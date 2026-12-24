import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DatabaseError

from app.core.clock import today
from app.models import FdrRecord, FdrRenewal, ReleaseRequest
from app.models.enums import AdminStatus, VerificationStatus

from .conftest import audits, events, sign_in
from .test_fdr import BODY, new, upload

NEW = {"new_reference_number": "REN-1", "new_amount": "1600000", "new_issue_date": "2028-01-10",
       "new_maturity_date": "2030-01-10", "new_interest_rate": "6.5"}
RELEASE = {"request_type": "refund", "reason": "The course was closed last year."}
YES, NO = {"decision": "approved"}, {"decision": "rejected", "note": "Send the signed letter first."}


@pytest.fixture
def case(client, db, world):
    """An FDR that was already verified, and signed-in headers for everyone."""
    world.h = {k: sign_in(client, getattr(world, k)) for k in ("a_admin", "b_admin", "officer", "root", "bank")}
    world.id = new(client, world.h["a_admin"])["id"]
    upload(client, world.h["a_admin"], world.id)
    client.post(f"/api/fdr/{world.id}/submit", headers=world.h["a_admin"])
    row = db.get(FdrRecord, uuid.UUID(world.id))
    row.verification_status = VerificationStatus.VERIFIED
    row.admin_status = AdminStatus.ACTIVE
    db.commit()
    return world


def ask(client, case, kind, body=None, who="a_admin", fdr=None):
    path, default = {"renewals": ("renewal", NEW), "releases": ("release-request", RELEASE)}[kind]
    return client.post(f"/api/fdr/{fdr or case.id}/{path}", headers=case.h[who], json=body or default)


def decide(client, case, kind, row, body, who="officer"):
    return client.post(f"/api/{kind}/{row['id']}/decision", headers=case.h[who], json=body)


def deposit(client, case):
    return client.get(f"/api/fdr/{case.id}", headers=case.h["a_admin"]).json()["admin_status"]


def code(r):
    return r.json()["error"]["code"]


def test_renewal_creates_a_draft_that_needs_its_own_verification(client, db, case):
    r = ask(client, case, "renewals")
    assert r.status_code == 201 and deposit(client, case) == "renewal_pending"
    done = decide(client, case, "renewals", r.json(), YES).json()
    assert done["status"] == "approved" and deposit(client, case) == "renewed"
    fresh = client.get(f"/api/fdr/{done['new_fdr_id']}", headers=case.h["a_admin"]).json()
    assert fresh["verification_status"] == "draft" and fresh["admin_status"] is None
    assert (fresh["reference_number"], fresh["amount"], fresh["bank_name"]) == ("REN-1", "1600000.00", BODY["bank_name"])
    submit = client.post(f"/api/fdr/{fresh['id']}/submit", headers=case.h["a_admin"])
    assert code(submit) == "document_required"
    assert client.get(f"/api/fdr/{fresh['id']}", headers=case.h["officer"]).status_code == 404
    total = client.get("/api/dashboard/summary", headers=case.h["a_admin"]).json()
    assert total["total_fdrs"] == 2 and float(total["total_amount"]) == 1600000  # the old deposit no longer counts
    for fdr in (case.id, fresh["id"]):  # reachable from both ends
        found = client.get(f"/api/renewals?fdr_id={fdr}", headers=case.h["a_admin"]).json()["items"]
        assert [i["id"] for i in found] == [r.json()["id"]] and "decided_by" not in found[0]
    assert audits(db, "renewal.request", target_id=r.json()["id"])
    assert audits(db, "renewal.decide", target_id=r.json()["id"])[0].detail["new_fdr_id"] == fresh["id"]


def test_release_approved_is_final(client, db, case):
    r = ask(client, case, "releases").json()
    assert deposit(client, case) == "release_requested"
    assert decide(client, case, "releases", r, YES).json()["status"] == "approved"
    assert deposit(client, case) == "released"
    for kind in ("renewals", "releases"):
        assert code(ask(client, case, kind)) == "invalid_transition"
    assert code(decide(client, case, "releases", r, NO)) == "already_decided"
    assert audits(db, "release.decide", actor_id=case.officer.id)


@pytest.mark.parametrize("kind", ["renewals", "releases"])
@pytest.mark.parametrize("days,status", [(0, "matured"), (30, "expiring_soon"), (400, "active")])
def test_refused_request_returns_the_deposit(client, db, case, kind, days, status):
    db.get(FdrRecord, uuid.UUID(case.id)).maturity_date = today() + timedelta(days)
    db.commit()
    start = today() + timedelta(400)
    body = {**NEW, "new_issue_date": str(start), "new_maturity_date": str(start + timedelta(365))}
    r = ask(client, case, kind, body if kind == "renewals" else None).json()
    done = decide(client, case, kind, r, NO).json()
    assert done["decision_note"] == NO["note"] and deposit(client, case) == status
    assert ask(client, case, kind, body if kind == "renewals" else None).status_code == 201  # may ask again


