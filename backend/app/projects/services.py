from uuid import UUID

from sqlalchemy import case, func, or_
from sqlalchemy.orm import joinedload

from app.activity.services import get_authorized_project_ids_subquery, record_activity
from app.common.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.common.pagination import build_pagination_meta
from app.common.permissions import (
    is_explicit_project_manager,
    is_project_manager,
    is_team_member,
    require_project_access,
    require_project_manager,
)
from app.extensions import db
from app.notifications.services import notify_project_invitation
from app.projects.models import Project, ProjectMember
from app.tasks.models import Task, TaskLabel
from app.teams.models import Team, TeamMember
from app.users.models import User

DEFAULT_PROJECT_LABELS = [
    ("Bug", "#EF4444"),
    ("Feature", "#4F46E5"),
    ("Design", "#8B5CF6"),
    ("Urgent", "#F59E0B"),
]


def _compute_progress(total_tasks: int, completed_tasks: int) -> float:
    if total_tasks <= 0:
        return 0.0
    return round((completed_tasks / total_tasks) * 100.0, 1)


def _serialize_project_summary(
    proj: Project,
    *,
    task_count: int,
    completed_task_count: int,
    member_count: int,
    can_manage: bool,
    project_managers: list[dict] | None = None,
) -> dict:
    return {
        "id": str(proj.id),
        "name": proj.name,
        "key": proj.key,
        "description": proj.description,
        "team_id": str(proj.team_id) if proj.team_id else None,
        "team_name": proj.team.name if proj.team else None,
        "visibility": proj.visibility,
        "status": proj.status,
        "start_date": proj.start_date.isoformat() if proj.start_date else None,
        "due_date": proj.due_date.isoformat() if proj.due_date else None,
        "created_by": str(proj.created_by) if proj.created_by else None,
        "task_count": task_count,
        "completed_task_count": completed_task_count,
        "progress_percent": _compute_progress(task_count, completed_task_count),
        "member_count": member_count,
        "project_managers": project_managers or [],
        "can_manage": can_manage,
        "created_at": proj.created_at.isoformat(),
        "updated_at": proj.updated_at.isoformat(),
    }


def _serialize_project_member(pm: ProjectMember) -> dict:
    return {
        "id": str(pm.id),
        "project_id": str(pm.project_id),
        "user_id": str(pm.user_id),
        "role": pm.role,
        "joined_at": pm.joined_at.isoformat(),
        "user": {
            "id": str(pm.user.id),
            "email": pm.user.email,
            "full_name": pm.user.full_name,
            "avatar_url": pm.user.avatar_url,
            "job_title": pm.user.job_title,
            "role": pm.user.role,
        },
    }


def _serialize_label(label: TaskLabel) -> dict:
    return {
        "id": str(label.id),
        "project_id": str(label.project_id),
        "name": label.name,
        "color": label.color,
        "created_at": label.created_at.isoformat(),
    }


