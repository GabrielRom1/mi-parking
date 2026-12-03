from datetime import datetime, timedelta

from flask import Blueprint, Response, abort, current_app, flash, jsonify, render_template, request, session
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.exceptions import RequestEntityTooLarge
from flask_wtf import FlaskForm
from flask_wtf.csrf import generate_csrf

from app.database import db
from app.decorators import role_required
from app.forms.incident_form import IncidentReportForm, ReplacementDecisionForm
from app.forms.my_reservations_form import (
    END_TIME_FORMAT,
    CancelReservationForm,
    CheckInForm,
    CheckOutForm,
    ExtendReservationForm,
)
from app.forms.quick_find_form import QuickFindForm
from app.forms.reservation_form import CheckoutActionForm, ReservationForm
from app.models import Lots, Reservation, Spots, User
from app.services import incidents, my_reservations
from app.services.calendar import build_ics, ics_filename
from app.services.notifications import checkout_action_url, send_email, send_cancellation_email
from app.view_as import enter_user_view_for_admins

from app.services.reservations import (
    ReservationError,
    can_use_area,
    check_out_reservation,
    chart_columns,
    default_range,
    extend_reservation,
    extension_available,
    eligible_lots,
    floor_number,
    is_lot_active,
    now,
    parse_range,
    reserve,
    spot_grid,
    spot_label,
    usable_areas,
    window_end,
)
from app.services.search import (
    DEFAULT_DURATION,
    DURATION_CHOICES,
    SORT_CHOICES,
    accessible_filter_on,
    quick_find,
    quick_find_range,
    release_holds,
    search_lots,
    sort_heading,
    starts_now,
)

reservations_bp = Blueprint('reservations', __name__)
# These are user pages, so an admin who opens one switches to 'View as user'.
reservations_bp.before_request(enter_user_view_for_admins)

_DAYS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
_MONTHS = (
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
    'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
)
_ROLE_NAMES = {'estudiante': 'Estudiantes', 'empleado': 'Empleados', 'admin': 'Administradores'}


@reservations_bp.app_template_filter('fecha')
def _format_date(value):
    """martes, 27 de octubre"""
    return f'{_DAYS[value.weekday()]}, {value.day} de {_MONTHS[value.month - 1]}'


@reservations_bp.app_template_filter('fecha_corta')
def _format_short_date(value):
    """mar 27 oct"""
    return f'{_DAYS[value.weekday()][:3]} {value.day} {_MONTHS[value.month - 1][:3]}'


@reservations_bp.app_template_filter('hora')
def _format_time(value):
    """9:30 AM"""
    return value.strftime('%I:%M %p').lstrip('0')


def _current_user():
    return db.session.get(User, session['user_id'])


def _get_lot(user, lot_id):
    """A top-level lot the user can use: 404 if it doesn't exist, 403 if their role can't use it."""
    lot = db.session.get(Lots, lot_id)
    if lot is None or lot.parent_id is not None:
        abort(404)
    if not usable_areas(user, lot):
        abort(403)
    return lot


def _chart_lot(user):
    """The lot picked in the chart's selector, or None for all eligible lots."""
    lot_id = request.args.get('lot', type=int)
    if lot_id is None:
        return None
    lot = db.session.get(Lots, lot_id)
    return lot if lot in eligible_lots(user) else None


def _accessible_only(user):
    """The "Solo espacios accesibles" checkbox, ignored for users who aren't offered it."""
    return accessible_filter_on(user, request.args.get('accessible'))


def _quick_find_form(user):
    form = QuickFindForm()
    form.lot.choices = [('', 'Cualquier lote')] + [
        (str(lot.id), lot.name) for lot in eligible_lots(user) if is_lot_active(lot)
    ]
    form.duration.choices = DURATION_CHOICES
    if form.duration.data is None:
        form.duration.data = DEFAULT_DURATION
    return form


@reservations_bp.route('/', methods=['GET'])
@role_required()
def index():
    user = _current_user()
    current = now()
    start, end = default_range(current)
    return render_template(
        'reservations/index.html',
        user=user,
        role_name=_ROLE_NAMES.get(user.role.name) if user.role else None,
        columns=chart_columns(user, current=current),
        lots=search_lots(user, start, end) if start else [],
        all_lots=eligible_lots(user),
        sort_choices=SORT_CHOICES,
        sort_heading=sort_heading('available'),
        csrf=generate_csrf(),  # for the Quick Find requests the page sends without a form
        accessible_filter=bool(user.requires_accessible_spot),
        chart_lot=None,
        window_end=window_end(current),
        start=start,
        end=end,
    )


