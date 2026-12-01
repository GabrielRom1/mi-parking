"""Demo activity so every page has something to show: a week of reservations
(completed, cancelled, in progress and upcoming), incident reports in every
status with photos, and a lot scheduled for deletion.

Runs once, from init_db, while the database has no reservations. Times are
relative to when it runs, so the usage reports (today / last 7 days) and the
48-hour availability chart have data right away. To get fresh demo data later,
delete instance/app.sqlite and restart.
"""

import os
import random
import struct
import zlib
from datetime import datetime, time, timedelta

from flask import current_app

from app.database import db
from app.models import IncidentReport, Lots, Reservation, Role, Spots, User
from app.services.reservations import is_lot_active, is_spot_open, now, usable_areas

# (name, location, is_paid, floors) — a lot with reservations, scheduled for
# deletion, so Lot Management shows its "Programado" state.
SCHEDULED_LOT = (
    "Anexo Pedreira", "Detrás del Edificio Pedreira", False, (("estudiante", 6, 0),),
)

# How often each lot is picked, so the usage ranking has a clear order.
LOT_WEIGHTS = {
    "Estudios Generales": 6,
    "Torre Norte": 4,
    "Plaza Universitaria": 3,
    "Facultad de Ciencias": 2,
    SCHEDULED_LOT[0]: 1,
}

# Start hours weighted toward the morning and lunch rushes, so the peak and the
# frequency chart have a shape.
START_HOURS = {7: 3, 8: 8, 9: 7, 10: 5, 11: 4, 12: 6, 13: 6, 14: 4, 15: 3, 16: 3, 17: 4, 18: 2, 19: 1, 20: 1}

CANCEL_REASONS = (
    "Cambio de horario.",
    "Se canceló la clase.",
    "Ya no necesito el espacio.",
    "Voy a llegar en transporte público.",
)

PHOTO_VEHICLE = "uploads/incidents/demo-vehiculo-no-autorizado.png"
PHOTO_BLOCKED = "uploads/incidents/demo-espacio-bloqueado.png"


def seed_demo_activity():
    if Reservation.query.first() is not None:
        return
    current = now()
    rng = random.Random(4030)
    users = _demo_users()
    if not users:
        return

    scheduled_lot = _create_scheduled_lot()
    seeder = _Seeder(current, rng, users)

    # The seeder queries spots while it builds reservations; don't flush half-built ones.
    with db.session.no_autoflush:
        seeder.add_scripted()
        for offset in range(-6, 2):
            day = current.date() + timedelta(days=offset)
            # Busy weekdays, quiet weekends; tomorrow only has what fits in the 48-hour window.
            count = 20 if day.weekday() >= 5 else 70
            seeder.add_random(day, count)

    _write_demo_photos()
    db.session.commit()

    if scheduled_lot is not None:
        # The lot has reservations, so deleting it only schedules the deletion.
        Lots.schedule_parent_deletion(scheduled_lot.id)


def _demo_users():
    """Demo users who can reserve (everyone with a student or staff role)."""
    return [
        user for user in User.query.filter(User.email.like('%@example.demo')).all()
        if user.role is not None and user.role.name in ('estudiante', 'empleado')
    ]


def _create_scheduled_lot():
    name, location, is_paid, floors = SCHEDULED_LOT
    if Lots.get_lot_by_name(name) is not None:
        return None
    roles = {role.name: role for role in Role.query.all()}
    lot = Lots(name=name, location=location, is_paid=is_paid, is_active=True, accessible=False)
    for number, (role_name, capacity, accessible_capacity) in enumerate(floors, start=1):
        floor = Lots(
            name=f"{name} · Piso {number}",
            location=location,
            is_paid=is_paid,
            is_active=True,
            accessible=accessible_capacity > 0,
            role=roles.get(role_name),
        )
        floor.spots = [Spots(is_accessible=spot < accessible_capacity) for spot in range(capacity)]
        lot.floors.append(floor)
    db.session.add(lot)
    db.session.commit()
    return lot


