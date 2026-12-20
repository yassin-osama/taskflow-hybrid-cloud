from app.activity.models import ActivityLog
from app.extensions import db
from app.notifications.models import Notification


def _login_headers(client, email: str, password: str = "Password123") -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.get_json()['data']['access_token']}"}


def test_projects_visibility_labels_and_audit_retention(app, client, create_user):
    admin = create_user("adm@p.test", role="admin")
    pm = create_user("pm@p.test", role="project_manager")
    m1 = create_user("m1@p.test", role="member")
    outsider = create_user("out@p.test", role="member")

    adm_h = _login_headers(client, admin.email)
    pm_h = _login_headers(client, pm.email)
    m1_h = _login_headers(client, m1.email)
    out_h = _login_headers(client, outsider.email)

    # Create private project -> seeds 4 starter labels
    p_res = client.post(
        "/api/projects",
        json={"name": "Core Platform", "key": "core1", "visibility": "private", "start_date": "2026-01-01", "due_date": "2026-12-31"},
        headers=pm_h,
    )
    assert p_res.status_code == 201
    proj = p_res.get_json()["data"]
    assert proj["key"] == "CORE1"
    assert len(proj["labels"]) == 4
    pid = proj["id"]

    # Outsider gets 404 on private project (no existence leakage)
    assert client.get(f"/api/projects/{pid}", headers=out_h).status_code == 404

    # Add m1 -> creates project_invitation notification
    add_m = client.post(f"/api/projects/{pid}/members", json={"user_id": str(m1.id), "role": "member"}, headers=pm_h)
    assert add_m.status_code == 201
    assert client.get(f"/api/projects/{pid}", headers=m1_h).status_code == 200

    # m1 cannot create labels or delete project
    assert client.post(f"/api/projects/{pid}/labels", json={"name": "Ops", "color": "#10B981"}, headers=m1_h).status_code == 403
    assert client.delete(f"/api/projects/{pid}", headers=m1_h).status_code == 403

    # Verify notification arrived for m1
    notifs = client.get("/api/notifications", headers=m1_h).get_json()
    assert notifs["meta"]["unread_count"] == 1
    assert notifs["data"][0]["type"] == "project_invitation"

    # Delete project -> audit history survives with project_id=NULL & project.deleted snapshot
    assert client.delete(f"/api/projects/{pid}", headers=pm_h).status_code == 200

    # Member cannot query include_deleted=true; Admin can!
    assert client.get("/api/activity?include_deleted=true", headers=m1_h).status_code == 403
    audit = client.get("/api/activity?include_deleted=true", headers=adm_h)
    assert audit.status_code == 200
    actions = [row["action"] for row in audit.get_json()["data"]]
    assert "project.deleted" in actions
    assert "project.created" in actions

    with app.app_context():
        assert db.session.query(ActivityLog).filter_by(action="project.deleted").count() == 1


def test_admin_creates_project_with_pm_only_and_full_notification_chain(client, create_user):
    admin = create_user("adm@chain.test", role="admin", full_name="Boss Admin")
    pm = create_user("pm@chain.test", role="project_manager", full_name="Lead PM")
    dev = create_user("dev@chain.test", role="member", full_name="Dev Member")

    adm_h = _login_headers(client, admin.email)
    pm_h = _login_headers(client, pm.email)
    dev_h = _login_headers(client, dev.email)

    # 1. Admin creates project and assigns PM directly -> PM gets project_invitation notification
    p_res = client.post(
        "/api/projects",
        json={"name": "Chain Project", "key": "CHN1", "project_manager_id": str(pm.id)},
        headers=adm_h,
    )
    assert p_res.status_code == 201
    pid = p_res.get_json()["data"]["id"]

    pm_notifs = client.get("/api/notifications", headers=pm_h).get_json()
    assert pm_notifs["meta"]["unread_count"] == 1
    assert pm_notifs["data"][0]["type"] == "project_invitation"

    # 2. Admin CANNOT add regular Member or create tasks (delegated strictly to PM)
    assert client.post(f"/api/projects/{pid}/members", json={"user_id": str(dev.id), "role": "member"}, headers=adm_h).status_code == 403
    assert client.post("/api/tasks", json={"project_id": pid, "title": "Admin Task"}, headers=adm_h).status_code == 403

    # 3. PM adds Dev Member -> Dev gets project_invitation notification
    assert client.post(f"/api/projects/{pid}/members", json={"user_id": str(dev.id), "role": "member"}, headers=pm_h).status_code == 201
    # 4. PM creates and assigns task to Dev -> Dev gets task_assigned notification
    t_res = client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Build Auth UI", "assignee_id": str(dev.id)},
        headers=pm_h,
    )
    assert t_res.status_code == 201
    tid = t_res.get_json()["data"]["id"]

    dev_types = [n["type"] for n in client.get("/api/notifications", headers=dev_h).get_json()["data"]]
    assert "project_invitation" in dev_types
    assert "task_assigned" in dev_types

    # 5. Dev moves task to in_progress & comments -> PM gets task_status_changed & comment_added!
    assert client.patch(f"/api/tasks/{tid}/status", json={"status": "in_progress"}, headers=dev_h).status_code == 200
    assert client.post(f"/api/tasks/{tid}/comments", json={"content": "Started working on this!"}, headers=dev_h).status_code == 201

    pm_types = [n["type"] for n in client.get("/api/notifications", headers=pm_h).get_json()["data"]]
    assert "task_status_changed" in pm_types
    assert "comment_added" in pm_types


