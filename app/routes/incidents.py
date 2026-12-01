from flask import Blueprint, render_template

from app.decorators import role_required
from app.navigation import current_user

# Incident reports (SRS Feature 4). For now these pages are placeholders, so every link
# in the navigation flow leads somewhere; the real pages keep these same routes.
incidents_bp = Blueprint('incidents', __name__)


@incidents_bp.route('/incidents/', methods=['GET'])
@role_required()
def mine():
    return render_template('incidents/mine.html', user=current_user())


@incidents_bp.route('/admin/incidents/', methods=['GET'])
@role_required('admin')
def admin_index():
    return render_template('incidents/admin.html', user=current_user())
