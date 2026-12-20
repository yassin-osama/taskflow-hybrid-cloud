from typing import Any
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.activity.models import ActivityLog
from app.common.pagination import build_pagination_meta
from app.extensions import db
from app.projects.models import Project, ProjectMember
from app.teams.models import TeamMember
from app.users.models import User


def get_authorized_project_ids_subquery(user: User):
    """Return a SQLAlchemy select subquery of project IDs authorized for `user`."""
    if user.role == "admin":
        return db.session.query(Project.id)

    explicit_ids = db.session.query(ProjectMember.project_id).filter(
        ProjectMember.user_id == user.id
    )
    team_ids = db.session.query(TeamMember.team_id).filter(TeamMember.user_id == user.id)
    return db.session.query(Project.id).filter(
        or_(
            Project.id.in_(explicit_ids),
            (Project.visibility == "team") & (Project.team_id.in_(team_ids)),
        )
    )


def record_activity(
    *,
    action: str,
    entity_type: str,
    entity_id: UUID,
    project_id: UUID | None = None,
    task_id: UUID | None = None,
    user_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    """Append an immutable audit log entry within the caller's active transaction."""
    entry = ActivityLog(
        project_id=project_id,
        task_id=task_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        event_metadata=metadata or {},
    )
    db.session.add(entry)
    return entry


def list_activity_for_user(
    user: User,
    *,
    page: int = 1,
    per_page: int = 20,
    include_deleted: bool = False,
) -> tuple[list[ActivityLog], dict]:
    query = db.session.query(ActivityLog).options(joinedload(ActivityLog.actor))

    if user.role == "admin":
        if not include_deleted:
            query = query.filter(ActivityLog.project_id.isnot(None))
    else:
        auth_proj_ids = get_authorized_project_ids_subquery(user)
        query = query.filter(ActivityLog.project_id.in_(auth_proj_ids))

    total = query.count()
    items = (
        query.order_by(ActivityLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return items, build_pagination_meta(page, per_page, total)


def list_activity_for_project(
    project_id: UUID,
    *,
    page: int = 1,
    per_page: int = 20,
) -> tuple[list[ActivityLog], dict]:
    query = (
        db.session.query(ActivityLog)
        .options(joinedload(ActivityLog.actor))
        .filter(ActivityLog.project_id == project_id)
    )
    total = query.count()
    items = (
        query.order_by(ActivityLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    return items, build_pagination_meta(page, per_page, total)
