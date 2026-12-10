from datetime import UTC, datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, jwt_required
from marshmallow import ValidationError
from sqlalchemy import or_, text
from sqlalchemy.exc import SQLAlchemyError

from app.auth import (
    current_user_id,
    has_role,
    hash_password,
    roles_required,
    verify_password,
)
from app.extensions import db
from app.models import (
    ROLE_ADMIN,
    ROLE_AUDITOR,
    ROLE_USER,
    CategoryModel,
    RecordModel,
    UserModel,
)
from app.schemas import (
    CategoryCreateSchema,
    LoginSchema,
    RecordCreateSchema,
    RegisterSchema,
    RoleUpdateSchema,
)

bp = Blueprint("api", __name__)


def _validation_error_response(err: ValidationError):
    return jsonify({
        "error": "invalid_request",
        "message": "Validation failed",
        "errors": err.messages,
    }), 400


def _forbidden(message: str = "Access denied: insufficient privileges"):
    return jsonify({"error": "forbidden", "message": message}), 403


def _not_found(message: str):
    return jsonify({"error": "not_found", "message": message}), 404


@bp.get("/healthz/live")
def liveness_check():
    """Перевірка життєздатності процесу застосунку (Liveness)."""
    return jsonify({
        "status": "alive",
        "timestamp": datetime.now(UTC).isoformat(),
    }), 200


@bp.get("/healthz/ready")
def readiness_check():
    """Перевірка готовності застосунку до обробки трафіку (Readiness)."""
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

    existing = UserModel.query.filter_by(name=data["name"]).first()
    if existing is not None:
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


@bp.get("/category")
@jwt_required()
def list_categories():
    """
    user: глобальні + власні персональні
    auditor/admin: усі категорії (або фільтр user_id)
    """
    requested_user_id = request.args.get("user_id")

    if has_role(ROLE_AUDITOR, ROLE_ADMIN):
        query = CategoryModel.query
        if requested_user_id is not None:
            try:
                user_id_int = int(requested_user_id)
            except ValueError:
                return jsonify({
                    "error": "invalid_request",
                    "message": "Query parameter 'user_id' must be an integer",
                }), 400
            query = query.filter(
                or_(
                    CategoryModel.user_id.is_(None),
                    CategoryModel.user_id == user_id_int,
                )
            )
    else:
        own_id = current_user_id()
        if requested_user_id is not None:
            try:
                user_id_int = int(requested_user_id)
            except ValueError:
                return jsonify({
                    "error": "invalid_request",
                    "message": "Query parameter 'user_id' must be an integer",
                }), 400
            if user_id_int != own_id:
                return _not_found("Categories not found")
        query = CategoryModel.query.filter(
            or_(
                CategoryModel.user_id.is_(None),
                CategoryModel.user_id == own_id,
            )
        )

    categories = query.order_by(CategoryModel.id).all()
    return jsonify([category.to_dict() for category in categories]), 200


@bp.post("/category")
@roles_required(ROLE_USER, ROLE_ADMIN)
def create_personal_category():
    """Персональна категорія. Auditor — лише читання."""
    if has_role(ROLE_AUDITOR) and not has_role(ROLE_ADMIN):
        return _forbidden()

    schema = CategoryCreateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    owner_id = current_user_id()
    if has_role(ROLE_ADMIN):
        # admin може створити персональну для себе (або лишити як personal owner=admin)
        owner_id = current_user_id()

    category = CategoryModel(name=data["name"], user_id=owner_id)
    db.session.add(category)
    db.session.commit()
    return jsonify(category.to_dict()), 201


@bp.post("/category/global")
@roles_required(ROLE_ADMIN)
def create_global_category():
    schema = CategoryCreateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    category = CategoryModel(name=data["name"], user_id=None)
    db.session.add(category)
    db.session.commit()
    return jsonify(category.to_dict()), 201


