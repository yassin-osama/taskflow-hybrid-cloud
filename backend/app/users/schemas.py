from marshmallow import RAISE, Schema, ValidationError, fields, validate, validates

from app.auth.schemas import UserPreferenceSchema, UserSummarySchema, validate_strong_password


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE


class UpdateProfileSchema(StrictSchema):
    full_name = fields.String(validate=validate.Length(min=2, max=120))
    email = fields.Email(validate=validate.Length(max=255))
    avatar_url = fields.String(allow_none=True, validate=validate.Length(max=500))
    job_title = fields.String(allow_none=True, validate=validate.Length(max=120))

    @validates("full_name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Full name cannot be blank.")

    @validates("avatar_url")
    def _validate_avatar_url(self, value: str | None, **kwargs) -> None:
        if value is not None and value != "" and not value.startswith("https://"):
            raise ValidationError("Avatar URL must start with 'https://'.")


class ChangePasswordSchema(StrictSchema):
    current_password = fields.String(required=True, load_only=True, validate=validate.Length(min=1))
    new_password = fields.String(required=True, load_only=True, validate=validate_strong_password)


class UpdatePreferencesSchema(StrictSchema):
    theme = fields.String(validate=validate.OneOf(["light", "dark", "system"]))
    notify_task_assigned = fields.Boolean()
    notify_task_status = fields.Boolean()
    notify_deadline_upcoming = fields.Boolean()
    notify_project_invite = fields.Boolean()
    notify_comment_added = fields.Boolean()


class AdminCreateUserSchema(StrictSchema):
    full_name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True, validate=validate.Length(max=255))
    password = fields.String(required=True, load_only=True, validate=validate_strong_password)
    role = fields.String(
        load_default="member",
        validate=validate.OneOf(["admin", "project_manager", "member"]),
    )
    job_title = fields.String(allow_none=True, load_default=None, validate=validate.Length(max=120))
    is_active = fields.Boolean(load_default=True)

    @validates("full_name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Full name cannot be blank.")


class AdminUpdateUserRoleSchema(StrictSchema):
    role = fields.String(validate=validate.OneOf(["admin", "project_manager", "member"]))
    is_active = fields.Boolean()
    job_title = fields.String(allow_none=True, validate=validate.Length(max=120))


class UserDirectoryItemSchema(Schema):
    id = fields.UUID()
    email = fields.Email()
    full_name = fields.String()
    avatar_url = fields.String(allow_none=True)
    job_title = fields.String(allow_none=True)
    role = fields.String()
    is_active = fields.Boolean()


__all__ = [
    "UpdateProfileSchema",
    "ChangePasswordSchema",
    "UpdatePreferencesSchema",
    "AdminCreateUserSchema",
    "AdminUpdateUserRoleSchema",
    "UserDirectoryItemSchema",
    "UserSummarySchema",
    "UserPreferenceSchema",
]
