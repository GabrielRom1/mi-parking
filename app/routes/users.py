from flask import Blueprint, jsonify, render_template, request, session

from app.decorators import role_required
from app.forms.user_role_form import SaveRolesForm
from app.models import Role, User
from app.services.users import UserError, change_roles

users_bp = Blueprint('users', __name__)

ROLE_LABELS = {'estudiante': 'Estudiante', 'empleado': 'Empleado', 'admin': 'Administrador'}


@users_bp.route('/', methods=['GET'])
@role_required('admin')
def index():
    """Every user; static/js/users.js filters the list as the admin types."""
    roles = Role.get_all_roles()
    role_filter = request.args.get('role', '')
    if role_filter not in {role.name for role in roles} | {'none'}:
        role_filter = ''
    return render_template(
        'users/index.html',
        user=User.get_user_by_id(session['user_id']),
        users=User.search(),
        roles=roles,
        role_labels=ROLE_LABELS,
        q=request.args.get('q', '').strip(),
        role_filter=role_filter,
        form=SaveRolesForm(),
    )


@users_bp.route('/roles', methods=['POST'])
@role_required('admin')
def update_roles():
    """Saves the pending role changes, sent by static/js/users.js as role-<user_id> fields."""
    form = SaveRolesForm()
    if not form.validate():
        return jsonify(message='Tu sesión expiró. Recarga la página e inténtalo de nuevo.'), 422

    requested = {}
    for key, role_name in request.form.items():
        if key.startswith('role-'):
            user_id = key.removeprefix('role-')
            if not user_id.isdigit():
                return jsonify(message='No pudimos leer los cambios. Recarga la página.'), 422
            requested[int(user_id)] = role_name

    try:
        changed = change_roles(User.get_user_by_id(session['user_id']), requested)
    except UserError as error:
        return jsonify(message=str(error)), 422

    count = len(requested)
    return jsonify(
        message='Se guardó 1 cambio.' if count == 1 else f'Se guardaron {count} cambios.',
        roles={str(person.id): person.role.name if person.role else None for person in changed},
    ), 200
