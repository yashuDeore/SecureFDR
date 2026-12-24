import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DatabaseError

from app.core.clock import today
from app.models import BankCheck, FdrRecord, FdrVerification
from app.schemas.identity import UserCreate
from app.services import users

from .conftest import PASSWORD, audits, events, sign_in
from .test_fdr import BODY, new, upload

REASON = {"observations": "The maturity date differs from the receipt.", "discrepancies": ["maturity_date"]}


@pytest.fixture
def case(client, world):
    """A submitted FDR and signed-in headers for everyone involved."""
    world.h = {k: sign_in(client, getattr(world, k)) for k in ("a_admin", "b_admin", "officer", "root", "bank")}
    world.fdr = new(client, world.h["a_admin"], reference_number=f"REF-{world.n}")
    upload(client, world.h["a_admin"], world.fdr["id"])
    world.url = f"/api/fdr/{world.fdr['id']}"
    assert client.post(f"{world.url}/submit", headers=world.h["a_admin"]).status_code == 200
    return world


def post(client, case, path, who="officer", json=None):
    return client.post(f"{case.url}/{path}", headers=case.h[who], json=json)


def code(r):
    return r.json()["error"]["code"]


def bank_replies(client, case, result="match", **body):
    check = post(client, case, "bank-check")
    assert check.status_code == 201, check.text
    r = client.post(f"/api/bank-checks/{check.json()['id']}/answer", headers=case.h["bank"], json={"result": result, **body})
    assert r.status_code == 200, r.text
    return r.json()


def second_officer(db, n):
    return users.create(db, None, UserCreate(email=f"officer-two{n}@example.com", full_name="Second",
                                             role="verification_officer"), PASSWORD)[0]


def test_reject_correct_resubmit_approve(client, db, case):
    assert post(client, case, "review").json()["verification_status"] == "under_review"
    bank_replies(client, case, "mismatch", note="Different maturity date")
    r = post(client, case, "reject", json=REASON).json()
    assert r["verification_status"] == "rejected" and r["admin_status"] is None
    seen = client.get(f"{case.url}/decisions", headers=case.h["a_admin"])
    assert seen.json()[0]["discrepancies"] == ["maturity_date"] and "officer" not in seen.text

    fixed = {**BODY, "reference_number": case.fdr["reference_number"], "maturity_date": "2029-01-10"}
    assert client.put(case.url, headers=case.h["a_admin"], json=fixed).status_code == 200
    assert post(client, case, "submit", "a_admin").status_code == 200
    review = client.get(f"{case.url}/review", headers=case.h["officer"]).json()
    assert review["reviewer"] is None and review["bank_check"] is None  # nothing carries over
    post(client, case, "review")
    assert code(post(client, case, "verify", json={})) == "bank_check_required"
    bank_replies(client, case)
    r = post(client, case, "verify", json={"observations": "All fields agree."}).json()
    assert r["verification_status"] == "verified" and r["admin_status"] == "active"
    history = client.get(f"{case.url}/decisions", headers=case.h["a_admin"]).json()
    assert [d["decision"] for d in history] == ["verified", "rejected"]
    for action in ("fdr.review_start", "bank_check.request", "fdr.reject", "fdr.verify"):
        assert audits(db, action, actor_id=case.officer.id)
    assert len(audits(db, "bank_check.answer", actor_id=case.bank.id)) == 2


def test_old_matching_reply_does_not_approve_a_changed_fdr(client, case):
    """The institution must not be able to change the amount after the bank confirmed the old one."""
    post(client, case, "review")
    bank_replies(client, case)
    post(client, case, "reject", json=REASON)
    changed = {**BODY, "reference_number": case.fdr["reference_number"], "amount": "99999999"}
    client.put(case.url, headers=case.h["a_admin"], json=changed)
    post(client, case, "submit", "a_admin")
    post(client, case, "review")
    assert code(post(client, case, "verify", json={})) == "bank_check_required"


@pytest.mark.parametrize("result", ["mismatch", "not_found"])
def test_only_a_match_allows_approval(client, case, result):
    post(client, case, "review")
    assert code(post(client, case, "verify", json={})) == "bank_check_required"
    bank_replies(client, case, result)
    assert code(post(client, case, "verify", json={})) == "bank_check_required"
    bank_replies(client, case)  # the officer may ask again
    assert post(client, case, "verify", json={}).status_code == 200


def test_steps_cannot_be_skipped_or_repeated(client, case):
    for path, body in (("verify", {}), ("reject", REASON), ("bank-check", None)):
        assert code(post(client, case, path, json=body)) == "not_under_review"
    post(client, case, "review")
    first = post(client, case, "bank-check").json()
    assert code(post(client, case, "bank-check")) == "check_pending"
    assert post(client, case, "reject", json=REASON).status_code == 200
    late = client.post(f"/api/bank-checks/{first['id']}/answer", headers=case.h["bank"], json={"result": "match"})
    assert code(late) == "check_closed"
    for path, body in (("verify", {}), ("reject", REASON)):
        assert code(post(client, case, path, json=body)) == "not_under_review"
    assert code(post(client, case, "review")) == "invalid_transition"


def test_drafts_cannot_be_reviewed(client, case):
    draft = new(client, case.h["a_admin"], reference_number=f"DR-{case.n}")
    for path in ("review", "verify", "reject", "bank-check"):
        body = REASON if path == "reject" else {}
        assert client.post(f"/api/fdr/{draft['id']}/{path}", headers=case.h["officer"], json=body).status_code == 404