def test_tasks_kanban_claim_field_rbac_and_comments(app, client, create_user):
    pm = create_user("pm@k.test", role="project_manager")
    m1 = create_user("m1@k.test", role="member")
    m2 = create_user("m2@k.test", role="member")

    pm_h = _login_headers(client, pm.email)
    m1_h = _login_headers(client, m1.email)
    m2_h = _login_headers(client, m2.email)

    proj = client.post("/api/projects", json={"name": "Kanban App", "key": "KANB"}, headers=pm_h).get_json()["data"]
    pid = proj["id"]
    label_id = proj["labels"][0]["id"]

    other_proj = client.post("/api/projects", json={"name": "Other", "key": "OTH"}, headers=pm_h).get_json()["data"]
    other_label_id = other_proj["labels"][0]["id"]

    client.post(f"/api/projects/{pid}/members", json={"user_id": str(m1.id), "role": "member"}, headers=pm_h)
    client.post(f"/api/projects/{pid}/members", json={"user_id": str(m2.id), "role": "member"}, headers=pm_h)

    # Cross-project label assignment rejected 422
    bad_lbl = client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Bad label", "label_ids": [other_label_id]},
        headers=pm_h,
    )
    assert bad_lbl.status_code == 422

    # Assigning a task to a Project Manager or Admin MUST be rejected 422 (Members execute tasks)
    assign_pm = client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Not for PM", "assignee_id": str(pm.id)},
        headers=pm_h,
    )
    assert assign_pm.status_code == 422

    # PM creates 2 unassigned tasks in 'todo'
    t1 = client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Task One", "priority": "high", "label_ids": [label_id]},
        headers=pm_h,
    ).get_json()["data"]
    t2 = client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Task Two", "priority": "medium"},
        headers=pm_h,
    ).get_json()["data"]
    assert t1["position"] == 0
    assert t2["position"] == 1

    # m1 CANNOT move or edit PM-created unassigned task before claiming it
    assert client.patch(f"/api/tasks/{t1['id']}/status", json={"status": "in_progress"}, headers=m1_h).status_code == 403
    assert client.put(f"/api/tasks/{t1['id']}", json={"title": "Hijack"}, headers=m1_h).status_code == 403

    # m1 claims t1 -> succeeds; m2 claiming same task gets 409 Conflict
    claimed = client.post(f"/api/tasks/{t1['id']}/claim", headers=m1_h)
    assert claimed.status_code == 200
    assert claimed.get_json()["data"]["assignee_id"] == str(m1.id)
    assert client.post(f"/api/tasks/{t1['id']}/claim", headers=m2_h).status_code == 409

    # Now m1 can edit title & move t1 to 'done', but CANNOT reassign t1 to m2
    assert client.put(f"/api/tasks/{t1['id']}", json={"assignee_id": str(m2.id)}, headers=m1_h).status_code == 403
    moved = client.patch(f"/api/tasks/{t1['id']}/status", json={"status": "done", "position": 0}, headers=m1_h)
    assert moved.status_code == 200
    assert moved.get_json()["data"]["status"] == "done"
    assert moved.get_json()["data"]["completed_at"] is not None

    # Live project progress updates to 50.0% (1 of 2 tasks done)
    p_after = client.get(f"/api/projects/{pid}", headers=pm_h).get_json()["data"]
    assert p_after["progress_percent"] == 50.0

    # Remaining 'todo' task reindexed to position 0
    t2_after = client.get(f"/api/tasks/{t2['id']}", headers=pm_h).get_json()["data"]
    assert t2_after["position"] == 0

    # Comment workflow + comment_added notification (actor excluded!)
    c_res = client.post(f"/api/tasks/{t1['id']}/comments", json={"content": "Looks great!"}, headers=m2_h)
    assert c_res.status_code == 201
    cid = c_res.get_json()["data"]["id"]

    # m1 cannot edit m2's comment; PM can delete it
    assert client.put(f"/api/tasks/{t1['id']}/comments/{cid}", json={"content": "Edited"}, headers=m1_h).status_code == 403
    assert client.put(f"/api/tasks/{t1['id']}/comments/{cid}", json={"content": "Updated by author"}, headers=m2_h).status_code == 200
    assert client.delete(f"/api/tasks/{t1['id']}/comments/{cid}", headers=pm_h).status_code == 200

    with app.app_context():
        # m1 (assignee) got comment_added; m2 (comment author) did NOT notify self
        m1_comment_notifs = db.session.query(Notification).filter_by(user_id=m1.id, type="comment_added").count()
        m2_comment_notifs = db.session.query(Notification).filter_by(user_id=m2.id, type="comment_added").count()
        assert m1_comment_notifs == 1
        assert m2_comment_notifs == 0
