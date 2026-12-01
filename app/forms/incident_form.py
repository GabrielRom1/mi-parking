from flask_wtf import FlaskForm
from wtforms import SelectField, TextAreaField
from wtforms.validators import InputRequired, Length

from app.models.Incident_Reports import INCIDENT_TYPES, STATUSES

# Statuses and types are saved in English (the DB enums) and shown in Spanish.
STATUS_LABELS = dict(zip(STATUSES, ('Abierto', 'En progreso', 'Resuelto')))
TYPE_LABELS = dict(zip(INCIDENT_TYPES, (
    'Espacio ocupado por un vehículo no autorizado',
    'Espacio bloqueado o inaccesible',
    'Otro',
)))


def _strip(value):
    return value.strip() if isinstance(value, str) else value


class IncidentReviewForm(FlaskForm):
    """Admin review of an incident report (REQ.4.2): status and notes."""

    status = SelectField(
        "Estado",
        choices=list(STATUS_LABELS.items()),
        validators=[InputRequired()],
    )

    admin_notes = TextAreaField(
        "Notas del administrador",
        filters=[_strip],
        validators=[Length(max=500, message="Las notas no pueden pasar de 500 caracteres.")],
    )