def list_projects(
    user: User,
    *,
    status: str | None = None,
    team_id: str | None = None,
    visibility: str | None = None,
    search: str | None = None,
    page: int = 1,
    per_page: int = 20,
) -> tuple[list[dict], dict]:
    auth_ids = get_authorized_project_ids_subquery(user)
    query = (
        db.session.query(Project)
        .options(joinedload(Project.team))
        .filter(Project.id.in_(auth_ids))
    )

    if status:
        query = query.filter(Project.status == status)
    if visibility:
        query = query.filter(Project.visibility == visibility)
    if team_id:
        try:
            query = query.filter(Project.team_id == UUID(team_id))
        except ValueError as exc:
            raise ValidationError("Invalid team_id filter.", details={"team_id": ["Must be a valid UUID."]}) from exc
    if search and search.strip():
        pat = f"%{search.strip()}%"
        query = query.filter(or_(Project.name.ilike(pat), Project.key.ilike(pat)))

    total = query.count()
    projects = (
        query.order_by(Project.updated_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    if not projects:
        return [], build_pagination_meta(page, per_page, total)

    project_ids = [p.id for p in projects]

    task_stats_rows = (
        db.session.query(
            Task.project_id,
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
        )
        .filter(Task.project_id.in_(project_ids))
        .group_by(Task.project_id)
        .all()
    )
    task_stats = {pid: (int(t), int(c)) for pid, t, c in task_stats_rows}

    member_counts = dict(
        db.session.query(ProjectMember.project_id, func.count(ProjectMember.id))
        .filter(ProjectMember.project_id.in_(project_ids))
        .group_by(ProjectMember.project_id)
        .all()
    )
    pm_rows = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(
            ProjectMember.project_id.in_(project_ids),
            ProjectMember.role == "project_manager",
        )
        .all()
    )
    pm_project_ids = set()
    pms_by_project: dict = {}
    for pm_row in pm_rows:
        if pm_row.user_id == user.id:
            pm_project_ids.add(pm_row.project_id)
        if pm_row.user:
            pms_by_project.setdefault(pm_row.project_id, []).append(
                {
                    "id": str(pm_row.user.id),
                    "full_name": pm_row.user.full_name,
                    "email": pm_row.user.email,
                }
            )

    data = [
        _serialize_project_summary(
            p,
            task_count=task_stats.get(p.id, (0, 0))[0],
            completed_task_count=task_stats.get(p.id, (0, 0))[1],
            member_count=member_counts.get(p.id, 0),
            can_manage=(user.role == "admin" or p.id in pm_project_ids),
            project_managers=pms_by_project.get(p.id, []),
        )
        for p in projects
    ]
    return data, build_pagination_meta(page, per_page, total)


def create_project(user: User, payload: dict) -> dict:
    normalized_key = payload["key"].strip().upper()
    if db.session.query(Project.id).filter_by(key=normalized_key).first():
        raise ConflictError(f"Project key '{normalized_key}' is already in use.", code="PROJECT_KEY_EXISTS")

    team_id = payload.get("team_id")
    if team_id is not None:
        team = db.session.get(Team, team_id)
        if not team:
            raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
        if user.role != "admin" and not is_team_member(user, team.id):
            raise ForbiddenError("You must belong to the team to link a project to it.", code="TEAM_ACCESS_DENIED")

    proj = Project(
        name=payload["name"].strip(),
        key=normalized_key,
        description=(payload.get("description") or "").strip() or None,
        team_id=team_id,
        visibility=payload.get("visibility", "private"),
        status=payload.get("status", "active"),
        start_date=payload.get("start_date"),
        due_date=payload.get("due_date"),
        created_by=user.id,
    )
    db.session.add(proj)
    db.session.flush()

    # Creator becomes explicit project_manager when PM; Admin assigns a chosen PM (if provided)
    pm_user_id = payload.get("project_manager_id")
    if user.role == "admin":
        if pm_user_id is not None:
            pm_user = db.session.get(User, pm_user_id)
            if not pm_user or not pm_user.is_active or pm_user.role != "project_manager":
                raise ValidationError(
                    "Selected user must be an active Project Manager.",
                    details={"project_manager_id": ["Must be an active user with the Project Manager role."]},
                )
            db.session.add(ProjectMember(project_id=proj.id, user_id=pm_user.id, role="project_manager"))
            notify_project_invitation(proj, pm_user.id, "project_manager", user)
    else:
        db.session.add(ProjectMember(project_id=proj.id, user_id=user.id, role="project_manager"))
        if pm_user_id is not None and pm_user_id != user.id:
            pm_user = db.session.get(User, pm_user_id)
            if not pm_user or not pm_user.is_active or pm_user.role != "project_manager":
                raise ValidationError(
                    "Selected user must be an active Project Manager.",
                    details={"project_manager_id": ["Must be an active user with the Project Manager role."]},
                )
            db.session.add(ProjectMember(project_id=proj.id, user_id=pm_user.id, role="project_manager"))
            notify_project_invitation(proj, pm_user.id, "project_manager", user)

    # Seed starter labels per project
    for label_name, hex_color in DEFAULT_PROJECT_LABELS:
        db.session.add(TaskLabel(project_id=proj.id, name=label_name, color=hex_color))

    record_activity(
        action="project.created",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={"project_key": proj.key, "project_name": proj.name, "visibility": proj.visibility},
    )
    db.session.commit()
    return get_project_detail(user, proj.id)


def get_project_detail(user: User, project_id: UUID) -> dict:
    proj = (
        db.session.query(Project)
        .options(joinedload(Project.team))
        .filter(Project.id == project_id)
        .first()
    )
    proj = require_project_access(user, proj)

    members = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.project_id == proj.id)
        .order_by(ProjectMember.role.desc(), ProjectMember.joined_at.asc())
        .all()
    )
    labels = (
        db.session.query(TaskLabel)
        .filter(TaskLabel.project_id == proj.id)
        .order_by(TaskLabel.name.asc())
        .all()
    )
    total_tasks, completed_tasks = (
        db.session.query(
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
        )
        .filter(Task.project_id == proj.id)
        .one()
    )

    detail = _serialize_project_summary(
        proj,
        task_count=int(total_tasks or 0),
        completed_task_count=int(completed_tasks or 0),
        member_count=len(members),
        can_manage=is_project_manager(user, proj),
    )
    detail["can_manage_tasks"] = is_explicit_project_manager(user, proj)
    serialized_members = [_serialize_project_member(m) for m in members]
    detail["members"] = serialized_members
    detail["project_managers"] = [m for m in serialized_members if m["role"] == "project_manager"]
    detail["labels"] = [_serialize_label(lbl) for lbl in labels]

    # All active users with workspace role='member' who hold access to this project
    # (explicit project_members + owning team_members on 'team'-visible projects)
    assignable_by_id: dict[UUID, dict] = {}
    for m in members:
        if m.user and m.user.is_active and m.user.role == "member":
            assignable_by_id[m.user.id] = {
                "id": str(m.user.id),
                "full_name": m.user.full_name,
                "email": m.user.email,
                "avatar_url": m.user.avatar_url,
                "job_title": m.user.job_title,
            }
    if proj.visibility == "team" and proj.team_id is not None:
        team_members = (
            db.session.query(TeamMember)
            .options(joinedload(TeamMember.user))
            .filter(TeamMember.team_id == proj.team_id)
            .all()
        )
        for tm in team_members:
            if tm.user and tm.user.is_active and tm.user.role == "member":
                assignable_by_id[tm.user.id] = {
                    "id": str(tm.user.id),
                    "full_name": tm.user.full_name,
                    "email": tm.user.email,
                    "avatar_url": tm.user.avatar_url,
                    "job_title": tm.user.job_title,
                }
    detail["assignable_members"] = sorted(assignable_by_id.values(), key=lambda x: x["full_name"].lower())
    return detail


