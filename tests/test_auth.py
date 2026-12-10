from freezegun import freeze_time


def test_liveness_timestamp(client):
    response = client.get("/healthz/live")
    assert response.status_code == 200
    assert response.json["status"] == "alive"
    assert "timestamp" in response.json


@freeze_time("2026-10-05 12:00:00")
def test_frozen_time_check(client):
    response = client.get("/healthz/live")
    assert response.status_code == 200
    assert response.json["timestamp"].startswith("2026-10-05T12:00:00")


def test_register_and_login(client):
    register = client.post(
        "/register",
        json={"name": "roma", "password": "password123"},
    )
    assert register.status_code == 201
    assert register.json["role"] == "user"
    assert "password_hash" not in register.json

    bad_login = client.post(
        "/login",
        json={"name": "roma", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/login",
        json={"name": "roma", "password": "password123"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json
    assert login.json["token_type"] == "Bearer"


def test_protected_endpoint_requires_jwt(client):
    response = client.get("/users")
    assert response.status_code == 401


def test_rbac_forbidden_access(client, user_jwt_header):
    response = client.post(
        "/category/global",
        headers=user_jwt_header,
        json={"name": "Global"},
    )
    assert response.status_code == 403
    assert response.json["error"] == "forbidden"


def test_user_cannot_list_users(client, user_jwt_header):
    response = client.get("/users", headers=user_jwt_header)
    assert response.status_code == 403
    assert response.json["error"] == "forbidden"


def test_auditor_can_list_users_but_cannot_write(client, auditor_jwt_header):
    users = client.get("/users", headers=auditor_jwt_header)
    assert users.status_code == 200

    create_record = client.post(
        "/record",
        headers=auditor_jwt_header,
        json={"category_id": 1, "amount": 10},
    )
    assert create_record.status_code == 403
