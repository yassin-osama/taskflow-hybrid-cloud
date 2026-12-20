import pytest
from flask_migrate import upgrade as alembic_upgrade
from sqlalchemy import text

from app import create_app
from app.common.security import hash_password
from app.extensions import db
from app.users.models import User, UserPreference

ALL_TABLES = [
    "task_label_assignments",
    "task_comments",
    "task_labels",
    "activity_logs",
    "notifications",
    "tasks",
    "project_members",
    "projects",
    "team_members",
    "teams",
    "refresh_tokens",
    "password_reset_tokens",
    "user_preferences",
    "users",
]


@pytest.fixture(scope="session")
def app():
    application = create_app("testing")
    with application.app_context():
        alembic_upgrade()
    yield application


@pytest.fixture(autouse=True)
def clean_db(app):
    yield
    with app.app_context():
        db.session.rollback()
        table_list = ", ".join(ALL_TABLES)
        db.session.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE"))
        db.session.commit()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def create_user(app):
    def _create(
        email: str,
        password: str = "Password123",
        full_name: str = "Test User",
        role: str = "member",
        is_active: bool = True,
    ) -> User:
        with app.app_context():
            user = User(
                email=email.lower(),
                password_hash=hash_password(password),
                full_name=full_name,
                role=role,
                is_active=is_active,
            )
            db.session.add(user)
            db.session.flush()
            db.session.add(UserPreference(user_id=user.id))
            db.session.commit()
            # Ensure attributes (id, email, role) stay readable outside app_context
            _ = (user.id, user.email, user.full_name, user.role, user.is_active)
            db.session.expunge(user)
            return user

    return _create