def update_project(user: User, project_id: UUID, payload: dict) -> dict:
    proj = db.session.get(Project, project_id)
    proj = require_project_manager(user, proj)

    new_team_id = payload.get("team_id", proj.team_id)
    new_visibility = payload.get("visibility", proj.visibility)
    new_start = payload.get("start_date", proj.start_date)
    new_due = payload.get("due_date", proj.due_date)

    if new_visibility == "team" and new_team_id is None:
        raise ValidationError(
            "A team is required when project visibility is 'team'.",
            details={"team_id": ["A team is required when project visibility is 'team'."]},
        )
    if new_start and new_due and new_due < new_start:
        raise ValidationError(
            "Due date must be on or after start date.",
            details={"due_date": ["Due date must be on or after start date."]},
        )
    if new_team_id is not None and new_team_id != proj.team_id:
        team = db.session.get(Team, new_team_id)
        if not team:
            raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
        if user.role != "admin" and not is_team_member(user, team.id):
            raise ForbiddenError("You must belong to the target team.", code="TEAM_ACCESS_DENIED")

    if "name" in payload:
        proj.name = payload["name"].strip()
    if "description" in payload:
        val = payload["description"]
        proj.description = val.strip() if isinstance(val, str) and val.strip() else None
    proj.team_id = new_team_id
    proj.visibility = new_visibility
    if "status" in payload:
        proj.status = payload["status"]
    proj.start_date = new_start
    proj.due_date = new_due

    record_activity(
        action="project.updated",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={"project_key": proj.key, "project_name": proj.name, "status": proj.status, "visibility": proj.visibility},
    )
    db.session.commit()
    return get_project_detail(user, proj.id)


