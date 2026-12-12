from datetime import UTC, datetime

from flask import Blueprint, g, jsonify, request
from marshmallow import ValidationError
from sqlalchemy import or_, text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import ROLE_ADMIN, ROLE_AUDITOR, ROLE_USER, CategoryModel, RecordModel
from app.schemas import CategoryCreateSchema, RecordCreateSchema
from app.security import (
    current_user_id,
    has_role,
    is_privileged,
    login_required,
    roles_required,
)
from app.services import ServiceError, create_record_for_principal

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


@bp.get("/category")
@login_required
def list_categories():
    requested_user_id = request.args.get("user_id")

    if is_privileged():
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
    schema = CategoryCreateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    category = CategoryModel(name=data["name"], user_id=current_user_id())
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
@login_required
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

    if category.user_id is None or category.user_id != current_user_id():
        return _not_found(f"Category {category_id} not found")

    db.session.delete(category)
    db.session.commit()
    return "", 204


@bp.post("/record")
@roles_required(ROLE_USER, ROLE_ADMIN)
def create_record():
    schema = RecordCreateSchema()
    try:
        data = schema.load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return _validation_error_response(err)

    try:
        record = create_record_for_principal(
            g.principal,
            category_id=data["category_id"],
            amount=data["amount"],
            user_id=data.get("user_id"),
        )
    except ServiceError as err:
        return jsonify({"error": err.code, "message": err.message}), err.http_status

    return jsonify(record.to_dict()), 201


@bp.get("/record/<int:record_id>")
@login_required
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
@login_required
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
@login_required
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

    if not is_privileged():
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


def _jsonrpc_error(code: int, message: str, request_id=None, http_fallback: int = 200):
    return {
        "jsonrpc": "2.0",
        "error": {"code": code, "message": message},
        "id": request_id,
    }, http_fallback


def _handle_jsonrpc_single(payload: dict):
    if not isinstance(payload, dict):
        body, _ = _jsonrpc_error(-32600, "Invalid Request", None)
        return body

    request_id = payload.get("id", None)
    if payload.get("jsonrpc") != "2.0" or "method" not in payload:
        body, _ = _jsonrpc_error(-32600, "Invalid Request", request_id)
        return body

    method = payload["method"]
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        body, _ = _jsonrpc_error(-32602, "Invalid params", request_id)
        return body

    # Auth for JSON-RPC via Bearer header (same as REST)
    from app.security import authenticate_request

    principal = authenticate_request()
    if principal is None:
        body, _ = _jsonrpc_error(-32001, "Unauthorized", request_id)
        return body

    if method == "create_record":
        try:
            record = create_record_for_principal(
                principal,
                category_id=int(params["category_id"]),
                amount=float(params["amount"]),
                user_id=params.get("user_id"),
            )
        except KeyError:
            body, _ = _jsonrpc_error(-32602, "Invalid params", request_id)
            return body
        except (TypeError, ValueError):
            body, _ = _jsonrpc_error(-32602, "Invalid params", request_id)
            return body
        except ServiceError as err:
            body, _ = _jsonrpc_error(-32000, err.message, request_id)
            return body

        return {
            "jsonrpc": "2.0",
            "result": {"record_id": record.id, "status": "created"},
            "id": request_id,
        }

    if method == "list_records":
        query = RecordModel.query
        actor_id = int(principal["user_id"])
        roles = principal.get("roles", [])
        privileged = ROLE_AUDITOR in roles or ROLE_ADMIN in roles
        filter_user_id = params.get("user_id")
        filter_category_id = params.get("category_id")

        if filter_user_id is None and filter_category_id is None:
            body, _ = _jsonrpc_error(
                -32602,
                "At least one of user_id/category_id is required",
                request_id,
            )
            return body

        if not privileged:
            query = query.filter_by(user_id=actor_id)
        elif filter_user_id is not None:
            query = query.filter_by(user_id=int(filter_user_id))

        if filter_category_id is not None:
            query = query.filter_by(category_id=int(filter_category_id))

        records = [record.to_dict() for record in query.order_by(RecordModel.id).all()]
        return {"jsonrpc": "2.0", "result": records, "id": request_id}

    body, _ = _jsonrpc_error(-32601, f"Method not found: {method}", request_id)
    return body


@bp.post("/rpc")
def json_rpc():
    """JSON-RPC 2.0 endpoint with single and batch request support."""
    payload = request.get_json(silent=True)
    if payload is None:
        body, status = _jsonrpc_error(-32700, "Parse error", None)
        return jsonify(body), status

    if isinstance(payload, list):
        if not payload:
            body, status = _jsonrpc_error(-32600, "Invalid Request", None)
            return jsonify(body), status
        responses = [_handle_jsonrpc_single(item) for item in payload]
        return jsonify(responses), 200

    if isinstance(payload, dict):
        return jsonify(_handle_jsonrpc_single(payload)), 200

    body, status = _jsonrpc_error(-32600, "Invalid Request", None)
    return jsonify(body), status
