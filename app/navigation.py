"""The navigation flow: where each kind of user starts, where to send them after
logging in, and the error pages they see when a link goes nowhere.

User:  landing → login → Reservar → Mis reservaciones → Mis reportes
Admin: landing → login → Gestión de lotes → Reportes → Incidentes
"""
from urllib.parse import urlsplit

from flask import current_app, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from app.models import User
from app.view_as import is_viewing_as_user

# Pages for logged-out visitors. Anyone already logged in is sent to their home instead.
_GUEST_ONLY_ENDPOINTS = {'auth_bp.login', 'auth_bp.register', 'public.index', 'public.hello_world'}

# Pages admins share with users that don't switch on 'View as user'.
_SHARED_ENDPOINTS = {'profile.index'}

_ERRORS = {
    403: ('No tienes acceso a esta página', 'Esta sección es para otro tipo de cuenta.'),
    404: ('No encontramos esta página', 'Puede que el enlace esté mal escrito o que la página ya no exista.'),
}


def current_user():
    user_id = session.get('user_id')
    return User.get_user_by_id(user_id) if user_id is not None else None


def home_endpoint(user):
    """Admins start at lot management, everyone else (and admins viewing as a user) at Reservar."""
    if user.is_admin and not is_viewing_as_user(user):
        return 'lots.index'
    return 'reservations.index'


def home_url(user):
    return url_for(home_endpoint(user))


def landing_url():
    # PR #9 renames the landing page's endpoint from public.hello_world to public.index.
    # TODO: use url_for('public.index') directly once PR #9 is merged.
    if 'public.index' in current_app.view_functions:
        return url_for('public.index')
    return url_for('public.hello_world')


def is_page_request():
    """True for a page the browser is opening, False for the fetches the page scripts make.

    Browsers say so in Sec-Fetch-Mode; without it (old browsers, tests) assume a page.
    """
    return request.method == 'GET' and request.headers.get('Sec-Fetch-Mode', 'navigate') == 'navigate'


def safe_next(user, target):
    """`target` if it's a page of this site that `user` may open, otherwise None.

    Only paths on this site are accepted (no "//other.site" or "https://..."), so the
    login page can't be used to send people somewhere else after they log in.
    Admins only go back to admin pages (or their profile): opening a user page would
    switch on 'View as user', and logging in should always start in the admin view.
    """
    if not target or not target.startswith('/') or target.startswith('//') or '\\' in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    try:
        endpoint, _ = current_app.url_map.bind('localhost').match(parts.path, method='GET')
    except HTTPException:
        return None
    if endpoint in _GUEST_ONLY_ENDPOINTS or endpoint == 'auth_bp.logout':
        return None
    required_role = getattr(current_app.view_functions[endpoint], 'required_role', None)
    if required_role is not None and (user.role is None or user.role.name != required_role):
        return None
    if user.is_admin and required_role != 'admin' and endpoint not in _SHARED_ENDPOINTS:
        return None
    return target


def _redirect_logged_in_guests():
    """The landing, login and register pages send anyone already logged in to their home."""
    if request.endpoint in _GUEST_ONLY_ENDPOINTS:
        user = current_user()
        if user is not None:
            return redirect(home_url(user))
    return None


def _error_page(error):
    title, text = _ERRORS[error.code]
    # The page scripts ask for JSON and show `message` themselves.
    if request.accept_mimetypes.best_match(['application/json', 'text/html']) == 'application/json':
        return jsonify(message=title), error.code
    user = current_user()
    if user is None:
        layout = 'errors/guest_layout.html'
    elif user.is_admin and not is_viewing_as_user(user):
        layout = 'admin/layout.html'
    else:
        layout = 'reservations/layout.html'
    return render_template(
        'errors/error.html',
        layout=layout,
        user=user,
        code=error.code,
        title=title,
        text=text,
        back_url=home_url(user) if user else landing_url(),
    ), error.code


def init_app(app):
    app.before_request(_redirect_logged_in_guests)
    for code in _ERRORS:
        app.register_error_handler(code, _error_page)

    @app.context_processor
    def inject_navigation():
        return {'home_url_for': home_url, 'landing_url': landing_url}
