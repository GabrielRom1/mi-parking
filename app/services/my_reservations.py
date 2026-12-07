from datetime import timedelta

from flask import current_app

from app.database import db
from app.models import Lots, Reservation, Spots
from app.services.notifications import (
    send_cancellation_email,
    send_checkout_timeout_email,
)
from app.services.reservations import (
    ReservationError,
    _closing,
    _schedule_limit,
    _slot,
    check_out_reservation,
    now,
)

NO_SHOW_REASON = 'Sin check-in dentro del periodo de gracia'
NO_CHECKOUT_REASON = 'Sin check-out dentro del periodo de gracia'


def cancel_no_shows(user=None):
    """Cancel the active reservations whose check-in closed without one (check_in_closes()).

    The scheduler runs this every minute for everyone (app/jobs.py). The pages run it for
    the current user too, so a reservation is never shown active after its check-in closed.
    Returns the cancelled reservations.
    """
    deadline = now() - timedelta(minutes=current_app.config['RESERVATION_CHECK_IN_GRACE_MINUTES'])
    query = Reservation.active_without_check_in_before(deadline)
    if user is not None:
        query = query.filter(Reservation.user_id == user.id)
    reservations = query.all()
    if not reservations:
        return []
    for reservation in reservations:
        reservation.status = 'Cancelled'
        reservation.cancelation_reason = NO_SHOW_REASON
    db.session.commit()
    for reservation in reservations:
        send_cancellation_email(reservation.user, reservation)
    return reservations


def cancel_overdue_checkouts(user=None):
    """Cancel the checked-in reservations that ended RESERVATION_CHECKOUT_GRACE_MINUTES ago without a check-out.

    The scheduler runs this every minute for everyone (app/jobs.py). The pages run it for
    the current user too, so an old reservation is never shown as in progress.
    Returns the cancelled reservations.
    """
    deadline = now() - timedelta(minutes=current_app.config['RESERVATION_CHECKOUT_GRACE_MINUTES'])
    query = Reservation.checked_in_without_checkout_before(deadline)
    if user is not None:
        query = query.filter(Reservation.user_id == user.id)
    reservations = query.all()
    if not reservations:
        return []
    for reservation in reservations:
        reservation.status = 'Cancelled'
        reservation.cancelation_reason = NO_CHECKOUT_REASON
    db.session.commit()
    for reservation in reservations:
        send_checkout_timeout_email(reservation.user, reservation)
    return reservations


MAX_REASON_LENGTH = 500


def get_own_reservation(user, reservation_id):
    """The user's reservation. Someone else's counts as not found."""
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.user_id != user.id:
        raise ReservationError('No encontramos esa reservación.')
    return reservation


def my_reservations(user, current=None):
    """The user's active reservations: 'current' have started, 'upcoming' haven't."""
    current = current or now()
    active = (
        Reservation.query
        .filter(Reservation.user_id == user.id, Reservation.status == 'Active',
                Reservation.spot_id.isnot(None))
        .order_by(Reservation.start_time)
        .all()
    )
    return {
        'current': [r for r in active if r.start_time <= current],
        'upcoming': [r for r in active if r.start_time > current],
    }


def past_reservations(user):
    """user's completed and cancelled reservations"""
    return (
        Reservation.query
        .filter(Reservation.user_id == user.id, Reservation.status != 'Active',
                Reservation.spot_id.isnot(None))
        .order_by(Reservation.start_time.desc())
        .all()
    )

# REQ.3.2 Cancel

def cancel(user, reservation_id, reason=None):
    """Steps 1 and 3: cancel a reservation the user hasn't checked in to, and save the optional reason."""
    reservation = get_own_reservation(user, reservation_id)
    if reservation.status != 'Active':
        raise ReservationError('Esta reservación ya no está activa.')
    if reservation.check_in_time is not None:
        raise ReservationError('Ya registraste tu llegada. Usa “Check out”.')

    reason = (reason or '').strip() or None
    if reason is not None and len(reason) > MAX_REASON_LENGTH:
        raise ReservationError('La razón no puede pasar de 500 caracteres.')

    reservation.status = 'Cancelled'
    reservation.cancelation_reason = reason
    db.session.commit()
    return reservation


# Check in

