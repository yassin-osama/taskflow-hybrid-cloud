from uuid import UUID

from sqlalchemy import func, or_

from app.activity.services import record_activity
from app.auth.services import revoke_all_user_refresh_tokens
from app.common.errors import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.common.pagination import build_pagination_meta
from app.common.security import hash_password, verify_password
from app.extensions import db
from app.users.models import User, UserPreference


def list_users(
    requesting_user: User,
    *,
    search: str | None = None,
    role: str | None = None,
    include_inactive: bool = False,
    page: int = 1,
    per_page: int = 20,
) -> tuple[list[User], dict]:
    query = db.session.query(User)
    if not (include_inactive and requesting_user.role == "admin"):
        query = query.filter(User.is_active.is_(True))
    if role:
        query = query.filter(User.role == role)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.job_title.ilike(pattern),
            )
        )

    total = query.count()
    items = (
        query.order_by(User.full_name.asc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return items, build_pagination_meta(page, per_page, total)


def update_user_profile(user: User, payload: dict) -> User:
    if "email" in payload:
        normalized = payload["email"].strip().lower()
        if normalized != user.email.lower():
            dup = (
                db.session.query(User.id)
                .filter(func.lower(User.email) == normalized, User.id != user.id)
                .first()
            )
            if dup:
                raise ConflictError("An account with this email already exists.", code="EMAIL_ALREADY_EXISTS")
            user.email = normalized

    if "full_name" in payload:
        user.full_name = payload["full_name"].strip()
    if "avatar_url" in payload:
        val = payload["avatar_url"]
        user.avatar_url = val.strip() if isinstance(val, str) and val.strip() else None
    if "job_title" in payload:
        val = payload["job_title"]
        user.job_title = val.strip() if isinstance(val, str) and val.strip() else None

    db.session.commit()
    return user


def change_user_password(user: User, current_password: str, new_password: str) -> None:
    if not verify_password(user.password_hash, current_password):
        raise UnauthorizedError("Current password is incorrect.", code="INVALID_PASSWORD")
    user.password_hash = hash_password(new_password)
    revoke_all_user_refresh_tokens(user.id)
    db.session.commit()


def get_or_create_preferences(user: User) -> UserPreference:
    prefs = db.session.get(UserPreference, user.id)
    if prefs is None:
        prefs = UserPreference(user_id=user.id)
        db.session.add(prefs)
        db.session.commit()
    return prefs


def update_user_preferences(user: User, payload: dict) -> UserPreference:
    prefs = get_or_create_preferences(user)
    for field_name in (
        "theme",
        "notify_task_assigned",
        "notify_task_status",
        "notify_deadline_upcoming",
        "notify_project_invite",
        "notify_comment_added",
    ):
        if field_name in payload:
            setattr(prefs, field_name, payload[field_name])
    db.session.commit()
    return prefs


def admin_create_user(admin_user: User, payload: dict) -> User:
    normalized_email = payload["email"].strip().lower()
    existing = (
        db.session.query(User.id)
        .filter(func.lower(User.email) == normalized_email)
        .first()
    )
    if existing:
        raise ConflictError(
            "An account with this email already exists.",
            code="EMAIL_ALREADY_EXISTS",
        )

    raw_title = payload.get("job_title")
    job_title = raw_title.strip() if isinstance(raw_title, str) and raw_title.strip() else None

    user = User(
        full_name=payload["full_name"].strip(),
        email=normalized_email,
        password_hash=hash_password(payload["password"]),
        role=payload.get("role", "member"),
        job_title=job_title,
        is_active=payload.get("is_active", True),
    )
    db.session.add(user)
    db.session.flush()

    db.session.add(UserPreference(user_id=user.id, theme="system"))
    record_activity(
        user_id=admin_user.id,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        metadata={
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    )
    db.session.commit()
    return user


def admin_update_user_role(admin_user: User, target_user_id: UUID, payload: dict) -> User:
    target = db.session.get(User, target_user_id)
    if not target:
        raise NotFoundError("User not found.", code="USER_NOT_FOUND")

    new_role = payload.get("role", target.role)
    new_active = payload.get("is_active", target.is_active)

    # Guard against removing or deactivating the last active Workspace Admin
    if target.role == "admin" and target.is_active and (new_role != "admin" or not new_active):
        other_active_admins = (
            db.session.query(User.id)
            .filter(User.role == "admin", User.is_active.is_(True), User.id != target.id)
            .count()
        )
        if other_active_admins == 0:
            raise ForbiddenError(
                "Cannot demote or deactivate the last active Workspace Admin.",
                code="LAST_ADMIN_PROTECTED",
            )

    target.role = new_role
    target.is_active = new_active
    if "job_title" in payload:
        val = payload["job_title"]
        target.job_title = val.strip() if isinstance(val, str) and val.strip() else None
    if not new_active:
        revoke_all_user_refresh_tokens(target.id)

    db.session.commit()
    return target
