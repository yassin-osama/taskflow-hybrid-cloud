import re

from marshmallow import RAISE, Schema, ValidationError, fields, validate, validates, validates_schema

KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,11}$")
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE


class CreateProjectSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=150))
    key = fields.String(required=True, validate=validate.Length(min=2, max=12))
    description = fields.String(allow_none=True, validate=validate.Length(max=5000))
    team_id = fields.UUID(allow_none=True, load_default=None)
    visibility = fields.String(load_default="private", validate=validate.OneOf(["private", "team"]))
    status = fields.String(
        load_default="active",
        validate=validate.OneOf(["planning", "active", "on_hold", "completed", "archived"]),
    )
    start_date = fields.Date(allow_none=True, load_default=None)
    due_date = fields.Date(allow_none=True, load_default=None)
    project_manager_id = fields.UUID(allow_none=True, load_default=None)

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Project name cannot be blank.")

    @validates("key")
    def _validate_key(self, value: str, **kwargs) -> None:
        normalized = value.strip().upper()
        if not KEY_RE.match(normalized):
            raise ValidationError("Project key must start with a letter and be 2-12 alphanumeric characters.")

    @validates_schema
    def _validate_cross_fields(self, data: dict, **kwargs) -> None:
        if data.get("visibility") == "team" and not data.get("team_id"):
            raise ValidationError({"team_id": ["A team is required when project visibility is 'team'."]})
        start = data.get("start_date")
        due = data.get("due_date")
        if start and due and due < start:
            raise ValidationError({"due_date": ["Due date must be on or after start date."]})


class UpdateProjectSchema(StrictSchema):
    name = fields.String(validate=validate.Length(min=2, max=150))
    description = fields.String(allow_none=True, validate=validate.Length(max=5000))
    team_id = fields.UUID(allow_none=True)
    visibility = fields.String(validate=validate.OneOf(["private", "team"]))
    status = fields.String(validate=validate.OneOf(["planning", "active", "on_hold", "completed", "archived"]))
    start_date = fields.Date(allow_none=True)
    due_date = fields.Date(allow_none=True)

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Project name cannot be blank.")


class AddProjectMemberSchema(StrictSchema):
    user_id = fields.UUID(required=True)
    role = fields.String(load_default="member", validate=validate.OneOf(["project_manager", "member"]))


class UpdateProjectMemberRoleSchema(StrictSchema):
    role = fields.String(required=True, validate=validate.OneOf(["project_manager", "member"]))


class CreateLabelSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=50))
    color = fields.String(load_default="#6366F1")

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Label name cannot be blank.")

    @validates("color")
    def _validate_color(self, value: str, **kwargs) -> None:
        if not HEX_COLOR_RE.match(value):
            raise ValidationError("Color must be a valid 6-digit hex code (e.g. #4F46E5).")


class UpdateLabelSchema(StrictSchema):
    name = fields.String(validate=validate.Length(min=1, max=50))
    color = fields.String()

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Label name cannot be blank.")

    @validates("color")
    def _validate_color(self, value: str, **kwargs) -> None:
        if not HEX_COLOR_RE.match(value):
            raise ValidationError("Color must be a valid 6-digit hex code (e.g. #4F46E5).")
