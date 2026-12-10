from functools import wraps

from flask import jsonify
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required
from passlib.hash import argon2


def hash_password(password: str) -> str:
    """Генерує стійкий Argon2id хеш пароля."""
    return argon2.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Перевіряє пароль проти Argon2 хешу."""
    return argon2.verify(password, hashed)


def roles_required(*required_roles: str):
    """Декоратор перевірки ролей доступу (RBAC)."""

    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            claims = get_jwt()
            user_roles = claims.get("roles", [])
            if not any(role in user_roles for role in required_roles):
                return jsonify({
                    "error": "forbidden",
                    "message": "Access denied: insufficient privileges",
                }), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_user_id() -> int:
    return int(get_jwt_identity())


def current_roles() -> list[str]:
    return list(get_jwt().get("roles", []))


def has_role(*roles: str) -> bool:
    user_roles = current_roles()
    return any(role in user_roles for role in roles)
