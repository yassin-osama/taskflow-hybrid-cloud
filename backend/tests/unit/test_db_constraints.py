from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.activity.models import ActivityLog
from app.extensions import db
from app.notifications.models import Notification
from app.projects.models import Project
from app.tasks.models import Task
from app.teams.models import Team
from app.users.models import User


def test_case_insensitive_unique_email_and_team_name(app, create_user):
    with app.app_context():
        user = create_user("Alice@Example.com")
        dup = User(email="ALICE@example.com", password_hash="x", full_name="Dup")
        db.session.add(dup)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        t1 = Team(name="Core Engineering", created_by=user.id)
        db.session.add(t1)
        db.session.commit()

        t2 = Team(name="  core engineering  ", created_by=user.id)
        db.session.add(t2)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_project_visibility_and_date_check_constraints(app, create_user):
    with app.app_context():
        user = create_user("pm@example.com", role="project_manager")

        # visibility='team' with team_id=None MUST fail DB CHECK constraint
        bad_vis = Project(name="Bad Vis", key="BV1", visibility="team", team_id=None, created_by=user.id)
        db.session.add(bad_vis)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        # due_date < start_date MUST fail DB CHECK constraint
        bad_dates = Project(
            name="Bad Dates",
            key="BD1",
            visibility="private",
            start_date=date(2026, 6, 10),
            due_date=date(2026, 6, 1),
            created_by=user.id,
        )
        db.session.add(bad_dates)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        # lowercase key MUST fail DB regex CHECK constraint
        bad_key = Project(name="Lower Key", key="tf1", visibility="private", created_by=user.id)
        db.session.add(bad_key)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_team_delete_restricted_when_projects_attached(app, create_user):
    with app.app_context():
        user = create_user("lead@example.com", role="project_manager")
        team = Team(name="Platform Team", created_by=user.id)
        db.session.add(team)
        db.session.flush()

        project = Project(
            name="Platform API",
            key="PLAT",
            team_id=team.id,
            visibility="team",
            created_by=user.id,
        )
        db.session.add(project)
        db.session.commit()

        # Raw team deletion MUST be blocked by ON DELETE RESTRICT
        db.session.delete(team)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_activity_logs_preserved_when_project_or_task_deleted(app, create_user):
    with app.app_context():
        user = create_user("admin@example.com", role="admin")
        project = Project(name="Audit Project", key="AUD1", visibility="private", created_by=user.id)
        db.session.add(project)
        db.session.flush()

        task = Task(project_id=project.id, title="Initial Task", created_by=user.id)
        db.session.add(task)
        db.session.flush()

        log = ActivityLog(
            project_id=project.id,
            task_id=task.id,
            user_id=user.id,
            action="task.created",
            entity_type="task",
            entity_id=task.id,
            event_metadata={"project_key": "AUD1", "task_title": "Initial Task"},
        )
        db.session.add(log)
        db.session.commit()
        log_id = log.id

        # Hard-delete the project (cascades task) -> activity_logs row MUST survive with NULL FKs
        db.session.delete(project)
        db.session.commit()

        preserved = db.session.get(ActivityLog, log_id)
        assert preserved is not None
        assert preserved.project_id is None
        assert preserved.task_id is None
        assert preserved.event_metadata["project_key"] == "AUD1"


def test_notification_dedupe_key_partial_unique_index(app, create_user):
    with app.app_context():
        user = create_user("notify@example.com")

        # Multiple notifications with dedupe_key=None are allowed
        db.session.add(Notification(user_id=user.id, type="task_assigned", title="T1", message="M1", dedupe_key=None))
        db.session.add(Notification(user_id=user.id, type="task_assigned", title="T2", message="M2", dedupe_key=None))
        db.session.commit()

        # Duplicate non-null dedupe_key MUST fail
        key = f"deadline_upcoming:task1:{user.id}:2026-12-20T10:00"
        db.session.add(
            Notification(user_id=user.id, type="deadline_upcoming", title="Due", message="Soon", dedupe_key=key)
        )
        db.session.commit()

        db.session.add(
            Notification(user_id=user.id, type="deadline_upcoming", title="Due", message="Soon", dedupe_key=key)
        )
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
