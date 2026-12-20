from marshmallow import RAISE, Schema, ValidationError, fields, validate, validates


class StrictSchema(Schema):
    class Meta:
        unknown = RAISE


class CreateTaskSchema(StrictSchema):
    project_id = fields.UUID(required=True)
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    description = fields.String(allow_none=True, load_default=None, validate=validate.Length(max=10000))
    status = fields.String(
        load_default="todo",
        validate=validate.OneOf(["todo", "in_progress", "in_review", "done"]),
    )
    priority = fields.String(
        load_default="medium",
        validate=validate.OneOf(["low", "medium", "high", "urgent"]),
    )
    assignee_id = fields.UUID(allow_none=True, load_default=None)
    due_date = fields.DateTime(allow_none=True, load_default=None)
    label_ids = fields.List(fields.UUID(), load_default=list)

    @validates("title")
    def _validate_title(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Task title cannot be blank.")


class UpdateTaskSchema(StrictSchema):
    title = fields.String(validate=validate.Length(min=1, max=200))
    description = fields.String(allow_none=True, validate=validate.Length(max=10000))
    status = fields.String(validate=validate.OneOf(["todo", "in_progress", "in_review", "done"]))
    priority = fields.String(validate=validate.OneOf(["low", "medium", "high", "urgent"]))
    position = fields.Integer(validate=validate.Range(min=0))
    assignee_id = fields.UUID(allow_none=True)
    due_date = fields.DateTime(allow_none=True)
    label_ids = fields.List(fields.UUID())

    @validates("title")
    def _validate_title(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Task title cannot be blank.")


class UpdateTaskStatusSchema(StrictSchema):
    status = fields.String(
        required=True,
        validate=validate.OneOf(["todo", "in_progress", "in_review", "done"]),
    )
    position = fields.Integer(load_default=None, allow_none=True, validate=validate.Range(min=0))


class CommentPayloadSchema(StrictSchema):
    content = fields.String(required=True, validate=validate.Length(min=1, max=5000))

    @validates("content")
    def _validate_content(self, value: str, **kwargs) -> None:
        if not value.strip():
            raise ValidationError("Comment content cannot be blank.")
