from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint
from sqlalchemy import or_

from app.activity.services import get_authorized_project_ids_subquery
from app.analytics.services import (
    get_analytics_overview,
    get_calendar_events,
    get_dashboard_analytics,
    get_project_analytics,
)
from app.common.permissions import get_current_user, require_workspace_roles
from app.extensions import db
from app.projects.models import Project
from app.tasks.models import Task
from app.teams.models import Team, TeamMember

analytics_blp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/api/analytics",
    description="Live SQL dashboard, project, and team productivity analytics",
)

calendar_blp = Blueprint(
    "calendar",
    __name__,
    url_prefix="/api/calendar",
    description="Calendar feed of authorized task due dates and project milestones",
)

search_blp = Blueprint(
    "search",
    __name__,
    url_prefix="/api/search",
    description="Global authorized search across projects, tasks, and teams",
)


@analytics_blp.route("/dashboard", methods=["GET"])
@jwt_required(locations=["headers"])
@analytics_blp.doc(security=[{"BearerAuth": []}])
def dashboard_metrics():
    user = get_current_user()
    return jsonify({"data": get_dashboard_analytics(user)}), 200


@analytics_blp.route("/projects/<uuid:project_id>", methods=["GET"])
@jwt_required(locations=["headers"])
@analytics_blp.doc(security=[{"BearerAuth": []}])
def project_metrics(project_id: UUID):
    user = get_current_user()
    return jsonify({"data": get_project_analytics(user, project_id)}), 200


@analytics_blp.route("/overview", methods=["GET"])
@require_workspace_roles("admin", "project_manager")
@analytics_blp.doc(security=[{"BearerAuth": []}])
def overview_metrics():
    user = get_current_user()
    try:
        days = int(request.args.get("days", 30))
    except ValueError:
        days = 30
    data = get_analytics_overview(
        user,
        team_id=request.args.get("team_id"),
        project_id=request.args.get("project_id"),
        days=days,
    )
    return jsonify({"data": data}), 200


@calendar_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@calendar_blp.doc(security=[{"BearerAuth": []}])
def calendar_feed():
    user = get_current_user()
    data = get_calendar_events(user, request.args.get("start"), request.args.get("end"))
    return jsonify({"data": data}), 200


@search_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@search_blp.doc(security=[{"BearerAuth": []}])
def global_search():
    user = get_current_user()
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify({"data": {"projects": [], "tasks": [], "teams": []}}), 200

    pat = f"%{q}%"
    auth_pids = get_authorized_project_ids_subquery(user)

    projects = (
        db.session.query(Project)
        .filter(Project.id.in_(auth_pids), or_(Project.name.ilike(pat), Project.key.ilike(pat)))
        .order_by(Project.updated_at.desc())
        .limit(8)
        .all()
    )
    tasks = (
        db.session.query(Task)
        .filter(Task.project_id.in_(auth_pids), or_(Task.title.ilike(pat), Task.description.ilike(pat)))
        .order_by(Task.updated_at.desc())
        .limit(8)
        .all()
    )
    team_query = db.session.query(Team).filter(Team.name.ilike(pat))
    if user.role != "admin":
        my_team_ids = db.session.query(TeamMember.team_id).filter(TeamMember.user_id == user.id)
        team_query = team_query.filter(Team.id.in_(my_team_ids))
    teams = team_query.order_by(Team.name.asc()).limit(8).all()

    return jsonify(
        {
            "data": {
                "projects": [
                    {"id": str(p.id), "name": p.name, "key": p.key, "status": p.status}
                    for p in projects
                ],
                "tasks": [
                    {
                        "id": str(t.id),
                        "title": t.title,
                        "status": t.status,
                        "priority": t.priority,
                        "project_id": str(t.project_id),
                    }
                    for t in tasks
                ],
                "teams": [{"id": str(t.id), "name": t.name} for t in teams],
            }
        }
    ), 200
