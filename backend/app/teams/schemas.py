from marshmallow import RAISE, Schema, ValidationError, fields, validate, validates


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE


class CreateTeamSchema(StrictSchema):
    name = fields.String(required=True, validate=validate.Length(min=2, max=120))
    description = fields.String(allow_none=True, validate=validate.Length(max=2000))

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Team name cannot be blank.")


class UpdateTeamSchema(StrictSchema):
    name = fields.String(validate=validate.Length(min=2, max=120))
    description = fields.String(allow_none=True, validate=validate.Length(max=2000))

    @validates("name")
    def _validate_name(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Team name cannot be blank.")


class AddTeamMemberSchema(StrictSchema):
    user_id = fields.UUID(required=True)
    role = fields.String(load_default="member", validate=validate.OneOf(["lead", "member"]))


class UpdateTeamMemberRoleSchema(StrictSchema):
    role = fields.String(required=True, validate=validate.OneOf(["lead", "member"]))
