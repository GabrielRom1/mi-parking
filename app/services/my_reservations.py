from datetime import timedelta

from flask import current_app

from app.database import db
from app.models import Reservation
from app.services.reservations import ReservationError, check_out_reservation, now

# How early before the start time a user can check in.
CHECK_IN_EARLY = timedelta(minutes=10)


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
        .filter(Reservation.user_id == user.id, Reservation.status == 'Active')
        .order_by(Reservation.start_time)
        .all()
    )
    return {
        'current': [r for r in active if r.start_time <= current],
        'upcoming': [r for r in active if r.start_time > current],
    }


# Cancel

def cancel(user, reservation_id, reason=None):
    """Steps 1 and 3: cancel an upcoming reservation and save the optional reason."""
    reservation = get_own_reservation(user, reservation_id)
    if reservation.status != 'Active':
        raise ReservationError('Esta reservación ya no está activa.')
    if reservation.start_time <= now():
        raise ReservationError('Esta reservación ya comenzó. Usa “Check out”.')

    reservation.status = 'Cancelled'
    reservation.cancelation_reason = (reason or '').strip() or None
    db.session.commit()
    return reservation


# Check in

def is_in_progress(reservation, current=None):
    """Active, and between CHECK_IN_EARLY before the start and the end."""
    current = current or now()
    return (
        reservation.status == 'Active'
        and reservation.start_time - CHECK_IN_EARLY <= current < reservation.end_time
    )


def check_in(user, reservation_id):
    """Record that the user arrived."""
    reservation = get_own_reservation(user, reservation_id)
    if reservation.status != 'Active':
        raise ReservationError('Esta reservación ya no está activa.')
    if reservation.check_in_time is not None:
        raise ReservationError('Ya registraste tu llegada.')
    current = now()
    opens = reservation.start_time - CHECK_IN_EARLY
    closes = reservation.start_time + timedelta(
        minutes=current_app.config['RESERVATION_CHECK_IN_GRACE_MINUTES']
    )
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
    if reservation.start_time > now():
        raise ReservationError('Esta reservación aún no comienza. Puedes cancelarla.')
    if reservation.check_in_time is None:
        raise ReservationError('Primero tienes que registrar tu llegada.')
    return check_out_reservation(reservation)


