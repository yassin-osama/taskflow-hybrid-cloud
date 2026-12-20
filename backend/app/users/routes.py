from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required, set_refresh_cookies
from flask_smorest import Blueprint

from app.auth.services import _issue_token_pair
from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user, require_workspace_roles
from app.extensions import db
from app.users.schemas import (
    AdminCreateUserSchema,
    AdminUpdateUserRoleSchema,
    ChangePasswordSchema,
    UpdatePreferencesSchema,
    UpdateProfileSchema,
    UserDirectoryItemSchema,
    UserPreferenceSchema,
    UserSummarySchema,
)
from app.users.services import (
    admin_create_user,
    admin_update_user_role,
    change_user_password,
    get_or_create_preferences,
    list_users,
    update_user_preferences,
    update_user_profile,
)

users_blp = Blueprint(
    "users",
    __name__,
    url_prefix="/api/users",
    description="User directory, profile settings, preferences, and Admin role management",
)

_dir_list_schema = UserDirectoryItemSchema(many=True)
_user_schema = UserSummarySchema()
_pref_schema = UserPreferenceSchema()


@users_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@users_blp.doc(security=[{"BearerAuth": []}])
def get_users():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args)
    include_inactive = request.args.get("include_inactive", "false").lower() in {"1", "true", "yes"}
    items, meta = list_users(
        user,
        search=request.args.get("search"),
        role=request.args.get("role"),
        include_inactive=include_inactive,
        page=page,
        per_page=per_page,
    )
    return jsonify({"data": _dir_list_schema.dump(items), "meta": meta}), 200


@users_blp.route("", methods=["POST"])
@require_workspace_roles("admin")
@users_blp.doc(security=[{"BearerAuth": []}])
@users_blp.arguments(AdminCreateUserSchema)
def post_user(payload):
    admin_user = get_current_user()
    created = admin_create_user(admin_user, payload)
    return jsonify({"data": _user_schema.dump(created)}), 201


@users_blp.route("/me", methods=["PATCH"])
@jwt_required(locations=["headers"])
@users_blp.doc(security=[{"BearerAuth": []}])
@users_blp.arguments(UpdateProfileSchema)
def patch_me(payload):
    user = get_current_user()
    updated = update_user_profile(user, payload)
    return jsonify({"data": _user_schema.dump(updated)}), 200


@users_blp.route("/me/password", methods=["PUT"])
@jwt_required(locations=["headers"])
@users_blp.doc(security=[{"BearerAuth": []}])
@users_blp.arguments(ChangePasswordSchema)
def put_my_password(payload):
    user = get_current_user()
    change_user_password(user, payload["current_password"], payload["new_password"])
    # Re-issue a fresh refresh cookie for the current device after revoking all other sessions
    _, new_refresh, _ = _issue_token_pair(user)
    db.session.commit()
    resp = jsonify({"data": {"message": "Password updated successfully. Other devices have been signed out."}})
    set_refresh_cookies(resp, new_refresh)
    return resp, 200


@users_blp.route("/me/preferences", methods=["GET"])
@jwt_required(locations=["headers"])
@users_blp.doc(security=[{"BearerAuth": []}])
def get_my_preferences():
    user = get_current_user()
    prefs = get_or_create_preferences(user)
    return jsonify({"data": _pref_schema.dump(prefs)}), 200


@users_blp.route("/me/preferences", methods=["PATCH"])
@jwt_required(locations=["headers"])
@users_blp.doc(security=[{"BearerAuth": []}])
@users_blp.arguments(UpdatePreferencesSchema)
def patch_my_preferences(payload):
    user = get_current_user()
    prefs = update_user_preferences(user, payload)
    return jsonify({"data": _pref_schema.dump(prefs)}), 200


@users_blp.route("/<uuid:user_id>/role", methods=["PATCH"])
@require_workspace_roles("admin")
@users_blp.doc(security=[{"BearerAuth": []}])
@users_blp.arguments(AdminUpdateUserRoleSchema)
def patch_user_role(payload, user_id: UUID):
    admin_user = get_current_user()
    updated = admin_update_user_role(admin_user, user_id, payload)
    return jsonify({"data": _user_schema.dump(updated)}), 200
