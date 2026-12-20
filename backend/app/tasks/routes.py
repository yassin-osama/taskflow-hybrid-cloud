from uuid import UUID

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint

from app.common.pagination import parse_pagination_args
from app.common.permissions import get_current_user
from app.tasks.schemas import (
    CommentPayloadSchema,
    CreateTaskSchema,
    UpdateTaskSchema,
    UpdateTaskStatusSchema,
)
from app.tasks.services import (
    add_task_comment,
    claim_task,
    create_task,
    delete_task,
    delete_task_comment,
    get_task_detail,
    list_task_comments,
    list_tasks,
    move_task_status,
    update_task,
    update_task_comment,
)

tasks_blp = Blueprint(
    "tasks",
    __name__,
    url_prefix="/api/tasks",
    description="Tasks, Kanban drag-and-drop, unassigned task claiming, and comments",
)


@tasks_blp.route("", methods=["GET"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def get_tasks():
    user = get_current_user()
    page, per_page = parse_pagination_args(request.args, default_per_page=50, max_per_page=200)
    items, meta = list_tasks(user, request.args, page=page, per_page=per_page)
    return jsonify({"data": items, "meta": meta}), 200


@tasks_blp.route("", methods=["POST"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
@tasks_blp.arguments(CreateTaskSchema)
def post_task(payload):
    user = get_current_user()
    return jsonify({"data": create_task(user, payload)}), 201


@tasks_blp.route("/<uuid:task_id>", methods=["GET"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def get_task(task_id: UUID):
    user = get_current_user()
    return jsonify({"data": get_task_detail(user, task_id)}), 200


@tasks_blp.route("/<uuid:task_id>/claim", methods=["POST"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def post_claim_task(task_id: UUID):
    user = get_current_user()
    return jsonify({"data": claim_task(user, task_id)}), 200


@tasks_blp.route("/<uuid:task_id>", methods=["PUT"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
@tasks_blp.arguments(UpdateTaskSchema)
def put_task(payload, task_id: UUID):
    user = get_current_user()
    return jsonify({"data": update_task(user, task_id, payload)}), 200


@tasks_blp.route("/<uuid:task_id>/status", methods=["PATCH"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
@tasks_blp.arguments(UpdateTaskStatusSchema)
def patch_task_status(payload, task_id: UUID):
    user = get_current_user()
    data = move_task_status(user, task_id, payload["status"], payload.get("position"))
    return jsonify({"data": data}), 200


@tasks_blp.route("/<uuid:task_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def del_task(task_id: UUID):
    user = get_current_user()
    return jsonify({"data": delete_task(user, task_id)}), 200


@tasks_blp.route("/<uuid:task_id>/comments", methods=["GET"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def get_comments(task_id: UUID):
    user = get_current_user()
    return jsonify({"data": list_task_comments(user, task_id)}), 200


@tasks_blp.route("/<uuid:task_id>/comments", methods=["POST"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
@tasks_blp.arguments(CommentPayloadSchema)
def post_comment(payload, task_id: UUID):
    user = get_current_user()
    return jsonify({"data": add_task_comment(user, task_id, payload["content"])}), 201


@tasks_blp.route("/<uuid:task_id>/comments/<uuid:comment_id>", methods=["PUT"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
@tasks_blp.arguments(CommentPayloadSchema)
def put_comment(payload, task_id: UUID, comment_id: UUID):
    user = get_current_user()
    return jsonify({"data": update_task_comment(user, task_id, comment_id, payload["content"])}), 200


@tasks_blp.route("/<uuid:task_id>/comments/<uuid:comment_id>", methods=["DELETE"])
@jwt_required(locations=["headers"])
@tasks_blp.doc(security=[{"BearerAuth": []}])
def del_comment(task_id: UUID, comment_id: UUID):
    user = get_current_user()
    return jsonify({"data": delete_task_comment(user, task_id, comment_id)}), 200
