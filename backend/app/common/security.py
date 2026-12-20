import hashlib
import secrets
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import current_app, request

from app.common.errors import ForbiddenError

# OWASP baseline Argon2id configuration
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)


def sha256_hex(raw_value: str) -> str:
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def generate_secure_token(num_bytes: int = 32) -> str:
    return secrets.token_urlsafe(num_bytes)


def _extract_origin(url_value: str) -> str | None:
    parsed = urlparse(url_value)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def enforce_strict_origin() -> None:
    """
    Defense-in-depth Origin/Referer allowlist verification for cookie-authenticated
    state-changing endpoints (/api/auth/refresh and /api/auth/logout).
    """
    allowed = {o.rstrip("/") for o in current_app.config.get("CORS_ORIGINS", [])}
    app_origin = current_app.config.get("APP_ORIGIN")
    if app_origin:
        allowed.add(app_origin.rstrip("/"))

    origin_header = request.headers.get("Origin")
    referer_header = request.headers.get("Referer")

    candidate: str | None = None
    if origin_header:
        candidate = _extract_origin(origin_header)
    elif referer_header:
        candidate = _extract_origin(referer_header)

    if not candidate or candidate not in allowed:
        raise ForbiddenError(
            "Request origin is missing or not allowed.",
            code="ORIGIN_NOT_ALLOWED",
        )
