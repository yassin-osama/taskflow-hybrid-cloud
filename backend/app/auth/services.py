from datetime import datetime, timedelta, timezone
from uuid import UUID

from flask import current_app, request
from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from sqlalchemy import func

from app.auth.models import PasswordResetToken, RefreshToken
from app.common.errors import ConflictError, UnauthorizedError, ValidationError
from app.common.mail import send_password_reset_email
from app.common.security import (
    generate_secure_token,
    hash_password,
    password_needs_rehash,
    sha256_hex,
    verify_password,
)
from app.extensions import db
from app.users.models import User, UserPreference, utcnow


def _issue_token_pair(user: User) -> tuple[str, str, RefreshToken]:
    """Create an HS256 access token + refresh token and persist SHA-256(refresh) in DB."""
    additional_claims = {"role": user.role}
    access_token = create_access_token(
        identity=str(user.id),
        additional_claims=additional_claims,
    )
    refresh_token = create_refresh_token(
        identity=str(user.id),
        additional_claims=additional_claims,
    )
    decoded = decode_token(refresh_token)
    jti = UUID(decoded["jti"])
    expires_at = datetime.fromtimestamp(decoded["exp"], tz=timezone.utc)

    token_row = RefreshToken(
        user_id=user.id,
        jti=jti,
        token_hash=sha256_hex(refresh_token),
        user_agent=(request.headers.get("User-Agent") or "")[:255] or None,
        ip_address=(request.remote_addr or "")[:45] or None,
        expires_at=expires_at,
    )
    db.session.add(token_row)
    db.session.flush()
    return access_token, refresh_token, token_row


def register_user(email: str, password: str, full_name: str) -> tuple[User, str, str]:
    """
    Public user registration — unconditionally creates role='member'.
    Admins are created solely via `flask create-admin` CLI or promoted by an Admin.
    """
    normalized_email = email.strip().lower()
    existing = db.session.query(User.id).filter(func.lower(User.email) == normalized_email).first()
    if existing:
        raise ConflictError("An account with this email already exists.", code="EMAIL_ALREADY_EXISTS")

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role="member",
        is_active=True,
        last_login_at=utcnow(),
    )
    db.session.add(user)
    db.session.flush()

    prefs = UserPreference(user_id=user.id)
    db.session.add(prefs)

    access_token, refresh_token, _ = _issue_token_pair(user)
    db.session.commit()
    return user, access_token, refresh_token


def login_user(email: str, password: str) -> tuple[User, str, str]:
    normalized_email = email.strip().lower()
    user = db.session.query(User).filter(func.lower(User.email) == normalized_email).first()

    if not user or not verify_password(user.password_hash, password):
        raise UnauthorizedError("Invalid email or password.", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise UnauthorizedError("This account has been deactivated.", code="ACCOUNT_INACTIVE")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()

    access_token, refresh_token, _ = _issue_token_pair(user)
    db.session.commit()
    return user, access_token, refresh_token


def rotate_refresh_token(jti_str: str, raw_refresh_token: str) -> tuple[str, str]:
    """
    Validate stored SHA-256 refresh hash, rotate token pair, and revoke all active
    sessions if reuse of an already-revoked token is detected.
    """
    try:
        jti_uuid = UUID(jti_str)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid refresh token.", code="INVALID_REFRESH_TOKEN") from exc

    token_row = db.session.query(RefreshToken).filter_by(jti=jti_uuid).first()
    if not token_row or token_row.token_hash != sha256_hex(raw_refresh_token):
        raise UnauthorizedError("Refresh token is invalid.", code="INVALID_REFRESH_TOKEN")

    now = utcnow()
    if token_row.revoked_at is not None:
        # Refresh token reuse detected -> revoke all active tokens for this user immediately
        revoke_all_user_refresh_tokens(token_row.user_id)
        db.session.commit()
        raise UnauthorizedError(
            "Refresh token reuse detected. All sessions have been revoked.",
            code="REFRESH_TOKEN_REUSE",
        )

    if token_row.expires_at <= now:
        token_row.revoked_at = now
        db.session.commit()
        raise UnauthorizedError("Refresh token has expired.", code="REFRESH_TOKEN_EXPIRED")

    user = db.session.get(User, token_row.user_id)
    if not user or not user.is_active:
        token_row.revoked_at = now
        db.session.commit()
        raise UnauthorizedError("User account is inactive.", code="ACCOUNT_INACTIVE")

    new_access, new_refresh, new_row = _issue_token_pair(user)
    token_row.revoked_at = now
    token_row.replaced_by_id = new_row.id
    db.session.commit()
    return new_access, new_refresh


def revoke_refresh_token(jti_str: str, raw_refresh_token: str) -> None:
    try:
        jti_uuid = UUID(jti_str)
    except (TypeError, ValueError):
        return

    token_row = db.session.query(RefreshToken).filter_by(jti=jti_uuid).first()
    if token_row and token_row.token_hash == sha256_hex(raw_refresh_token) and token_row.revoked_at is None:
        token_row.revoked_at = utcnow()
        db.session.commit()


def revoke_all_user_refresh_tokens(user_id: UUID) -> None:
    now = utcnow()
    db.session.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)


def request_password_reset(email: str) -> None:
    """
    Generate a 30-minute single-use password reset token (stored only as SHA-256 hash)
    and dispatch via SMTP (or console in dev/test only). Silent no-op for unknown emails.
    """
    normalized_email = email.strip().lower()
    user = (
        db.session.query(User)
        .filter(func.lower(User.email) == normalized_email, User.is_active.is_(True))
        .first()
    )
    if not user:
        return

    now = utcnow()
    # Invalidate previous unused reset tokens for this user
    db.session.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)

    raw_token = generate_secure_token(32)
    reset_row = PasswordResetToken(
        user_id=user.id,
        token_hash=sha256_hex(raw_token),
        expires_at=now + timedelta(minutes=30),
    )
    db.session.add(reset_row)
    db.session.commit()

    frontend_url = current_app.config["FRONTEND_URL"].rstrip("/")
    reset_url = f"{frontend_url}/reset-password?token={raw_token}"
    send_password_reset_email(user.email, user.full_name, reset_url)


def reset_password(raw_token: str, new_password: str) -> None:
    token_hash = sha256_hex(raw_token.strip())
    reset_row = db.session.query(PasswordResetToken).filter_by(token_hash=token_hash).first()
    now = utcnow()

    if not reset_row or reset_row.used_at is not None or reset_row.expires_at <= now:
        raise ValidationError("Password reset token is invalid or has expired.", code="INVALID_RESET_TOKEN")

    user = db.session.get(User, reset_row.user_id)
    if not user or not user.is_active:
        raise ValidationError("Password reset token is invalid or has expired.", code="INVALID_RESET_TOKEN")

    user.password_hash = hash_password(new_password)
    reset_row.used_at = now
    revoke_all_user_refresh_tokens(user.id)
    db.session.commit()
