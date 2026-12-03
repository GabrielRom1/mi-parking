import os
import uuid

from flask import current_app

from app.database import db
from app.models import IncidentReport, Reservation, Spots
from app.services.my_reservations import get_own_reservation, is_in_progress
from app.services.reservations import (
    ReservationError,
    _open_spots,
    _validate_spot,
    active_reservations_by_spot,
    eligible_lots,
    is_lot_active,
    now,
    usable_areas,
)

# The values the incident_type column accepts, with what the user sees.
INCIDENT_TYPES = {
    'Spot Occupied by Unauthorized Vehicle': 'Espacio ocupado por un vehículo no autorizado',
    'Spot Blocked/Inaccessible': 'Espacio bloqueado o inaccesible',
    'Other': 'Otro',
}

# The first bytes of each allowed image type, so a renamed file isn't accepted.
_IMAGE_SIGNATURES = {b'\x89PNG\r\n\x1a\n': 'png', b'\xff\xd8\xff': 'jpg'}

MAX_PHOTO_BYTES = 5 * 1024 * 1024
PHOTO_TOO_LARGE = f'La foto no puede pasar de {MAX_PHOTO_BYTES // (1024 * 1024)} MB.'
# The whole report request: the photo plus room for the other fields.
MAX_REPORT_REQUEST_BYTES = MAX_PHOTO_BYTES + 64 * 1024


def submit_report(user, reservation_id, incident_type, description=None, photo=None):
    """Save an 'Open' incident report for a reservation that's in progress, and cancel that reservation.
    Its spot can't be used, so the reservation is closed right away, a replacement, if accepted, is a new one
    """
    reservation = get_own_reservation(user, reservation_id)
    if not is_in_progress(reservation):
        raise ReservationError('Solo puedes reportar un incidente durante una reservación activa.')
    if reservation.incident_report is not None:
        raise ReservationError('Ya reportaste un incidente para esta reservación.')
    if incident_type not in INCIDENT_TYPES:
        raise ReservationError('Escoge el tipo de incidente.')
    description = (description or '').strip() or None
    if description is None and (incident_type == 'Other' or photo is None):
        raise ReservationError('Describe el incidente o añade una foto.')

    photo_path = _save_photo(photo) if photo is not None else None
    report = IncidentReport(
        user=user,
        reservation=reservation,
        incident_type=incident_type,
        description=description,
        photo_path=photo_path,
        status='Open',
    )
    db.session.add(report)
    try:
        db.session.flush()
        reservation.status = 'Cancelled'
        reservation.cancelation_reason = f'Cerrada por el reporte de incidente #{report.id}'
        db.session.commit()
    except Exception:
        db.session.rollback()
        if photo_path:
            os.remove(os.path.join(current_app.instance_path, photo_path))
        raise

    return report


def _save_photo(photo):
    """Save the photo under instance/uploads/incidents/ and return its path relative to instance/."""
    data = photo.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise ReservationError(PHOTO_TOO_LARGE)
    extension = next(
        (ext for signature, ext in _IMAGE_SIGNATURES.items() if data.startswith(signature)), None
    )
    if extension is None:
        raise ReservationError('La foto tiene que ser JPG o PNG.')

    relative = os.path.join('uploads', 'incidents', f'{uuid.uuid4().hex}.{extension}')
    absolute = os.path.join(current_app.instance_path, relative)
    os.makedirs(os.path.dirname(absolute), exist_ok=True)
    with open(absolute, 'wb') as file:
        file.write(data)
    return relative


def remaining_time(reservation, current=None):
    """(start, end) of what's left of the reservation. Reporting a few minutes early starts at the original start."""
    current = current or now()
    return max(current, reservation.start_time), reservation.end_time


def find_replacement(user, reservation, current=None):
    """A spot the user can take from now until the reservation's end, or None."""
    start, end = remaining_time(reservation, current)
    if start >= end:
        return None

    original_lot = reservation.spot.lot.parent or reservation.spot.lot
    lots = sorted(eligible_lots(user), key=lambda lot: lot.id != original_lot.id)
    for lot in lots:
        areas = [area for area in usable_areas(user, lot) if is_lot_active(area)]
        spots = [
            spot for spot in _open_spots(areas, start.date())
            if spot.id != reservation.spot_id and spot.is_reservable_by(user)
        ]
        if user.requires_accessible_spot:
            spots.sort(key=lambda spot: not spot.is_accessible)
        ranges = active_reservations_by_spot([spot.id for spot in spots], start, end)
        for spot in spots:
            if not ranges[spot.id] and _can_take(user, spot, start, end):
                return spot
    return None


def _can_take(user, spot, start, end):
    """The same spot checks reserve() does: role, lot active, schedules, accessibility."""
    try:
        _validate_spot(user, spot, start, end)
    except ReservationError:
        return False
    return True


def accept_replacement(user, reservation_id, spot_id):
    """Close the original reservation and reserve `spot_id` for the rest of its time."""
    original = get_own_reservation(user, reservation_id)
    report = original.incident_report
    if report is None:
        raise ReservationError('Esta reservación no tiene un reporte de incidente.')
    if report.replacement_reservation_id is not None:
        raise ReservationError('Ya aceptaste un espacio de reemplazo para este reporte.')
    start, end = remaining_time(original)
    if start >= end:
        raise ReservationError('Tu reservación ya terminó.')

    spot = db.session.get(Spots, spot_id)
    _validate_spot(user, spot, start, end)

    # Same write lock as reserve(), so nobody takes the spot between the check and the save.
    db.session.execute(db.update(Spots).where(Spots.id == spot.id).values(id=Spots.id))
    try:
        taken = (
            Reservation.active_overlapping(start, end)
            .filter(Reservation.spot_id == spot.id)
            .first()
        )
        if taken is not None:
            raise ReservationError('Ese espacio ya no está disponible. Reporta el problema a la administración.')

        original.cancelation_reason = f'Reemplazada por el reporte de incidente #{report.id}'
        # The user checks in again at the new spot.
        replacement = Reservation.create(user, spot, start, end)
        db.session.add(replacement)
        report.replacement_reservation = replacement
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return replacement


def decline_replacement(user, reservation_id):
    """Record that the user turned down the replacement. The original was already cancelled by submit_report().

    The report stays open for the admin.
    """
    original = get_own_reservation(user, reservation_id)
    report = original.incident_report
    if report is None:
        raise ReservationError('Esta reservación no tiene un reporte de incidente.')
    if report.replacement_reservation_id is not None:
        raise ReservationError('Ya aceptaste un espacio de reemplazo para este reporte.')
    original.cancelation_reason = f'Cerrada por el reporte de incidente #{report.id}: se rechazó el reemplazo'
    db.session.commit()
    return original
