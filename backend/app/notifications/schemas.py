from marshmallow import Schema, fields


class NotificationActorSchema(Schema):
    id = fields.UUID()
    full_name = fields.String()
    avatar_url = fields.String(allow_none=True)


class NotificationSchema(Schema):
    id = fields.UUID()
    user_id = fields.UUID()
    actor_id = fields.UUID(allow_none=True)
    type = fields.String()
    title = fields.String()
    message = fields.String()
    entity_type = fields.String(allow_none=True)
    entity_id = fields.UUID(allow_none=True)
    is_read = fields.Boolean()
    read_at = fields.DateTime(format="iso", allow_none=True)
    created_at = fields.DateTime(format="iso")
    actor = fields.Nested(NotificationActorSchema, allow_none=True)
