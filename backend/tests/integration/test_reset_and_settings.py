from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DatabaseError

from app.core.config import settings
from app.models import PasswordReset
from app.services import mail

from .conftest import PASSWORD, audits, events, reload_user, sign_in

NEW = "purple kettle mountain 4"
DEFAULTS = {"login_max_failures": 5, "login_lock_minutes": 15, "session_hours": 12, "review_reminder_days": 3,
            "require_staff_mfa": False}


@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(mail, "deliver", box.append)
    monkeypatch.setattr(settings, "rate_limit_reset", 1000)
    return box


def ask(client, email, **kw):
    return client.post("/api/auth/forgot-password", json={"email": email}, **kw)


def use(client, token, password=NEW):
    return client.post("/api/auth/reset-password", json={"token": token, "new_password": password})


def link(sent):
    return sent[-1].get_content().split("/reset-password#")[1].split()[0]


def login(client, user, password):
    return client.post("/api/auth/login", json={"email": user.email, "password": password}).status_code


def test_reset_changes_password_unlocks_and_ends_sessions(client, db, world, sent):
    h = sign_in(client, world.a_admin)
    for _ in range(5):
        login(client, world.a_admin, "wrong")
    ask(client, world.a_admin.email.upper())
    token = link(sent)
    assert sent[0]["To"] == world.a_admin.email
    assert token not in str(db.execute(select(PasswordReset.token_hash)).all())  # only a hash is stored
    assert use(client, token).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert login(client, world.a_admin, PASSWORD) == 401 and login(client, world.a_admin, NEW) == 200
    assert use(client, token).json()["error"]["code"] == "invalid_link"  # works once
    assert audits(db, "auth.password_reset", actor_id=world.a_admin.id)
    assert token not in str([a.detail for a in audits(db, "auth.password_reset_request")])


def test_reply_does_not_reveal_accounts(client, db, world, sent):
    reload_user(db, world.b_admin).is_active = False
    db.commit()
    replies = [ask(client, e) for e in (world.a_admin.email, "nobody@example.com", world.b_admin.email)]
    assert {(r.status_code, r.text) for r in replies} == {(202, "null")}
    assert [m["To"] for m in sent] == [world.a_admin.email]


def test_a_failing_mail_server_is_not_visible(client, world, monkeypatch):
    def broken(_):
        raise OSError("mail server said no")
    monkeypatch.setattr(mail, "deliver", broken)
    assert ask(client, world.a_admin.email).status_code == 202


def test_host_header_cannot_change_the_link(client, world, sent):
    ask(client, world.a_admin.email, headers={"X-Forwarded-Host": "evil.example", "Origin": "https://evil.example"})
    assert f"{settings.cors_origins[0]}/reset-password#" in sent[0].get_content() and "evil" not in sent[0].as_string()


def test_no_email_flood_and_only_the_newest_link_works(client, db, world, sent):
    ask(client, world.a_admin.email)
    ask(client, world.a_admin.email)
    assert len(sent) == 1
    first = link(sent)
    db.get(PasswordReset, world.a_admin.id).created_at = datetime.now(UTC) - timedelta(minutes=3)
    db.commit()
    ask(client, world.a_admin.email)
    assert len(sent) == 2 and use(client, first).status_code == 400 and use(client, link(sent)).status_code == 204


def test_expired_guessed_and_cancelled_links(client, db, world, sent):
    ask(client, world.a_admin.email)
    db.get(PasswordReset, world.a_admin.id).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert use(client, link(sent)).status_code == 400
    assert use(client, "x" * 64).status_code == 400 and events(db, "password_reset.invalid_link")
    root = sign_in(client, world.root)
    for action in ("deactivate", "admin_reset"):  # both must also cancel a link that is already in an inbox
        user = world.b_admin if action == "deactivate" else world.officer
        ask(client, user.email)
        token = link(sent)
        if action == "deactivate":
            assert client.patch(f"/api/users/{user.id}", headers=root, json={"is_active": False}).status_code == 200
            assert client.patch(f"/api/users/{user.id}", headers=root, json={"is_active": True}).status_code == 200
        else:
            assert client.post(f"/api/users/{user.id}/reset-password", headers=root).status_code == 200
        assert use(client, token).status_code == 400, action


def test_weak_password_keeps_the_link(client, world, sent):
    ask(client, world.a_admin.email)
    assert use(client, link(sent), "short").json()["error"]["code"] == "weak_password"
    assert use(client, link(sent)).status_code == 204


def test_parallel_use_succeeds_once(client, world, sent):
    ask(client, world.a_admin.email)
    token = link(sent)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda i: use(client, token, f"{NEW} number {i}").status_code, range(4)))
    assert codes == [204, 400, 400, 400]


def test_reset_is_rate_limited(client):
    assert [ask(client, "x@example.com").status_code for _ in range(7)] == [202] * 5 + [429] * 2


def test_outbox_exists_only_in_development(tmp_path, monkeypatch):
    monkeypatch.setattr(mail, "OUTBOX", tmp_path / "outbox")
    for env, files in (("production", 0), ("test", 0), ("development", 1)):
        monkeypatch.setattr(settings, "app_env", env)
        mail.deliver(mail.message("a@example.com", "Hello", "Body"))
        assert len(list(tmp_path.glob("outbox/*"))) == files, env


@pytest.fixture
def root(client, world):
    h = sign_in(client, world.root)
    yield h
    assert client.put("/api/settings", headers=sign_in(client, world.root), json=DEFAULTS).status_code == 200


def test_settings_apply_and_are_audited(client, db, world, root):
    body = {**DEFAULTS, "login_max_failures": 3, "session_hours": 1}
    r = client.put("/api/settings", headers=root, json=body)
    assert r.status_code == 200 and {k: r.json()[k] for k in body} == body
    log = audits(db, "settings.update", actor_id=world.root.id)[0]
    assert log.detail == {"login_max_failures": {"from": 5, "to": 3}, "session_hours": {"from": 12, "to": 1}}
    r = client.post("/api/auth/login", json={"email": world.officer.email, "password": PASSWORD})
    age = int(r.headers["set-cookie"].lower().split("max-age=")[1].split(";")[0])
    assert 3500 < age <= 3600
    for _ in range(3):
        login(client, world.a_admin, "wrong")
    assert login(client, world.a_admin, PASSWORD) == 401


@pytest.mark.parametrize("change", [{"login_max_failures": 0}, {"login_max_failures": 1000}, {"login_lock_minutes": 0},
                                    {"session_hours": 25}, {"review_reminder_days": 0}, {"email_enabled": True}])
def test_protections_cannot_be_switched_off(client, root, change):
    assert client.put("/api/settings", headers=root, json={**DEFAULTS, **change}).status_code == 422


def test_the_database_enforces_the_limits_too(db, world):
    for sql in ("UPDATE system_settings SET login_max_failures = 1000", "INSERT INTO system_settings VALUES (2,5,15,12,3)"):
        with pytest.raises(DatabaseError):
            db.execute(text(sql))
        db.rollback()
