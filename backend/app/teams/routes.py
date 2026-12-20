from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint

from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user, require_workspace_roles
from app.teams.schemas import (
    AddTeamMemberSchema,
    CreateTeamSchema,
    UpdateTeamMemberRoleSchema,
    UpdateTeamSchema,
)
from app.teams.services import (
    add_team_member,
    create_team,
    delete_team,
    get_team_detail,
    list_teams,
    remove_team_member,
    update_team,
    update_team_member_role,
)

teams_blp = Blueprint(
    "teams",
    __name__,
    url_prefix="/api/teams",
    description="Team management, membership, and safe transactional deletion",
)


@teams_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
def get_teams():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args)
    items, meta = list_teams(user, search=request.args.get("search"), page=page, per_page=per_page)
    return jsonify({"data": items, "meta": meta}), 200


@teams_blp.route("", methods=["POST"])
@require_workspace_roles("admin", "project_manager")
@teams_blp.doc(security=[{"BearerAuth": []}])
@teams_blp.arguments(CreateTeamSchema)
def post_team(payload):
    user = get_current_user()
    data = create_team(user, payload)
    return jsonify({"data": data}), 201


@teams_blp.route("/<uuid:team_id>", methods=["GET"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
def get_team(team_id: UUID):
    user = get_current_user()
    return jsonify({"data": get_team_detail(user, team_id)}), 200


@teams_blp.route("/<uuid:team_id>", methods=["PUT"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
@teams_blp.arguments(UpdateTeamSchema)
def put_team(payload, team_id: UUID):
    user = get_current_user()
    return jsonify({"data": update_team(user, team_id, payload)}), 200


@teams_blp.route("/<uuid:team_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
def del_team(team_id: UUID):
    user = get_current_user()
    return jsonify({"data": delete_team(user, team_id)}), 200


@teams_blp.route("/<uuid:team_id>/members", methods=["POST"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
@teams_blp.arguments(AddTeamMemberSchema)
def post_team_member(payload, team_id: UUID):
    user = get_current_user()
    member = add_team_member(user, team_id, payload["user_id"], payload["role"])
    return jsonify({"data": member}), 201


@teams_blp.route("/<uuid:team_id>/members/<uuid:target_user_id>", methods=["PATCH"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
@teams_blp.arguments(UpdateTeamMemberRoleSchema)
def patch_team_member(payload, team_id: UUID, target_user_id: UUID):
    user = get_current_user()
    member = update_team_member_role(user, team_id, target_user_id, payload["role"])
    return jsonify({"data": member}), 200


@teams_blp.route("/<uuid:team_id>/members/<uuid:target_user_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@teams_blp.doc(security=[{"BearerAuth": []}])
def del_team_member(team_id: UUID, target_user_id: UUID):
    user = get_current_user()
    return jsonify({"data": remove_team_member(user, team_id, target_user_id)}), 200
