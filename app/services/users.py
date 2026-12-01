from app.models import Role, User


class UserError(Exception):
    """A change to a user was rejected. The message is shown to the admin."""


def change_roles(admin, requested):
    """Save {user_id: role_name} all together, or nothing if any change is invalid.

    An empty role name removes the role. An admin can't change their own role, and at least one admin has to remain.
    Returns the users whose role changed.
    """
    if not requested:
        raise UserError('No hay cambios para guardar.')

    changes = []
    for user_id, role_name in requested.items():
        user = User.get_user_by_id(user_id)
        if user is None:
            raise UserError('No encontramos uno de los usuarios. Recarga la página.')
        role = Role.get_by_name(role_name) if role_name else None
        if role_name and role is None:
            raise UserError(f'Escoge un rol válido para {user.first_name} {user.last_name}.')
        if user.id == admin.id:
            raise UserError('No puedes cambiar tu propio rol.')
        if user.role is not role:
            changes.append((user, role))

    admins_after = User.count_admins() + sum(
        (role is not None and role.name == 'admin') - user.is_admin for user, role in changes
    )
    if admins_after < 1:
        raise UserError('Tiene que quedar al menos un administrador.')

    User.change_roles(changes)
    return [user for user, _ in changes]