@reservations_bp.route('/chart', methods=['GET'])
@role_required()
def chart():
    user = _current_user()
    lot = _chart_lot(user)
    return render_template(
        'reservations/include/chart.html',
        columns=chart_columns(user, lot, accessible_only=_accessible_only(user)),
        chart_lot=lot,
    )


@reservations_bp.route('/lots', methods=['GET'])
@role_required()
def lots():
    user = _current_user()
    start, end = parse_range(request.args)
    query = request.args.get('q', '')
    order = request.args.get('sort', 'available')
    lots = search_lots(
        user, start, end,
        query=query,
        order=order,
        accessible_only=_accessible_only(user),
    ) if start else []
    return render_template(
        'reservations/include/lots.html',
        lots=lots,
        searching=bool(query.strip()) or _accessible_only(user),
        sort_heading=sort_heading(order),
        chart_lot=_chart_lot(user),
        start=start,
        end=end,
    )


@reservations_bp.route('/lots/<int:lot_id>/spots', methods=['GET'])
@role_required()
def choose_spot(lot_id):
    user = _current_user()
    lot = _get_lot(user, lot_id)
    start, end = parse_range(request.args)
    return render_template(
        'reservations/include/choose_spot.html',
        lot=lot,
        floors=spot_grid(user, lot, start, end, accessible_only=_accessible_only(user)),
        lot_active=is_lot_active(lot),
        selected=request.args.get('spot', type=int),
        start=start,
        end=end,
    )


@reservations_bp.route('/spots/<int:spot_id>/confirm', methods=['GET'])
@role_required()
def confirm(spot_id):
    user = _current_user()
    spot = db.session.get(Spots, spot_id)
    if spot is None or spot.lot is None:
        abort(404)
    if not can_use_area(user, spot.lot):
        abort(403)
    start, end = parse_range(request.args)
    form = ReservationForm(data={'spot_id': spot.id, 'start_time': start, 'end_time': end})
    return render_template(
        'reservations/include/confirm.html',
        form=form,
        spot=spot,
        label=spot_label(spot),
        floor=floor_number(spot.lot),
        lot=spot.lot.parent or spot.lot,
        start=start,
        end=end,
    )


@reservations_bp.route('/', methods=['POST'])
@role_required()
def create():
    user = _current_user()
    form = ReservationForm()
    if not form.validate():
        if 'csrf_token' in form.errors:
            message = 'Tu sesión expiró. Recarga la página e inténtalo de nuevo.'
        else:
            message = 'Escoge un espacio y un horario en la gráfica e inténtalo de nuevo.'
        return jsonify(message=message), 422

    try:
        reservation = reserve(user, form.spot_id.data, form.start_time.data, form.end_time.data)
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    spot = reservation.spot
    details = {
        'reservation': reservation,
        'lot': spot.lot.parent or spot.lot,
        'label': spot_label(spot),
        'floor': floor_number(spot.lot),
    }
    email_sent = send_email(
        user.email,
        'Tu reservación en MiParking está confirmada',
        'reservation_confirmed',
        attachments=[(ics_filename(reservation), build_ics(reservation), 'text/calendar')],
        user=user,
        **details,
    )
    return jsonify(
        html=render_template(
            'reservations/include/confirmed.html', user=user, email_sent=email_sent, **details
        ),
    ), 201


@reservations_bp.route('/<int:reservation_id>/calendar.ics', methods=['GET'])
@role_required()
def calendar(reservation_id):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        abort(404)
    if reservation.user_id != session['user_id']:
        abort(403)
    return Response(
        build_ics(reservation),
        mimetype='text/calendar',
        headers={'Content-Disposition': f'attachment; filename={ics_filename(reservation)}'},
    )


def _reservation_from_checkout_token(token):
    serializer = URLSafeTimedSerializer(
        current_app.config['SECRET_KEY'],
        salt='reservation-checkout',
    )
    try:
        payload = serializer.loads(
            token,
        )
    except BadData:
        abort(404)

    if (
        not isinstance(payload, dict)
        or type(payload.get('reservation_id')) is not int
        or type(payload.get('user_id')) is not int
        or not isinstance(payload.get('end_time'), str)
        or payload.get('action') not in ('checkout', 'extend')
    ):
        abort(404)
    try:
        expected_end = datetime.fromisoformat(payload['end_time'])
    except ValueError:
        abort(404)

    reservation = db.session.get(Reservation, payload['reservation_id'])
    # An early check out moves end_time back, so a checked-out reservation
    # keeps working with its link and shows the "already checked out" page.
    if (
        reservation is None
        or reservation.user_id != payload['user_id']
        or (reservation.end_time != expected_end and reservation.check_out_time is None)
    ):
        abort(404)
    return reservation, expected_end, payload['action']