@bp.delete("/category/<int:category_id>")
@jwt_required()
def delete_category(category_id: int):
    category = db.session.get(CategoryModel, category_id)
    if category is None:
        return _not_found(f"Category {category_id} not found")

    if has_role(ROLE_ADMIN):
        db.session.delete(category)
        db.session.commit()
        return "", 204

    if has_role(ROLE_AUDITOR):
        return _forbidden()

    # user: лише власна персональна
    if category.user_id is None or category.user_id != current_user_id():
        return _not_found(f"Category {category_id} not found")

    db.session.delete(category)
    db.session.commit()
    return "", 204


@bp.post("/record")
@roles_required(ROLE_USER, ROLE_ADMIN)
def create_record():
    if has_role(ROLE_AUDITOR) and not has_role(ROLE_ADMIN):
        return _forbidden()

    schema = RecordCreateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    actor_id = current_user_id()
    if has_role(ROLE_ADMIN) and data.get("user_id") is not None:
        target_user_id = data["user_id"]
    else:
        target_user_id = actor_id
        if data.get("user_id") is not None and data["user_id"] != actor_id:
            return _not_found(f"User {data['user_id']} not found")

    user = db.session.get(UserModel, target_user_id)
    if user is None:
        return _not_found(f"User {target_user_id} not found")

    category = db.session.get(CategoryModel, data["category_id"])
    if category is None:
        return _not_found(f"Category {data['category_id']} not found")

    if category.user_id is not None and category.user_id != target_user_id:
        return _forbidden(
            f"Category {category.id} is personal and belongs to user {category.user_id}"
        )

    record = RecordModel(
        user_id=target_user_id,
        category_id=data["category_id"],
        amount=float(data["amount"]),
    )
    db.session.add(record)
    db.session.commit()
    return jsonify(record.to_dict()), 201


@bp.get("/record/<int:record_id>")
@jwt_required()
def get_record(record_id: int):
    record = db.session.get(RecordModel, record_id)
    if record is None:
        return _not_found(f"Record {record_id} not found")

    if (
        has_role(ROLE_USER)
        and not has_role(ROLE_AUDITOR, ROLE_ADMIN)
        and record.user_id != current_user_id()
    ):
        return _not_found(f"Record {record_id} not found")

    return jsonify(record.to_dict()), 200


@bp.delete("/record/<int:record_id>")
@jwt_required()
def delete_record(record_id: int):
    if has_role(ROLE_AUDITOR) and not has_role(ROLE_ADMIN):
        return _forbidden()

    record = db.session.get(RecordModel, record_id)
    if record is None:
        return _not_found(f"Record {record_id} not found")

    if (
        has_role(ROLE_USER)
        and not has_role(ROLE_ADMIN)
        and record.user_id != current_user_id()
    ):
        return _not_found(f"Record {record_id} not found")

    db.session.delete(record)
    db.session.commit()
    return "", 204


@bp.get("/record")
@jwt_required()
def list_records():
    user_id = request.args.get("user_id")
    category_id = request.args.get("category_id")

    if user_id is None and category_id is None:
        return jsonify({
            "error": "invalid_request",
            "message": (
                "At least one query parameter "
                "('user_id' or 'category_id') is required for filtration"
            ),
        }), 400

    query = RecordModel.query
    actor_id = current_user_id()
    is_privileged = has_role(ROLE_AUDITOR, ROLE_ADMIN)

    if not is_privileged:
        # user бачить лише свої записи
        if user_id is not None:
            try:
                user_id_int = int(user_id)
            except ValueError:
                return jsonify({
                    "error": "invalid_request",
                    "message": "Query parameter 'user_id' must be an integer",
                }), 400
            if user_id_int != actor_id:
                return _not_found("Records not found")
        query = query.filter_by(user_id=actor_id)
    elif user_id is not None:
        try:
            user_id_int = int(user_id)
        except ValueError:
            return jsonify({
                "error": "invalid_request",
                "message": "Query parameter 'user_id' must be an integer",
            }), 400
        query = query.filter_by(user_id=user_id_int)

    if category_id is not None:
        try:
            category_id_int = int(category_id)
        except ValueError:
            return jsonify({
                "error": "invalid_request",
                "message": "Query parameter 'category_id' must be an integer",
            }), 400
        query = query.filter_by(category_id=category_id_int)

    records = query.order_by(RecordModel.id).all()
    return jsonify([record.to_dict() for record in records]), 200
