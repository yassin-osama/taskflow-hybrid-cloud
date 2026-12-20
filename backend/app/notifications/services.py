from datetime import timedelta
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import joinedload

from app.common.errors import NotFoundError
from app.common.pagination import build_pagination_meta
from app.common.permissions import has_project_access
from app.extensions import db
from app.notifications.models import Notification
from app.projects.models import Project, ProjectMember
from app.tasks.models import Task, TaskComment
from app.users.models import User, UserPreference, utcnow

PREFERENCE_FIELD_BY_TYPE = {
    "task_assigned": "notify_task_assigned",
    "task_status_changed": "notify_task_status",
    "deadline_upcoming": "notify_deadline_upcoming",
    "project_invitation": "notify_project_invite",
    "comment_added": "notify_comment_added",
}


def _on_notifications_created(notifications: list[Notification]) -> None:
    """
    Extension hook for future real-time WebSocket / Redis pub-sub fan-out.
    Currently a no-op because v1 uses PostgreSQL-backed polling via TanStack Query.
    """
    return None


def _filter_eligible_recipients(
    recipient_ids: set[UUID],
    *,
    notif_type: str,
    actor_id: UUID | None,
) -> list[UUID]:
    """Enforce actor exclusion, active-user check, and user_preferences opt-in gate."""
    candidate_ids = {uid for uid in recipient_ids if uid is not None and uid != actor_id}
    if not candidate_ids:
        return []

    pref_col_name = PREFERENCE_FIELD_BY_TYPE[notif_type]
    rows = (
        db.session.query(User.id, UserPreference)
        .outerjoin(UserPreference, UserPreference.user_id == User.id)
        .filter(User.id.in_(candidate_ids), User.is_active.is_(True))
        .all()
    )

    eligible: list[UUID] = []
    for uid, pref in rows:
        if pref is None or getattr(pref, pref_col_name, True) is True:
            eligible.append(uid)
    return eligible


def _get_project_manager_ids(project_id: UUID) -> set[UUID]:
    rows = (
        db.session.query(ProjectMember.user_id)
        .filter_by(project_id=project_id, role="project_manager")
        .all()
    )
    return {row[0] for row in rows}


def emit_notifications(
    *,
    recipient_ids: set[UUID],
    notif_type: str,
    title: str,
    message: str,
    actor_id: UUID | None = None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
) -> list[Notification]:
    eligible = _filter_eligible_recipients(
        recipient_ids,
        notif_type=notif_type,
        actor_id=actor_id,
    )
    created: list[Notification] = []
    for uid in eligible:
        n = Notification(
            user_id=uid,
            actor_id=actor_id,
            type=notif_type,
            title=title[:160],
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
        )
        db.session.add(n)
        created.append(n)
    _on_notifications_created(created)
    return created


def notify_task_assigned(task: Task, assignee_id: UUID | None, actor: User) -> list[Notification]:
    if assignee_id is None:
        return []
    return emit_notifications(
        recipient_ids={assignee_id},
        notif_type="task_assigned",
        title=f"Assigned to task: {task.title}",
        message=f"{actor.full_name} assigned you to '{task.title}'.",
        actor_id=actor.id,
        entity_type="task",
        entity_id=task.id,
    )


def notify_task_status_changed(
    task: Task, old_status: str, new_status: str, actor: User
) -> list[Notification]:
    recipients: set[UUID] = _get_project_manager_ids(task.project_id)
    if task.assignee_id:
        recipients.add(task.assignee_id)
    if task.created_by:
        recipients.add(task.created_by)
    return emit_notifications(
        recipient_ids=recipients,
        notif_type="task_status_changed",
        title=f"Task status updated: {task.title}",
        message=f"{actor.full_name} moved '{task.title}' from {old_status.replace('_', ' ')} to {new_status.replace('_', ' ')}.",
        actor_id=actor.id,
        entity_type="task",
        entity_id=task.id,
    )


def notify_project_invitation(
    project: Project, invited_user_id: UUID, role: str, actor: User
) -> list[Notification]:
    role_label = "Project Manager" if role == "project_manager" else "Member"
    return emit_notifications(
        recipient_ids={invited_user_id},
        notif_type="project_invitation",
        title=f"Added to project: {project.name}",
        message=f"{actor.full_name} added you to '{project.name}' ({project.key}) as {role_label}.",
        actor_id=actor.id,
        entity_type="project",
        entity_id=project.id,
    )


