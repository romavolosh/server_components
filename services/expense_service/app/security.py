from functools import wraps

from flask import g, jsonify, request

from app.grpc_client import auth_client
from app.models import ROLE_ADMIN, ROLE_AUDITOR


def _extract_bearer() -> str | None:
    header = request.headers.get("Authorization", "")
    if not header:
        return None
    return header


def authenticate_request() -> dict | None:
    token = _extract_bearer()
    if not token:
        return None
    return auth_client.validate_token(token)


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        principal = authenticate_request()
        if principal is None:
            return jsonify({
                "error": "unauthorized",
                "message": "Valid Bearer token required",
            }), 401
        g.principal = principal
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*required_roles: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            roles = g.principal.get("roles", [])
            if not any(role in roles for role in required_roles):
                return jsonify({
                    "error": "forbidden",
                    "message": "Access denied: insufficient privileges",
                }), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_user_id() -> int:
    return int(g.principal["user_id"])


def has_role(*roles: str) -> bool:
    user_roles = g.principal.get("roles", [])
    return any(role in user_roles for role in roles)


def is_privileged() -> bool:
    return has_role(ROLE_AUDITOR, ROLE_ADMIN)
