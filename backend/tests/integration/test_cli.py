from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import select

from app import cli
from app.models import User

from .conftest import PASSWORD, reload_user


def test_demo_password_sets_unlocks_and_leaves_others_alone(client, db, world, monkeypatch):
    monkeypatch.setattr(cli.settings, "seed_password", SecretStr("first seeded password"))
    assert cli.seed() == 0
    pune = db.scalar(select(User).where(User.email == "pune.admin@example.com"))
    pune.locked_until = datetime.now(UTC) + timedelta(minutes=10)
    db.commit()

    def login(email, password):
        return client.post("/api/auth/login", json={"email": email, "password": password}).status_code

    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "short")
    assert cli.demo_password() == 1 and login("officer@example.com", "first seeded password") == 200
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "purple kettle mountain")
    assert cli.demo_password() == 0
    assert reload_user(db, pune).locked_until is None
    assert login("pune.admin@example.com", "purple kettle mountain") == 200
    assert login("officer@example.com", "first seeded password") == 401
    assert login(world.officer.email, PASSWORD) == 200

    monkeypatch.setattr(cli.settings, "app_env", "production")
    assert cli.demo_password() == 1
