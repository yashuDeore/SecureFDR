import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.core.clock import today
from app.models import FdrRecord, Notification
from app.models.enums import AdminStatus, VerificationStatus
from app.services import checks, notifications

from .conftest import audits, sign_in
from .test_fdr import new, upload


@pytest.fixture
def case(client, world):
    world.h = {k: sign_in(client, getattr(world, k)) for k in ("a_admin", "b_admin", "officer", "bank")}
    world.fdr = new(client, world.h["a_admin"])
    upload(client, world.h["a_admin"], world.fdr["id"])
    assert client.post(f"/api/fdr/{world.fdr['id']}/submit", headers=world.h["a_admin"]).status_code == 200
    world.id = uuid.UUID(world.fdr["id"])
    return world


def titles(client, case, who, **params):
    items = client.get("/api/notifications", headers=case.h[who], params={"page_size": 100, **params}).json()["items"]
    return [i["title"].replace(case.fdr["fdr_code"], "X") for i in items if i["fdr_id"] == case.fdr["id"]]


def make_live(db, case, days, status=AdminStatus.ACTIVE):
    row = db.get(FdrRecord, case.id, populate_existing=True)
    row.verification_status, row.admin_status, row.maturity_date = VerificationStatus.VERIFIED, status, today() + timedelta(days)
    db.commit()


def test_each_step_tells_the_right_people(client, case):
    url = f"/api/fdr/{case.fdr['id']}"
    o = case.h["officer"]
    assert titles(client, case, "officer") == ["X is ready to review"] and titles(client, case, "a_admin") == []
    client.post(f"{url}/review", headers=o)
    check = client.post(f"{url}/bank-check", headers=o).json()
    assert titles(client, case, "bank") == ["X needs a bank check"]
    client.post(f"/api/bank-checks/{check['id']}/answer", headers=case.h["bank"], json={"result": "match"})
    assert titles(client, case, "officer")[0] == "The bank answered about X"
    client.post(f"{url}/verify", headers=o, json={})
    release = client.post(f"{url}/release-request", headers=case.h["a_admin"],
                          json={"request_type": "release", "reason": "No longer needed."}).json()
    assert titles(client, case, "officer")[0] == "X: release requested"
    client.post(f"/api/releases/{release['id']}/decision", headers=o, json={"decision": "approved"})
    assert titles(client, case, "a_admin") == ["X: release approved", "X was approved"]
    assert titles(client, case, "b_admin") == []


def test_a_rolled_back_change_sends_nothing(client, case):
    url = f"/api/fdr/{case.fdr['id']}"
    assert client.post(f"{url}/verify", headers=case.h["officer"], json={}).status_code == 409
    assert titles(client, case, "a_admin") == []


@pytest.mark.parametrize("days,title,status", [
    (91, None, "active"), (90, "X matures within 90 days", "expiring_soon"), (30, "X matures within 30 days", "expiring_soon"),
    (5, "X matures within 7 days", "expiring_soon"), (0, "X has matured", "matured"), (-9, "X has matured", "matured")])
def test_reminder_and_status_follow_the_calendar(client, db, case, days, title, status):
    make_live(db, case, days)
    for _ in range(3):  # running it again changes nothing
        checks.run(db)
    assert titles(client, case, "a_admin") == ([title] if title else [])
    assert client.get(f"/api/fdr/{case.fdr['id']}", headers=case.h["a_admin"]).json()["admin_status"] == status
    assert len(audits(db, "fdr.status_change", target_id=case.fdr["id"])) == (0 if status == "active" else 1)
    assert titles(client, case, "b_admin") == []


def test_one_notice_per_step_as_time_passes(client, db, case):
    make_live(db, case, 60)
    for later in range(0, 70, 5):
        checks.run(db, today() + timedelta(later))
    assert titles(client, case, "a_admin") == ["X has matured", "X matures within 7 days", "X matures within 30 days",
                                               "X matures within 90 days"]


