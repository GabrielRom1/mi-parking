from flask import Blueprint, render_template, request, session

from app.decorators import role_required
from app.models import Role, User

users_bp = Blueprint('users', __name__)

ROLE_LABELS = {'estudiante': 'Estudiante', 'empleado': 'Empleado', 'admin': 'Administrador'}


@users_bp.route('/', methods=['GET'])
@role_required('admin')
def index():
    roles = Role.get_all_roles()
    q = request.args.get('q', '').strip()
    role_filter = request.args.get('role', '')
    if role_filter not in {role.name for role in roles} | {'none'}:
        role_filter = ''
    return render_template(
        'users/index.html',
        user=User.get_user_by_id(session['user_id']),
        users=User.search(q, role_filter),
        roles=roles,
        role_labels=ROLE_LABELS,
        q=q,
        role_filter=role_filter,
    )