def delete_project(user: User, project_id: UUID) -> dict:
    """
    Record immutable `project.deleted` snapshot BEFORE hard-deleting project.
    Operational child rows cascade; `activity_logs.project_id` transitions to NULL
    via ON DELETE SET NULL so full audit history is preserved permanently.
    """
    proj = db.session.get(Project, project_id)
    proj = require_project_manager(user, proj)

    record_activity(
        action="project.deleted",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={
            "project_key": proj.key,
            "project_name": proj.name,
            "deleted_by_email": user.email,
        },
    )
    db.session.flush()
    db.session.delete(proj)
    db.session.commit()
    return {"message": "Project deleted successfully."}


def list_project_members(user: User, project_id: UUID) -> list[dict]:
    proj = require_project_access(user, db.session.get(Project, project_id))
    members = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.project_id == proj.id)
        .order_by(ProjectMember.role.desc(), ProjectMember.joined_at.asc())
        .all()
    )
    return [_serialize_project_member(m) for m in members]


def add_project_member(user: User, project_id: UUID, target_user_id: UUID, role: str) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    target = db.session.get(User, target_user_id)
    if not target or not target.is_active:
        raise NotFoundError("User not found or inactive.", code="USER_NOT_FOUND")

    # Clean governance: Admin assigns Project Managers only; PMs add regular Members (or co-PMs)
    if user.role == "admin":
        if role != "project_manager" or target.role != "project_manager":
            raise ForbiddenError(
                "Admins only assign Project Managers to projects; the Project Manager adds regular project members.",
                code="ADMIN_ASSIGNS_PM_ONLY",
            )
    else:
        if role == "project_manager" and target.role != "project_manager":
            raise ValidationError(
                "Only users with the Project Manager workspace role can be assigned as Project Manager.",
                details={"user_id": ["Target user must have the Project Manager workspace role."]},
            )
        if role == "member" and target.role != "member":
            raise ValidationError(
                "Only users with the Member workspace role can be added as project members.",
                details={"user_id": ["Target user must have the Member workspace role."]},
            )

    existing = (
        db.session.query(ProjectMember)
        .filter_by(project_id=proj.id, user_id=target.id)
        .first()
    )
    if existing:
        raise ConflictError("User is already a member of this project.", code="PROJECT_MEMBER_EXISTS")

    pm = ProjectMember(project_id=proj.id, user_id=target.id, role=role)
    db.session.add(pm)

    notify_project_invitation(proj, target.id, role, user)
    record_activity(
        action="project.member_added",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={"project_key": proj.key, "member_email": target.email, "role": role},
    )
    db.session.commit()

    pm = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter(ProjectMember.id == pm.id)
        .one()
    )
    return _serialize_project_member(pm)


