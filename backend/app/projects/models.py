import uuid

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db
from app.users.models import utcnow


class Project(db.Model):
    __tablename__ = "projects"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    name = db.Column(String(150), nullable=False)
    key = db.Column(String(12), nullable=False, unique=True)
    description = db.Column(Text, nullable=True)
    team_id = db.Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="RESTRICT"), nullable=True)
    visibility = db.Column(String(20), nullable=False, default="private", server_default=text("'private'"))
    status = db.Column(String(20), nullable=False, default="active", server_default=text("'active'"))
    start_date = db.Column(Date, nullable=True)
    due_date = db.Column(Date, nullable=True)
    created_by = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    team = db.relationship("Team", back_populates="projects")
    members = db.relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    tasks = db.relationship("Task", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    labels = db.relationship("TaskLabel", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="name_nonempty"),
        CheckConstraint("key ~ '^[A-Z][A-Z0-9]{1,11}$'", name="valid_key"),
        CheckConstraint("visibility IN ('private', 'team')", name="valid_visibility"),
        CheckConstraint("status IN ('planning', 'active', 'on_hold', 'completed', 'archived')", name="valid_status"),
        CheckConstraint("due_date IS NULL OR start_date IS NULL OR due_date >= start_date", name="valid_date_range"),
        CheckConstraint("visibility <> 'team' OR team_id IS NOT NULL", name="team_visibility_requires_team"),
        Index("idx_projects_team_status", "team_id", "status"),
    )


class ProjectMember(db.Model):
    __tablename__ = "project_members"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    project_id = db.Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = db.Column(String(30), nullable=False, default="member", server_default=text("'member'"))
    joined_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    project = db.relationship("Project", back_populates="members")
    user = db.relationship("User", back_populates="project_memberships")

    __table_args__ = (
        CheckConstraint("role IN ('project_manager', 'member')", name="valid_role"),
        UniqueConstraint("project_id", "user_id", name="uq_project_members_project_user"),
        Index("idx_project_members_user", "user_id"),
    )
