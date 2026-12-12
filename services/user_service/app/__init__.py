import os
from datetime import timedelta

from flask import Flask

from app.extensions import db, jwt


def create_app() -> Flask:
    application = Flask(__name__)
    application.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://user:user@user-db:5432/users",
    )
    application.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    application.config["JWT_SECRET_KEY"] = os.getenv(
        "JWT_SECRET_KEY",
        "dev-secret-change-me",
    )
    application.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=12)

    db.init_app(application)
    jwt.init_app(application)

    from app import models  # noqa: F401
    from app.views import bp

    application.register_blueprint(bp)
    return application
