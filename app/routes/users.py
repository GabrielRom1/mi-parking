from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.decorators import role_required
from app.forms.user_role_form import ChangeRoleForm
from app.models import Role, User
from app.services.users import UserError, change_role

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
        form=ChangeRoleForm(),
    )


@users_bp.route('/<int:user_id>/role', methods=['POST'])
@role_required('admin')
def update_role(user_id):
    form = ChangeRoleForm()
    if not form.validate():
        if 'csrf_token' in form.errors:
            flash('Tu sesión expiró. Recarga la página e inténtalo de nuevo.', 'error')
        else:
            flash('Escoge un rol.', 'error')
    else:
        try:
            changed = change_role(User.get_user_by_id(session['user_id']), user_id, form.role.data)
        except UserError as error:
            flash(str(error), 'error')
        else:
            label = ROLE_LABELS.get(changed.role.name, changed.role.name)
            flash(f'{changed.first_name} {changed.last_name} ahora tiene el rol {label}.', 'success')

    filters = {key: value for key, value in (('q', form.q.data), ('role', form.role_filter.data)) if value}
    return redirect(url_for('users.index', **filters))
