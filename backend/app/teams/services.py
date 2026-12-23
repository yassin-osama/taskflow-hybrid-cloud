from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.activity.services import record_activity
from app.common.errors import ConflictError, ForbiddenError, NotFoundError
from app.common.pagination import build_pagination_meta
from app.common.permissions import (
    has_project_access,
    require_team_access,
    require_team_lead_or_admin,
)
from app.extensions import db
from app.projects.models import Project, ProjectMember
from app.teams.models import Team, TeamMember
from app.users.models import User


def _serialize_team_summary(team: Team, member_count: int, project_count: int, my_role: str | None) -> dict:
    return {
        "id": str(team.id),
        "name": team.name,
        "description": team.description,
        "created_by": str(team.created_by) if team.created_by else None,
        "member_count": member_count,
        "project_count": project_count,
        "my_role": my_role,
        "created_at": team.created_at.isoformat(),
        "updated_at": team.updated_at.isoformat(),
    }


def _serialize_team_member(tm: TeamMember) -> dict:
    return {
        "id": str(tm.id),
        "team_id": str(tm.team_id),
        "user_id": str(tm.user_id),
        "role": tm.role,
        "joined_at": tm.joined_at.isoformat(),
        "user": {
            "id": str(tm.user.id),
            "email": tm.user.email,
            "full_name": tm.user.full_name,
            "avatar_url": tm.user.avatar_url,
            "job_title": tm.user.job_title,
            "role": tm.user.role,
        },
    }


