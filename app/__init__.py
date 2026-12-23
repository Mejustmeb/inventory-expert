import os

from dotenv import load_dotenv
from flask import Flask

from .config import config_by_name
from .extensions import db, migrate


def create_app(config_name=None):
    load_dotenv()
    instance_path = os.environ.get("FLASK_INSTANCE_PATH")
    app = Flask(__name__, instance_path=instance_path) if instance_path else Flask(__name__)

    env_name = (config_name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    if env_name not in config_by_name:
        raise ValueError(f"Unknown app config: {env_name}")

    app.config.from_object(config_by_name[env_name])
    app.config["ENV"] = env_name
    if env_name == "production":
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or app.config["SECRET_KEY"]
        app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or app.config["SQLALCHEMY_DATABASE_URI"]

    db.init_app(app)
    migrations_dir = os.environ.get("FLASK_MIGRATIONS_DIR") or "migrations"
    migrate.init_app(app, db, directory=migrations_dir)

    from . import models  # noqa: F401
    from .routes import api_bp, ui_bp
    app.register_blueprint(api_bp)
    app.register_blueprint(ui_bp)

    return app
