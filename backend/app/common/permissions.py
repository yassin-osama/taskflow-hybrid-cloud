from functools import wraps
from uuid import UUID

from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required

from app.common.errors import ForbiddenError, NotFoundError, UnauthorizedError
from app.extensions import db
from app.projects.models import Project, ProjectMember
from app.tasks.models import Task
from app.teams.models import TeamMember
from app.users.models import User

# Fields a non-PM Member (assignee or unassigned creator) is allowed to modify on a task
MEMBER_EDITABLE_TASK_FIELDS = {
    "title",
    "description",
    "status",
    "priority",
    "due_date",
    "label_ids",
    "position",
    "assignee_id",  # further restricted below: only self-unassign (None) or unchanged
}


def get_current_user() -> User:
    """Return the authenticated active User from the current access JWT."""
    claims = get_jwt()
    if claims.get("type") != "access":
        raise UnauthorizedError("Access token required.", code="INVALID_TOKEN_TYPE")
    identity = get_jwt_identity()
    try:
        user_uuid = UUID(str(identity))
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token subject.", code="INVALID_TOKEN") from exc

    user = db.session.get(User, user_uuid)
    if not user or not user.is_active:
        raise UnauthorizedError("User account is inactive or no longer exists.", code="ACCOUNT_INACTIVE")
    return user


