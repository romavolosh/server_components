from marshmallow import Schema, fields, pre_load, validate

from app.models import VALID_ROLES


def _strip_name(data: dict) -> dict:
    if isinstance(data, dict) and isinstance(data.get("name"), str):
        data["name"] = data["name"].strip()
    return data


class RegisterSchema(Schema):
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))
    password = fields.Str(required=True, validate=validate.Length(min=8, max=128))

    @pre_load
    def strip_name(self, data, **_kwargs):
        return _strip_name(data)


class LoginSchema(Schema):
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))
    password = fields.Str(required=True, validate=validate.Length(min=1, max=128))

    @pre_load
    def strip_name(self, data, **_kwargs):
        return _strip_name(data)


class RoleUpdateSchema(Schema):
    role = fields.Str(
        required=True,
        validate=validate.OneOf(sorted(VALID_ROLES)),
    )


class CategoryCreateSchema(Schema):
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))

    @pre_load
    def strip_name(self, data, **_kwargs):
        return _strip_name(data)


class RecordCreateSchema(Schema):
    user_id = fields.Int(load_default=None, allow_none=True, validate=validate.Range(min=1))
    category_id = fields.Int(required=True, validate=validate.Range(min=1))
    amount = fields.Float(required=True, validate=validate.Range(min=0.01))