@reservations_bp.route('/checkout/<token>', methods=['GET', 'POST'])
def checkout_action(token):
    reservation, expected_end, token_action = _reservation_from_checkout_token(token)
    action = request.args.get('action', 'checkout')
    if action != token_action:
        abort(400)
    current = now()
    if token_action == 'extend' and current >= expected_end:
        abort(404)
    checkout_deadline = expected_end + timedelta(
        minutes=current_app.config['RESERVATION_CHECKOUT_GRACE_MINUTES']
    )
    if token_action == 'checkout' and current >= checkout_deadline:
        abort(404)
    if token_action == 'extend' and reservation.checkout_reminder_sent_at is None:
        abort(404)
    form = CheckoutActionForm()

    if request.method == 'POST':
        if not form.validate_on_submit():
            abort(400)
        if request.form.get('action') != token_action:
            abort(400)
        action = token_action
        if action == 'checkout':
            try:
                check_out_reservation(reservation)
            except ReservationError as error:
                flash(str(error), 'error')
            else:
                flash('Tu salida quedó confirmada. ¡Gracias!', 'success')
            return render_template(
                'reservations/checkout.html',
                reservation=reservation,
                action='checkout',
                form=form,
                can_extend=extension_available(
                    reservation, expected_end=expected_end
                ),
                extension_url=(
                    checkout_action_url(reservation, 'extend')
                    if extension_available(
                        reservation, expected_end=expected_end
                    )
                    else None
                ),
                checked_out=reservation.check_out_time is not None,
            )
        if action == 'extend':
            try:
                extend_reservation(reservation, expected_end)
            except ReservationError as error:
                db.session.rollback()
                flash(str(error), 'error')
            else:
                flash(
                    'Tu reservación se extendió por un bloque adicional.',
                    'success',
                )
            return render_template(
                'reservations/checkout.html',
                reservation=reservation,
                action='extend',
                form=form,
                can_extend=extension_available(
                    reservation, expected_end=expected_end
                ),
                extension_url=None,
                checked_out=reservation.check_out_time is not None,
            )
        abort(400)

    return render_template(
        'reservations/checkout.html',
        reservation=reservation,
        action=action,
        form=form,
        can_extend=extension_available(
            reservation, expected_end=expected_end
        ),
        extension_url=(
            checkout_action_url(reservation, 'extend')
            if token_action == 'checkout'
            and extension_available(reservation, expected_end=expected_end)
            else None
        ),
        checked_out=reservation.check_out_time is not None,
    )

@reservations_bp.route('/mine', methods=['GET'])
@role_required()
def mine():
    """Mis reservaciones (SRS REQ.3.2).

    Browsers get the page. Scripts that ask for JSON get the user's active
    reservations: 'current' have started, 'upcoming' haven't.
    """
    user = _current_user()
    if request.accept_mimetypes.best != 'application/json':
        my_reservations.cancel_no_shows(user)
        my_reservations.cancel_overdue_checkouts(user)
        active = my_reservations.my_reservations(user)
        return render_template(
            'reservations/mine.html',
            user=user,
            today=active['current'],
            upcoming=active['upcoming'],
            past=my_reservations.past_reservations(user),
            current=now(),
            spot_label=spot_label,
            form=CancelReservationForm(),
            incident_types=incidents.INCIDENT_TYPES,
            check_in_opens=my_reservations.check_in_opens,
            check_in_closes=my_reservations.check_in_closes,
        )
    groups = my_reservations.my_reservations(user)
    return jsonify(
        current=[_reservation_json(r) for r in groups['current']],
        upcoming=[_reservation_json(r) for r in groups['upcoming']],
    ), 200


@reservations_bp.route('/<int:reservation_id>/cancel', methods=['POST'])
@role_required()
def cancel(reservation_id):
    user = _current_user()
    form = CancelReservationForm()
    if not form.validate():
        return jsonify(message=_form_error_message(form)), 422
    try:
        reservation = my_reservations.cancel(user, reservation_id, form.reason.data)
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    # Confirmation email.
    email_sent = send_cancellation_email(user, reservation)
    return jsonify(
        message='Cancelamos tu reservación.'
        + (' Te enviamos un correo de confirmación.' if email_sent else ''),
    ), 200