def test_only_one_open_request_of_any_kind(client, case):
    calls = ["renewals", "releases"] * 2
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda k: ask(client, case, k).status_code, calls))
    assert codes == [201, 409, 409, 409]


def test_simultaneous_decisions_leave_one(client, db, case):
    r = ask(client, case, "renewals").json()
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda b: decide(client, case, "renewals", r, b).status_code, [YES, NO, YES, NO]))
    assert codes == [200, 409, 409, 409]
    drafts = db.scalars(select(FdrRecord).where(FdrRecord.institution_id == case.a.id,
                                                FdrRecord.reference_number == "REN-1")).all()
    assert len(drafts) <= 1


def test_unverified_deposits_cannot_be_renewed_or_released(client, case):
    draft = new(client, case.h["a_admin"], reference_number="DRAFT-9")
    for kind in ("renewals", "releases"):
        assert code(ask(client, case, kind, fdr=draft["id"])) == "invalid_transition"


@pytest.mark.parametrize("kind", ["renewals", "releases"])
def test_roles_and_tenants(client, db, case, kind):
    for who in ("officer", "root", "bank"):
        assert ask(client, case, kind, who=who).status_code == 403
    assert ask(client, case, kind, who="b_admin").status_code == 404
    assert events(db, "access.cross_tenant", case.b_admin)
    r = ask(client, case, kind).json()
    for who in ("a_admin", "b_admin", "root", "bank"):
        assert decide(client, case, kind, r, YES, who).status_code == 403
    assert client.get(f"/api/{kind}", headers=case.h["bank"]).status_code == 403
    assert client.get(f"/api/{kind}", headers=case.h["b_admin"]).json()["total"] == 0
    assert client.get(f"/api/{kind}?fdr_id={case.id}", headers=case.h["b_admin"]).json()["total"] == 0
    for who in ("a_admin", "officer", "root"):
        found = client.get(f"/api/{kind}?status=pending&fdr_id={case.id}", headers=case.h[who]).json()
        assert [i["id"] for i in found["items"]] == [r["id"]]
    assert client.get(f"/api/{kind}?status=approved&fdr_id={case.id}", headers=case.h["a_admin"]).json()["total"] == 0
    assert deposit(client, case) in ("renewal_pending", "release_requested")


@pytest.mark.parametrize("kind,model", [("renewals", FdrRenewal), ("releases", ReleaseRequest)])
def test_nobody_decides_their_own_request(client, db, case, kind, model):
    r = ask(client, case, kind).json()
    row = db.get(model, uuid.UUID(r["id"]))
    row.requested_by = case.officer.id  # as if this officer had been the institution's administrator
    db.commit()
    assert code(decide(client, case, kind, r, YES)) == "own_request"
    with pytest.raises(DatabaseError):  # the database refuses it too
        db.execute(update(model).where(model.id == row.id).values(decided_by=case.officer.id))
    db.rollback()


@pytest.mark.parametrize("kind,body", [
    ("renewals", {**NEW, "new_maturity_date": "2028-01-10"}), ("renewals", {**NEW, "new_issue_date": "2027-12-31"}),
    ("renewals", {**NEW, "new_amount": "0"}), ("renewals", {**NEW, "new_reference_number": "<script>"}),
    ("renewals", {**NEW, "status": "approved"}), ("renewals", {**NEW, "new_fdr_id": str(uuid.uuid4())}),
    ("releases", {**RELEASE, "reason": "short"}), ("releases", {**RELEASE, "request_type": "transfer"}),
    ("releases", {**RELEASE, "status": "approved"})])
def test_bad_requests_change_nothing(client, case, kind, body):
    assert ask(client, case, kind, body).status_code == 422
    assert deposit(client, case) == "active"


def test_refusal_needs_a_reason_and_receipt_numbers_stay_unique(client, case):
    assert code(ask(client, case, "renewals", {**NEW, "new_reference_number": BODY["reference_number"]})) == "duplicate_fdr"
    r = ask(client, case, "renewals").json()
    for body in ({"decision": "rejected"}, {"decision": "pending"}, {**YES, "decided_by": str(case.officer.id)}):
        assert decide(client, case, "renewals", r, body).status_code == 422
    new(client, case.h["a_admin"], reference_number="REN-1")  # the number was taken after the request
    assert code(decide(client, case, "renewals", r, YES)) == "duplicate_fdr"
    assert deposit(client, case) == "renewal_pending"
