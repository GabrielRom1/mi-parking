from flask_wtf import FlaskForm


class SaveRolesForm(FlaskForm):
    """Only carries the CSRF token. The roles come as role-<user_id> fields, read in routes/users.py."""
