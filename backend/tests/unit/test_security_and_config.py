import pytest

from app import create_app
from app.common.security import hash_password, sha256_hex, verify_password


def test_argon2id_hashing_and_verification():
    pw = "SuperSecret99"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert pw not in hashed
    assert verify_password(hashed, pw) is True
    assert verify_password(hashed, "WrongPass99") is False


def test_sha256_token_hashing_length():
    digest = sha256_hex("raw-token-value")
    assert len(digest) == 64
    assert digest == sha256_hex("raw-token-value")
    assert digest != sha256_hex("different-token")


def test_production_config_fails_fast_on_unsafe_settings():
    with pytest.raises(RuntimeError) as exc:
        create_app(
            "production",
            config_overrides={
                "SECRET_KEY": "short",
                "JWT_SECRET_KEY": "short",
                "JWT_COOKIE_SECURE": False,
                "MAIL_BACKEND": "console",
                "SMTP_HOST": "",
                "CORS_ORIGINS": ["*"],
            },
        )
    msg = str(exc.value)
    assert "SECRET_KEY" in msg
    assert "JWT_SECRET_KEY" in msg
    assert "JWT_COOKIE_SECURE" in msg
    assert "MAIL_BACKEND" in msg
    assert "SMTP_HOST" in msg
    assert "CORS_ORIGINS" in msg


def test_production_config_passes_when_hardened():
    app = create_app(
        "production",
        config_overrides={
            "SECRET_KEY": "a" * 64,
            "JWT_SECRET_KEY": "b" * 64,
            "JWT_COOKIE_SECURE": True,
            "MAIL_BACKEND": "smtp",
            "SMTP_HOST": "smtp.example.com",
            "CORS_ORIGINS": ["https://taskflow.example.com"],
        },
    )
    assert app.config["JWT_ALGORITHM"] == "HS256"
    assert app.config["JWT_REFRESH_COOKIE_PATH"] == "/api/auth"
    assert app.config["JWT_COOKIE_SECURE"] is True
