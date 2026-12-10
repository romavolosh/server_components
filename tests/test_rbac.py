from app.auth import hash_password
from app.extensions import db
from app.models import ROLE_USER, CategoryModel, RecordModel, UserModel


def test_admin_creates_global_category(client, admin_jwt_header):
    response = client.post(
        "/category/global",
        headers=admin_jwt_header,
        json={"name": "Food"},
    )
    assert response.status_code == 201
    assert response.json["user_id"] is None


def test_user_personal_category_and_record_flow(client, app, admin_jwt_header):
    # admin створює глобальну категорію
    global_category = client.post(
        "/category/global",
        headers=admin_jwt_header,
        json={"name": "Food"},
    )
    assert global_category.status_code == 201

    # реєстрація звичайного user
    register = client.post(
        "/register",
        json={"name": "spender", "password": "password123"},
    )
    assert register.status_code == 201
    user_id = register.json["id"]

    login = client.post(
        "/login",
        json={"name": "spender", "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login.json['access_token']}"}

    personal = client.post(
        "/category",
        headers=headers,
        json={"name": "My Food"},
    )
    assert personal.status_code == 201
    assert personal.json["user_id"] == user_id

    record = client.post(
        "/record",
        headers=headers,
        json={"category_id": personal.json["id"], "amount": 25.5},
    )
    assert record.status_code == 201
    assert record.json["user_id"] == user_id

    # чужий профіль для user -> 404
    other = client.get("/user/1", headers=headers)
    # admin is usually id=1; spender cannot see it
    assert other.status_code == 404


def test_user_cannot_read_foreign_record(client, app, admin_jwt_header, user_jwt_header):
    with app.app_context():
        admin = UserModel.query.filter_by(name="admin").one()
        category = CategoryModel(name="Food", user_id=None)
        db.session.add(category)
        db.session.flush()
        record = RecordModel(
            user_id=admin.id,
            category_id=category.id,
            amount=10.0,
        )
        db.session.add(record)
        db.session.commit()
        record_id = record.id

    response = client.get(f"/record/{record_id}", headers=user_jwt_header)
    assert response.status_code == 404


def test_admin_can_change_role(client, app, admin_jwt_header):
    with app.app_context():
        user = UserModel(
            name="to-promote",
            password_hash=hash_password("password123"),
            role=ROLE_USER,
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    response = client.patch(
        f"/user/{user_id}/role",
        headers=admin_jwt_header,
        json={"role": "auditor"},
    )
    assert response.status_code == 200
    assert response.json["role"] == "auditor"
