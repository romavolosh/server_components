import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import os

import pytest

# Ensure test config is visible before app import side effects.
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg2://expense:expense@127.0.0.1:5432/expense",
)
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key")

from app import create_app
from app.auth import hash_password
from app.extensions import db
from app.models import ROLE_ADMIN, ROLE_AUDITOR, ROLE_USER, UserModel


@pytest.fixture
def app():
    application = create_app()
    application.config.update({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": os.environ["DATABASE_URL"],
        "JWT_SECRET_KEY": os.environ["JWT_SECRET_KEY"],
    })

    with application.app_context():
        db.drop_all()
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _auth_header(client, name: str, password: str) -> dict[str, str]:
    response = client.post("/login", json={"name": name, "password": password})
    assert response.status_code == 200, response.get_json()
    token = response.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_jwt_header(client, app):
    with app.app_context():
        user = UserModel(
            name="regular",
            password_hash=hash_password("password123"),
            role=ROLE_USER,
        )
        db.session.add(user)
        db.session.commit()
    return _auth_header(client, "regular", "password123")


@pytest.fixture
def auditor_jwt_header(client, app):
    with app.app_context():
        user = UserModel(
            name="auditor",
            password_hash=hash_password("password123"),
            role=ROLE_AUDITOR,
        )
        db.session.add(user)
        db.session.commit()
    return _auth_header(client, "auditor", "password123")


@pytest.fixture
def admin_jwt_header(client, app):
    with app.app_context():
        user = UserModel(
            name="admin",
            password_hash=hash_password("password123"),
            role=ROLE_ADMIN,
        )
        db.session.add(user)
        db.session.commit()
    return _auth_header(client, "admin", "password123")
