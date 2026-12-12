from app.extensions import db
from app.models import ROLE_ADMIN, ROLE_AUDITOR, CategoryModel, RecordModel


class ServiceError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


def create_record_for_principal(principal: dict, category_id: int, amount: float, user_id=None):
    roles = principal.get("roles", [])
    actor_id = int(principal["user_id"])

    if ROLE_AUDITOR in roles and ROLE_ADMIN not in roles:
        raise ServiceError("forbidden", "Access denied: insufficient privileges", 403)

    if ROLE_ADMIN in roles and user_id is not None:
        target_user_id = int(user_id)
    else:
        target_user_id = actor_id
        if user_id is not None and int(user_id) != actor_id:
            raise ServiceError("not_found", f"User {user_id} not found", 404)

    category = db.session.get(CategoryModel, category_id)
    if category is None:
        raise ServiceError("not_found", f"Category {category_id} not found", 404)

    if category.user_id is not None and category.user_id != target_user_id:
        raise ServiceError(
            "forbidden",
            f"Category {category.id} is personal and belongs to user {category.user_id}",
            403,
        )

    record = RecordModel(
        user_id=target_user_id,
        category_id=category_id,
        amount=float(amount),
    )
    db.session.add(record)
    db.session.commit()
    return record
