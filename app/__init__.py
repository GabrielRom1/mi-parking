import os

from flask import Flask

from config import Config
from app.database import db, init_db
# from app.extensions import bcrypt

from flask_bcrypt import Bcrypt

from flask_apscheduler import APScheduler
from flask_mailman import Mail

bcrypt = Bcrypt()
mail = Mail()
scheduler = APScheduler()



def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    os.makedirs(app.instance_path, exist_ok=True)
    bcrypt.init_app(app)
    mail.init_app(app)
    init_db(app, bcrypt)


    app.config.update(
        SCHEDULER_API_ENABLED=False,
    )

    scheduler.init_app(app)
    
    from app.jobs import register_jobs
    register_jobs(scheduler, app)
    if not app.debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        scheduler.start()



    from app.routes.auth import auth_bp
    from app.routes.public import public_bp
    from app.routes.lots import lots_bp
    from app.routes.reservations import reservations_bp
    from app import view_as
    view_as.init_app(app)

    from app import navigation
    navigation.init_app(app)

    from app.routes.auth import auth_bp
    from app.routes.public import public_bp
    from app.routes.lots import lots_bp
    from app.routes.reservations import reservations_bp
    from app.routes.reports import reports_bp
    from app.routes.profile import profile_bp
    from app.routes.incidents import incidents_bp

    app.register_blueprint(auth_bp, url_prefix="/")
    app.register_blueprint(public_bp, url_prefix="/")
    app.register_blueprint(lots_bp, url_prefix="/admin/lots")
    app.register_blueprint(reservations_bp, url_prefix="/reservations")
    app.register_blueprint(reports_bp, url_prefix="/admin/reports")
    app.register_blueprint(profile_bp, url_prefix="/profile")
    app.register_blueprint(incidents_bp, url_prefix="/")

    return app


__all__ = ["create_app", "db"]