def notify_comment_added(task: Task, comment: TaskComment, actor: User) -> list[Notification]:
    recipients: set[UUID] = set()
    if task.assignee_id:
        recipients.add(task.assignee_id)
    if task.created_by:
        recipients.add(task.created_by)

    prior_commenter_ids = {
        row[0]
        for row in db.session.query(TaskComment.user_id)
        .filter(TaskComment.task_id == task.id, TaskComment.user_id.isnot(None))
        .distinct()
        .all()
    }
    if prior_commenter_ids:
        commenters = db.session.query(User).filter(User.id.in_(prior_commenter_ids)).all()
        for commenter in commenters:
            if has_project_access(commenter, task.project):
                recipients.add(commenter.id)

    snippet = comment.content.strip()[:120]
    return emit_notifications(
        recipient_ids=recipients,
        notif_type="comment_added",
        title=f"New comment on: {task.title}",
        message=f"{actor.full_name} commented: \"{snippet}\"",
        actor_id=actor.id,
        entity_type="task",
        entity_id=task.id,
    )


def dispatch_upcoming_deadlines(window_hours: int = 24) -> int:
    """
    Idempotent upcoming-deadline notification dispatcher (Section 8.3).
    Uses deterministic dedupe_key + PostgreSQL ON CONFLICT DO NOTHING so overlapping
    or hourly runs never create duplicate alerts, while due_date/assignee changes
    naturally generate a fresh reminder.
    """
    now = utcnow()
    horizon = now + timedelta(hours=window_hours)

    upcoming_tasks = (
        db.session.query(Task)
        .filter(
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date >= now,
            Task.due_date <= horizon,
        )
        .all()
    )

    inserted_count = 0
    for task in upcoming_tasks:
        raw_recipients: set[UUID] = (
            {task.assignee_id}
            if task.assignee_id is not None
            else _get_project_manager_ids(task.project_id)
        )
        eligible = _filter_eligible_recipients(
            raw_recipients,
            notif_type="deadline_upcoming",
            actor_id=None,
        )
        due_iso = task.due_date.strftime("%Y-%m-%dT%H:%M")
        for recipient_id in eligible:
            dedupe_key = f"deadline_upcoming:{task.id}:{recipient_id}:{due_iso}"
            stmt = (
                pg_insert(Notification)
                .values(
                    user_id=recipient_id,
                    actor_id=None,
                    type="deadline_upcoming",
                    title=f"Upcoming deadline: {task.title}"[:160],
                    message=f"Task '{task.title}' is due on {task.due_date.strftime('%Y-%m-%d %H:%M UTC')}.",
                    entity_type="task",
                    entity_id=task.id,
                    dedupe_key=dedupe_key,
                    is_read=False,
                )
                .on_conflict_do_nothing(
                    index_elements=["dedupe_key"],
                    index_where=Notification.dedupe_key.isnot(None),
                )
                .returning(Notification.id)
            )
            if db.session.execute(stmt).scalar_one_or_none() is not None:
                inserted_count += 1

    db.session.commit()
    return inserted_count


def list_notifications_for_user(
    user: User,
    *,
    unread_only: bool = False,
    page: int = 1,
    per_page: int = 20,
) -> tuple[list[Notification], dict]:
    base_query = (
        db.session.query(Notification)
        .options(joinedload(Notification.actor))
        .filter(Notification.user_id == user.id)
    )
    unread_count = (
        db.session.query(Notification.id)
        .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
        .count()
    )

    query = base_query.filter(Notification.is_read.is_(False)) if unread_only else base_query
    total = query.count()
    items = (
        query.order_by(Notification.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    meta = build_pagination_meta(page, per_page, total)
    meta["unread_count"] = unread_count
    return items, meta


def mark_notification_read(user: User, notification_id: UUID) -> Notification:
    notif = (
        db.session.query(Notification)
        .options(joinedload(Notification.actor))
        .filter(Notification.id == notification_id, Notification.user_id == user.id)
        .first()
    )
    if not notif:
        raise NotFoundError("Notification not found.", code="NOTIFICATION_NOT_FOUND")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = utcnow()
        db.session.commit()
    return notif


def mark_all_notifications_read(user: User) -> int:
    now = utcnow()
    updated = (
        db.session.query(Notification)
        .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
        .update({"is_read": True, "read_at": now}, synchronize_session=False)
    )
    db.session.commit()
    return updated
