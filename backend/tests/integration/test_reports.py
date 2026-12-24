import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.clock import IST, today
from app.models import FdrRecord, SecurityEvent
from app.models.enums import AdminStatus, EventCategory, Severity, VerificationStatus
from app.services import reports

from .conftest import audits, sign_in
from .test_fdr import new


def table(client, h, **params):
    r = client.get("/api/reports/fdr.csv", headers=h, params=params)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def report(client, h, **params):
    r = client.get("/api/reports/fdr", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()["rows"]


def test_figures_filters_and_ended_deposits(client, db, world):
    h = sign_in(client, world.a_admin)
    new(client, h, reference_number="R-1", bank_name="Alpha Bank", amount="100.50", maturity_date="2025-06-01")
    new(client, h, reference_number="R-2", bank_name="ALPHA bank", amount="200", maturity_date="2030-01-01")
    done = new(client, h, reference_number="R-3", bank_name="Beta Bank", amount="999", maturity_date="2031-01-01")
    row = db.get(FdrRecord, uuid.UUID(done["id"]))
    row.verification_status, row.admin_status, row.submitted_at = (
        VerificationStatus.VERIFIED, AdminStatus.RELEASED, datetime.now(UTC))
    db.commit()
    mine, = report(client, h)
    assert (mine["name"], mine["receipts"], mine["current_amount"], mine["verified"], mine["waiting"], mine["matured"]) == (
        world.a.name, 3, "300.50", 1, 0, 1)
    banks = report(client, h, by="bank")
    assert [(b["name"].lower(), b["receipts"], float(b["current_amount"])) for b in banks] == [
        ("alpha bank", 2, 300.5), ("beta bank", 1, 0)]
    numbers = lambda **p: [r["Receipt number"] for r in table(client, h, **p)]  # noqa: E731
    assert numbers() == ["R-1", "R-2", "R-3"]
    assert numbers(matures_from="2030-01-01", matures_to="2030-01-01") == ["R-2"]
    assert numbers(admin_status="released") == ["R-3"] and numbers(verification_status="draft") == ["R-1", "R-2"]


def test_each_role_sees_only_its_own_scope(client, db, world):
    a, b = sign_in(client, world.a_admin), sign_in(client, world.b_admin)
    new(client, a, reference_number="SCOPE-1")
    asked = {"institution_id": str(world.a.id)}
    assert table(client, b, **asked) == [] and report(client, b, **asked) == []
    officer = sign_in(client, world.officer)
    assert table(client, officer, **asked) == []  # drafts stay hidden from officers
    assert [r["Receipt number"] for r in table(client, sign_in(client, world.root), **asked)] == ["SCOPE-1"]
    log = audits(db, "report.download", actor_id=world.officer.id)[0]
    assert log.detail == {"rows": 0, "filters": asked}


@pytest.mark.parametrize("text", ["=HYPERLINK(1)", "+1", "-1", "@SUM(1)", "\uff1d1+1"])
def test_spreadsheet_formulas_are_neutralised(client, world, text):
    h = sign_in(client, world.a_admin)
    new(client, h, bank_name=text)
    assert table(client, h)[0]["Bank"] == f"'{text}"


def test_commas_quotes_and_other_scripts_survive(client, world):
    h = sign_in(client, world.a_admin)
    name = 'भारतीय "State", Bank'
    new(client, h, bank_name=name)
    assert table(client, h)[0]["Bank"] == name


def test_a_huge_export_is_refused(client, world, monkeypatch):
    h = sign_in(client, world.a_admin)
    new(client, h, reference_number="H-1")
    new(client, h, reference_number="H-2")
    monkeypatch.setattr(reports, "MAX_ROWS", 1)
    r = client.get("/api/reports/fdr.csv", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "too_many_rows"


@pytest.mark.parametrize("params", [{"by": "user"}, {"matures_from": "x"}, {"institution_id": "1"}, {"admin_status": "x"}])
def test_bad_filters(client, world, params):
    assert client.get("/api/reports/fdr", headers=sign_in(client, world.root), params=params).status_code == 422


def summary(client, h, days=7):
    r = client.get("/api/security/summary", headers=h, params={"days": days})
    assert r.status_code == 200, r.text
    return r.json()


def test_security_figures_match_events(client, db, world):
    h = sign_in(client, world.root)
    before = summary(client, h)
    add = lambda kind, level, when, category=EventCategory.AUTHORIZATION: db.add(SecurityEvent(  # noqa: E731
        event_type=kind, category=category, severity=level, created_at=when, ip="203.0.113.77", detail={}))
    midnight = datetime(*today().timetuple()[:3], tzinfo=UTC) - IST  # start of today in India
    now = datetime.now(UTC)
    for _ in range(3000):
        add("test.flood", Severity.HIGH, now)
    add("test.edge", Severity.CRITICAL, midnight - timedelta(seconds=1))  # yesterday in India
    add("login.failed", Severity.LOW, now, EventCategory.AUTHENTICATION)
    add("test.old", Severity.CRITICAL, midnight - timedelta(days=6, seconds=1))  # one second too old
    db.commit()
    after = summary(client, h)
    grew = {k: after["by_severity"][k] - before["by_severity"][k] for k in after["by_severity"]}
    assert grew == {"low": 1, "medium": 0, "high": 3000, "critical": 1}
    assert after["failed_logins"] - before["failed_logins"] == 1
    assert after["refused_requests"] - before["refused_requests"] == 3001
    assert [d["day"] for d in after["by_day"]] == [str(today() - timedelta(i)) for i in range(6, -1, -1)]
    assert after["by_day"][-2]["critical"] - before["by_day"][-2]["critical"] == 1
    assert after["top_events"][0] == {"event_type": "test.flood", "severity": "high", "count": 3000}
    assert after["top_addresses"][0] == {"ip": "203.0.113.77", "count": 3001}
    assert len(summary(client, h, 90)["by_day"]) == 90


def test_locked_accounts_and_bad_ranges(client, db, world):
    h = sign_in(client, world.root)
    before = summary(client, h)["locked_accounts"]
    world.bank.locked_until = datetime.now(UTC) + timedelta(minutes=5)
    db.merge(world.bank)
    db.commit()
    assert summary(client, h)["locked_accounts"] == before + 1
    for days in (0, 91, "x"):
        assert client.get("/api/security/summary", headers=h, params={"days": days}).status_code == 422