class _Seeder:
    def __init__(self, current, rng, users):
        self.current = current
        self.rng = rng
        self.users = users
        self.by_email = {user.email: user for user in users}
        self.slot = timedelta(minutes=current_app.config['RESERVATION_SLOT_MINUTES'])
        self.opening = current_app.config['RESERVATION_OPENING_HOUR']
        self.closing = current_app.config['RESERVATION_CLOSING_HOUR']
        self.window_end = current + timedelta(hours=current_app.config['RESERVATION_WINDOW_HOURS'])
        self.lots = Lots.query.filter(Lots.parent_id.is_(None)).order_by(Lots.id).all()
        self.user_times = {}
        self.spot_times = {}

    # ---- Times ----

    def _day_open(self, day):
        return datetime.combine(day, time(self.opening))

    def _day_close(self, day):
        return datetime.combine(day, time(self.closing))

    def _floor_slot(self, moment):
        minutes = moment.minute - moment.minute % (self.slot.seconds // 60)
        return moment.replace(minute=minutes, second=0, microsecond=0)

    # ---- Spots ----

    def _free(self, times, start, end):
        return all(end <= taken_start or taken_end <= start for taken_start, taken_end in times)

    def _find_spot(self, user, lot, start, end):
        """A free spot in `lot` this user may take, preferring accessible ones for users who need them."""
        spots = [
            spot
            for area in usable_areas(user, lot) if is_lot_active(area)
            for spot in sorted(area.spots, key=lambda spot: spot.id)
            if is_spot_open(spot, start.date()) and spot.is_reservable_by(user)
            and self._free(self.spot_times.get(spot.id, ()), start, end)
        ]
        if user.requires_accessible_spot:
            spots.sort(key=lambda spot: not spot.is_accessible)
        else:
            self.rng.shuffle(spots)
        return spots[0] if spots else None

    # ---- Reservations ----

    def _add(self, user, lot, start, end, cancelled=False):
        """Book a spot in `lot`, with the status a real reservation would have by now. None if nothing fits."""
        if lot is None or not self._free(self.user_times.get(user.id, ()), start, end):
            return None
        spot = self._find_spot(user, lot, start, end)
        if spot is None:
            return None

        reservation = Reservation(user=user, spot=spot, start_time=start, end_time=end)
        if cancelled:
            reservation.status = 'Cancelled'
            reservation.cancelation_reason = self.rng.choice(CANCEL_REASONS)
        elif end <= self.current:
            reservation.status = 'Completed'
            reservation.check_in_time = start + timedelta(minutes=self.rng.randint(0, 12))
            reservation.check_out_time = end - timedelta(minutes=self.rng.randint(0, 25))
        else:
            reservation.status = 'Active'
            if start <= self.current:
                reservation.check_in_time = start + timedelta(minutes=self.rng.randint(0, 10))

        db.session.add(reservation)
        if not cancelled:
            self.user_times.setdefault(user.id, []).append((start, end))
            self.spot_times.setdefault(spot.id, []).append((start, end))
        return reservation

    def _lot(self, name):
        return next((lot for lot in self.lots if lot.name == name), None)

    def add_random(self, day, count):
        """`count` reservations on `day` from random demo users, spread over the lots."""
        lots = [lot for lot in self.lots if lot.name in LOT_WEIGHTS]
        weights = [LOT_WEIGHTS[lot.name] for lot in lots]
        hours, hour_weights = list(START_HOURS), list(START_HOURS.values())
        added = attempts = 0
        while added < count and attempts < count * 10:
            attempts += 1
            hour = self.rng.choices(hours, hour_weights)[0]
            start = datetime.combine(day, time(hour, self.rng.choice((0, 30))))
            end = min(start + self.slot * self.rng.randint(2, 8), self._day_close(day))
            if start >= self.window_end or end <= start:
                continue
            cancelled = self.rng.random() < 0.1
            if self._add(self.rng.choice(self.users), self.rng.choices(lots, weights)[0], start, end, cancelled):
                added += 1

    def add_scripted(self):
        """Reservations for the main demo logins, and the incident reports."""
        today = self.current.date()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        student = self.by_email.get('estudiante@example.demo')
        staff = self.by_email.get('empleado@example.demo')
        accessible = self.by_email.get('estudiante.accesible@example.demo')
        others = [user for user in self.users if user not in (student, staff, accessible)]
        other_student = next((u for u in others if u.role.name == 'estudiante' and not u.requires_accessible_spot), None)
        other_staff = next((u for u in others if u.role.name == 'empleado' and not u.requires_accessible_spot), None)

        # A reservation that started about an hour ago (or the latest one that fits today).
        recent_start = max(
            self._day_open(today),
            self._floor_slot(min(self.current, self._day_close(today))) - timedelta(hours=1),
        )
        if recent_start + timedelta(minutes=30) > self.current:
            recent_start = datetime.combine(yesterday, time(15))
        recent_end = min(recent_start + timedelta(hours=3), self._day_close(recent_start.date()))

        def at(day, hour, minute=0):
            return datetime.combine(day, time(hour, minute))

        def incident(reservation, kind, status, description=None, photo=None, notes=None, delay=20):
            if reservation is None:
                return
            db.session.add(IncidentReport(
                user=reservation.user,
                reservation=reservation,
                incident_type=kind,
                status=status,
                description=description,
                photo_path=photo,
                admin_notes=notes,
                created_at=min(reservation.start_time + timedelta(minutes=delay), self.current - timedelta(minutes=1)),
            ))

        if student:
            incident(
                self._add(student, self._lot('Estudios Generales'), recent_start, recent_end),
                'Spot Occupied by Unauthorized Vehicle', 'Open',
                'Hay un carro rojo sin permiso estacionado en mi espacio.', PHOTO_VEHICLE,
            )
            self._add(student, self._lot('Torre Norte'), at(tomorrow, 9), at(tomorrow, 11))
            self._add(student, self._lot('Estudios Generales'), at(today - timedelta(days=4), 8), at(today - timedelta(days=4), 12))

        if staff:
            incident(
                self._add(staff, self._lot('Facultad de Ciencias'), at(yesterday, 9), at(yesterday, 13)),
                'Spot Blocked/Inaccessible', 'In Progress',
                'Hay conos y una carretilla de construcción bloqueando la entrada al espacio.', PHOTO_BLOCKED,
                'Se le notificó a Planificación y Construcción. Esperando que retiren el equipo.',
            )
            self._add(staff, self._lot('Facultad de Ciencias'), at(tomorrow, 13), at(tomorrow, 15))

        if accessible:
            incident(
                self._add(accessible, self._lot('Plaza Universitaria'), at(today - timedelta(days=2), 10), at(today - timedelta(days=2), 12)),
                'Spot Occupied by Unauthorized Vehicle', 'Resolved',
                'Un vehículo sin rótulo de impedido estaba en el espacio accesible.', None,
                'Seguridad emitió un boleto y el vehículo fue removido a las 10:40 a. m.', delay=10,
            )
            self._add(accessible, self._lot('Plaza Universitaria'), at(tomorrow, 10), at(tomorrow, 12))

        if other_student:
            incident(
                self._add(other_student, self._lot('Torre Norte'), at(today - timedelta(days=3), 13), at(today - timedelta(days=3), 16)),
                'Other', 'Resolved',
                'La luz del piso 1 no funciona y el área del espacio está muy oscura.', None,
                'Se reportó a mantenimiento y reemplazaron la bombilla.',
            )
            incident(
                self._add(other_student, self._lot('Estudios Generales'), at(today - timedelta(days=5), 8), at(today - timedelta(days=5), 10)),
                'Spot Blocked/Inaccessible', 'Resolved',
                None, PHOTO_BLOCKED,
                'Los conos se colocaron por error. Ya se removieron.', delay=5,
            )

        if other_staff:
            incident(
                self._add(other_staff, self._lot('Torre Norte'), max(self._day_open(recent_start.date()), recent_start - timedelta(hours=1)), recent_end),
                'Spot Occupied by Unauthorized Vehicle', 'Open',
                'Una guagua blanca ocupa el espacio desde temprano.', None,
            )


# ---- Demo photos ----

def _write_demo_photos():
    """Save the photos where services.incidents saves uploads (photo_path is relative to instance/)."""
    for relative, drawing in ((PHOTO_VEHICLE, _vehicle_scene()), (PHOTO_BLOCKED, _blocked_scene())):
        path = os.path.join(current_app.instance_path, *relative.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, 'wb') as file:
                file.write(_png(*drawing))


ASPHALT = (74, 74, 78)
LINE = (236, 236, 228)


def _stalls():
    """Asphalt with white stall lines."""
    shapes = [(0, 0, 640, 400, ASPHALT)]
    shapes += [(x, 40, x + 8, 400, LINE) for x in (70, 250, 430, 610)]
    shapes.append((0, 32, 640, 40, LINE))
    return shapes


def _vehicle_scene():
    """A red car parked in the middle stall."""
    shapes = _stalls()
    shapes += [
        (282, 70, 400, 360, (176, 22, 36)),     # body
        (296, 120, 386, 180, (40, 48, 60)),     # windshield
        (296, 270, 386, 320, (40, 48, 60)),     # rear window
        (270, 100, 282, 150, (24, 24, 24)), (400, 100, 412, 150, (24, 24, 24)),  # wheels
        (270, 280, 282, 330, (24, 24, 24)), (400, 280, 412, 330, (24, 24, 24)),
        (296, 72, 316, 82, (255, 228, 140)), (366, 72, 386, 82, (255, 228, 140)),  # headlights
    ]
    return 640, 400, shapes


def _blocked_scene():
    """Orange cones and a barrier across the middle stall."""
    shapes = _stalls()
    for x in (290, 340, 390):
        shapes += [
            (x - 6, 300, x + 30, 312, (30, 30, 30)),   # base
            (x, 200, x + 24, 300, (240, 110, 20)),     # cone
            (x, 235, x + 24, 250, (250, 250, 250)),    # stripe
        ]
    shapes += [(270, 150, 440, 170, (250, 200, 30))] + [(x, 150, x + 18, 170, (30, 30, 30)) for x in range(282, 440, 40)]
    shapes += [(276, 170, 284, 300, (160, 160, 160)), (426, 170, 434, 300, (160, 160, 160))]
    return 640, 400, shapes


def _png(width, height, shapes):
    """An RGB PNG built from filled rectangles (x0, y0, x1, y1, color), drawn in order."""
    rows = [bytearray(width * 3) for _ in range(height)]
    for x0, y0, x1, y1, color in shapes:
        x0, x1 = max(0, x0), min(width, x1)
        span = bytes(color) * (x1 - x0)
        for y in range(max(0, y0), min(height, y1)):
            rows[y][x0 * 3:x1 * 3] = span
    raw = b''.join(b'\x00' + bytes(row) for row in rows)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (
        b'\x89PNG\r\n\x1a\n'
        + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(raw, 9))
        + chunk(b'IEND', b'')
    )
