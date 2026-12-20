from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import case, cast, Date, func
from sqlalchemy.orm import joinedload

from app.activity.services import get_authorized_project_ids_subquery
from app.common.errors import ValidationError
from app.common.permissions import require_project_access, require_team_access
from app.extensions import db
from app.projects.models import Project
from app.tasks.models import Task
from app.teams.models import Team
from app.users.models import User, utcnow

STATUSES = ("todo", "in_progress", "in_review", "done")
PRIORITIES = ("low", "medium", "high", "urgent")


def _pct(part: int, total: int) -> float:
    return round((part / total) * 100.0, 1) if total > 0 else 0.0


def _scoped_project_ids(user: User, *, team_id: str | None = None, project_id: str | None = None):
    auth_ids = get_authorized_project_ids_subquery(user)
    query = db.session.query(Project.id).filter(Project.id.in_(auth_ids))

    if team_id:
        try:
            tid = UUID(team_id)
        except ValueError as exc:
            raise ValidationError("Invalid team_id.", details={"team_id": ["Must be a valid UUID."]}) from exc
        require_team_access(user, tid)
        query = query.filter(Project.team_id == tid)

    if project_id:
        try:
            pid = UUID(project_id)
        except ValueError as exc:
            raise ValidationError("Invalid project_id.", details={"project_id": ["Must be a valid UUID."]}) from exc
        require_project_access(user, db.session.get(Project, pid))
        query = query.filter(Project.id == pid)

    return query


def get_dashboard_analytics(user: User) -> dict:
    now = utcnow()
    next_week = now + timedelta(days=7)
    auth_proj_ids = get_authorized_project_ids_subquery(user)

    total_projects = db.session.query(func.count(Project.id)).filter(Project.id.in_(auth_proj_ids)).scalar() or 0

    total_tasks, completed_tasks, overdue_tasks, unassigned_tasks = (
        db.session.query(
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        ((Task.status != "done") & (Task.due_date.isnot(None)) & (Task.due_date < now), 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(case(((Task.status != "done") & (Task.assignee_id.is_(None)), 1), else_=0)),
                0,
            ),
        )
        .filter(Task.project_id.in_(auth_proj_ids))
        .one()
    )
    total_tasks = int(total_tasks or 0)
    completed_tasks = int(completed_tasks or 0)
    pending_tasks = total_tasks - completed_tasks
    overdue_tasks = int(overdue_tasks or 0)
    unassigned_tasks = int(unassigned_tasks or 0)

    admin_overview = None
    if user.role == "admin":
        role_rows = db.session.query(User.role, func.count(User.id)).group_by(User.role).all()
        role_counts = {r: int(c) for r, c in role_rows}
        active_users = db.session.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0
        total_teams = db.session.query(func.count(Team.id)).scalar() or 0
        private_projects = (
            db.session.query(func.count(Project.id)).filter(Project.visibility == "private").scalar() or 0
        )
        admin_overview = {
            "total_users": sum(role_counts.values()),
            "active_users": int(active_users),
            "admins_count": role_counts.get("admin", 0),
            "pms_count": role_counts.get("project_manager", 0),
            "members_count": role_counts.get("member", 0),
            "total_teams": int(total_teams),
            "private_projects": int(private_projects),
        }

    # Portfolio tasks by status across authorized projects (used by Admin & PM dashboard)
    portfolio_status_rows = (
        db.session.query(Task.status, func.count(Task.id))
        .filter(Task.project_id.in_(auth_proj_ids))
        .group_by(Task.status)
        .all()
    )
    tasks_by_status = {s: 0 for s in STATUSES}
    for st, cnt in portfolio_status_rows:
        if st in tasks_by_status:
            tasks_by_status[st] = int(cnt)

    # Personal task overview
    personal_rows = (
        db.session.query(Task.status, func.count(Task.id))
        .filter(Task.project_id.in_(auth_proj_ids), Task.assignee_id == user.id)
        .group_by(Task.status)
        .all()
    )
    personal_by_status = {s: 0 for s in STATUSES}
    for st, cnt in personal_rows:
        if st in personal_by_status:
            personal_by_status[st] = int(cnt)

    personal_overdue = (
        db.session.query(func.count(Task.id))
        .filter(
            Task.project_id.in_(auth_proj_ids),
            Task.assignee_id == user.id,
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date < now,
        )
        .scalar()
        or 0
    )

    # Upcoming deadlines (next 7 days, plus recently overdue if helpful? Keep strictly upcoming 7 days here)
    upcoming_tasks = (
        db.session.query(Task)
        .options(joinedload(Task.project), joinedload(Task.assignee))
        .filter(
            Task.project_id.in_(auth_proj_ids),
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date >= now,
            Task.due_date <= next_week,
        )
        .order_by(Task.due_date.asc())
        .limit(10)
        .all()
    )

    # Project progress list
    progress_rows = (
        db.session.query(
            Project.id,
            Project.name,
            Project.key,
            Project.status,
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
        )
        .outerjoin(Task, Task.project_id == Project.id)
        .filter(Project.id.in_(auth_proj_ids))
        .group_by(Project.id, Project.name, Project.key, Project.status)
        .order_by(Project.updated_at.desc())
        .limit(8)
        .all()
    )

    return {
        "summary": {
            "total_projects": int(total_projects),
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": pending_tasks,
            "overdue_tasks": overdue_tasks,
            "unassigned_tasks": unassigned_tasks,
            "completion_percentage": _pct(completed_tasks, total_tasks),
        },
        "admin_overview": admin_overview,
        "tasks_by_status": tasks_by_status,
        "personal_tasks": {
            "total": sum(personal_by_status.values()),
            **personal_by_status,
            "overdue": int(personal_overdue),
        },
        "upcoming_deadlines": [
            {
                "id": str(t.id),
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat(),
                "project_id": str(t.project_id),
                "project_key": t.project.key if t.project else None,
                "project_name": t.project.name if t.project else None,
                "assignee_name": t.assignee.full_name if t.assignee else None,
            }
            for t in upcoming_tasks
        ],
        "project_progress": [
            {
                "project_id": str(pid),
                "name": name,
                "key": key,
                "status": pstatus,
                "total_tasks": int(t_cnt or 0),
                "completed_tasks": int(c_cnt or 0),
                "progress_percent": _pct(int(c_cnt or 0), int(t_cnt or 0)),
            }
            for pid, name, key, pstatus, t_cnt, c_cnt in progress_rows
        ],
    }


