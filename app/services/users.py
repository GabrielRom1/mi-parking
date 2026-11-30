from app.models import Role, User


class UserError(Exception):
    """A change to a user was rejected. The message is shown to the admin."""


def change_role(admin, user_id, role_name):
    """Give the user another role. An admin can't change their own role, so there's always one left."""
    user = User.get_user_by_id(user_id)
    if user is None:
        raise UserError('No encontramos ese usuario.')
    role = Role.get_by_name(role_name)
    if role is None:
        raise UserError('Escoge un rol válido.')
    if user.id == admin.id:
        raise UserError('No puedes cambiar tu propio rol.')
    if user.is_admin and role.name != 'admin' and User.count_admins() <= 1:
        raise UserError('Tiene que quedar al menos un administrador.')

    user.change_role(role)
    return user
