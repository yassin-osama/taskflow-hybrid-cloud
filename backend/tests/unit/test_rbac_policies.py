import pytest

from app.common.errors import ForbiddenError, NotFoundError
from app.common.permissions import (
    assert_can_create_task,
    assert_can_delete_task,
    assert_can_edit_task,
    assert_can_move_task_status,
    has_project_access,
    is_project_manager,
    require_project_access,
    require_project_manager,
)
from app.extensions import db
from app.projects.models import Project, ProjectMember
from app.tasks.models import Task
from app.teams.models import Team, TeamMember


def test_project_visibility_and_role_precedence(app, create_user):
    with app.app_context():
        admin = create_user("admin@tf.test", role="admin")
        pm = create_user("pm@tf.test", role="project_manager")
        team_lead = create_user("lead@tf.test", role="member")
        teammate = create_user("mate@tf.test", role="member")
        outsider = create_user("out@tf.test", role="member")

        team = Team(name="Alpha", created_by=pm.id)
        db.session.add(team)
        db.session.flush()
        db.session.add(TeamMember(team_id=team.id, user_id=team_lead.id, role="lead"))
        db.session.add(TeamMember(team_id=team.id, user_id=teammate.id, role="member"))

        private_proj = Project(name="Secret", key="SEC", team_id=team.id, visibility="private", created_by=pm.id)
        team_proj = Project(name="Shared", key="SHR", team_id=team.id, visibility="team", created_by=pm.id)
        db.session.add_all([private_proj, team_proj])
        db.session.flush()

        db.session.add(ProjectMember(project_id=private_proj.id, user_id=pm.id, role="project_manager"))
        db.session.add(ProjectMember(project_id=team_proj.id, user_id=pm.id, role="project_manager"))
        db.session.commit()

        # Private project: Admin & explicit PM allowed; team members & outsiders get 404 (no existence leak)
        assert has_project_access(admin, private_proj) is True
        assert has_project_access(pm, private_proj) is True
        assert has_project_access(teammate, private_proj) is False
        with pytest.raises(NotFoundError):
            require_project_access(teammate, private_proj)
        with pytest.raises(NotFoundError):
            require_project_access(outsider, private_proj)

        # Team-visible project: team members get implicit participant access, NOT PM privileges
        assert has_project_access(teammate, team_proj) is True
        assert has_project_access(team_lead, team_proj) is True
        assert is_project_manager(team_lead, team_proj) is False
        assert is_project_manager(pm, team_proj) is True
        assert is_project_manager(admin, team_proj) is True
        with pytest.raises(ForbiddenError):
            require_project_manager(team_lead, team_proj)
        with pytest.raises(ForbiddenError):
            require_project_access(outsider, team_proj)


def test_task_rbac_field_level_and_unassigned_claim_policy(app, create_user):
    with app.app_context():
        pm = create_user("pm2@tf.test", role="project_manager")
        m1 = create_user("m1@tf.test", role="member")
        m2 = create_user("m2@tf.test", role="member")

        proj = Project(name="Board", key="BRD", visibility="private", created_by=pm.id)
        db.session.add(proj)
        db.session.flush()
        db.session.add_all(
            [
                ProjectMember(project_id=proj.id, user_id=pm.id, role="project_manager"),
                ProjectMember(project_id=proj.id, user_id=m1.id, role="member"),
                ProjectMember(project_id=proj.id, user_id=m2.id, role="member"),
            ]
        )

        unassigned_by_pm = Task(project_id=proj.id, title="PM Unassigned", created_by=pm.id, assignee_id=None)
        unassigned_by_m1 = Task(project_id=proj.id, title="M1 Unassigned", created_by=m1.id, assignee_id=None)
        assigned_to_m1 = Task(project_id=proj.id, title="M1 Assigned", created_by=pm.id, assignee_id=m1.id)
        db.session.add_all([unassigned_by_pm, unassigned_by_m1, assigned_to_m1])
        db.session.commit()

        # Only PM / Admin can create tasks; regular Member cannot create project tasks
        assert_can_create_task(pm, proj, None)
        assert_can_create_task(pm, proj, m1.id)
        with pytest.raises(ForbiddenError):
            assert_can_create_task(m1, proj, None)
        with pytest.raises(ForbiddenError):
            assert_can_create_task(m1, proj, m2.id)

        # Unassigned task created by PM: m1 MUST claim before editing or moving
        with pytest.raises(ForbiddenError) as move_err:
            assert_can_move_task_status(m1, unassigned_by_pm)
        assert move_err.value.code == "TASK_CLAIM_REQUIRED"
        with pytest.raises(ForbiddenError) as edit_err:
            assert_can_edit_task(m1, unassigned_by_pm, {"title": "New"})
        assert edit_err.value.code == "TASK_CLAIM_REQUIRED"

        # Own unassigned task created by m1: m1 CAN edit, move, and delete
        assert_can_move_task_status(m1, unassigned_by_m1)
        assert_can_edit_task(m1, unassigned_by_m1, {"title": "Updated"})
        assert_can_delete_task(m1, unassigned_by_m1)

        # Assigned task to m1: m1 can edit fields and self-unassign, CANNOT reassign to m2 or delete PM-created task
        assert_can_edit_task(m1, assigned_to_m1, {"title": "Done soon", "assignee_id": None})
        assert_can_move_task_status(m1, assigned_to_m1)
        with pytest.raises(ForbiddenError):
            assert_can_edit_task(m1, assigned_to_m1, {"assignee_id": m2.id})
        with pytest.raises(ForbiddenError):
            assert_can_delete_task(m1, assigned_to_m1)

        # PM can edit, reassign, move, and delete any task
        assert_can_edit_task(pm, assigned_to_m1, {"assignee_id": m2.id})
        assert_can_move_task_status(pm, unassigned_by_pm)
        assert_can_delete_task(pm, assigned_to_m1)