@reservations_bp.route('/<int:reservation_id>/check-out', methods=['POST'])
@role_required()
def check_out(reservation_id):
    form = CheckOutForm()
    if not form.validate():
        return jsonify(message=_form_error_message(form)), 422
    try:
        my_reservations.check_out(_current_user(), reservation_id)
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    return jsonify(message='Registramos tu salida.'), 200


def _form_error_message(form):
    """Same expired-session message as create(), otherwise the first field error."""
    if 'csrf_token' in form.errors:
        return 'Tu sesión expiró. Recarga la página e inténtalo de nuevo.'
    for errors in form.errors.values():
        if errors:
            return errors[0]
    return 'No pudimos completar la acción. Inténtalo de nuevo.'


@reservations_bp.route('/<int:reservation_id>/extend', methods=['GET'])
@role_required()
def extension_options(reservation_id):
    """The choices for the new end time dropdown."""
    try:
        reservation = my_reservations.get_own_reservation(_current_user(), reservation_id)
    except ReservationError as error:
        return jsonify(message=str(error)), 404
    form = ExtendReservationForm()
    form.set_choices(my_reservations.extension_options(reservation))
    return jsonify(
        options=[{'value': value, 'label': label} for value, label in form.new_end.choices],
    ), 200


@reservations_bp.route('/<int:reservation_id>/extend', methods=['POST'])
@role_required()
def extend(reservation_id):
    user = _current_user()
    try:
        reservation = my_reservations.get_own_reservation(user, reservation_id)
    except ReservationError as error:
        return jsonify(message=str(error)), 404

    if not my_reservations.extension_options(reservation):
        return jsonify(message='Esta reservación no se puede extender en este momento.'), 422
    form = ExtendReservationForm()
    if not form.validate():
        return jsonify(message=_form_error_message(form)), 422
    try:
        new_end = datetime.strptime(form.new_end.data, END_TIME_FORMAT)
    except ValueError:
        return jsonify(message='Escoge una hora de la lista.'), 422

    try:
        reservation = my_reservations.extend(user, reservation_id, new_end)
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    return jsonify(
        message=f'Extendimos tu reservación hasta las {_format_time(reservation.end_time)}.',
        end_time=reservation.end_time.isoformat(),
    ), 200


@reservations_bp.route('/<int:reservation_id>/check-in', methods=['POST'])
@role_required()
def check_in(reservation_id):
    form = CheckInForm()
    if not form.validate():
        return jsonify(message=_form_error_message(form)), 422
    try:
        my_reservations.check_in(_current_user(), reservation_id)
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    return jsonify(message='Registramos tu llegada.'), 200


@reservations_bp.route('/<int:reservation_id>/incident', methods=['POST'])
@role_required()
def report_incident(reservation_id):
    """Save the report, then offer a replacement spot for the rest of the reservation."""
    user = _current_user()
    # Rejects a bigger upload from its size header, before the body is read.
    request.max_content_length = incidents.MAX_REPORT_REQUEST_BYTES
    try:
        form = IncidentReportForm()
        valid = form.validate()
    except RequestEntityTooLarge:
        return jsonify(message=incidents.PHOTO_TOO_LARGE), 413
    if not valid:
        return jsonify(message=_form_error_message(form)), 422
    try:
        report = incidents.submit_report(
            user, reservation_id, form.incident_type.data, form.description.data, form.uploaded_photo()
        )
    except ReservationError as error:
        return jsonify(message=str(error)), 422

    reservation = report.reservation
    start, end = incidents.remaining_time(reservation)
    spot = incidents.find_replacement(user, reservation, start)
    if spot is None:
        return jsonify(
            message='Recibimos tu reporte. No hay espacios de reemplazo disponibles.',
            report_id=report.id,
            replacement=None,
        ), 201

    # Remember the offer, so the decision endpoint reserves this spot and not one sent by the client.
    offers = session.get('replacement_offers', {})
    offers[str(reservation.id)] = spot.id
    session['replacement_offers'] = offers
    return jsonify(
        message='Recibimos tu reporte. Encontramos un espacio de reemplazo.',
        report_id=report.id,
        replacement=_spot_offer(spot, start, end),
    ), 201