def list_teams(user: User, *, search: str | None = None, page: int = 1, per_page: int = 20) -> tuple[list[dict], dict]:
    query = db.session.query(Team)
    if user.role != "admin":
        my_team_ids = db.session.query(TeamMember.team_id).filter(TeamMember.user_id == user.id)
        query = query.filter(Team.id.in_(my_team_ids))

    if search and search.strip():
        query = query.filter(Team.name.ilike(f"%{search.strip()}%"))

    total = query.count()
    teams = (
        query.order_by(Team.name.asc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    if not teams:
        return [], build_pagination_meta(page, per_page, total)

    team_ids = [t.id for t in teams]
    member_counts = dict(
        db.session.query(TeamMember.team_id, func.count(TeamMember.id))
        .filter(TeamMember.team_id.in_(team_ids))
        .group_by(TeamMember.team_id)
        .all()
    )
    project_counts = dict(
        db.session.query(Project.team_id, func.count(Project.id))
        .filter(Project.team_id.in_(team_ids))
        .group_by(Project.team_id)
        .all()
    )
    my_roles = dict(
        db.session.query(TeamMember.team_id, TeamMember.role)
        .filter(TeamMember.team_id.in_(team_ids), TeamMember.user_id == user.id)
        .all()
    )

    data = [
        _serialize_team_summary(
            t,
            member_counts.get(t.id, 0),
            project_counts.get(t.id, 0),
            my_roles.get(t.id),
        )
        for t in teams
    ]
    return data, build_pagination_meta(page, per_page, total)


def create_team(user: User, payload: dict) -> dict:
    clean_name = payload["name"].strip()
    dup = (
        db.session.query(Team.id)
        .filter(func.lower(func.btrim(Team.name)) == clean_name.lower())
        .first()
    )
    if dup:
        raise ConflictError("A team with this name already exists.", code="TEAM_NAME_EXISTS")

    team = Team(
        name=clean_name,
        description=(payload.get("description") or "").strip() or None,
        created_by=user.id,
    )
    db.session.add(team)
    db.session.flush()

    db.session.add(TeamMember(team_id=team.id, user_id=user.id, role="lead"))
    record_activity(
        action="team.created",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={"team_name": team.name},
    )
    db.session.commit()
    return _serialize_team_summary(team, member_count=1, project_count=0, my_role="lead")


def get_team_detail(user: User, team_id: UUID) -> dict:
    team = db.session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_access(user, team.id)

    members = (
        db.session.query(TeamMember)
        .options(joinedload(TeamMember.user))
        .filter(TeamMember.team_id == team.id)
        .order_by(TeamMember.role.asc(), TeamMember.joined_at.asc())
        .all()
    )
    team_projects = (
        db.session.query(Project)
        .filter(Project.team_id == team.id)
        .order_by(Project.created_at.desc())
        .all()
    )
    visible_projects = [
        {
            "id": str(p.id),
            "name": p.name,
            "key": p.key,
            "visibility": p.visibility,
            "status": p.status,
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "due_date": p.due_date.isoformat() if p.due_date else None,
        }
        for p in team_projects
        if has_project_access(user, p)
    ]

    my_role = next((m.role for m in members if m.user_id == user.id), None)
    detail = _serialize_team_summary(team, len(members), len(visible_projects), my_role)
    detail["members"] = [_serialize_team_member(m) for m in members]
    detail["projects"] = visible_projects
    return detail


def update_team(user: User, team_id: UUID, payload: dict) -> dict:
    team = db.session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_lead_or_admin(user, team.id)

    if "name" in payload:
        clean_name = payload["name"].strip()
        dup = (
            db.session.query(Team.id)
            .filter(func.lower(func.btrim(Team.name)) == clean_name.lower(), Team.id != team.id)
            .first()
        )
        if dup:
            raise ConflictError("A team with this name already exists.", code="TEAM_NAME_EXISTS")
        team.name = clean_name

    if "description" in payload:
        val = payload["description"]
        team.description = val.strip() if isinstance(val, str) and val.strip() else None

    record_activity(
        action="team.updated",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={"team_name": team.name},
    )
    db.session.commit()
    return get_team_detail(user, team.id)


def delete_team(user: User, team_id: UUID) -> dict:
    """
    Detach team-visible projects and delete the team inside one transaction:
    1. Lock team and all owned projects.
    2. Convert visibility='team' projects to 'private', set team_id=NULL.
    3. Ensure every detached project retains at least one explicit project_manager.
    4. Record immutable activity logs for each detached project and the deleted team.
    5. Flush project updates, then delete team (satisfies ON DELETE RESTRICT cleanly).
    """
    team = db.session.query(Team).filter(Team.id == team_id).with_for_update().first()
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_lead_or_admin(user, team.id)

    lead_user_ids = [
        row[0]
        for row in db.session.query(TeamMember.user_id)
        .filter(TeamMember.team_id == team.id, TeamMember.role == "lead")
        .all()
    ]
    fallback_pm_ids = lead_user_ids or [user.id]

    owned_projects = (
        db.session.query(Project)
        .filter(Project.team_id == team.id)
        .with_for_update()
        .all()
    )

    detached_count = 0
    for proj in owned_projects:
        prev_visibility = proj.visibility
        if proj.visibility == "team":
            proj.visibility = "private"
        proj.team_id = None

        existing_pm = (
            db.session.query(ProjectMember.id)
            .filter_by(project_id=proj.id, role="project_manager")
            .first()
        )
        if existing_pm is None:
            for pm_uid in fallback_pm_ids:
                existing_member = (
                    db.session.query(ProjectMember)
                    .filter_by(project_id=proj.id, user_id=pm_uid)
                    .first()
                )
                if existing_member:
                    existing_member.role = "project_manager"
                else:
                    db.session.add(
                        ProjectMember(project_id=proj.id, user_id=pm_uid, role="project_manager")
                    )

        record_activity(
            action="project.detached_from_team",
            entity_type="project",
            entity_id=proj.id,
            project_id=proj.id,
            user_id=user.id,
            metadata={
                "project_key": proj.key,
                "project_name": proj.name,
                "former_team_id": str(team.id),
                "former_team_name": team.name,
                "previous_visibility": prev_visibility,
                "new_visibility": proj.visibility,
            },
        )
        detached_count += 1

    record_activity(
        action="team.deleted",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={
            "team_name": team.name,
            "detached_project_count": detached_count,
            "deleted_by_email": user.email,
        },
    )

    # Flush project updates first so zero projects reference team.id under ON DELETE RESTRICT
    db.session.flush()
    db.session.delete(team)
    db.session.commit()
    return {"message": "Team deleted successfully.", "detached_projects": detached_count}


def add_team_member(user: User, team_id: UUID, target_user_id: UUID, role: str) -> dict:
    team = db.session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_lead_or_admin(user, team.id)

    target_user = db.session.get(User, target_user_id)
    if not target_user or not target_user.is_active:
        raise NotFoundError("User not found or inactive.", code="USER_NOT_FOUND")

    existing = (
        db.session.query(TeamMember)
        .filter_by(team_id=team.id, user_id=target_user.id)
        .first()
    )
    if existing:
        raise ConflictError("User is already a member of this team.", code="TEAM_MEMBER_EXISTS")

    tm = TeamMember(team_id=team.id, user_id=target_user.id, role=role)
    db.session.add(tm)
    record_activity(
        action="team.member_added",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={"team_name": team.name, "member_email": target_user.email, "role": role},
    )
    db.session.commit()

    tm = (
        db.session.query(TeamMember)
        .options(joinedload(TeamMember.user))
        .filter(TeamMember.id == tm.id)
        .one()
    )
    return _serialize_team_member(tm)


def update_team_member_role(user: User, team_id: UUID, target_user_id: UUID, role: str) -> dict:
    team = db.session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_lead_or_admin(user, team.id)

    tm = (
        db.session.query(TeamMember)
        .options(joinedload(TeamMember.user))
        .filter_by(team_id=team.id, user_id=target_user_id)
        .first()
    )
    if not tm:
        raise NotFoundError("Team member not found.", code="TEAM_MEMBER_NOT_FOUND")

    if tm.role == "lead" and role != "lead" and user.role != "admin":
        other_leads = (
            db.session.query(TeamMember.id)
            .filter(TeamMember.team_id == team.id, TeamMember.role == "lead", TeamMember.user_id != target_user_id)
            .count()
        )
        if other_leads == 0:
            raise ForbiddenError("A team must have at least one Team Lead.", code="LAST_TEAM_LEAD")

    tm.role = role
    record_activity(
        action="team.member_role_updated",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={"team_name": team.name, "member_email": tm.user.email, "role": role},
    )
    db.session.commit()
    return _serialize_team_member(tm)


def remove_team_member(user: User, team_id: UUID, target_user_id: UUID) -> dict:
    team = db.session.get(Team, team_id)
    if not team:
        raise NotFoundError("Team not found.", code="TEAM_NOT_FOUND")
    require_team_lead_or_admin(user, team.id)

    tm = (
        db.session.query(TeamMember)
        .options(joinedload(TeamMember.user))
        .filter_by(team_id=team.id, user_id=target_user_id)
        .first()
    )
    if not tm:
        raise NotFoundError("Team member not found.", code="TEAM_MEMBER_NOT_FOUND")

    if tm.role == "lead" and user.role != "admin":
        other_leads = (
            db.session.query(TeamMember.id)
            .filter(TeamMember.team_id == team.id, TeamMember.role == "lead", TeamMember.user_id != target_user_id)
            .count()
        )
        if other_leads == 0:
            raise ForbiddenError("Cannot remove the last Team Lead.", code="LAST_TEAM_LEAD")

    member_email = tm.user.email
    db.session.delete(tm)
    record_activity(
        action="team.member_removed",
        entity_type="team",
        entity_id=team.id,
        user_id=user.id,
        metadata={"team_name": team.name, "member_email": member_email},
    )
    db.session.commit()
    return {"message": "Member removed from team."}
