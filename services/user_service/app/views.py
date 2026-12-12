from datetime import UTC, datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, jwt_required
from marshmallow import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.auth import (
    current_user_id,
    has_role,
    hash_password,
    roles_required,
    verify_password,
)
from app.extensions import db
from app.models import ROLE_ADMIN, ROLE_AUDITOR, ROLE_USER, UserModel
from app.schemas import LoginSchema, RegisterSchema, RoleUpdateSchema

bp = Blueprint("api", __name__)


def _validation_error_response(err: ValidationError):
    return jsonify({
        "error": "invalid_request",
        "message": "Validation failed",
        "errors": err.messages,
    }), 400


def _not_found(message: str):
    return jsonify({"error": "not_found", "message": message}), 404


@bp.get("/healthz/live")
def liveness_check():
    return jsonify({
        "status": "alive",
        "timestamp": datetime.now(UTC).isoformat(),
    }), 200


@bp.get("/healthz/ready")
def readiness_check():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({
            "status": "ready",
            "database": "connected",
            "timestamp": datetime.now(UTC).isoformat(),
        }), 200
    except SQLAlchemyError:
        return jsonify({
            "status": "not_ready",
            "database": "unavailable",
            "timestamp": datetime.now(UTC).isoformat(),
        }), 503


@bp.post("/register")
def register():
    schema = RegisterSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    if UserModel.query.filter_by(name=data["name"]).first() is not None:
        return jsonify({
            "error": "conflict",
            "message": f"User '{data['name']}' already exists",
        }), 409

    user = UserModel(
        name=data["name"],
        password_hash=hash_password(data["password"]),
        role=ROLE_USER,
    )
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict()), 201


@bp.post("/login")
def login():
    schema = LoginSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    user = UserModel.query.filter_by(name=data["name"]).first()
    if user is None or not verify_password(data["password"], user.password_hash):
        return jsonify({
            "error": "unauthorized",
            "message": "Invalid credentials",
        }), 401

    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={"roles": [user.role], "name": user.name},
    )
    return jsonify({
        "access_token": access_token,
        "token_type": "Bearer",
        "user": user.to_dict(),
    }), 200


@bp.get("/users")
@roles_required(ROLE_AUDITOR, ROLE_ADMIN)
def list_users():
    users = UserModel.query.order_by(UserModel.id).all()
    return jsonify([user.to_dict() for user in users]), 200


@bp.get("/user/<int:user_id>")
@jwt_required()
def get_user(user_id: int):
    if (
        has_role(ROLE_USER)
        and not has_role(ROLE_AUDITOR, ROLE_ADMIN)
        and current_user_id() != user_id
    ):
        return _not_found(f"User {user_id} not found")

    user = db.session.get(UserModel, user_id)
    if user is None:
        return _not_found(f"User {user_id} not found")
    return jsonify(user.to_dict()), 200


@bp.delete("/user/<int:user_id>")
@roles_required(ROLE_ADMIN)
def delete_user(user_id: int):
    user = db.session.get(UserModel, user_id)
    if user is None:
        return _not_found(f"User {user_id} not found")
    db.session.delete(user)
    db.session.commit()
    return "", 204


@bp.patch("/user/<int:user_id>/role")
@roles_required(ROLE_ADMIN)
def update_user_role(user_id: int):
    schema = RoleUpdateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    user = db.session.get(UserModel, user_id)
    if user is None:
        return _not_found(f"User {user_id} not found")
    user.role = data["role"]
    db.session.commit()
    return jsonify(user.to_dict()), 200
