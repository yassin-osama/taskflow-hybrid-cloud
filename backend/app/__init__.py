import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from app.common.cli import register_cli_commands
from app.common.errors import error_response, register_error_handlers
from app.common.health import health_bp
from app.common.logging import configure_logging
from app.config import CONFIG_MAP, validate_production_config
from app.extensions import cors, db, jwt, limiter, migrate, smorest_api


def _register_jwt_callbacks() -> None:
    @jwt.expired_token_loader
    def _expired_token(jwt_header, jwt_payload):
        return error_response(401, "TOKEN_EXPIRED", "Authentication token has expired.")

    @jwt.invalid_token_loader
    def _invalid_token(reason: str):
        return error_response(401, "INVALID_TOKEN", f"Invalid authentication token: {reason}")

    @jwt.unauthorized_loader
    def _missing_token(reason: str):
        return error_response(401, "AUTHENTICATION_REQUIRED", f"Authentication required: {reason}")

    @jwt.needs_fresh_token_loader
    def _needs_fresh_token(jwt_header, jwt_payload):
        return error_response(401, "FRESH_TOKEN_REQUIRED", "A fresh authentication token is required.")

    @jwt.revoked_token_loader
    def _revoked_token(jwt_header, jwt_payload):
        return error_response(401, "TOKEN_REVOKED", "Authentication token has been revoked.")


def _import_all_models() -> None:
    """Import all 14 SQLAlchemy models so Alembic / Flask-Migrate discovers every table."""
    from app.activity import models as _activity_models  # noqa: F401
    from app.auth import models as _auth_models  # noqa: F401
    from app.notifications import models as _notification_models  # noqa: F401
    from app.projects import models as _project_models  # noqa: F401
    from app.tasks import models as _task_models  # noqa: F401
    from app.teams import models as _team_models  # noqa: F401
    from app.users import models as _user_models  # noqa: F401


def create_app(config_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    # Load root .env when running locally (does not override already-set env vars)
    root_env = Path(__file__).resolve().parents[2] / ".env"
    if root_env.exists():
        load_dotenv(root_env, override=False)

    env_key = (config_name or os.getenv("FLASK_ENV", "development")).lower()
    if env_key not in CONFIG_MAP:
        raise ValueError(f"Unknown config_name '{env_key}'. Expected one of {list(CONFIG_MAP)}.")

    app = Flask(__name__)
    app.config.from_object(CONFIG_MAP[env_key])
    if config_overrides:
        app.config.update(config_overrides)

    validate_production_config(app)
    configure_logging(app)

    # Initialize core extensions
    db.init_app(app)
    _import_all_models()
    migrate.init_app(app, db)
    jwt.init_app(app)
    _register_jwt_callbacks()
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
    )
    limiter.init_app(app)
    smorest_api.init_app(app)

    # Error handlers, health probes, API blueprints, CLI commands
    register_error_handlers(app)
    app.register_blueprint(health_bp)

    from app.activity.routes import activity_blp
    from app.analytics.routes import analytics_blp, calendar_blp, search_blp
    from app.auth.routes import auth_blp
    from app.notifications.routes import notifications_blp
    from app.projects.routes import projects_blp
    from app.tasks.routes import tasks_blp
    from app.teams.routes import teams_blp
    from app.users.routes import users_blp

    for blp in (
        auth_blp,
        users_blp,
        teams_blp,
        projects_blp,
        tasks_blp,
        notifications_blp,
        activity_blp,
        analytics_blp,
        calendar_blp,
        search_blp,
    ):
        smorest_api.register_blueprint(blp)

    register_cli_commands(app)

    return app
