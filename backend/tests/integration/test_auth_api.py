from http.cookies import SimpleCookie

from app.auth.models import PasswordResetToken, RefreshToken
from app.common.security import sha256_hex
from app.extensions import db
from app.users.models import User

ORIGIN_HEADER = {"Origin": "http://localhost"}


def _extract_cookies(response) -> dict[str, SimpleCookie]:
    parsed: dict[str, SimpleCookie] = {}
    for header_val in response.headers.getlist("Set-Cookie"):
        c = SimpleCookie()
        c.load(header_val)
        for name in c:
            parsed[name] = c
    return parsed


def test_health_and_openapi_endpoints(client):
    live = client.get("/api/health/live")
    assert live.status_code == 200
    assert live.get_json()["data"]["status"] == "alive"

    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.get_json()["data"]["database"] == "ok"

    spec = client.get("/api/openapi.json")
    assert spec.status_code == 200
    spec_json = spec.get_json()
    assert spec_json["openapi"].startswith("3.0")
    assert "/api/auth/login" in spec_json["paths"]


def test_register_always_member_and_rejects_role_injection(client):
    # Attempting to pass role="admin" MUST fail with 422
    bad = client.post(
        "/api/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "Password123",
            "full_name": "Attacker",
            "role": "admin",
        },
    )
    assert bad.status_code == 422
    assert bad.get_json()["error"]["code"] == "VALIDATION_ERROR"

    # Valid registration creates member + sets Path=/api/auth cookies
    resp = client.post(
        "/api/auth/register",
        json={
            "email": "Yassin@Example.com",
            "password": "Password123",
            "full_name": "Yassin Osama",
        },
    )
    assert resp.status_code == 201
    body = resp.get_json()["data"]
    assert body["user"]["email"] == "yassin@example.com"
    assert body["user"]["role"] == "member"
    assert body["user"]["preferences"]["theme"] == "system"
    assert body["access_token"]

    cookies = _extract_cookies(resp)
    assert "refresh_token" in cookies
    assert "csrf_refresh_token" in cookies
    assert cookies["refresh_token"]["refresh_token"]["path"] == "/api/auth"
    assert cookies["refresh_token"]["refresh_token"]["httponly"] is True
    assert cookies["refresh_token"]["refresh_token"]["samesite"] == "Lax"

    # Duplicate email (case-insensitive) fails with 409
    dup = client.post(
        "/api/auth/register",
        json={
            "email": "YASSIN@example.com",
            "password": "Password123",
            "full_name": "Yassin 2",
        },
    )
    assert dup.status_code == 409
    assert dup.get_json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"


