"""Incident reports (SRS Feature 4).

Admins review reports at /admin/incidents/ (REQ.4.2). The list opens each report
in a modal: incidents.js loads the modal's contents from `admin_panel` and saves
through `admin_update` as JSON. Without JavaScript, `admin_detail` renders the
list with the modal already open and the form posts normally.
"""

import os

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from app.decorators import role_required
from app.forms.incident_form import STATUS_LABELS, TYPE_LABELS, IncidentReviewForm
from app.models import IncidentReport
from app.navigation import current_user
from app.services.reservations import floor_number, spot_label

incidents_bp = Blueprint('incidents', __name__)

# ?status= values for the admin list filter, in the order the filter shows them.
STATUS_FILTERS = {
    'open': 'Open',
    'in-progress': 'In Progress',
    'resolved': 'Resolved',
}
STATUS_SLUGS = {status: slug for slug, status in STATUS_FILTERS.items()}


# ========== User pages ==========

@incidents_bp.route('/incidents/', methods=['GET'])
@role_required()
def mine():
    user = current_user()
    status_filter = _status_filter()
    reports = IncidentReport.get_for_user(user.id)
    by_status = {}
    for report in reports:
        by_status[report.status] = by_status.get(report.status, 0) + 1
    counts = {slug: by_status.get(status, 0) for slug, status in STATUS_FILTERS.items()}
    counts['all'] = len(reports)
    if status_filter:
        reports = [r for r in reports if r.status == STATUS_FILTERS[status_filter]]
    return render_template(
        'incidents/mine.html',
        user=user,
        reports=[(report, _spot_details(report), _replacement_details(report)) for report in reports],
        counts=counts,
        status_filter=status_filter,
        status_filters=STATUS_FILTERS,
        **_labels(),
    )


@incidents_bp.route('/incidents/<int:report_id>/photo', methods=['GET'])
@role_required()
def photo(report_id):
    report = _get_report_or_404(report_id)
    if report.user_id != current_user().id:
        abort(404)
    return _send_photo(report)


def _replacement_details(report):
    replacement = report.replacement_reservation
    if replacement is None or replacement.spot is None:
        return None
    area = replacement.spot.lot
    return {
        'lot': area.parent.name if area.parent is not None else area.name,
        'label': spot_label(replacement.spot),
        'floor': floor_number(area),
        'reservation': replacement,
    }


# ========== Admin review (REQ.4.2) ==========

def _get_report_or_404(report_id):
    report = IncidentReport.get_report_by_id(report_id)
    if report is None:
        abort(404)
    return report


def _wants_json():
    return request.accept_mimetypes.best == 'application/json'


def _status_filter():
    status_filter = request.args.get('status')
    return status_filter if status_filter in STATUS_FILTERS else None


def _counts():
    """Reports per status filter, plus 'all', for the filter tabs."""
    by_status = IncidentReport.count_all_by_status()
    counts = {slug: by_status.get(status, 0) for slug, status in STATUS_FILTERS.items()}
    counts['all'] = sum(by_status.values())
    return counts


def _spot_details(report):
    """Lot name, floor and spot label, the way the rest of the app names spots."""
    spot = report.reservation.spot if report.reservation else None
    if spot is None:
        return None
    area = spot.lot
    return {
        'lot': area.parent.name if area.parent is not None else area.name,
        'floor': floor_number(area),
        'label': spot_label(spot),
        'is_accessible': spot.is_accessible,
    }


def _labels():
    return {'status_labels': STATUS_LABELS, 'type_labels': TYPE_LABELS, 'status_slugs': STATUS_SLUGS}


def _render_panel(report, form):
    return render_template(
        'incidents/include/panel.html',
        report=report,
        spot=_spot_details(report),
        replacement=_replacement_details(report),
        form=form,
        **_labels(),
    )


def _render_index(open_report=None, form=None, status=200):
    """The admin list. With `open_report`, its modal is rendered open."""
    status_filter = _status_filter()
    reports = IncidentReport.get_for_admin(STATUS_FILTERS.get(status_filter))
    return render_template(
        'incidents/index.html',
        user=current_user(),
        reports=[(report, _spot_details(report)) for report in reports],
        counts=_counts(),
        status_filter=status_filter,
        status_filters=STATUS_FILTERS,
        open_report=open_report,
        spot=_spot_details(open_report) if open_report else None,
        replacement=_replacement_details(open_report) if open_report else None,
        form=form,
        **_labels(),
    ), status


@incidents_bp.route('/admin/incidents/', methods=['GET'])
@role_required('admin')
def admin_index():
    return _render_index()


@incidents_bp.route('/admin/incidents/<int:report_id>', methods=['GET'])
@role_required('admin')
def admin_detail(report_id):
    report = _get_report_or_404(report_id)
    return _render_index(report, IncidentReviewForm(formdata=None, obj=report))


@incidents_bp.route('/admin/incidents/<int:report_id>/panel', methods=['GET'])
@role_required('admin')
def admin_panel(report_id):
    """The modal's contents, loaded by incidents.js."""
    report = _get_report_or_404(report_id)
    return _render_panel(report, IncidentReviewForm(formdata=None, obj=report))


@incidents_bp.route('/admin/incidents/<int:report_id>', methods=['POST'])
@role_required('admin')
def admin_update(report_id):
    report = _get_report_or_404(report_id)
    form = IncidentReviewForm()
    if not form.validate_on_submit():
        if _wants_json():
            return jsonify(
                message='Corrige los datos del incidente.',
                panel_html=_render_panel(report, form),
            ), 422
        return _render_index(report, form, status=422)

    report.update_review(form.status.data, form.admin_notes.data)
    message = f'Se actualizó el incidente #{report.id}.'
    if _wants_json():
        return jsonify(
            message=message,
            status=STATUS_SLUGS[report.status],
            counts=_counts(),
            row_html=render_template(
                'incidents/include/row.html',
                report=report,
                spot=_spot_details(report),
                **_labels(),
            ),
        )
    flash(message, 'success')
    return redirect(url_for('incidents.admin_index'))


@incidents_bp.route('/admin/incidents/<int:report_id>/photo', methods=['GET'])
@role_required('admin')
def admin_photo(report_id):
    """The report's photo, for admins only.

    Photos are saved in instance/uploads/incidents/ and photo_path is relative to
    instance/ (see services.incidents._save_photo). Only the file name is used, and
    send_from_directory rejects anything outside that folder.
    """
    return _send_photo(_get_report_or_404(report_id))

def _send_photo(report):
    if not report.photo_path:
        abort(404)
    name = report.photo_path.replace('\\', '/').rsplit('/', 1)[-1]
    return send_from_directory(os.path.join(current_app.instance_path, 'uploads', 'incidents'), name)
