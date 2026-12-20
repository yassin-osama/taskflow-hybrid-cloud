import json
import logging
import re
import time
from uuid import uuid4

from flask import Flask, g, request

SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|secret|token|authorization|cookie|csrf)", re.IGNORECASE
)


class RedactingJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = record.getMessage()
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": msg,
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def sanitize_dict(data: dict) -> dict:
    return {
        k: ("[REDACTED]" if SENSITIVE_KEY_PATTERN.search(str(k)) else v)
        for k, v in data.items()
    }


def configure_logging(app: Flask) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingJsonFormatter())
    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    app.logger.propagate = False

    @app.before_request
    def _attach_request_context():
        g.request_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:12]}"
        g.request_start_time = time.perf_counter()

    @app.after_request
    def _log_response(response):
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        duration_ms = round((time.perf_counter() - getattr(g, "request_start_time", time.perf_counter())) * 1000, 2)
        if not app.config.get("TESTING"):
            app.logger.info(
                "%s %s -> %s (%.2fms) [%s]",
                request.method,
                request.path,
                response.status_code,
                duration_ms,
                getattr(g, "request_id", ""),
            )
        return response
