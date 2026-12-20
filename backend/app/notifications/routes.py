from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint

from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user
from app.notifications.schemas import NotificationSchema
from app.notifications.services import (
    list_notifications_for_user,
    mark_all_notifications_read,
    mark_notification_read,
)

notifications_blp = Blueprint(
    "notifications",
    __name__,
    url_prefix="/api/notifications",
    description="In-app notification center",
)

_notif_schema = NotificationSchema()
_notif_list_schema = NotificationSchema(many=True)


@notifications_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@notifications_blp.doc(security=[{"BearerAuth": []}])
def list_notifications():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args)
    unread_only = request.args.get("unread_only", "false").lower() in {"1", "true", "yes"}
    items, meta = list_notifications_for_user(
        user, unread_only=unread_only, page=page, per_page=per_page
    )
    return jsonify({"data": _notif_list_schema.dump(items), "meta": meta}), 200


@notifications_blp.route("/<uuid:notification_id>/read", methods=["PATCH"])
@jwt_required(locations=["headers"])
@notifications_blp.doc(security=[{"BearerAuth": []}])
def read_notification(notification_id: UUID):
    user = get_current_user()
    notif = mark_notification_read(user, notification_id)
    return jsonify({"data": _notif_schema.dump(notif)}), 200


@notifications_blp.route("/read-all", methods=["PATCH"])
@jwt_required(locations=["headers"])
@notifications_blp.doc(security=[{"BearerAuth": []}])
def read_all_notifications():
    user = get_current_user()
    updated = mark_all_notifications_read(user)
    return jsonify({"data": {"updated_count": updated}}), 200