def test_each_role_is_limited_to_its_part(client, db, case):
    post(client, case, "review")
    check = post(client, case, "bank-check").json()
    for who in ("a_admin", "b_admin", "root", "bank"):
        assert client.get("/api/verifications/pending", headers=case.h[who]).status_code == 403
        assert client.get(f"{case.url}/review", headers=case.h[who]).status_code == 403
        for path, body in (("review", None), ("bank-check", None), ("verify", {}), ("reject", REASON)):
            assert post(client, case, path, who, body).status_code == 403, (who, path)
    for who in ("a_admin", "b_admin", "root", "officer"):
        assert client.get("/api/bank-checks", headers=case.h[who]).status_code == 403
        r = client.post(f"/api/bank-checks/{check['id']}/answer", headers=case.h[who], json={"result": "match"})
        assert r.status_code == 403
    assert events(db, "access.function_denied", case.a_admin)
    assert client.get(f"{case.url}/decisions", headers=case.h["b_admin"]).status_code == 404
    assert client.get(f"{case.url}/decisions", headers=case.h["bank"]).status_code == 403


def test_bank_desk_sees_only_lookup_details(client, case):
    post(client, case, "review")
    post(client, case, "bank-check")
    items = client.get("/api/bank-checks?page_size=100", headers=case.h["bank"]).json()["items"]
    task = next(i for i in items if i["fdr_code"] == case.fdr["fdr_code"])
    assert task["simulated"] is True and task["amount"] == BODY["amount"]
    assert not {"requested_by", "answered_by", "fdr_id", "documents"} & set(task)


def test_only_the_assigned_officer_decides(client, db, case):
    post(client, case, "review")
    case.h["two"] = sign_in(client, second_officer(db, case.n))
    assert code(post(client, case, "reject", "two", REASON)) == "not_reviewer"
    assert post(client, case, "review", "two").status_code == 200
    assert code(post(client, case, "reject", json=REASON)) == "not_reviewer"
    assert audits(db, "fdr.review_takeover")[-1].detail["previous_reviewer"] == str(case.officer.id)
    assert post(client, case, "reject", "two", REASON).status_code == 200


def test_nobody_approves_their_own_entry(client, db, case):
    """An account that entered an FDR and later became an officer or bank verifier stays shut out."""
    row = db.get(FdrRecord, uuid.UUID(case.fdr["id"]))
    row.created_by = case.officer.id
    db.commit()
    assert code(post(client, case, "review")) == "own_fdr"
    row.created_by = case.bank.id
    db.commit()
    post(client, case, "review")
    check = post(client, case, "bank-check").json()
    r = client.post(f"/api/bank-checks/{check['id']}/answer", headers=case.h["bank"], json={"result": "match"})
    assert code(r) == "own_request"
    with pytest.raises(DatabaseError):  # the database refuses it too
        db.execute(update(BankCheck).where(BankCheck.id == uuid.UUID(check["id"])).values(answered_by=case.officer.id))
    db.rollback()


@pytest.mark.parametrize("path,body", [
    ("reject", {}), ("reject", {"observations": "too short", "discrepancies": ["amount"]}),
    ("reject", {"observations": " " * 40, "discrepancies": ["amount"]}),
    ("reject", {**REASON, "discrepancies": []}), ("reject", {**REASON, "discrepancies": ["<script>"]}),
    ("reject", {**REASON, "observations": "x" * 2001}), ("reject", {**REASON, "observations": "long enough\x00 text"}),
    ("verify", {"admin_status": "released"}), ("verify", {"officer_id": str(uuid.uuid4())})])
def test_bad_decisions_refused(client, case, path, body):
    post(client, case, "review")
    assert post(client, case, path, json=body).status_code == 422
    assert client.get(case.url, headers=case.h["officer"]).json()["verification_status"] == "under_review"


def test_simultaneous_opposite_decisions_leave_one(client, db, case):
    post(client, case, "review")
    bank_replies(client, case)
    calls = [("verify", {}), ("reject", REASON)] * 2
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda c: post(client, case, c[0], json=c[1]).status_code, calls))
    assert codes == [200, 409, 409, 409]
    saved = db.scalars(select(FdrVerification).where(FdrVerification.fdr_id == uuid.UUID(case.fdr["id"]))).all()
    assert len(saved) == 1


@pytest.mark.parametrize("days,status", [(0, "matured"), (1, "expiring_soon"), (90, "expiring_soon"), (91, "active")])
def test_deposit_status_follows_the_maturity_date(client, db, case, days, status):
    db.get(FdrRecord, uuid.UUID(case.fdr["id"])).maturity_date = today() + timedelta(days)
    db.commit()
    post(client, case, "review")
    bank_replies(client, case)
    assert post(client, case, "verify", json={}).json()["admin_status"] == status


def test_queue_and_duplicate_hints(client, case):
    other = new(client, case.h["b_admin"], reference_number=case.fdr["reference_number"])
    find = {"search": case.fdr["reference_number"]}
    dup = lambda: client.get(f"{case.url}/review", headers=case.h["officer"]).json()["duplicates"]  # noqa: E731
    assert other["id"] not in {d["id"] for d in dup()}  # another institution's draft stays private
    upload(client, case.h["b_admin"], other["id"])
    client.post(f"/api/fdr/{other['id']}/submit", headers=case.h["b_admin"])
    hit = next(d for d in dup() if d["id"] == other["id"])
    assert hit["same"] == ["receipt_number", "document"] and hit["institution_name"] == case.b.name

    queue = lambda **q: client.get("/api/verifications/pending", params={**find, **q}, headers=case.h["officer"]).json()  # noqa: E731
    assert [i["fdr"]["id"] for i in queue()["items"]] == [case.fdr["id"], other["id"]]  # longest waiting first
    post(client, case, "review")
    item = queue(verification_status="under_review")["items"][0]
    assert item["reviewer"]["id"] == str(case.officer.id)
    post(client, case, "reject", json=REASON)
    assert [i["fdr"]["id"] for i in queue()["items"]] == [other["id"]]
