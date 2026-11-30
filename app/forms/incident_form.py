from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileSize
from wtforms import RadioField, SelectField, TextAreaField
from wtforms.validators import DataRequired, Length

from app.services.incidents import INCIDENT_TYPES, MAX_PHOTO_BYTES


class IncidentReportForm(FlaskForm):
    """Send it as multipart/form-data so the photo comes through."""

    incident_type = SelectField(
        'Tipo de incidente',
        choices=list(INCIDENT_TYPES.items()),
        validators=[DataRequired(message='Escoge el tipo de incidente.')],
    )
    description = TextAreaField(
        'Descripción',
        validators=[Length(max=500, message='La descripción no puede pasar de 500 caracteres.')],
    )
    photo = FileField(
        'Foto (opcional)',
        validators=[
            FileAllowed(['jpg', 'jpeg', 'png'], 'La foto tiene que ser JPG o PNG.'),
            FileSize(max_size=MAX_PHOTO_BYTES, message='La foto no puede pasar de 5 MB.'),
        ],
    )

    def uploaded_photo(self):
        """The uploaded file, or None if the user didn't attach one."""
        photo = self.photo.data
        return photo if photo and getattr(photo, 'filename', '') else None

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        # Description is required if the type is Other or there's no photo.
        if not (self.description.data or '').strip() and (
            self.incident_type.data == 'Other' or self.uploaded_photo() is None
        ):
            self.description.errors.append('Describe el incidente o añade una foto.')
            return False
        return True


class ReplacementDecisionForm(FlaskForm):
    """Accept or Decline the replacement spot."""

    decision = RadioField(
        'Decisión',
        choices=[('accept', 'Aceptar'), ('decline', 'Rechazar')],
        validators=[DataRequired(message='Escoge si aceptas o rechazas el espacio.')],
    )
