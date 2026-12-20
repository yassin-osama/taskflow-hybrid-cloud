import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db
from app.users.models import utcnow


class Task(db.Model):
    __tablename__ = "tasks"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    project_id = db.Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(String(200), nullable=False)
    description = db.Column(Text, nullable=True)
    status = db.Column(String(20), nullable=False, default="todo", server_default=text("'todo'"))
    priority = db.Column(String(20), nullable=False, default="medium", server_default=text("'medium'"))
    position = db.Column(Integer, nullable=False, default=0, server_default=text("0"))
    assignee_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    due_date = db.Column(DateTime(timezone=True), nullable=True)
    completed_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    project = db.relationship("Project", back_populates="tasks")
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    creator = db.relationship("User", foreign_keys=[created_by])
    comments = db.relationship("TaskComment", back_populates="task", cascade="all, delete-orphan", passive_deletes=True)
    label_assignments = db.relationship(
        "TaskLabelAssignment", back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(title)) > 0", name="title_nonempty"),
        CheckConstraint("status IN ('todo', 'in_progress', 'in_review', 'done')", name="valid_status"),
        CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="valid_priority"),
        CheckConstraint("position >= 0", name="position_nonnegative"),
        Index("idx_tasks_kanban", "project_id", "status", "position"),
        Index("idx_tasks_assignee_status_due", "assignee_id", "status", "due_date"),
        Index(
            "idx_tasks_overdue",
            "due_date",
            postgresql_where=text("status <> 'done' AND due_date IS NOT NULL"),
        ),
    )


class TaskComment(db.Model):
    __tablename__ = "task_comments"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    task_id = db.Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    content = db.Column(Text, nullable=False)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    task = db.relationship("Task", back_populates="comments")
    author = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(content)) > 0", name="content_nonempty"),
        Index("idx_task_comments_task_created", "task_id", "created_at"),
    )


class TaskLabel(db.Model):
    __tablename__ = "task_labels"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    project_id = db.Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(String(50), nullable=False)
    color = db.Column(String(7), nullable=False, default="#6366F1", server_default=text("'#6366F1'"))
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    project = db.relationship("Project", back_populates="labels")
    assignments = db.relationship(
        "TaskLabelAssignment", back_populates="label", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="name_nonempty"),
        CheckConstraint("color ~ '^#[0-9A-Fa-f]{6}$'", name="valid_hex_color"),
        Index("uq_task_labels_project_name_lower", "project_id", func.lower(func.btrim(name)), unique=True),
    )


class TaskLabelAssignment(db.Model):
    __tablename__ = "task_label_assignments"

    task_id = db.Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    label_id = db.Column(UUID(as_uuid=True), ForeignKey("task_labels.id", ondelete="CASCADE"), primary_key=True)
    assigned_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    task = db.relationship("Task", back_populates="label_assignments")
    label = db.relationship("TaskLabel", back_populates="assignments")
