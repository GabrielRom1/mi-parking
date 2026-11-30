from flask_wtf import FlaskForm
from wtforms import HiddenField, SelectField
from wtforms.validators import DataRequired


class ChangeRoleForm(FlaskForm):
    # services.users.change_role() checks the role exists, with a message in Spanish.
    role = SelectField('Rol', validators=[DataRequired(message='Escoge un rol.')], validate_choice=False)
    # The list's filters, so the page comes back the same after saving.
    q = HiddenField()
    role_filter = HiddenField()