def is_in_progress(reservation, current=None):
    """Active, and between check_in_opens() and the end."""
    current = current or now()
    return (
        reservation.status == 'Active'
        and check_in_opens(reservation) <= current < reservation.end_time
    )

def check_in_closes(reservation):
    """When check-in stops being possible: RESERVATION_CHECK_IN_GRACE_MINUTES after the start."""
    return reservation.start_time + timedelta(
        minutes=current_app.config['RESERVATION_CHECK_IN_GRACE_MINUTES']
    )


def check_in_opens(reservation):
    """The earliest time the user can check in: RESERVATION_CHECK_IN_EARLY_MINUTES before the start."""
    return reservation.start_time - timedelta(
        minutes=current_app.config['RESERVATION_CHECK_IN_EARLY_MINUTES']
    )


def check_in(user, reservation_id):
    """Record that the user arrived."""
    cancel_no_shows(user)
    reservation = get_own_reservation(user, reservation_id)
    if reservation.status == 'Cancelled' and reservation.cancelation_reason == NO_SHOW_REASON:
        raise ReservationError(
            'Pasó el tiempo para registrar tu llegada y la reservación se canceló automáticamente.'
        )
    if reservation.status != 'Active':
        raise ReservationError('Esta reservación ya no está activa.')
    if reservation.check_in_time is not None:
        raise ReservationError('Ya registraste tu llegada.')
    current = now()
    opens = check_in_opens(reservation)
    closes = check_in_closes(reservation)
    if current < opens:
        raise ReservationError(
            f"Todavía es temprano. Puedes registrar tu llegada desde las {opens.strftime('%I:%M %p').lstrip('0')}."
        )
    if current >= closes:
        raise ReservationError('Ya pasó el tiempo para registrar tu llegada.')

    reservation.check_in_time = current
    db.session.commit()
    return reservation


# Check out

def check_out(user, reservation_id):
    """End the user's reservation."""
    reservation = get_own_reservation(user, reservation_id)
    if reservation.status != 'Active':
        raise ReservationError('Esta reservación ya no está activa.')
    if reservation.check_in_time is None:
        raise ReservationError('Primero tienes que registrar tu llegada.')
    return check_out_reservation(reservation)


# Extension

def extension_ends(current_end, max_slots, slot, limit, is_free):
    """End times one to `max_slots` slots after `current_end`, stopping at the first that doesn't fit."""
    ends = []
    for count in range(1, max_slots + 1):
        end = current_end + slot * count
        if end > limit or not is_free(end):
            break
        ends.append(end)
    return ends


def extension_options(reservation, current=None):
    """The new end times the user can pick, with the same rules as extension_available()."""
    current = current or now()
    if (
        reservation.status != 'Active'
        or reservation.check_in_time is None
        or reservation.check_out_time is not None
        or reservation.end_time <= current
    ):
        return []

    spot = reservation.spot
    limit = _closing(reservation.end_time.date())
    scheduled = _schedule_limit(spot, Lots.reservable_until(spot.lot_id))
    if scheduled is not None:
        limit = min(limit, scheduled)

    def is_free(end):
        overlapping = (
            Reservation.active_overlapping(reservation.end_time, end)
            .filter(Reservation.id != reservation.id)
        )
        return (
            overlapping.filter(Reservation.spot_id == reservation.spot_id).first() is None
            and overlapping.filter(Reservation.user_id == reservation.user_id).first() is None
        )

    return extension_ends(
        reservation.end_time,
        current_app.config['RESERVATION_MAX_EXTENSION_SLOTS'],
        _slot(),
        limit,
        is_free,
    )


def extend(user, reservation_id, new_end):
    """Move the end time to `new_end`, one of extension_options()."""
    reservation = get_own_reservation(user, reservation_id)
    try:
        # Same write lock as reserve(), so the options are checked again right before saving.
        db.session.execute(
            db.update(Spots).where(Spots.id == reservation.spot_id).values(id=Spots.id)
        )
        db.session.refresh(reservation, with_for_update=True)
        if new_end not in extension_options(reservation):
            raise ReservationError('Esa hora ya no está disponible. Escoge otra.')

        reservation.end_time = new_end
        reservation.checkout_reminder_sent_at = None
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return reservation
