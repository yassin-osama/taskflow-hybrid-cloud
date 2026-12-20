from typing import Any

from flask import Flask, g, jsonify
from marshmallow import ValidationError as MarshmallowValidationError
from werkzeug.exceptions import HTTPException


class AppError(Exception):
    """Base application exception rendered into TaskFlow's standard error envelope."""

    status_code = 400
    code = "BAD_REQUEST"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class ValidationError(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
):
    payload = {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": getattr(g, "request_id", None),
        }
    }
    return jsonify(payload), status_code


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        return error_response(err.status_code, err.code, err.message, err.details)

    @app.errorhandler(MarshmallowValidationError)
    def handle_marshmallow_error(err: MarshmallowValidationError):
        details = err.messages if isinstance(err.messages, dict) else {"_schema": err.messages}
        return error_response(422, "VALIDATION_ERROR", "Invalid input payload.", details)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        status = err.code or 500
        # flask-smorest attaches webargs validation details on `err.data["messages"]`
        data = getattr(err, "data", None) or {}
        messages = data.get("messages")
        if status == 422 and isinstance(messages, dict):
            details = messages.get("json") or messages.get("query") or messages
            return error_response(422, "VALIDATION_ERROR", "Invalid input payload.", details)
        if status == 429:
            return error_response(429, "RATE_LIMIT_EXCEEDED", "Too many requests. Please slow down.")
        code = (err.name or "HTTP_ERROR").upper().replace(" ", "_")
        message = err.description if status < 500 else "An internal server error occurred."
        return error_response(status, code, message)

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        app.logger.exception("Unhandled server exception: %s", err)
        return error_response(500, "INTERNAL_SERVER_ERROR", "An internal server error occurred.")
