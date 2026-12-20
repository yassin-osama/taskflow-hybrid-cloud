from marshmallow import Schema, fields


class ActivityActorSchema(Schema):
    id = fields.UUID()
    full_name = fields.String()
    email = fields.Email()
    avatar_url = fields.String(allow_none=True)


class ActivityLogSchema(Schema):
    id = fields.UUID()
    project_id = fields.UUID(allow_none=True)
    task_id = fields.UUID(allow_none=True)
    user_id = fields.UUID(allow_none=True)
    action = fields.String()
    entity_type = fields.String()
    entity_id = fields.UUID()
    metadata = fields.Dict(attribute="event_metadata")
    created_at = fields.DateTime(format="iso")
    actor = fields.Nested(ActivityActorSchema, allow_none=True)
