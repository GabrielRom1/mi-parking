
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.database import db
from app import bcrypt
from app.forms.login_form import LoginForm
from app.forms.register_form import RegisterForm
from app.models import Role, User
from app.decorators import role_required
from app.navigation import home_url, landing_url, safe_next
from app.view_as import start_viewing_as_user

auth_bp = Blueprint('auth_bp', __name__)


def _home_url_for(user):
    if user.role is not None and user.role.name == "admin":
        return url_for("lots.index")
    return url_for('reservations.index')


def _signed_in_user():
    user_id = session.get('user_id')
    return User.get_user_by_id(user_id) if user_id is not None else None


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    user = _signed_in_user()
    if user is not None:
        return redirect(_home_url_for(user))

    form = LoginForm()
    credentials_error = False

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.get_user_by_email(email)
        password_matches = user is not None and bcrypt.check_password_hash(
            user.password_hash, form.password.data
        )
        if not password_matches:
            credentials_error = True
        else:
            session.clear()
            session.permanent = True
            session['user_id'] = user.id
            flash({'title': f'¡Bienvenido/a, {user.first_name}!', 'message': 'Iniciaste sesión correctamente.'}, 'toast')
            # Back to the page they were trying to open, or to their home:
            # lot management for admins, Reservar for everyone else.
            return redirect(safe_next(user, request.args.get('next')) or home_url(user))
    return render_template(
        'login.html',
        form=form,
        credentials_error=credentials_error,
    )


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    user = _signed_in_user()
    if user is not None:
        return redirect(_home_url_for(user))

    form = RegisterForm()

    if form.validate_on_submit():
        role = None
        if form.user_role.data:
            role = Role.query.filter_by(name=form.user_role.data).one()

        user = User.create_user(
            email=form.email.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            password_hash=bcrypt.generate_password_hash(
                form.password.data
            ).decode("utf-8"),
            requires_accessible_spot=(
                form.requires_accessible_spot.data == 'yes'
            ),
            role=role,
        )

        db.session.add(user)
        db.session.commit()

        flash('¡Cuenta creada exitosamente!', 'success')
        return redirect(url_for('auth_bp.login'))

    return render_template('register.html', form=form)

@auth_bp.route('/logout')
def logout():
    session.clear()
    # After session.clear(), or the message would be wiped with the old session.
    flash({'title': 'Sesión cerrada', 'message': 'Cerraste sesión correctamente. ¡Hasta pronto!'}, 'toast')
    return redirect(landing_url())


@auth_bp.route('/view-as/user')
@role_required('admin')
def view_as_user():
    start_viewing_as_user()
    return redirect(url_for('reservations.index'))


@auth_bp.route('/view-as/admin')
@role_required('admin')
def view_as_admin():
    # role_required('admin') already ended 'View as user'.
    return redirect(url_for('lots.index'))
