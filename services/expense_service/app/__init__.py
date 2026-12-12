import os

from flask import Flask

from app.extensions import db


def create_app() -> Flask:
    application = Flask(__name__)
    application.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://expense:expense@expense-db:5432/expenses",
    )
    application.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(application)

    from app import models  # noqa: F401
    from app.views import bp

    application.register_blueprint(bp)
    return application
