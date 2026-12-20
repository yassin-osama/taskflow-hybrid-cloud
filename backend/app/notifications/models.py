import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, desc, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db
from app.users.models import utcnow


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    type = db.Column(String(40), nullable=False)
    title = db.Column(String(160), nullable=False)
    message = db.Column(Text, nullable=False)
    entity_type = db.Column(String(30), nullable=True)
    entity_id = db.Column(UUID(as_uuid=True), nullable=True)
    dedupe_key = db.Column(String(120), nullable=True)
    is_read = db.Column(Boolean, nullable=False, default=False, server_default=text("FALSE"))
    read_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    recipient = db.relationship("User", foreign_keys=[user_id])
    actor = db.relationship("User", foreign_keys=[actor_id])

    __table_args__ = (
        CheckConstraint(
            "type IN ('task_assigned', 'task_status_changed', 'deadline_upcoming', 'project_invitation', 'comment_added')",
            name="valid_type",
        ),
        CheckConstraint(
            "entity_type IS NULL OR entity_type IN ('project', 'task', 'team', 'comment')",
            name="valid_entity_type",
        ),
        Index(
            "uq_notifications_dedupe_key",
            "dedupe_key",
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
        Index(
            "idx_notifications_user_unread",
            "user_id",
            desc("created_at"),
            postgresql_where=text("is_read = FALSE"),
        ),
        Index("idx_notifications_user_created", "user_id", desc("created_at")),
    )
