import functools
import itertools
import os
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text

from app.core.config import REPO_ROOT, settings
from app.core.database import SessionLocal, engine
from app.main import app
from app.middleware.http import limiter
from app.models import AuditLog, Institution, SecurityEvent, User
from app.schemas.identity import UserCreate
from app.services import users

PASSWORD = "violet tractor umbrella 9"
_n = itertools.count(1)
# Every test creates five accounts with the same password. Hash it once; signing in still verifies for real.
users.hash_password = functools.lru_cache(users.hash_password)
ALEMBIC = Config(REPO_ROOT / "backend" / "alembic.ini")


# A second test run can use its own schema, so that two halves of the suite can run side by side.
SCHEMA = os.getenv("TEST_SCHEMA", "public")
assert SCHEMA.isidentifier()


@event.listens_for(engine, "connect")
def _use_schema(connection, _record):
    connection.cursor().execute(f"SET search_path TO {SCHEMA}")
    connection.commit()


@pytest.fixture(scope="session", autouse=True)
def database():
    """Rebuild the test database from the real migrations. Refuses any other database."""
    assert settings.db_name.endswith("_test")
    with engine.begin() as con:
        con.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        con.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    command.upgrade(ALEMBIC, "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _fresh_limits():
    limiter.reset()


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def world(db):
    """Two institutions and one user per role, with unique names for each test."""
    n = next(_n)
    a, b = (Institution(name=f"Inst {x}{n}", aicte_code=f"T-{x}{n}", state="S", city="C",
                        contact_email=f"{x}{n}@example.com") for x in "AB")
    db.add_all([a, b])
    db.commit()

    def make(name, role, inst=None):
        return users.create(db, None, UserCreate(email=f"{name}{n}@example.com", full_name=name, role=role,
                                                 institution_id=inst.id if inst else None), PASSWORD)[0]
    return SimpleNamespace(
        n=n, a=a, b=b, a_admin=make("aadmin", "institution_admin", a), b_admin=make("badmin", "institution_admin", b),
        officer=make("officer", "verification_officer"), root=make("root", "super_admin"),
        bank=make("bank", "bank_verifier"))


def sign_in(client, user, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": user.email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def events(db, event_type, user=None):
    stmt = select(SecurityEvent).where(SecurityEvent.event_type == event_type)
    return db.scalars(stmt.where(SecurityEvent.user_id == user.id) if user else stmt).all()


def audits(db, action, **where):
    return db.scalars(select(AuditLog).filter_by(action=action, **where)).all()


def reload_user(db, user):
    return db.scalar(select(User).where(User.id == user.id).execution_options(populate_existing=True))
