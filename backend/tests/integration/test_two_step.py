import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.models import MfaBackupCode, SystemSettings, UserMfa
from app.security import totp
from app.services import mail

from .conftest import PASSWORD, audits, events, reload_user, sign_in


@pytest.fixture
def clock(monkeypatch):
    """Time that the test moves on, because each code works only once."""
    now = SimpleNamespace(t=time.time())
    monkeypatch.setattr(totp, "time", SimpleNamespace(time=lambda: now.t))
    return now


def app_code(secret, clock, steps=0):
    return totp.code_at(secret, int(clock.t) // 30 + steps)


def turn_on(client, user, clock):
    h = sign_in(client, user)
    r = client.post("/api/auth/mfa/setup", headers=h, json={"password": PASSWORD})
    assert r.status_code == 200 and r.json()["qr"].startswith("data:image/svg+xml")
    secret = totp.base64.b32decode(r.json()["secret"])
    r = client.post("/api/auth/mfa/enable", headers=h, json={"code": app_code(secret, clock)})
    assert r.status_code == 200, r.text
    clock.t += 30
    return h, secret, r.json()["backup_codes"]


def login(client, user, code=None, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": user.email, "password": password, **({"code": code} if code else {})})
    return "ok" if r.status_code == 200 else r.json()["error"]["code"]


def test_second_step_is_required_and_codes_work_once(client, db, world, clock):
    other = sign_in(client, world.a_admin)
    h, secret, _ = turn_on(client, world.a_admin, clock)
    assert client.get("/api/auth/me", headers=h).status_code == 200  # this session stays
    assert client.get("/api/auth/me", headers=other).status_code == 401  # the other one ends
    r = client.post("/api/auth/login", json={"email": world.a_admin.email, "password": PASSWORD})
    assert r.status_code == 401 and "access_token" not in r.text and "set-cookie" not in r.headers
    assert login(client, world.a_admin) == "code_required"
    code = app_code(secret, clock)
    assert login(client, world.a_admin, code, "wrong password") == "invalid_credentials"
    assert login(client, world.a_admin, code) == "ok"
    assert login(client, world.a_admin, code) == "invalid_code"  # seen over the shoulder, too late
    assert login(client, world.a_admin, app_code(secret, clock, 5)) == "invalid_code"
    assert login(client, world.a_admin, app_code(secret, clock, -5)) == "invalid_code"
    assert events(db, "login.failed", world.a_admin)[-1].severity == "medium"


def test_secret_and_backup_codes_are_not_stored_in_plain_text(client, db, world, clock):
    _, secret, codes = turn_on(client, world.a_admin, clock)
    row = db.get(UserMfa, world.a_admin.id)
    assert secret not in row.secret and totp.decrypt(row.secret, world.a_admin.id) == secret
    with pytest.raises(Exception):  # copied to another account's row
        totp.decrypt(row.secret, world.b_admin.id)
    hashes = db.scalars(select(MfaBackupCode.code_hash).where(MfaBackupCode.user_id == world.a_admin.id)).all()
    assert len(set(hashes)) == len(set(codes)) == 10 and not set(codes) & set(hashes)
    logged = str([a.detail for a in audits(db, "auth.mfa_enable", actor_id=world.a_admin.id)])
    assert totp.base32(secret) not in logged


def test_backup_code_works_once_and_can_be_replaced(client, db, world, clock):
    h, secret, codes = turn_on(client, world.a_admin, clock)
    assert login(client, world.a_admin, codes[0].lower().replace("-", " ")) == "ok"
    assert login(client, world.a_admin, codes[0]) == "invalid_code"
    assert client.get("/api/auth/mfa", headers=h).json() == {"enabled": True, "backup_codes_left": 9}
    assert events(db, "mfa.backup_code_used", world.a_admin)
    r = client.post("/api/auth/mfa/backup-codes", headers=h, json={"password": PASSWORD, "code": app_code(secret, clock)})
    assert login(client, world.a_admin, codes[1]) == "invalid_code"
    assert login(client, world.a_admin, r.json()["backup_codes"][0]) == "ok"


def test_one_code_sent_in_parallel_signs_in_once(client, world, clock):
    _, secret, codes = turn_on(client, world.a_admin, clock)
    for code in (app_code(secret, clock), codes[0]):
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: login(client, world.a_admin, code), range(4)))
        assert results.count("ok") == 1, results


