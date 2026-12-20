import uuid

from sqlalchemy import CHAR, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.extensions import db
from app.users.models import utcnow


class RefreshToken(db.Model):
    __tablename__ = "refresh_tokens"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    jti = db.Column(UUID(as_uuid=True), nullable=False, unique=True)
    token_hash = db.Column(CHAR(64), nullable=False, unique=True)
    user_agent = db.Column(String(255), nullable=True)
    ip_address = db.Column(String(45), nullable=True)
    expires_at = db.Column(DateTime(timezone=True), nullable=False)
    revoked_at = db.Column(DateTime(timezone=True), nullable=True)
    replaced_by_id = db.Column(UUID(as_uuid=True), ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    user = db.relationship("User", back_populates="refresh_tokens")
    replaced_by = db.relationship("RefreshToken", remote_side=[id], uselist=False)

    __table_args__ = (
        Index(
            "idx_refresh_tokens_user_active",
            "user_id",
            "expires_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    user_id = db.Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = db.Column(CHAR(64), nullable=False, unique=True)
    expires_at = db.Column(DateTime(timezone=True), nullable=False)
    used_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    user = db.relationship("User", back_populates="password_reset_tokens")
