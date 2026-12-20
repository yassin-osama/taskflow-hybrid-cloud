from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import case, func, or_
from sqlalchemy.orm import joinedload

from app.activity.services import get_authorized_project_ids_subquery, record_activity
from app.common.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.common.pagination import build_pagination_meta
from app.common.permissions import (
    assert_can_create_task,
    assert_can_delete_task,
    assert_can_edit_task,
    assert_can_move_task_status,
    has_project_access,
    is_project_manager,
    require_project_access,
)
from app.extensions import db
from app.notifications.services import (
    notify_comment_added,
    notify_task_assigned,
    notify_task_status_changed,
)
from app.projects.models import Project
from app.tasks.models import Task, TaskComment, TaskLabel, TaskLabelAssignment
from app.users.models import User, utcnow

PRIORITY_ORDER_EXPR = case(
    (Task.priority == "urgent", 4),
    (Task.priority == "high", 3),
    (Task.priority == "medium", 2),
    (Task.priority == "low", 1),
    else_=0,
)

SORT_ALLOWLIST = {
    "position": Task.position,
    "due_date": Task.due_date,
    "priority": PRIORITY_ORDER_EXPR,
    "created_at": Task.created_at,
    "updated_at": Task.updated_at,
    "title": Task.title,
}


def _normalize_due_date(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _serialize_user_mini(u: User | None) -> dict | None:
    if u is None:
        return None
    return {
        "id": str(u.id),
        "email": u.email,
        "full_name": u.full_name,
        "avatar_url": u.avatar_url,
    }


def _serialize_comment(c: TaskComment) -> dict:
    return {
        "id": str(c.id),
        "task_id": str(c.task_id),
        "user_id": str(c.user_id) if c.user_id else None,
        "author": _serialize_user_mini(c.author),
        "content": c.content,
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }


def _serialize_task(task: Task, *, comments_count: int = 0, include_comments: bool = False) -> dict:
    now = utcnow()
    is_overdue = bool(task.due_date is not None and task.status != "done" and task.due_date < now)
    labels = [
        {
            "id": str(la.label.id),
            "name": la.label.name,
            "color": la.label.color,
        }
        for la in task.label_assignments
        if la.label is not None
    ]
    data = {
        "id": str(task.id),
        "project_id": str(task.project_id),
        "project_key": task.project.key if task.project else None,
        "project_name": task.project.name if task.project else None,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "position": task.position,
        "assignee_id": str(task.assignee_id) if task.assignee_id else None,
        "assignee": _serialize_user_mini(task.assignee),
        "created_by": str(task.created_by) if task.created_by else None,
        "creator": _serialize_user_mini(task.creator),
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "is_overdue": is_overdue,
        "labels": labels,
        "comments_count": comments_count,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }
    if include_comments:
        sorted_comments = sorted(task.comments, key=lambda item: item.created_at)
        data["comments"] = [_serialize_comment(c) for c in sorted_comments]
        data["comments_count"] = len(sorted_comments)
    return data


def _validate_assignee_for_project(project: Project, assignee_id: UUID | None) -> User | None:
    if assignee_id is None:
        return None
    assignee = db.session.get(User, assignee_id)
    if not assignee or not assignee.is_active:
        raise ValidationError("Assignee not found or inactive.", details={"assignee_id": ["User not found or inactive."]})
    if assignee.role != "member":
        raise ValidationError(
            "Tasks can only be assigned to Members (Admins and Project Managers manage and delegate tasks).",
            details={"assignee_id": ["Tasks can only be assigned to users with the Member role."]},
        )
    if not has_project_access(assignee, project):
        raise ValidationError(
            "Assignee does not have access to this project.",
            details={"assignee_id": ["Assignee must have access to the project."]},
        )
    return assignee


def _validate_labels_for_project(project_id: UUID, label_ids: list[UUID]) -> list[UUID]:
    unique_ids = list(dict.fromkeys(label_ids))
    if not unique_ids:
        return []
    found_ids = {
        row[0]
        for row in db.session.query(TaskLabel.id)
        .filter(TaskLabel.project_id == project_id, TaskLabel.id.in_(unique_ids))
        .all()
    }
    if len(found_ids) != len(unique_ids):
        raise ValidationError(
            "One or more labels do not belong to this project.",
            details={"label_ids": ["All labels must belong to the task's project."]},
        )
    return unique_ids


def _reindex_column(project_id: UUID, status: str) -> None:
    tasks_in_col = (
        db.session.query(Task)
        .filter(Task.project_id == project_id, Task.status == status)
        .order_by(Task.position.asc(), Task.created_at.asc())
        .all()
    )
    for idx, t in enumerate(tasks_in_col):
        t.position = idx


def _load_task_with_relations(task_id: UUID, *, include_comments: bool = False) -> Task | None:
    opts = [
        joinedload(Task.project),
        joinedload(Task.assignee),
        joinedload(Task.creator),
        joinedload(Task.label_assignments).joinedload(TaskLabelAssignment.label),
    ]
    if include_comments:
        opts.append(joinedload(Task.comments).joinedload(TaskComment.author))
    return db.session.query(Task).options(*opts).filter(Task.id == task_id).first()


def list_tasks(user: User, args: dict, *, page: int = 1, per_page: int = 50) -> tuple[list[dict], dict]:
    auth_proj_ids = get_authorized_project_ids_subquery(user)
    query = (
        db.session.query(Task)
        .options(
            joinedload(Task.project),
            joinedload(Task.assignee),
            joinedload(Task.creator),
            joinedload(Task.label_assignments).joinedload(TaskLabelAssignment.label),
        )
        .filter(Task.project_id.in_(auth_proj_ids))
    )

    project_id = args.get("project_id")
    if project_id:
        try:
            pid = UUID(project_id)
        except ValueError as exc:
            raise ValidationError("Invalid project_id.", details={"project_id": ["Must be a valid UUID."]}) from exc
        require_project_access(user, db.session.get(Project, pid))
        query = query.filter(Task.project_id == pid)

    assignee_param = args.get("assignee_id")
    if assignee_param:
        if assignee_param == "me":
            query = query.filter(Task.assignee_id == user.id)
        elif assignee_param == "unassigned":
            query = query.filter(Task.assignee_id.is_(None))
        else:
            try:
                query = query.filter(Task.assignee_id == UUID(assignee_param))
            except ValueError as exc:
                raise ValidationError("Invalid assignee_id.", details={"assignee_id": ["Must be UUID, 'me', or 'unassigned'."]}) from exc

    status_param = args.get("status")
    if status_param:
        statuses = [s.strip() for s in status_param.split(",") if s.strip()]
        query = query.filter(Task.status.in_(statuses))

    priority_param = args.get("priority")
    if priority_param:
        priorities = [p.strip() for p in priority_param.split(",") if p.strip()]
        query = query.filter(Task.priority.in_(priorities))

    label_param = args.get("label_id")
    if label_param:
        try:
            lid = UUID(label_param)
        except ValueError as exc:
            raise ValidationError("Invalid label_id.", details={"label_id": ["Must be a valid UUID."]}) from exc
        query = query.filter(
            Task.id.in_(
                db.session.query(TaskLabelAssignment.task_id).filter(TaskLabelAssignment.label_id == lid)
            )
        )

    if args.get("overdue", "").lower() in {"1", "true", "yes"}:
        query = query.filter(Task.status != "done", Task.due_date.isnot(None), Task.due_date < utcnow())

    due_from = args.get("due_from")
    if due_from:
        try:
            dt_from = datetime.fromisoformat(due_from.replace("Z", "+00:00"))
            query = query.filter(Task.due_date >= _normalize_due_date(dt_from))
        except ValueError as exc:
            raise ValidationError("Invalid due_from date.", details={"due_from": ["Must be ISO-8601 date/datetime."]}) from exc

    due_to = args.get("due_to")
    if due_to:
        try:
            dt_to = datetime.fromisoformat(due_to.replace("Z", "+00:00"))
            query = query.filter(Task.due_date <= _normalize_due_date(dt_to))
        except ValueError as exc:
            raise ValidationError("Invalid due_to date.", details={"due_to": ["Must be ISO-8601 date/datetime."]}) from exc

    search = args.get("search")
    if search and search.strip():
        pat = f"%{search.strip()}%"
        query = query.filter(or_(Task.title.ilike(pat), Task.description.ilike(pat)))

    sort_by = args.get("sort_by", "position" if project_id else "updated_at")
    if sort_by not in SORT_ALLOWLIST:
        raise ValidationError(
            f"Unsupported sort_by '{sort_by}'.",
            details={"sort_by": [f"Allowed values: {', '.join(SORT_ALLOWLIST)}."]},
        )
    sort_order = args.get("sort_order", "asc" if sort_by == "position" else "desc").lower()
    sort_col = SORT_ALLOWLIST[sort_by]
    order_expr = sort_col.asc().nullslast() if sort_order == "asc" else sort_col.desc().nullslast()

    total = query.count()
    tasks = (
        query.order_by(order_expr, Task.created_at.asc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    if not tasks:
        return [], build_pagination_meta(page, per_page, total)

    task_ids = [t.id for t in tasks]
    comment_counts = dict(
        db.session.query(TaskComment.task_id, func.count(TaskComment.id))
        .filter(TaskComment.task_id.in_(task_ids))
        .group_by(TaskComment.task_id)
        .all()
    )

    data = [_serialize_task(t, comments_count=comment_counts.get(t.id, 0)) for t in tasks]
    return data, build_pagination_meta(page, per_page, total)


def create_task(user: User, payload: dict) -> dict:
    project = db.session.get(Project, payload["project_id"])
    project = require_project_access(user, project)
    assignee_id = payload.get("assignee_id")
    assert_can_create_task(user, project, assignee_id)
    _validate_assignee_for_project(project, assignee_id)
    valid_label_ids = _validate_labels_for_project(project.id, payload.get("label_ids", []))

    status = payload.get("status", "todo")
    max_pos = (
        db.session.query(func.max(Task.position))
        .filter(Task.project_id == project.id, Task.status == status)
        .scalar()
    )
    next_pos = 0 if max_pos is None else int(max_pos) + 1

    task = Task(
        project_id=project.id,
        title=payload["title"].strip(),
        description=(payload.get("description") or "").strip() or None,
        status=status,
        priority=payload.get("priority", "medium"),
        position=next_pos,
        assignee_id=assignee_id,
        created_by=user.id,
        due_date=_normalize_due_date(payload.get("due_date")),
        completed_at=utcnow() if status == "done" else None,
    )
    db.session.add(task)
    db.session.flush()

    for lid in valid_label_ids:
        db.session.add(TaskLabelAssignment(task_id=task.id, label_id=lid))

    notify_task_assigned(task, assignee_id, user)
    record_activity(
        action="task.created",
        entity_type="task",
        entity_id=task.id,
        project_id=project.id,
        task_id=task.id,
        user_id=user.id,
        metadata={"project_key": project.key, "task_title": task.title, "status": task.status, "priority": task.priority},
    )
    db.session.commit()

    loaded = _load_task_with_relations(task.id, include_comments=True)
    return _serialize_task(loaded, include_comments=True)


def get_task_detail(user: User, task_id: UUID) -> dict:
    task = _load_task_with_relations(task_id, include_comments=True)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)
    return _serialize_task(task, include_comments=True)


def claim_task(user: User, task_id: UUID) -> dict:
    """Atomically claim an unassigned task under SELECT ... FOR UPDATE (Members only)."""
    if user.role != "member":
        raise ForbiddenError(
            "Only Members can claim tasks. Admins and Project Managers assign tasks to Members.",
            code="MEMBER_ONLY_CLAIM",
        )
    task = db.session.query(Task).filter(Task.id == task_id).with_for_update().first()
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)

    if task.assignee_id is not None:
        raise ConflictError("This task is already assigned.", code="TASK_ALREADY_ASSIGNED")

    task.assignee_id = user.id
    record_activity(
        action="task.claimed",
        entity_type="task",
        entity_id=task.id,
        project_id=task.project_id,
        task_id=task.id,
        user_id=user.id,
        metadata={"task_title": task.title, "claimed_by": user.email},
    )
    db.session.commit()
    loaded = _load_task_with_relations(task.id, include_comments=True)
    return _serialize_task(loaded, include_comments=True)


def update_task(user: User, task_id: UUID, payload: dict) -> dict:
    task = db.session.query(Task).filter(Task.id == task_id).with_for_update().first()
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")

    assert_can_edit_task(user, task, payload)

    old_status = task.status
    old_assignee = task.assignee_id

    if "assignee_id" in payload:
        _validate_assignee_for_project(task.project, payload["assignee_id"])
        task.assignee_id = payload["assignee_id"]

    if "title" in payload:
        task.title = payload["title"].strip()
    if "description" in payload:
        val = payload["description"]
        task.description = val.strip() if isinstance(val, str) and val.strip() else None
    if "priority" in payload:
        task.priority = payload["priority"]
    if "due_date" in payload:
        task.due_date = _normalize_due_date(payload["due_date"])
    if "status" in payload and payload["status"] != old_status:
        new_status = payload["status"]
        task.status = new_status
        task.completed_at = utcnow() if new_status == "done" else None
        if "position" not in payload:
            max_pos = (
                db.session.query(func.max(Task.position))
                .filter(Task.project_id == task.project_id, Task.status == new_status, Task.id != task.id)
                .scalar()
            )
            task.position = 0 if max_pos is None else int(max_pos) + 1
    if "position" in payload:
        task.position = payload["position"]

    if "label_ids" in payload:
        valid_lids = _validate_labels_for_project(task.project_id, payload["label_ids"])
        db.session.query(TaskLabelAssignment).filter(TaskLabelAssignment.task_id == task.id).delete(
            synchronize_session=False
        )
        for lid in valid_lids:
            db.session.add(TaskLabelAssignment(task_id=task.id, label_id=lid))

    if task.assignee_id != old_assignee and task.assignee_id is not None:
        notify_task_assigned(task, task.assignee_id, user)
    if task.status != old_status:
        notify_task_status_changed(task, old_status, task.status, user)

    record_activity(
        action="task.updated",
        entity_type="task",
        entity_id=task.id,
        project_id=task.project_id,
        task_id=task.id,
        user_id=user.id,
        metadata={
            "task_title": task.title,
            "status_from": old_status,
            "status_to": task.status,
            "fields": sorted(payload.keys()),
        },
    )
    db.session.commit()
    loaded = _load_task_with_relations(task.id, include_comments=True)
    return _serialize_task(loaded, include_comments=True)


def move_task_status(user: User, task_id: UUID, new_status: str, target_position: int | None) -> dict:
    """Transactional Kanban drag-and-drop column move & position reindexing."""
    task = db.session.query(Task).filter(Task.id == task_id).with_for_update().first()
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    assert_can_move_task_status(user, task)

    old_status = task.status
    project_id = task.project_id

    # Lock all tasks in source & destination columns of this project deterministically
    locked_tasks = (
        db.session.query(Task)
        .filter(Task.project_id == project_id, Task.status.in_({old_status, new_status}))
        .order_by(Task.position.asc(), Task.created_at.asc())
        .with_for_update()
        .all()
    )

    dest_list = [t for t in locked_tasks if t.status == new_status and t.id != task.id]
    if target_position is None or target_position > len(dest_list):
        insert_idx = len(dest_list)
    else:
        insert_idx = max(0, target_position)

    task.status = new_status
    if new_status == "done" and old_status != "done":
        task.completed_at = utcnow()
    elif new_status != "done" and old_status == "done":
        task.completed_at = None

    dest_list.insert(insert_idx, task)
    for idx, t in enumerate(dest_list):
        t.position = idx

    if old_status != new_status:
        src_list = [t for t in locked_tasks if t.status == old_status and t.id != task.id]
        for idx, t in enumerate(src_list):
            t.position = idx
        notify_task_status_changed(task, old_status, new_status, user)

    record_activity(
        action="task.status_changed" if old_status != new_status else "task.reordered",
        entity_type="task",
        entity_id=task.id,
        project_id=project_id,
        task_id=task.id,
        user_id=user.id,
        metadata={
            "task_title": task.title,
            "from": old_status,
            "to": new_status,
            "position": task.position,
        },
    )
    db.session.commit()
    loaded = _load_task_with_relations(task.id, include_comments=False)
    comment_count = db.session.query(TaskComment.id).filter_by(task_id=task.id).count()
    return _serialize_task(loaded, comments_count=comment_count)


def delete_task(user: User, task_id: UUID) -> dict:
    task = db.session.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    assert_can_delete_task(user, task)

    project_id = task.project_id
    col_status = task.status
    record_activity(
        action="task.deleted",
        entity_type="task",
        entity_id=task.id,
        project_id=project_id,
        task_id=task.id,
        user_id=user.id,
        metadata={
            "task_title": task.title,
            "project_key": task.project.key if task.project else None,
            "deleted_by_email": user.email,
        },
    )
    db.session.flush()
    db.session.delete(task)
    db.session.flush()
    _reindex_column(project_id, col_status)
    db.session.commit()
    return {"message": "Task deleted successfully."}


def list_task_comments(user: User, task_id: UUID) -> list[dict]:
    task = db.session.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)
    comments = (
        db.session.query(TaskComment)
        .options(joinedload(TaskComment.author))
        .filter(TaskComment.task_id == task.id)
        .order_by(TaskComment.created_at.asc())
        .all()
    )
    return [_serialize_comment(c) for c in comments]