def get_project_analytics(user: User, project_id: UUID) -> dict:
    proj = require_project_access(user, db.session.get(Project, project_id))
    now = utcnow()

    status_rows = (
        db.session.query(Task.status, func.count(Task.id))
        .filter(Task.project_id == proj.id)
        .group_by(Task.status)
        .all()
    )
    by_status = {s: 0 for s in STATUSES}
    for st, cnt in status_rows:
        by_status[st] = int(cnt)

    priority_rows = (
        db.session.query(Task.priority, func.count(Task.id))
        .filter(Task.project_id == proj.id)
        .group_by(Task.priority)
        .all()
    )
    by_priority = {p: 0 for p in PRIORITIES}
    for pr, cnt in priority_rows:
        by_priority[pr] = int(cnt)

    total_tasks = sum(by_status.values())
    completed_tasks = by_status["done"]
    overdue_tasks = (
        db.session.query(func.count(Task.id))
        .filter(
            Task.project_id == proj.id,
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date < now,
        )
        .scalar()
        or 0
    )

    workload_rows = (
        db.session.query(
            User.id,
            User.full_name,
            User.email,
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        ((Task.status != "done") & (Task.due_date.isnot(None)) & (Task.due_date < now), 1),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .join(Task, Task.assignee_id == User.id)
        .filter(Task.project_id == proj.id)
        .group_by(User.id, User.full_name, User.email)
        .order_by(func.count(Task.id).desc())
        .all()
    )

    return {
        "project": {
            "id": str(proj.id),
            "name": proj.name,
            "key": proj.key,
            "status": proj.status,
        },
        "summary": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": total_tasks - completed_tasks,
            "overdue_tasks": int(overdue_tasks),
            "completion_percentage": _pct(completed_tasks, total_tasks),
        },
        "tasks_by_status": by_status,
        "tasks_by_priority": by_priority,
        "member_workload": [
            {
                "user_id": str(uid),
                "full_name": fname,
                "email": email,
                "assigned_tasks": int(a_cnt or 0),
                "completed_tasks": int(c_cnt or 0),
                "overdue_tasks": int(o_cnt or 0),
                "completion_rate": _pct(int(c_cnt or 0), int(a_cnt or 0)),
            }
            for uid, fname, email, a_cnt, c_cnt, o_cnt in workload_rows
        ],
    }