def test_login_me_refresh_rotation_reuse_detection_and_logout(app, client):
    reg = client.post(
        "/api/auth/register",
        json={"email": "flow@example.com", "password": "Password123", "full_name": "Flow User"},
    )
    assert reg.status_code == 201
    access_token = reg.get_json()["data"]["access_token"]
    cookies_1 = _extract_cookies(reg)
    raw_refresh_1 = cookies_1["refresh_token"]["refresh_token"].value
    csrf_1 = cookies_1["csrf_refresh_token"]["csrf_refresh_token"].value

    # /api/auth/me works with Bearer token
    me_ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_ok.status_code == 200
    assert me_ok.get_json()["data"]["email"] == "flow@example.com"

    # /api/auth/me rejects unauthenticated
    me_unauth = client.get("/api/auth/me")
    assert me_unauth.status_code == 401

    # Refresh WITHOUT Origin header MUST be rejected (403)
    no_origin = client.post("/api/auth/refresh", headers={"X-CSRF-TOKEN": csrf_1})
    assert no_origin.status_code == 403
    assert no_origin.get_json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"

    # Refresh WITH bad Origin header MUST be rejected (403)
    bad_origin = client.post(
        "/api/auth/refresh",
        headers={"Origin": "https://evil.attacker", "X-CSRF-TOKEN": csrf_1},
    )
    assert bad_origin.status_code == 403

    # Refresh WITHOUT X-CSRF-TOKEN MUST be rejected (401)
    no_csrf = client.post("/api/auth/refresh", headers=ORIGIN_HEADER)
    assert no_csrf.status_code == 401

    # Valid refresh succeeds and rotates token pair
    refreshed = client.post(
        "/api/auth/refresh",
        headers={**ORIGIN_HEADER, "X-CSRF-TOKEN": csrf_1},
    )
    assert refreshed.status_code == 200
    assert refreshed.get_json()["data"]["access_token"]

    cookies_2 = _extract_cookies(refreshed)
    csrf_2 = cookies_2["csrf_refresh_token"]["csrf_refresh_token"].value

    # Verify old token is revoked and linked to replacement in PostgreSQL
    with app.app_context():
        old_row = db.session.query(RefreshToken).filter_by(token_hash=sha256_hex(raw_refresh_1)).first()
        assert old_row is not None
        assert old_row.revoked_at is not None
        assert old_row.replaced_by_id is not None

    # Replay the old revoked refresh cookie -> triggers reuse detection & revokes ALL active sessions!
    client.set_cookie("refresh_token", raw_refresh_1, path="/api/auth")
    client.set_cookie("csrf_refresh_token", csrf_1, path="/api/auth")
    reused = client.post(
        "/api/auth/refresh",
        headers={**ORIGIN_HEADER, "X-CSRF-TOKEN": csrf_1},
    )
    assert reused.status_code == 401
    assert reused.get_json()["error"]["code"] == "REFRESH_TOKEN_REUSE"

    with app.app_context():
        active_count = db.session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count()
        assert active_count == 0

    # Login again and test clean logout
    logged_in = client.post(
        "/api/auth/login",
        json={"email": "flow@example.com", "password": "Password123"},
    )
    assert logged_in.status_code == 200
    csrf_3 = _extract_cookies(logged_in)["csrf_refresh_token"]["csrf_refresh_token"].value

    logged_out = client.post(
        "/api/auth/logout",
        headers={**ORIGIN_HEADER, "X-CSRF-TOKEN": csrf_3},
    )
    assert logged_out.status_code == 200
    with app.app_context():
        active_count = db.session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count()
        assert active_count == 0


def test_forgot_and_reset_password_flow(app, client, monkeypatch):
    captured_links: list[str] = []

    def _capture_mail(to_email, full_name, reset_url):
        captured_links.append(reset_url)

    monkeypatch.setattr("app.auth.services.send_password_reset_email", _capture_mail)

    client.post(
        "/api/auth/register",
        json={"email": "reset@example.com", "password": "OldPassword1", "full_name": "Reset User"},
    )

    # Unknown email still returns generic 200 (no enumeration)
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert len(captured_links) == 0

    # Known email creates hashed token and sends reset link
    known = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert known.status_code == 200
    assert len(captured_links) == 1
    raw_token = captured_links[0].split("token=")[1]

    with app.app_context():
        row = db.session.query(PasswordResetToken).filter_by(token_hash=sha256_hex(raw_token)).first()
        assert row is not None
        assert row.used_at is None

    # Complete reset -> revokes existing refresh tokens & updates password
    done = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword99"},
    )
    assert done.status_code == 200

    # Token cannot be reused
    again = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPass99"},
    )
    assert again.status_code == 422

    # Old password fails, new password succeeds, and prior refresh tokens were revoked
    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": "OldPassword1"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "reset@example.com", "password": "NewPassword99"}).status_code == 200


def test_cli_create_admin_and_seed_demo(app):
    runner = app.test_cli_runner()
    res = runner.invoke(
        args=["create-admin", "--email", "boss@taskflow.io", "--name", "Boss Admin", "--password", "AdminPass99"]
    )
    assert res.exit_code == 0
    assert "Workspace Admin created" in res.output

    with app.app_context():
        admin = db.session.query(User).filter_by(email="boss@taskflow.io").first()
        assert admin is not None
        assert admin.role == "admin"
        assert admin.preferences is not None

    # Duplicate email fails cleanly
    dup = runner.invoke(
        args=["create-admin", "--email", "boss@taskflow.io", "--name", "Boss 2", "--password", "AdminPass99"]
    )
    assert dup.exit_code != 0

    # seed-demo is idempotent
    s1 = runner.invoke(args=["seed-demo"])
    assert s1.exit_code == 0
    assert "4 new accounts created" in s1.output
    s2 = runner.invoke(args=["seed-demo"])
    assert s2.exit_code == 0
    assert "0 new accounts created" in s2.output
