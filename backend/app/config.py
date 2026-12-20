import os
from datetime import timedelta


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]


class BaseConfig:
    """Shared base configuration for all TaskFlow environments."""

    ENV_NAME = os.getenv("FLASK_ENV", "development").lower()
    DEBUG = False
    TESTING = False

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-insecure-secret-change-in-production-32bytes")
    JWT_SECRET_KEY = os.getenv(
        "JWT_SECRET_KEY", "dev-only-insecure-jwt-secret-change-in-production-32bytes"
    )

    # Database
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://taskflow_app:taskflow_dev_password@127.0.0.1:5433/taskflow",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    # JWT Architecture (Standardized on HS256, Path=/api/auth cookie + CSRF double-submit)
    JWT_ALGORITHM = "HS256"
    JWT_TOKEN_LOCATION = ["headers", "cookies"]
    JWT_HEADER_NAME = "Authorization"
    JWT_HEADER_TYPE = "Bearer"
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        minutes=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_MINUTES", "15"))
    )
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(
        days=int(os.getenv("JWT_REFRESH_TOKEN_EXPIRES_DAYS", "7"))
    )
    JWT_REFRESH_COOKIE_NAME = "refresh_token"
    JWT_REFRESH_COOKIE_PATH = "/api/auth"
    JWT_REFRESH_CSRF_COOKIE_NAME = "csrf_refresh_token"
    JWT_REFRESH_CSRF_COOKIE_PATH = "/"
    JWT_REFRESH_CSRF_HEADER_NAME = "X-CSRF-TOKEN"
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_CSRF_IN_COOKIES = True
    JWT_COOKIE_SAMESITE = "Lax"
    JWT_COOKIE_SECURE = _parse_bool(os.getenv("JWT_COOKIE_SECURE"), default=False)

    # Origins & CORS
    APP_ORIGIN = os.getenv("APP_ORIGIN", "http://localhost").rstrip("/")
    CORS_ORIGINS = _parse_csv(
        os.getenv("CORS_ORIGINS"),
        default=["http://localhost", "http://localhost:5173"],
    )
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost").rstrip("/")

    # Rate Limiting
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_ENABLED = _parse_bool(os.getenv("RATELIMIT_ENABLED"), default=True)
    RATELIMIT_DEFAULT = "120 per minute"
    RATELIMIT_HEADERS_ENABLED = True

    # Mail / Password Reset
    MAIL_BACKEND = os.getenv("MAIL_BACKEND", "console").lower()
    MAIL_FROM = os.getenv("MAIL_FROM", "no-reply@taskflow.local")
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS = _parse_bool(os.getenv("SMTP_USE_TLS"), default=True)

    # OpenAPI / Swagger UI via flask-smorest
    API_TITLE = "TaskFlow REST API"
    API_VERSION = "1.0.0"
    OPENAPI_VERSION = "3.0.3"
    OPENAPI_URL_PREFIX = "/api"
    OPENAPI_JSON_PATH = "openapi.json"
    OPENAPI_SWAGGER_UI_PATH = "/docs"
    OPENAPI_SWAGGER_UI_URL = "https://cdn.jsdelivr.net/npm/swagger-ui-dist/"
    API_SPEC_OPTIONS = {
        "components": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            }
        }
    }


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"
    DEBUG = True


class TestingConfig(BaseConfig):
    ENV_NAME = "testing"
    TESTING = True
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://taskflow_app:taskflow_dev_password@127.0.0.1:5433/taskflow_test",
    )
    JWT_COOKIE_SECURE = False
    RATELIMIT_ENABLED = False
    MAIL_BACKEND = "console"
    SECRET_KEY = "test-secret-key-with-at-least-thirty-two-bytes-length"
    JWT_SECRET_KEY = "test-jwt-secret-key-with-at-least-thirty-two-bytes-length"


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"
    DEBUG = False
    JWT_COOKIE_SECURE = _parse_bool(os.getenv("JWT_COOKIE_SECURE"), default=True)
    MAIL_BACKEND = os.getenv("MAIL_BACKEND", "smtp").lower()


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def validate_production_config(app) -> None:
    """Fail fast in production if critical security settings are unsafe."""
    if app.config.get("ENV_NAME") != "production":
        return

    errors: list[str] = []
    secret_key = app.config.get("SECRET_KEY", "")
    jwt_secret = app.config.get("JWT_SECRET_KEY", "")
    if len(secret_key) < 32 or "dev-only" in secret_key or "replace-with" in secret_key:
        errors.append("SECRET_KEY must be a strong secret of at least 32 characters in production.")
    if len(jwt_secret) < 32 or "dev-only" in jwt_secret or "replace-with" in jwt_secret:
        errors.append("JWT_SECRET_KEY must be a strong secret of at least 32 characters in production.")
    if secret_key == jwt_secret:
        errors.append("SECRET_KEY and JWT_SECRET_KEY must be distinct in production.")
    if not app.config.get("JWT_COOKIE_SECURE", False):
        errors.append("JWT_COOKIE_SECURE must be True in production.")
    if app.config.get("MAIL_BACKEND") != "smtp":
        errors.append("MAIL_BACKEND must be 'smtp' in production (console logging is forbidden).")
    if not app.config.get("SMTP_HOST"):
        errors.append("SMTP_HOST must be configured in production for password reset delivery.")
    if "*" in app.config.get("CORS_ORIGINS", []):
        errors.append("CORS_ORIGINS cannot contain wildcard '*' when credentials are enabled.")

    if errors:
        raise RuntimeError("Invalid production configuration:\n- " + "\n- ".join(errors))