def update_project_member_role(user: User, project_id: UUID, target_user_id: UUID, role: str) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    pm = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter_by(project_id=proj.id, user_id=target_user_id)
        .first()
    )
    if not pm:
        raise NotFoundError("Project member not found.", code="PROJECT_MEMBER_NOT_FOUND")

    if pm.role == "project_manager" and role != "project_manager" and user.role != "admin":
        other_pms = (
            db.session.query(ProjectMember.id)
            .filter(
                ProjectMember.project_id == proj.id,
                ProjectMember.role == "project_manager",
                ProjectMember.user_id != target_user_id,
            )
            .count()
        )
        if other_pms == 0:
            raise ForbiddenError("A project must have at least one Project Manager.", code="LAST_PROJECT_MANAGER")

    pm.role = role
    record_activity(
        action="project.member_role_updated",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={"project_key": proj.key, "member_email": pm.user.email, "role": role},
    )
    db.session.commit()
    return _serialize_project_member(pm)


def remove_project_member(user: User, project_id: UUID, target_user_id: UUID) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    pm = (
        db.session.query(ProjectMember)
        .options(joinedload(ProjectMember.user))
        .filter_by(project_id=proj.id, user_id=target_user_id)
        .first()
    )
    if not pm:
        raise NotFoundError("Project member not found.", code="PROJECT_MEMBER_NOT_FOUND")

    if pm.role == "project_manager" and user.role != "admin":
        other_pms = (
            db.session.query(ProjectMember.id)
            .filter(
                ProjectMember.project_id == proj.id,
                ProjectMember.role == "project_manager",
                ProjectMember.user_id != target_user_id,
            )
            .count()
        )
        if other_pms == 0:
            raise ForbiddenError("Cannot remove the last Project Manager.", code="LAST_PROJECT_MANAGER")

    member_email = pm.user.email
    db.session.delete(pm)
    record_activity(
        action="project.member_removed",
        entity_type="project",
        entity_id=proj.id,
        project_id=proj.id,
        user_id=user.id,
        metadata={"project_key": proj.key, "member_email": member_email},
    )
    db.session.commit()
    return {"message": "Member removed from project."}


def list_project_labels(user: User, project_id: UUID) -> list[dict]:
    proj = require_project_access(user, db.session.get(Project, project_id))
    labels = (
        db.session.query(TaskLabel)
        .filter(TaskLabel.project_id == proj.id)
        .order_by(TaskLabel.name.asc())
        .all()
    )
    return [_serialize_label(lbl) for lbl in labels]


def create_project_label(user: User, project_id: UUID, payload: dict) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    clean_name = payload["name"].strip()
    dup = (
        db.session.query(TaskLabel.id)
        .filter(TaskLabel.project_id == proj.id, func.lower(func.btrim(TaskLabel.name)) == clean_name.lower())
        .first()
    )
    if dup:
        raise ConflictError("A label with this name already exists in this project.", code="LABEL_EXISTS")

    label = TaskLabel(project_id=proj.id, name=clean_name, color=payload["color"])
    db.session.add(label)
    db.session.commit()
    return _serialize_label(label)


def update_project_label(user: User, project_id: UUID, label_id: UUID, payload: dict) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    label = db.session.query(TaskLabel).filter_by(id=label_id, project_id=proj.id).first()
    if not label:
        raise NotFoundError("Label not found.", code="LABEL_NOT_FOUND")

    if "name" in payload:
        clean_name = payload["name"].strip()
        dup = (
            db.session.query(TaskLabel.id)
            .filter(
                TaskLabel.project_id == proj.id,
                func.lower(func.btrim(TaskLabel.name)) == clean_name.lower(),
                TaskLabel.id != label.id,
            )
            .first()
        )
        if dup:
            raise ConflictError("A label with this name already exists in this project.", code="LABEL_EXISTS")
        label.name = clean_name
    if "color" in payload:
        label.color = payload["color"]

    db.session.commit()
    return _serialize_label(label)


def delete_project_label(user: User, project_id: UUID, label_id: UUID) -> dict:
    proj = require_project_manager(user, db.session.get(Project, project_id))
    label = db.session.query(TaskLabel).filter_by(id=label_id, project_id=proj.id).first()
    if not label:
        raise NotFoundError("Label not found.", code="LABEL_NOT_FOUND")
    db.session.delete(label)
    db.session.commit()
    return {"message": "Label deleted successfully."}