def test_guessing_codes_locks_the_account(client, db, world, clock, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_login", 100)
    _, secret, _ = turn_on(client, world.a_admin, clock)
    for _ in range(4):
        assert login(client, world.a_admin, "000000") == "invalid_code"
        assert login(client, world.a_admin) == "code_required"  # must not reset the counter
    assert login(client, world.a_admin, "000000") == "invalid_code"
    assert login(client, world.a_admin, app_code(secret, clock)) == "invalid_credentials"
    assert events(db, "login.account_locked", world.a_admin)


def test_password_reset_does_not_bypass_the_second_step(client, db, world, clock, monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "deliver", sent.append)
    _, secret, _ = turn_on(client, world.a_admin, clock)
    for _ in range(5):
        login(client, world.a_admin, "000000")
    client.post("/api/auth/forgot-password", json={"email": world.a_admin.email})
    token = sent[0].get_content().split("#")[1].split()[0]
    new = "purple kettle mountain 4"
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": new}).status_code == 204
    assert login(client, world.a_admin, app_code(secret, clock), new) == "invalid_credentials"  # still locked
    reload_user(db, world.a_admin).locked_until = None
    db.commit()
    assert login(client, world.a_admin, None, new) == "code_required"
    assert login(client, world.a_admin, app_code(secret, clock), new) == "ok"


def test_changes_need_password_and_code(client, db, world, clock):
    h = sign_in(client, world.a_admin)
    assert client.post("/api/auth/mfa/setup", headers=h, json={"password": "wrong"}).status_code == 400
    assert client.post("/api/auth/mfa/enable", headers=h, json={"code": "123456"}).status_code == 409
    h, secret, _ = turn_on(client, world.a_admin, clock)
    assert client.post("/api/auth/mfa/setup", headers=h, json={"password": PASSWORD}).status_code == 409
    off = lambda p, c: client.post("/api/auth/mfa/disable", headers=h, json={"password": p, "code": c}).status_code
    assert off("wrong", app_code(secret, clock)) == 400 and off(PASSWORD, "000000") == 400
    assert off(PASSWORD, app_code(secret, clock)) == 204
    assert login(client, world.a_admin) == "ok"
    assert audits(db, "auth.mfa_disable", actor_id=world.a_admin.id) and events(db, "mfa.disabled", world.a_admin)


def test_unfinished_setup_changes_nothing(client, world, clock):
    h = sign_in(client, world.a_admin)
    client.post("/api/auth/mfa/setup", headers=h, json={"password": PASSWORD})
    assert client.post("/api/auth/mfa/enable", headers=h, json={"code": "000000"}).status_code == 400
    assert login(client, world.a_admin) == "ok"


def test_admin_can_help_after_a_lost_phone(client, db, world, clock):
    h, *_ = turn_on(client, world.a_admin, clock)
    url = f"/api/users/{world.a_admin.id}"
    root = sign_in(client, world.root)
    assert client.get(url, headers=root).json()["mfa_enabled"] is True
    assert client.post(f"/api/users/{world.root.id}/mfa-off", headers=root).status_code == 403
    r = client.post(f"{url}/mfa-off", headers=root)
    assert r.status_code == 200 and r.json()["mfa_enabled"] is False
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert login(client, world.a_admin) == "ok" and audits(db, "user.mfa_off", actor_id=world.root.id)
    assert client.post(f"{url}/mfa-off", headers=root).status_code == 409


def test_temporary_password_must_be_replaced_first(client, db, world):
    h = sign_in(client, world.a_admin)
    reload_user(db, world.a_admin).must_change_password = True
    db.commit()
    assert client.get("/api/auth/mfa", headers=h).json()["error"]["code"] == "password_change_required"


@pytest.fixture
def staff_rule(client, db, world, clock):
    """The settings row is shared by all tests, so it is put back afterwards."""
    root, *_ = turn_on(client, world.root, clock)
    body = {k: v for k, v in client.get("/api/settings", headers=root).json().items() if not k.endswith("_enabled")}
    put = lambda on: client.put("/api/settings", headers=root, json={**body, "require_staff_mfa": on})
    yield SimpleNamespace(root=root, put=put)
    db.rollback()
    db.execute(update(SystemSettings).values(require_staff_mfa=False))
    db.commit()


def test_staff_must_set_it_up_when_required(client, db, world, clock, staff_rule):
    officer, college = sign_in(client, world.officer), sign_in(client, world.a_admin)
    assert staff_rule.put(True).status_code == 200
    # Applies at once, also to a session that is already open.
    for path in ("/api/fdr", "/api/verifications/pending", "/api/notifications", "/api/dashboard/summary"):
        r = client.get(path, headers=officer)
        assert (r.status_code, r.json().get("error", {}).get("code")) == (403, "two_step_required"), path
    assert client.get("/api/auth/me", headers=officer).json()["two_step_missing"] is True
    assert client.get("/api/fdr", headers=college).status_code == 200  # institutions may choose
    assert client.get("/api/auth/me", headers=college).json()["two_step_missing"] is False
    officer, secret, _ = turn_on(client, world.officer, clock)
    assert client.get("/api/fdr", headers=officer).status_code == 200
    r = client.post("/api/auth/mfa/disable", headers=officer, json={"password": PASSWORD, "code": app_code(secret, clock)})
    assert r.status_code == 403 and r.json()["error"]["code"] == "two_step_required"
    assert staff_rule.put(False).status_code == 200
    assert client.get("/api/fdr", headers=sign_in(client, world.bank)).json()["error"]["code"] == "forbidden"


def test_admin_needs_it_before_requiring_it(client, world):
    root = sign_in(client, world.root)
    body = {k: v for k, v in client.get("/api/settings", headers=root).json().items() if not k.endswith("_enabled")}
    r = client.put("/api/settings", headers=root, json={**body, "require_staff_mfa": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "own_two_step_first"
    assert client.get("/api/settings", headers=root).json()["require_staff_mfa"] is False
