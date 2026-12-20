from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint

from app.activity.schemas import ActivityLogSchema
from app.activity.services import list_activity_for_project
from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user, require_project_access, require_workspace_roles
from app.extensions import db
from app.projects.models import Project
from app.projects.schemas import (
    AddProjectMemberSchema,
    CreateLabelSchema,
    CreateProjectSchema,
    UpdateLabelSchema,
    UpdateProjectMemberRoleSchema,
    UpdateProjectSchema,
)
from app.projects.services import (
    add_project_member,
    create_project,
    create_project_label,
    delete_project,
    delete_project_label,
    get_project_detail,
    list_project_labels,
    list_project_members,
    list_projects,
    remove_project_member,
    update_project,
    update_project_label,
    update_project_member_role,
)

projects_blp = Blueprint(
    "projects",
    __name__,
    url_prefix="/api/projects",
    description="Project management, visibility control, members, labels, and project activity",
)

_activity_list_schema = ActivityLogSchema(many=True)


@projects_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def get_projects():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args)
    items, meta = list_projects(
        user,
        status=request.args.get("status"),
        team_id=request.args.get("team_id"),
        visibility=request.args.get("visibility"),
        search=request.args.get("search"),
        page=page,
        per_page=per_page,
    )
    return jsonify({"data": items, "meta": meta}), 200


@projects_blp.route("", methods=["POST"])
@require_workspace_roles("admin", "project_manager")
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(CreateProjectSchema)
def post_project(payload):
    user = get_current_user()
    return jsonify({"data": create_project(user, payload)}), 201


@projects_blp.route("/<uuid:project_id>", methods=["GET"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def get_project(project_id: UUID):
    user = get_current_user()
    return jsonify({"data": get_project_detail(user, project_id)}), 200


@projects_blp.route("/<uuid:project_id>", methods=["PUT"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(UpdateProjectSchema)
def put_project(payload, project_id: UUID):
    user = get_current_user()
    return jsonify({"data": update_project(user, project_id, payload)}), 200


@projects_blp.route("/<uuid:project_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def del_project(project_id: UUID):
    user = get_current_user()
    return jsonify({"data": delete_project(user, project_id)}), 200


@projects_blp.route("/<uuid:project_id>/members", methods=["GET"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def get_members(project_id: UUID):
    user = get_current_user()
    return jsonify({"data": list_project_members(user, project_id)}), 200


@projects_blp.route("/<uuid:project_id>/members", methods=["POST"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(AddProjectMemberSchema)
def post_member(payload, project_id: UUID):
    user = get_current_user()
    data = add_project_member(user, project_id, payload["user_id"], payload["role"])
    return jsonify({"data": data}), 201


@projects_blp.route("/<uuid:project_id>/members/<uuid:target_user_id>", methods=["PATCH"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(UpdateProjectMemberRoleSchema)
def patch_member(payload, project_id: UUID, target_user_id: UUID):
    user = get_current_user()
    data = update_project_member_role(user, project_id, target_user_id, payload["role"])
    return jsonify({"data": data}), 200


@projects_blp.route("/<uuid:project_id>/members/<uuid:target_user_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def del_member(project_id: UUID, target_user_id: UUID):
    user = get_current_user()
    return jsonify({"data": remove_project_member(user, project_id, target_user_id)}), 200


@projects_blp.route("/<uuid:project_id>/labels", methods=["GET"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def get_labels(project_id: UUID):
    user = get_current_user()
    return jsonify({"data": list_project_labels(user, project_id)}), 200


@projects_blp.route("/<uuid:project_id>/labels", methods=["POST"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(CreateLabelSchema)
def post_label(payload, project_id: UUID):
    user = get_current_user()
    return jsonify({"data": create_project_label(user, project_id, payload)}), 201


@projects_blp.route("/<uuid:project_id>/labels/<uuid:label_id>", methods=["PUT"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
@projects_blp.arguments(UpdateLabelSchema)
def put_label(payload, project_id: UUID, label_id: UUID):
    user = get_current_user()
    return jsonify({"data": update_project_label(user, project_id, label_id, payload)}), 200


@projects_blp.route("/<uuid:project_id>/labels/<uuid:label_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def del_label(project_id: UUID, label_id: UUID):
    user = get_current_user()
    return jsonify({"data": delete_project_label(user, project_id, label_id)}), 200


@projects_blp.route("/<uuid:project_id>/activity", methods=["GET"])
@jwt_required(locations=["headers"])
@projects_blp.doc(security=[{"BearerAuth": []}])
def get_project_activity(project_id: UUID):
    user = get_current_user()
    proj = require_project_access(user, db.session.get(Project, project_id))
    page, per_page = parse_pagination_args(request.args)
    items, meta = list_activity_for_project(proj.id, page=page, per_page=per_page)
    return jsonify({"data": _activity_list_schema.dump(items), "meta": meta}), 200
