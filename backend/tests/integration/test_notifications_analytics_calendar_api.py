from datetime import timedelta

from app.users.models import utcnow


def _login_headers(client, email: str, password: str = "Password123") -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.get_json()['data']['access_token']}"}


def test_deadline_idempotency_notifications_analytics_calendar_and_search(app, client, create_user):
    pm = create_user("pm@an.test", role="project_manager", full_name="PM Analytics")
    dev = create_user("dev@an.test", role="member", full_name="Dev Analytics")
    outsider = create_user("out@an.test", role="member", full_name="Outsider")

    pm_h = _login_headers(client, pm.email)
    dev_h = _login_headers(client, dev.email)
    out_h = _login_headers(client, outsider.email)

    proj = client.post(
        "/api/projects",
        json={"name": "Analytics Engine", "key": "ANLY", "visibility": "private"},
        headers=pm_h,
    ).get_json()["data"]
    pid = proj["id"]
    client.post(f"/api/projects/{pid}/members", json={"user_id": str(dev.id), "role": "member"}, headers=pm_h)

    now = utcnow()
    # 1) Done task
    client.post(
        "/api/tasks",
        json={"project_id": pid, "title": "Shipped feature", "status": "done", "priority": "high", "assignee_id": str(dev.id)},
        headers=pm_h,
    )
    # 2) Upcoming deadline task (due in 6 hours)
    upcoming = client.post(
        "/api/tasks",
        json={
            "project_id": pid,
            "title": "Due very soon",
            "status": "in_progress",
            "priority": "urgent",
            "assignee_id": str(dev.id),
            "due_date": (now + timedelta(hours=6)).isoformat(),
        },
        headers=pm_h,
    ).get_json()["data"]
    # 3) Overdue task (due 2 days ago)
    client.post(
        "/api/tasks",
        json={
            "project_id": pid,
            "title": "Overdue bug",
            "status": "todo",
            "priority": "high",
            "assignee_id": str(dev.id),
            "due_date": (now - timedelta(days=2)).isoformat(),
        },
        headers=pm_h,
    )

    # Run `flask check-deadlines` TWICE -> first creates 1 notification, second creates 0 (idempotent!)
    runner = app.test_cli_runner()
    r1 = runner.invoke(args=["check-deadlines"])
    assert r1.exit_code == 0
    assert "1 new notification(s)" in r1.output

    r2 = runner.invoke(args=["check-deadlines"])
    assert r2.exit_code == 0
    assert "0 new notification(s)" in r2.output

    # Rescheduling due_date by +4 hours naturally triggers a fresh notification on next check
    client.put(
        f"/api/tasks/{upcoming['id']}",
        json={"due_date": (now + timedelta(hours=10)).isoformat()},
        headers=pm_h,
    )
    r3 = runner.invoke(args=["check-deadlines"])
    assert r3.exit_code == 0
    assert "1 new notification(s)" in r3.output

    # Mark single & all notifications read
    notifs = client.get("/api/notifications?unread_only=true", headers=dev_h).get_json()
    assert notifs["meta"]["unread_count"] >= 2
    first_id = notifs["data"][0]["id"]
    assert client.patch(f"/api/notifications/{first_id}/read", headers=dev_h).status_code == 200
    assert client.patch("/api/notifications/read-all", headers=dev_h).status_code == 200
    assert client.get("/api/notifications", headers=dev_h).get_json()["meta"]["unread_count"] == 0

    # Live Dashboard Analytics
    dash = client.get("/api/analytics/dashboard", headers=dev_h).get_json()["data"]
    assert dash["summary"]["total_projects"] == 1
    assert dash["summary"]["total_tasks"] == 3
    assert dash["summary"]["completed_tasks"] == 1
    assert dash["summary"]["pending_tasks"] == 2
    assert dash["summary"]["overdue_tasks"] == 1
    assert len(dash["upcoming_deadlines"]) == 1

    # Outsider sees 0 projects & 0 tasks in dashboard and search
    out_dash = client.get("/api/analytics/dashboard", headers=out_h).get_json()["data"]
    assert out_dash["summary"]["total_projects"] == 0
    assert out_dash["summary"]["total_tasks"] == 0

    # Live Project Analytics & Overview Analytics
    p_an = client.get(f"/api/analytics/projects/{pid}", headers=pm_h).get_json()["data"]
    assert p_an["summary"]["completion_percentage"] == 33.3
    assert p_an["tasks_by_status"]["done"] == 1
    assert p_an["tasks_by_priority"]["urgent"] == 1
    assert len(p_an["member_workload"]) == 1

    ov = client.get("/api/analytics/overview?days=14", headers=pm_h).get_json()["data"]
    assert len(ov["completion_trend"]) == 14
    assert ov["summary"]["overdue_tasks"] == 1
    assert len(ov["overdue_list"]) == 1

    # Regular Member cannot access workspace Analytics overview (Admin & PM only)
    assert client.get("/api/analytics/overview?days=14", headers=dev_h).status_code == 403

    # Calendar & Global Search
    start_s = (now - timedelta(days=5)).date().isoformat()
    end_s = (now + timedelta(days=5)).date().isoformat()
    cal = client.get(f"/api/calendar?start={start_s}&end={end_s}", headers=dev_h).get_json()["data"]
    assert len(cal["tasks"]) == 2

    s_ok = client.get("/api/search?q=Analytics", headers=dev_h).get_json()["data"]
    assert len(s_ok["projects"]) == 1
    s_out = client.get("/api/search?q=Analytics", headers=out_h).get_json()["data"]
    assert len(s_out["projects"]) == 0