@reservations_bp.route('/<int:reservation_id>/incident/replacement', methods=['POST'])
@role_required()
def replacement_decision(reservation_id):
    """Accept or decline the replacement spot offered by report_incident()."""
    user = _current_user()
    form = ReplacementDecisionForm()
    if not form.validate():
        return jsonify(message=_form_error_message(form)), 422

    offers = session.get('replacement_offers', {})
    spot_id = offers.get(str(reservation_id))
    if spot_id is None:
        return jsonify(message='No tienes una oferta de reemplazo pendiente para esta reservación.'), 422

    if form.decision.data == 'decline':
        try:
            incidents.decline_replacement(user, reservation_id)
        except ReservationError as error:
            return jsonify(message=str(error)), 422
        offers.pop(str(reservation_id))
        session['replacement_offers'] = offers
        return jsonify(
            message='Rechazaste el espacio de reemplazo y cerramos tu reservación. Tu reporte sigue abierto para administración.',
        ), 200

    try:
        replacement = incidents.accept_replacement(user, reservation_id, spot_id)
    except ReservationError as error:
        return jsonify(message=str(error)), 422
    offers.pop(str(reservation_id))
    session['replacement_offers'] = offers

    # Same confirmation email as a new reservation.
    spot = replacement.spot
    email_sent = send_email(
        user.email,
        'Tu reservación de reemplazo en MiParking está confirmada',
        'reservation_confirmed',
        attachments=[(ics_filename(replacement), build_ics(replacement), 'text/calendar')],
        user=user,
        reservation=replacement,
        lot=spot.lot.parent or spot.lot,
        label=spot_label(spot),
        floor=floor_number(spot.lot),
    )
    return jsonify(
        message='Aceptaste el espacio de reemplazo. Recuerda registrar tu llegada en el nuevo espacio.'
        + (' Te enviamos los detalles por correo.' if email_sent else ''),
        reservation_id=replacement.id,
        replacement=_spot_offer(spot, replacement.start_time, replacement.end_time),
    ), 201


def _reservation_json(reservation):
    """A reservation for the My Reservations list."""
    return {
        **_spot_offer(reservation.spot, reservation.start_time, reservation.end_time),
        'id': reservation.id,
        'date': _format_short_date(reservation.start_time),
        'checked_in': reservation.check_in_time is not None,
        'has_incident_report': reservation.incident_report is not None,
    }


def _spot_offer(spot, start, end):
    """The lot, spot number and time slot the Replacement Offer shows (REQ.4.3 Fields)."""
    lot = spot.lot.parent or spot.lot
    return {
        'spot_id': spot.id,
        'lot': lot.name,
        'floor': floor_number(spot.lot),
        'label': spot_label(spot),
        'is_accessible': bool(spot.is_accessible),
        'start': start.isoformat(),
        'end': end.isoformat(),
        'time': f'{_format_time(start)} – {_format_time(end)}',
    }


@reservations_bp.route('/quick-find', methods=['POST'])
@role_required()
def quick_find_result():
    """The Quick Find dialog with the best spot for the user, held for them (SRS REQ.5.1, Figma "4 · Quick Find").

    The page posts here when the dialog opens and whenever its fields change;
    "Buscar otro" posts again with the spots already shown in `skip`.
    """
    user = _current_user()
    form = _quick_find_form(user)
    if not form.validate_on_submit():
        message = (
            'Tu sesión expiró. Recarga la página e inténtalo de nuevo.'
            if 'csrf_token' in form.errors
            else 'Revisa los campos e inténtalo de nuevo.'
        )
        return render_template('reservations/include/quick_find.html', form=form, error=message), 422

    if form.start_time.data and form.end_time.data:
        start, end = form.start_time.data, form.end_time.data
    else:
        start, end = quick_find_range(form.duration.data or DEFAULT_DURATION)
    preferred = db.session.get(Lots, int(form.lot.data)) if form.lot.data else None

    suggestion = None
    error = None
    if start is not None:
        try:
            suggestion = quick_find(user, start, end, preferred, form.skipped_ids())
        except ReservationError as exc:
            error = str(exc)

    lot, spot = suggestion or (None, None)
    return render_template(
        'reservations/include/quick_find.html',
        form=form,
        chart_range=bool(form.start_time.data and form.end_time.data),
        starts_now=starts_now(start) if start else False,
        lot=lot,
        spot=spot,
        preferred_lot=preferred,
        label=spot_label(spot) if spot else None,
        floor=floor_number(spot.lot) if spot else None,
        start=start,
        end=end,
        error=error,
        skip=','.join(str(spot_id) for spot_id in [*form.skipped_ids(), *([spot.id] if spot else [])]),
    )


@reservations_bp.route('/quick-find/release', methods=['POST'])
@role_required()
def quick_find_release():
    """Free the user's Quick Find hold when they close the suggestion without reserving."""
    if not FlaskForm().validate_on_submit():  # only the CSRF token
        abort(400)
    release_holds(_current_user())
    return '', 204
