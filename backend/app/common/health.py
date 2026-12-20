from flask import Blueprint, jsonify
from sqlalchemy import text

from app.extensions import db, limiter

health_bp = Blueprint("health", __name__, url_prefix="/api/health")


@health_bp.get("/live")
@limiter.exempt
def liveness():
    return jsonify({"data": {"status": "alive"}}), 200


@health_bp.get("/ready")
@limiter.exempt
def readiness():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"data": {"status": "ready", "database": "ok"}}), 200
    except Exception:
        return jsonify(
            {
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Database connectivity check failed.",
                    "details": {},
                }
            }
        ), 503
