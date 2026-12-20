from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    email = db.Column(String(255), nullable=False)
    password_hash = db.Column(Text, nullable=False)
    full_name = db.Column(String(120), nullable=False)
    avatar_url = db.Column(String(500), nullable=True)
    job_title = db.Column(String(120), nullable=True)
    role = db.Column(String(30), nullable=False, default="member", server_default=text("'member'"))
    is_active = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    last_login_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    preferences = db.relationship(
        "UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )
    team_memberships = db.relationship("TeamMember", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    project_memberships = db.relationship("ProjectMember", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    refresh_tokens = db.relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan", passive_deletes=True)
    password_reset_tokens = db.relationship(
        "PasswordResetToken", back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("role IN ('admin', 'project_manager', 'member')", name="valid_role"),
        CheckConstraint("avatar_url IS NULL OR avatar_url ~ '^https://'", name="avatar_url_https"),
        Index("uq_users_email_lower", func.lower(email), unique=True),
    )


class UserPreference(db.Model):
    __tablename__ = "user_preferences"

    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    theme = db.Column(String(16), nullable=False, default="system", server_default=text("'system'"))
    notify_task_assigned = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    notify_task_status = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    notify_deadline_upcoming = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    notify_project_invite = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    notify_comment_added = db.Column(Boolean, nullable=False, default=True, server_default=text("TRUE"))
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    user = db.relationship("User", back_populates="preferences")

    __table_args__ = (
        CheckConstraint("theme IN ('light', 'dark', 'system')", name="valid_theme"),
    )
