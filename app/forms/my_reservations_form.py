from flask_wtf import FlaskForm
from wtforms import SelectField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

END_TIME_FORMAT = '%Y-%m-%dT%H:%M'


class CancelReservationForm(FlaskForm):
    """SRS REQ.3.2. Reason: text field, optional."""

    reason = TextAreaField('Razón (opcional)', validators=[Optional(), Length(max=500)])


class CheckInForm(FlaskForm):
    """No fields, it only carries the CSRF token."""


class CheckOutForm(FlaskForm):
    """SRS REQ.3.3. No fields, it only carries the CSRF token."""


class ExtendReservationForm(FlaskForm):
    """Dropdown with the new end time."""

    # my_reservations.extend() checks the time again before saving.
    new_end = SelectField(
        'Nueva hora de salida',
        validators=[DataRequired(message='Escoge la nueva hora de salida.')],
        validate_choice=False,
    )

    def set_choices(self, end_times):
        self.new_end.choices = [
            (end.strftime(END_TIME_FORMAT), end.strftime('%I:%M %p').lstrip('0'))
            for end in end_times
        ]
