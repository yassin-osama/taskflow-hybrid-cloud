from app.activity.models import ActivityLog
from app.extensions import db
from app.projects.models import Project, ProjectMember


def _login_headers(client, email: str, password: str = "Password123") -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.get_json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_users_profile_preferences_password_and_admin_role(client, create_user):
    admin = create_user("admin@u.test", role="admin", full_name="Admin One")
    member = create_user("member@u.test", role="member", full_name="Member One")

    m_headers = _login_headers(client, member.email)
    a_headers = _login_headers(client, admin.email)

    # User directory search
    res = client.get("/api/users?search=Member", headers=m_headers)
    assert res.status_code == 200
    assert len(res.get_json()["data"]) == 1

    # Profile update rejects non-HTTPS avatar URL
    bad_avatar = client.patch("/api/users/me", json={"avatar_url": "http://insecure.example/a.png"}, headers=m_headers)
    assert bad_avatar.status_code == 422

    # Valid profile & preferences update
    ok_prof = client.patch(
        "/api/users/me",
        json={"full_name": "Member Updated", "job_title": "Engineer", "avatar_url": "https://cdn.example/a.png"},
        headers=m_headers,
    )
    assert ok_prof.status_code == 200
    assert ok_prof.get_json()["data"]["full_name"] == "Member Updated"

    ok_prefs = client.patch(
        "/api/users/me/preferences",
        json={"theme": "dark", "notify_comment_added": False},
        headers=m_headers,
    )
    assert ok_prefs.status_code == 200
    assert ok_prefs.get_json()["data"]["theme"] == "dark"
    assert ok_prefs.get_json()["data"]["notify_comment_added"] is False

    # Password change works and invalidates old password
    pw_res = client.put(
        "/api/users/me/password",
        json={"current_password": "Password123", "new_password": "NewPassword99"},
        headers=m_headers,
    )
    assert pw_res.status_code == 200
    assert client.post("/api/auth/login", json={"email": member.email, "password": "Password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": member.email, "password": "NewPassword99"}).status_code == 200

    # Non-admin cannot change roles; Admin cannot demote last active admin
    assert client.patch(f"/api/users/{member.id}/role", json={"role": "admin"}, headers=m_headers).status_code == 403
    assert client.patch(f"/api/users/{admin.id}/role", json={"role": "member"}, headers=a_headers).status_code == 403

    # Admin promotes member to project_manager
    promoted = client.patch(f"/api/users/{member.id}/role", json={"role": "project_manager"}, headers=a_headers)
    assert promoted.status_code == 200
    assert promoted.get_json()["data"]["role"] == "project_manager"


def test_teams_crud_and_transactional_detach_delete(app, client, create_user):
    pm = create_user("pm@t.test", role="project_manager", full_name="PM Lead")
    dev = create_user("dev@t.test", role="member", full_name="Dev Member")

    pm_h = _login_headers(client, pm.email)
    dev_h = _login_headers(client, dev.email)

    # Regular member cannot create team
    assert client.post("/api/teams", json={"name": "Blocked Team"}, headers=dev_h).status_code == 403

    # PM creates team
    created = client.post("/api/teams", json={"name": "Backend Squad", "description": "APIs"}, headers=pm_h)
    assert created.status_code == 201
    team_id = created.get_json()["data"]["id"]

    # Case-insensitive duplicate team name fails 409
    assert client.post("/api/teams", json={"name": "  backend squad "}, headers=pm_h).status_code == 409

    # Add dev to team
    added = client.post(f"/api/teams/{team_id}/members", json={"user_id": str(dev.id), "role": "member"}, headers=pm_h)
    assert added.status_code == 201

    # Link a team-visible project to this team
    proj_res = client.post(
        "/api/projects",
        json={"name": "Team API", "key": "TAPI", "team_id": team_id, "visibility": "team"},
        headers=pm_h,
    )
    assert proj_res.status_code == 201
    proj_id = proj_res.get_json()["data"]["id"]

    # Dev implicitly has access while on team
    assert client.get(f"/api/projects/{proj_id}", headers=dev_h).status_code == 200

    # Delete team -> atomically converts project to private + team_id=NULL + logs audit + succeeds!
    deleted = client.delete(f"/api/teams/{team_id}", headers=pm_h)
    assert deleted.status_code == 200
    assert deleted.get_json()["data"]["detached_projects"] == 1

    with app.app_context():
        proj = db.session.get(Project, proj_id)
        assert proj is not None
        assert proj.team_id is None
        assert proj.visibility == "private"
        # At least one explicit PM still exists on detached project
        pm_count = db.session.query(ProjectMember).filter_by(project_id=proj.id, role="project_manager").count()
        assert pm_count >= 1
        actions = {row.action for row in db.session.query(ActivityLog).all()}
        assert "project.detached_from_team" in actions
        assert "team.deleted" in actions

    # Dev loses implicit access because project is now private
    assert client.get(f"/api/projects/{proj_id}", headers=dev_h).status_code == 404


def test_admin_creates_user_directly_and_user_can_login(app, client, create_user):
    admin = create_user("admin@create.test", role="admin", full_name="Workspace Admin")
    pm = create_user("pm@create.test", role="project_manager", full_name="Workspace PM")
    member = create_user("mem@create.test", role="member", full_name="Workspace Member")

    a_h = _login_headers(client, admin.email)
    pm_h = _login_headers(client, pm.email)
    m_h = _login_headers(client, member.email)

    payload = {
        "full_name": "Omar Developer",
        "email": "Omar.Dev@Example.com",
        "password": "DevPass2026!",
        "role": "member",
        "job_title": "Backend Engineer",
    }

    # Non-admins cannot create users via POST /api/users
    assert client.post("/api/users", json=payload, headers=pm_h).status_code == 403
    assert client.post("/api/users", json=payload, headers=m_h).status_code == 403

    # Admin creates member directly
    created = client.post("/api/users", json=payload, headers=a_h)
    assert created.status_code == 201
    data = created.get_json()["data"]
    assert data["email"] == "omar.dev@example.com"
    assert data["full_name"] == "Omar Developer"
    assert data["role"] == "member"
    assert data["job_title"] == "Backend Engineer"

    # Case-insensitive duplicate email rejected with 409
    dup = client.post("/api/users", json=payload, headers=a_h)
    assert dup.status_code == 409

    # Created user can immediately log in with the assigned credentials
    login_res = client.post(
        "/api/auth/login",
        json={"email": "omar.dev@example.com", "password": "DevPass2026!"},
    )
    assert login_res.status_code == 200
    assert login_res.get_json()["data"]["user"]["email"] == "omar.dev@example.com"

    # Immutable audit log recorded
    with app.app_context():
        actions = {row.action for row in db.session.query(ActivityLog).all()}
        assert "user.created" in actions
