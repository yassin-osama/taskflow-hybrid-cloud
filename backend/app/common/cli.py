from datetime import date, timedelta
import os

import click
from flask import Flask
from sqlalchemy import func

from app.activity.services import record_activity
from app.auth.schemas import validate_strong_password
from app.common.security import hash_password
from app.extensions import db
from app.notifications.services import dispatch_upcoming_deadlines, emit_notifications
from app.projects.models import Project, ProjectMember
from app.projects.services import DEFAULT_PROJECT_LABELS
from app.tasks.models import Task, TaskComment, TaskLabel, TaskLabelAssignment
from app.teams.models import Team, TeamMember
from app.users.models import User, UserPreference, utcnow


def register_cli_commands(app: Flask) -> None:
    @app.cli.command("create-admin")
    @click.option("--email", prompt="Admin email", help="Workspace admin email address.")
    @click.option("--name", prompt="Full name", help="Workspace admin full name.")
    @click.option(
        "--password",
        default=None,
        help="Admin password (omit to enter interactively or use INITIAL_ADMIN_PASSWORD).",
    )
    def create_admin(email: str, name: str, password: str | None) -> None:
        """Securely bootstrap a Workspace Admin account from the server CLI."""
        raw_password = password or os.getenv("INITIAL_ADMIN_PASSWORD")
        if not raw_password:
            raw_password = click.prompt("Admin password", hide_input=True, confirmation_prompt=True)

        try:
            validate_strong_password(raw_password)
        except Exception as err:
            raise click.ClickException(str(err)) from err

        normalized_email = email.strip().lower()
        existing = db.session.query(User).filter(func.lower(User.email) == normalized_email).first()
        if existing:
            raise click.ClickException(
                f"User with email '{normalized_email}' already exists (role={existing.role})."
            )

        admin = User(
            email=normalized_email,
            password_hash=hash_password(raw_password),
            full_name=name.strip(),
            role="admin",
            is_active=True,
        )
        db.session.add(admin)
        db.session.flush()
        db.session.add(UserPreference(user_id=admin.id))
        db.session.commit()
        click.echo(f"Workspace Admin created: {admin.email} (id={admin.id})")

    @app.cli.command("check-deadlines")
    @click.option("--hours", default=24, show_default=True, help="Lookahead window in hours.")
    def check_deadlines(hours: int) -> None:
        """Idempotently dispatch upcoming-deadline notifications for non-done tasks."""
        created = dispatch_upcoming_deadlines(window_hours=hours)
        click.echo(f"Deadline check complete: {created} new notification(s) created.")

    @app.cli.command("seed-demo")
    def seed_demo() -> None:
        """Idempotently seed demo-ready users, teams, projects, tasks, comments, and activity."""
        demo_users = [
            ("admin@taskflow.demo", "Admin1234!", "Workspace Admin", "admin", "Workspace Administrator"),
            ("pm@taskflow.demo", "Manager1234!", "Nour Hassan", "project_manager", "Engineering Manager"),
            ("member@taskflow.demo", "Member1234!", "Omar Khaled", "member", "Full-Stack Engineer"),
            ("designer@taskflow.demo", "Design1234!", "Salma Tarek", "member", "Senior Product Designer"),
        ]
        users_by_email: dict[str, User] = {}
        created_users = 0
        for email, pwd, full_name, role, title in demo_users:
            user = db.session.query(User).filter(func.lower(User.email) == email).first()
            if not user:
                user = User(
                    email=email,
                    password_hash=hash_password(pwd),
                    full_name=full_name,
                    role=role,
                    job_title=title,
                    is_active=True,
                )
                db.session.add(user)
                db.session.flush()
                db.session.add(UserPreference(user_id=user.id))
                created_users += 1
            users_by_email[email] = user

        admin = users_by_email["admin@taskflow.demo"]
        pm = users_by_email["pm@taskflow.demo"]
        member = users_by_email["member@taskflow.demo"]
        designer = users_by_email["designer@taskflow.demo"]

        # Seed demo teams & projects only if demo key 'TF' doesn't exist yet
        if not db.session.query(Project.id).filter_by(key="TF").first():
            now = utcnow()
            today = now.date()

            eng_team = Team(
                name="Core Engineering",
                description="Backend platform, APIs, database architecture, and DevOps.",
                created_by=pm.id,
            )
            design_team = Team(
                name="Product Design",
                description="Design system, UX flows, and interactive prototypes.",
                created_by=admin.id,
            )
            db.session.add_all([eng_team, design_team])
            db.session.flush()

            db.session.add_all(
                [
                    TeamMember(team_id=eng_team.id, user_id=pm.id, role="lead"),
                    TeamMember(team_id=eng_team.id, user_id=member.id, role="member"),
                    TeamMember(team_id=eng_team.id, user_id=admin.id, role="member"),
                    TeamMember(team_id=design_team.id, user_id=admin.id, role="lead"),
                    TeamMember(team_id=design_team.id, user_id=designer.id, role="member"),
                ]
            )

            p_core = Project(
                name="TaskFlow Platform v1",
                key="TF",
                description="Core SaaS workspace, Kanban engine, RBAC security, and live analytics.",
                team_id=eng_team.id,
                visibility="team",
                status="active",
                start_date=today - timedelta(days=14),
                due_date=today + timedelta(days=21),
                created_by=pm.id,
            )
            p_design = Project(
                name="Design System Refresh",
                key="DSGN",
                description="Indigo/Violet tokens, dark mode polish, and responsive Kanban cards.",
                team_id=design_team.id,
                visibility="team",
                status="active",
                start_date=today - timedelta(days=7),
                due_date=today + timedelta(days=14),
                created_by=admin.id,
            )
            p_sec = Project(
                name="Security Hardening Audit",
                key="SEC",
                description="Private penetration testing checklist and VM1/VM2 TLS verification.",
                team_id=None,
                visibility="private",
                status="planning",
                start_date=today,
                due_date=today + timedelta(days=30),
                created_by=admin.id,
            )
            db.session.add_all([p_core, p_design, p_sec])
            db.session.flush()

            db.session.add_all(
                [
                    ProjectMember(project_id=p_core.id, user_id=pm.id, role="project_manager"),
                    ProjectMember(project_id=p_core.id, user_id=member.id, role="member"),
                    ProjectMember(project_id=p_design.id, user_id=pm.id, role="project_manager"),
                    ProjectMember(project_id=p_design.id, user_id=designer.id, role="member"),
                    ProjectMember(project_id=p_sec.id, user_id=admin.id, role="project_manager"),
                ]
            )

            label_map: dict[tuple, TaskLabel] = {}
            for proj in (p_core, p_design, p_sec):
                for lname, lcolor in DEFAULT_PROJECT_LABELS:
                    lbl = TaskLabel(project_id=proj.id, name=lname, color=lcolor)
                    db.session.add(lbl)
                    db.session.flush()
                    label_map[(proj.key, lname)] = lbl

            # Operational tasks are assigned ONLY to Members (or left Unassigned for claiming);
            # Admins and Project Managers oversee, plan, and delegate rather than holding personal tasks.
            demo_tasks = [
                (p_core, "Set up PostgreSQL 16 schema & migrations", "done", "high", 0, member.id, now - timedelta(days=3), now - timedelta(days=4), ["Feature"]),
                (p_core, "Implement rotating JWT refresh & CSRF protection", "done", "urgent", 1, member.id, now - timedelta(days=1), now - timedelta(days=2), ["Feature"]),
                (p_core, "Build Kanban drag-and-drop column reordering", "in_progress", "high", 0, member.id, now + timedelta(hours=12), None, ["Feature", "Urgent"]),
                (p_core, "Fix overdue filter timezone edge case", "in_review", "medium", 0, member.id, now - timedelta(days=1), None, ["Bug"]),
                (p_core, "Add Kubernetes StatefulSet & Ingress manifests", "todo", "medium", 0, None, now + timedelta(days=5), None, ["Feature"]),
                (p_design, "Finalize Indigo/Violet color tokens & dark theme", "done", "high", 0, designer.id, now - timedelta(days=2), now - timedelta(days=2), ["Design"]),
                (p_design, "Design responsive Calendar & Analytics charts", "in_progress", "high", 0, designer.id, now + timedelta(days=3), None, ["Design"]),
                (p_sec, "Verify VM2 UFW firewall & hostssl pg_hba rules", "todo", "urgent", 0, None, now + timedelta(days=2), None, ["Urgent"]),
            ]

            for proj, title, status, prio, pos, assignee_id, due_dt, comp_dt, lbl_names in demo_tasks:
                t = Task(
                    project_id=proj.id,
                    title=title,
                    description=f"Seeded demo task for {proj.name}.",
                    status=status,
                    priority=prio,
                    position=pos,
                    assignee_id=assignee_id,
                    created_by=pm.id if proj.key == "TF" else admin.id,
                    due_date=due_dt,
                    completed_at=comp_dt,
                )
                db.session.add(t)
                db.session.flush()
                for lname in lbl_names:
                    db.session.add(TaskLabelAssignment(task_id=t.id, label_id=label_map[(proj.key, lname)].id))
                record_activity(
                    action="task.created",
                    entity_type="task",
                    entity_id=t.id,
                    project_id=proj.id,
                    task_id=t.id,
                    user_id=t.created_by,
                    metadata={"project_key": proj.key, "task_title": t.title, "status": t.status},
                )
                if title.startswith("Build Kanban"):
                    db.session.add(
                        TaskComment(
                            task_id=t.id,
                            user_id=pm.id,
                            content="Make sure column reindexing runs inside SELECT FOR UPDATE.",
                        )
                    )
                    emit_notifications(
                        recipient_ids={member.id},
                        notif_type="task_assigned",
                        title=f"Assigned to task: {t.title}",
                        message=f"{pm.full_name} assigned you to '{t.title}'.",
                        actor_id=pm.id,
                        entity_type="task",
                        entity_id=t.id,
                    )

        db.session.commit()
        click.echo(f"Demo seed complete ({created_users} new accounts created).")