def get_analytics_overview(
    user: User,
    *,
    team_id: str | None = None,
    project_id: str | None = None,
    days: int = 30,
) -> dict:
    days = max(7, min(days, 90))
    now = utcnow()
    since_dt = now - timedelta(days=days - 1)
    scoped_pids = _scoped_project_ids(user, team_id=team_id, project_id=project_id)

    total_projects = db.session.query(func.count(Project.id)).filter(Project.id.in_(scoped_pids)).scalar() or 0

    status_rows = (
        db.session.query(Task.status, func.count(Task.id))
        .filter(Task.project_id.in_(scoped_pids))
        .group_by(Task.status)
        .all()
    )
    by_status = {s: 0 for s in STATUSES}
    for st, cnt in status_rows:
        by_status[st] = int(cnt)

    priority_rows = (
        db.session.query(Task.priority, func.count(Task.id))
        .filter(Task.project_id.in_(scoped_pids))
        .group_by(Task.priority)
        .all()
    )
    by_priority = {p: 0 for p in PRIORITIES}
    for pr, cnt in priority_rows:
        by_priority[pr] = int(cnt)

    total_tasks = sum(by_status.values())
    completed_tasks = by_status["done"]
    overdue_tasks = (
        db.session.query(func.count(Task.id))
        .filter(
            Task.project_id.in_(scoped_pids),
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date < now,
        )
        .scalar()
        or 0
    )

    # Project completion breakdown
    progress_rows = (
        db.session.query(
            Project.id,
            Project.name,
            Project.key,
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
        )
        .outerjoin(Task, Task.project_id == Project.id)
        .filter(Project.id.in_(scoped_pids))
        .group_by(Project.id, Project.name, Project.key)
        .order_by(Project.name.asc())
        .all()
    )

    # Daily created vs completed trend over window
    created_by_day = dict(
        db.session.query(cast(Task.created_at, Date), func.count(Task.id))
        .filter(Task.project_id.in_(scoped_pids), Task.created_at >= since_dt)
        .group_by(cast(Task.created_at, Date))
        .all()
    )
    completed_by_day = dict(
        db.session.query(cast(Task.completed_at, Date), func.count(Task.id))
        .filter(
            Task.project_id.in_(scoped_pids),
            Task.completed_at.isnot(None),
            Task.completed_at >= since_dt,
        )
        .group_by(cast(Task.completed_at, Date))
        .all()
    )
    start_day = since_dt.date()
    trend = []
    for offset in range(days):
        d = start_day + timedelta(days=offset)
        trend.append(
            {
                "date": d.isoformat(),
                "created": int(created_by_day.get(d, 0)),
                "completed": int(completed_by_day.get(d, 0)),
            }
        )

    # Team productivity overview
    productivity_rows = (
        db.session.query(
            User.id,
            User.full_name,
            User.email,
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        ((Task.status != "done") & (Task.due_date.isnot(None)) & (Task.due_date < now), 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Task.status == "done")
                            & (
                                (Task.due_date.is_(None))
                                | (Task.completed_at.is_(None))
                                | (Task.completed_at <= Task.due_date)
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .join(Task, Task.assignee_id == User.id)
        .filter(Task.project_id.in_(scoped_pids))
        .group_by(User.id, User.full_name, User.email)
        .order_by(func.coalesce(func.sum(case((Task.status == "done", 1), else_=0)), 0).desc())
        .all()
    )

    overdue_items = (
        db.session.query(Task)
        .options(joinedload(Task.project), joinedload(Task.assignee))
        .filter(
            Task.project_id.in_(scoped_pids),
            Task.status != "done",
            Task.due_date.isnot(None),
            Task.due_date < now,
        )
        .order_by(Task.due_date.asc())
        .limit(20)
        .all()
    )

    return {
        "summary": {
            "total_projects": int(total_projects),
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": total_tasks - completed_tasks,
            "overdue_tasks": int(overdue_tasks),
            "completion_percentage": _pct(completed_tasks, total_tasks),
        },
        "tasks_by_status": by_status,
        "tasks_by_priority": by_priority,
        "project_progress": [
            {
                "project_id": str(pid),
                "name": name,
                "key": key,
                "total_tasks": int(t_cnt or 0),
                "completed_tasks": int(c_cnt or 0),
                "progress_percent": _pct(int(c_cnt or 0), int(t_cnt or 0)),
            }
            for pid, name, key, t_cnt, c_cnt in progress_rows
        ],
        "completion_trend": trend,
        "team_productivity": [
            {
                "user_id": str(uid),
                "full_name": fname,
                "email": email,
                "total_assigned": int(t_cnt or 0),
                "completed": int(c_cnt or 0),
                "pending": int(t_cnt or 0) - int(c_cnt or 0),
                "overdue": int(o_cnt or 0),
                "completion_rate": _pct(int(c_cnt or 0), int(t_cnt or 0)),
                "on_time_rate": _pct(int(ontime_cnt or 0), int(c_cnt or 0)),
            }
            for uid, fname, email, t_cnt, c_cnt, o_cnt, ontime_cnt in productivity_rows
        ],
        "overdue_list": [
            {
                "id": str(t.id),
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "due_date": t.due_date.isoformat(),
                "project_id": str(t.project_id),
                "project_key": t.project.key if t.project else None,
                "project_name": t.project.name if t.project else None,
                "assignee_name": t.assignee.full_name if t.assignee else "Unassigned",
            }
            for t in overdue_items
        ],
    }


def get_calendar_events(user: User, start_str: str | None, end_str: str | None) -> dict:
    today = utcnow().date()
    try:
        start_d = date.fromisoformat(start_str) if start_str else today.replace(day=1)
        end_d = date.fromisoformat(end_str) if end_str else (start_d + timedelta(days=42))
    except ValueError as exc:
        raise ValidationError("Invalid calendar date range.", details={"range": ["Use YYYY-MM-DD format."]}) from exc

    if end_d < start_d:
        raise ValidationError("End date must be on or after start date.", details={"end": ["Must be >= start."]})

    start_dt = datetime.combine(start_d, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, datetime.max.time(), tzinfo=timezone.utc)
    auth_pids = get_authorized_project_ids_subquery(user)

    tasks = (
        db.session.query(Task)
        .options(joinedload(Task.project), joinedload(Task.assignee))
        .filter(
            Task.project_id.in_(auth_pids),
            Task.due_date.isnot(None),
            Task.due_date >= start_dt,
            Task.due_date <= end_dt,
        )
        .order_by(Task.due_date.asc())
        .all()
    )

    projects = (
        db.session.query(Project)
        .filter(
            Project.id.in_(auth_pids),
            (
                (Project.due_date.isnot(None) & (Project.due_date >= start_d) & (Project.due_date <= end_d))
                | (Project.start_date.isnot(None) & (Project.start_date >= start_d) & (Project.start_date <= end_d))
            ),
        )
        .all()
    )

    return {
        "range": {"start": start_d.isoformat(), "end": end_d.isoformat()},
        "tasks": [
            {
                "id": str(t.id),
                "type": "task_due",
                "title": t.title,
                "date": t.due_date.isoformat(),
                "status": t.status,
                "priority": t.priority,
                "project_id": str(t.project_id),
                "project_key": t.project.key if t.project else None,
                "project_name": t.project.name if t.project else None,
                "assignee_name": t.assignee.full_name if t.assignee else None,
            }
            for t in tasks
        ],
        "projects": [
            {
                "id": str(p.id),
                "type": "project_milestone",
                "name": p.name,
                "key": p.key,
                "status": p.status,
                "start_date": p.start_date.isoformat() if p.start_date else None,
                "due_date": p.due_date.isoformat() if p.due_date else None,
            }
            for p in projects
        ],
    }