def add_task_comment(user: User, task_id: UUID, content: str) -> dict:
    task = db.session.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)

    comment = TaskComment(task_id=task.id, user_id=user.id, content=content.strip())
    db.session.add(comment)
    db.session.flush()

    notify_comment_added(task, comment, user)
    record_activity(
        action="comment.created",
        entity_type="comment",
        entity_id=comment.id,
        project_id=task.project_id,
        task_id=task.id,
        user_id=user.id,
        metadata={"task_title": task.title},
    )
    db.session.commit()

    loaded = (
        db.session.query(TaskComment)
        .options(joinedload(TaskComment.author))
        .filter(TaskComment.id == comment.id)
        .one()
    )
    return _serialize_comment(loaded)


def update_task_comment(user: User, task_id: UUID, comment_id: UUID, content: str) -> dict:
    task = db.session.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)

    comment = (
        db.session.query(TaskComment)
        .options(joinedload(TaskComment.author))
        .filter_by(id=comment_id, task_id=task.id)
        .first()
    )
    if not comment:
        raise NotFoundError("Comment not found.", code="COMMENT_NOT_FOUND")
    if comment.user_id != user.id:
        raise ForbiddenError("Only the comment author can edit this comment.", code="COMMENT_EDIT_DENIED")

    comment.content = content.strip()
    db.session.commit()
    return _serialize_comment(comment)


def delete_task_comment(user: User, task_id: UUID, comment_id: UUID) -> dict:
    task = db.session.get(Task, task_id)
    if not task:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    require_project_access(user, task.project)

    comment = db.session.query(TaskComment).filter_by(id=comment_id, task_id=task.id).first()
    if not comment:
        raise NotFoundError("Comment not found.", code="COMMENT_NOT_FOUND")

    if comment.user_id != user.id and not is_project_manager(user, task.project):
        raise ForbiddenError(
            "Only the comment author, Project Manager, or Admin can delete this comment.",
            code="COMMENT_DELETE_DENIED",
        )

    db.session.delete(comment)
    db.session.commit()
    return {"message": "Comment deleted successfully."}
