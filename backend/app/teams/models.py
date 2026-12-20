import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db
from app.users.models import utcnow


class Team(db.Model):
    __tablename__ = "teams"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    name = db.Column(String(120), nullable=False)
    description = db.Column(Text, nullable=True)
    created_by = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    members = db.relationship("TeamMember", back_populates="team", cascade="all, delete-orphan", passive_deletes=True)
    projects = db.relationship("Project", back_populates="team", passive_deletes=True)

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(name)) > 0", name="name_nonempty"),
        Index("uq_teams_name_lower", func.lower(func.btrim(name)), unique=True),
    )


class TeamMember(db.Model):
    __tablename__ = "team_members"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    team_id = db.Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = db.Column(String(30), nullable=False, default="member", server_default=text("'member'"))
    joined_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    team = db.relationship("Team", back_populates="members")
    user = db.relationship("User", back_populates="team_memberships")

    __table_args__ = (
        CheckConstraint("role IN ('lead', 'member')", name="valid_role"),
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        Index("idx_team_members_user", "user_id"),
    )
