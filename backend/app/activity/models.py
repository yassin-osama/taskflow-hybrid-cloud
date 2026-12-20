import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, desc, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.extensions import db
from app.users.models import utcnow


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    project_id = db.Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    task_id = db.Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = db.Column(String(60), nullable=False)
    entity_type = db.Column(String(30), nullable=False)
    entity_id = db.Column(UUID(as_uuid=True), nullable=False)
    # Column name in PostgreSQL is literally `metadata`; Python attr avoids SQLAlchemy's `Model.metadata`
    event_metadata = db.Column("metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    project = db.relationship("Project", foreign_keys=[project_id])
    task = db.relationship("Task", foreign_keys=[task_id])
    actor = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        Index("idx_activity_project_created", "project_id", desc("created_at")),
        Index("idx_activity_created", desc("created_at")),
    )
