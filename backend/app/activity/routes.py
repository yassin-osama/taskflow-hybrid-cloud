from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint

from app.activity.schemas import ActivityLogSchema
from app.activity.services import list_activity_for_user
from app.common.errors import ForbiddenError
from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user

activity_blp = Blueprint(
    "activity",
    __name__,
    url_prefix="/api/activity",
    description="Immutable workspace and project activity feed",
)

_activity_list_schema = ActivityLogSchema(many=True)


@activity_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@activity_blp.doc(security=[{"BearerAuth": []}])
def get_recent_activity():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args)
    include_deleted = request.args.get("include_deleted", "false").lower() in {"1", "true", "yes"}
    if include_deleted and user.role != "admin":
        raise ForbiddenError(
            "Only Workspace Admins can inspect workspace-wide deleted entity audit logs.",
            code="ADMIN_REQUIRED",
        )

    items, meta = list_activity_for_user(
        user,
        page=page,
        per_page=per_page,
        include_deleted=include_deleted,
    )
    return jsonify({"data": _activity_list_schema.dump(items), "meta": meta}), 200