@pytest.mark.parametrize("status", [AdminStatus.RENEWAL_PENDING, AdminStatus.RELEASED, AdminStatus.RENEWED])
def test_deposits_that_ended_or_wait_are_left_alone(client, db, case, status):
    make_live(db, case, 3, status)
    checks.run(db)
    assert titles(client, case, "a_admin") == []
    assert db.get(FdrRecord, case.id, populate_existing=True).admin_status == status


def test_one_broken_record_does_not_stop_the_rest(client, db, case, monkeypatch):
    make_live(db, case, 5)
    real, broken = checks._maturity, []

    def flaky(db, fdr, day):
        if fdr.id != case.id:
            broken.append(fdr.id)
            raise RuntimeError
        real(db, fdr, day)

    other = new(client, case.h["a_admin"], reference_number="EARLIER-1")
    row = db.get(FdrRecord, uuid.UUID(other["id"]))
    row.verification_status, row.admin_status, row.maturity_date = VerificationStatus.VERIFIED, AdminStatus.ACTIVE, today()
    row.submitted_at = datetime.now(UTC)
    db.commit()
    monkeypatch.setattr(checks, "_maturity", flaky)
    checks.run(db)
    assert uuid.UUID(other["id"]) in broken and titles(client, case, "a_admin") == ["X matures within 7 days"]


def test_a_clock_set_back_does_not_reverse_a_status(db, case):
    make_live(db, case, 20, AdminStatus.MATURED)
    checks.run(db)
    assert db.get(FdrRecord, case.id, populate_existing=True).admin_status == AdminStatus.MATURED


def test_officers_are_reminded_once_about_a_late_review(client, db, case):
    checks.run(db)
    assert "X is still waiting" not in titles(client, case, "officer")
    db.get(FdrRecord, case.id).submitted_at = datetime.now(UTC) - timedelta(days=4)
    db.commit()
    checks.run(db)
    checks.run(db)
    assert titles(client, case, "officer").count("X is still waiting") == 1


def test_notices_are_private_and_can_be_read(client, db, case):
    mine = client.get("/api/notifications", headers=case.h["officer"]).json()["items"][0]
    for who in ("a_admin", "b_admin", "bank"):
        assert client.post(f"/api/notifications/{mine['id']}/read", headers=case.h[who]).status_code == 404
    assert client.get("/api/notifications").status_code == 401
    count = lambda: client.get("/api/notifications/unread-count", headers=case.h["officer"]).json()["unread"]  # noqa: E731
    before = count()
    assert client.post(f"/api/notifications/{mine['id']}/read", headers=case.h["officer"]).json()["read_at"]
    assert count() == before - 1
    assert mine["id"] not in {i["id"] for i in client.get("/api/notifications?unread=true", headers=case.h["officer"]).json()["items"]}
    client.post("/api/notifications/read-all", headers=case.h["officer"])
    assert count() == 0
    others = select(Notification).where(Notification.user_id != case.officer.id, Notification.read_at.is_not(None))
    assert db.scalars(others).all() == []


class FakeSmtp:
    sent, secure, fail = [], False, False

    def __init__(self, *_, **__): ...
    def __enter__(self): return self
    def __exit__(self, *_): ...
    def starttls(self, context): FakeSmtp.secure = context.check_hostname
    def login(self, *_): assert FakeSmtp.secure

    def send_message(self, mail):
        if FakeSmtp.fail:
            raise OSError
        FakeSmtp.sent.append(mail)


def test_email_is_optional_encrypted_and_sent_once(db, case, monkeypatch):
    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSmtp)
    assert notifications.send_emails(db) == 0  # off by default
    for name, value in (("smtp_host", "mail.test"), ("smtp_user", "u"), ("smtp_password", SecretStr("p"))):
        monkeypatch.setattr(notifications.settings, name, value)
    FakeSmtp.fail = True
    with pytest.raises(OSError):
        notifications.send_emails(db)
    db.rollback()
    FakeSmtp.fail = False
    while notifications.send_emails(db):
        pass
    mine = [m for m in FakeSmtp.sent if m["To"] == case.officer.email and case.fdr["fdr_code"] in m["Subject"]]
    assert len(mine) == 1 and FakeSmtp.secure
    assert "1500000" not in mine[0].as_string() and "AB123" not in mine[0].as_string()  # no deposit details