def require_workspace_roles(*allowed_roles: str):
    """Decorator enforcing workspace-level RBAC (users.role) on Flask endpoints."""

    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if user.role not in allowed_roles:
                raise ForbiddenError(
                    "You do not have permission to perform this action.",
                    code="INSUFFICIENT_ROLE",
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def is_team_member(user: User, team_id: UUID) -> bool:
    if user.role == "admin":
        return True
    return (
        db.session.query(TeamMember.id)
        .filter_by(team_id=team_id, user_id=user.id)
        .first()
        is not None
    )


def is_team_lead(user: User, team_id: UUID) -> bool:
    if user.role == "admin":
        return True
    return (
        db.session.query(TeamMember.id)
        .filter_by(team_id=team_id, user_id=user.id, role="lead")
        .first()
        is not None
    )


def require_team_access(user: User, team_id: UUID) -> None:
    if not is_team_member(user, team_id):
        raise ForbiddenError("You are not a member of this team.", code="TEAM_ACCESS_DENIED")


def require_team_lead_or_admin(user: User, team_id: UUID) -> None:
    if not is_team_lead(user, team_id):
        raise ForbiddenError("Only Team Leads or Admins can manage this team.", code="TEAM_MANAGE_DENIED")


def get_explicit_project_role(user: User, project_id: UUID) -> str | None:
    row = (
        db.session.query(ProjectMember.role)
        .filter_by(project_id=project_id, user_id=user.id)
        .first()
    )
    return row[0] if row else None


def has_project_access(user: User, project: Project) -> bool:
    """
    Authoritative Project Visibility Policy (Architecture Section 6.2):
    1. Workspace Admin -> full access to all projects.
    2. Explicit row in project_members -> access granted.
    3. visibility == 'team' and team_id IS NOT NULL and user in team_members -> implicit member access.
    """
    if user.role == "admin":
        return True
    if get_explicit_project_role(user, project.id) is not None:
        return True
    if project.visibility == "team" and project.team_id is not None:
        return is_team_member(user, project.team_id)
    return False


def is_project_manager(user: User, project: Project) -> bool:
    """
    True iff user is a Workspace Admin OR explicitly holds project_members.role == 'project_manager'.
    Note: team_members.role == 'lead' does NOT implicitly grant project manager privileges.
    """
    if user.role == "admin":
        return True
    return get_explicit_project_role(user, project.id) == "project_manager"


def require_project_access(user: User, project: Project | None) -> Project:
    if project is None:
        raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
    if not has_project_access(user, project):
        # Prevent existence leakage for private projects
        if project.visibility == "private":
            raise NotFoundError("Project not found.", code="PROJECT_NOT_FOUND")
        raise ForbiddenError("You do not have access to this project.", code="PROJECT_ACCESS_DENIED")
    return project


def require_project_manager(user: User, project: Project | None) -> Project:
    project = require_project_access(user, project)
    if not is_project_manager(user, project):
        raise ForbiddenError(
            "Only Project Managers or Admins can manage this project.",
            code="PROJECT_MANAGE_DENIED",
        )
    return project


def is_explicit_project_manager(user: User, project: Project) -> bool:
    """True iff user is an explicit project_manager on this project (NOT Admin oversight)."""
    return get_explicit_project_role(user, project.id) == "project_manager"


def assert_can_create_task(user: User, project: Project, assignee_id: UUID | None) -> None:
    """
    Only a Project Manager assigned to the project may create and assign tasks.
    Workspace Admins create projects and assign Project Managers; PMs manage members and tasks.
    """
    require_project_access(user, project)
    if user.role == "admin":
        raise ForbiddenError(
            "Admins create projects and assign Project Managers; only the Project Manager creates and assigns tasks.",
            code="ADMIN_DELEGATES_TASKS_TO_PM",
        )
    if not is_explicit_project_manager(user, project):
        raise ForbiddenError(
            "Only a Project Manager of this project can create tasks.",
            code="TASK_CREATE_DENIED",
        )


def assert_can_edit_task(user: User, task: Task, update_fields: dict) -> None:
    """
    Field-level task edit authorization (Architecture Sections 8.2 & 9.2):
    - Admin / Project PM: may edit all fields.
    - Assignee (or Creator when task is unassigned/self-assigned):
      may edit title, description, status, priority, due_date, label_ids, position,
      and may self-unassign (assignee_id=None), but CANNOT reassign to another user.
    """
    project = require_project_access(user, task.project)
    if is_project_manager(user, project):
        return

    is_assignee = task.assignee_id == user.id
    is_unassigned_creator = task.assignee_id is None and task.created_by == user.id
    if not (is_assignee or is_unassigned_creator):
        if task.assignee_id is None:
            raise ForbiddenError(
                "Claim this unassigned task before editing it.",
                code="TASK_CLAIM_REQUIRED",
            )
        raise ForbiddenError(
            "You can only edit tasks assigned to you.",
            code="TASK_EDIT_DENIED",
        )

    if "assignee_id" in update_fields:
        new_assignee = update_fields["assignee_id"]
        if new_assignee is not None and new_assignee != task.assignee_id:
            raise ForbiddenError(
                "Only Project Managers or Admins can assign tasks to other members.",
                code="TASK_ASSIGN_DENIED",
            )


def assert_can_move_task_status(user: User, task: Task) -> None:
    """
    Kanban status movement authorization (Architecture Sections 8.2 & 9.2):
    - Admin / Project PM: any task in project.
    - Regular Member: assigned to self OR own unassigned created task.
      Other unassigned tasks must be claimed first via POST /api/tasks/{id}/claim.
    """
    project = require_project_access(user, task.project)
    if is_project_manager(user, project):
        return
    if task.assignee_id == user.id:
        return
    if task.assignee_id is None and task.created_by == user.id:
        return
    if task.assignee_id is None:
        raise ForbiddenError(
            "Claim this unassigned task before moving it.",
            code="TASK_CLAIM_REQUIRED",
        )
    raise ForbiddenError(
        "You can only change the status of tasks assigned to you.",
        code="TASK_STATUS_DENIED",
    )


def assert_can_delete_task(user: User, task: Task) -> None:
    project = require_project_access(user, task.project)
    if is_project_manager(user, project):
        return
    if task.created_by == user.id and (task.assignee_id is None or task.assignee_id == user.id):
        return
    raise ForbiddenError(
        "Only Project Managers, Admins, or the creator of an unassigned/self-assigned task can delete it.",
        code="TASK_DELETE_DENIED",
    )
