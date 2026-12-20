import re

from marshmallow import RAISE, Schema, ValidationError, fields, validate, validates

PASSWORD_LETTER_RE = re.compile(r"[A-Za-z]")
PASSWORD_DIGIT_RE = re.compile(r"\d")


def validate_strong_password(value: str) -> None:
    if len(value) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not PASSWORD_LETTER_RE.search(value) or not PASSWORD_DIGIT_RE.search(value):
        raise ValidationError("Password must include at least one letter and one number.")


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE


class RegisterRequestSchema(StrictSchema):
    email = fields.Email(required=True, validate=validate.Length(max=255))
    password = fields.String(required=True, load_only=True, validate=validate_strong_password)
    full_name = fields.String(required=True, validate=validate.Length(min=2, max=120))

    @validates("full_name")
    def _validate_full_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Full name cannot be blank.")


class LoginRequestSchema(StrictSchema):
    email = fields.Email(required=True)
    password = fields.String(required=True, load_only=True, validate=validate.Length(min=1))


class ForgotPasswordRequestSchema(StrictSchema):
    email = fields.Email(required=True)


class ResetPasswordRequestSchema(StrictSchema):
    token = fields.String(required=True, validate=validate.Length(min=16, max=255))
    new_password = fields.String(required=True, load_only=True, validate=validate_strong_password)


class UserPreferenceSchema(Schema):
    theme = fields.String()
    notify_task_assigned = fields.Boolean()
    notify_task_status = fields.Boolean()
    notify_deadline_upcoming = fields.Boolean()
    notify_project_invite = fields.Boolean()
    notify_comment_added = fields.Boolean()
    updated_at = fields.DateTime(format="iso")


class UserSummarySchema(Schema):
    id = fields.UUID()
    email = fields.Email()
    full_name = fields.String()
    avatar_url = fields.String(allow_none=True)
    job_title = fields.String(allow_none=True)
    role = fields.String()
    is_active = fields.Boolean()
    last_login_at = fields.DateTime(format="iso", allow_none=True)
    created_at = fields.DateTime(format="iso")
    preferences = fields.Nested(UserPreferenceSchema, allow_none=True)


class AuthTokenPayloadSchema(Schema):
    user = fields.Nested(UserSummarySchema)
    access_token = fields.String()


class AuthTokenEnvelopeSchema(Schema):
    data = fields.Nested(AuthTokenPayloadSchema)


class RefreshPayloadSchema(Schema):
    access_token = fields.String()


class RefreshEnvelopeSchema(Schema):
    data = fields.Nested(RefreshPayloadSchema)


class UserEnvelopeSchema(Schema):
    data = fields.Nested(UserSummarySchema)


class MessagePayloadSchema(Schema):
    message = fields.String()


class MessageEnvelopeSchema(Schema):
    data = fields.Nested(MessagePayloadSchema)
