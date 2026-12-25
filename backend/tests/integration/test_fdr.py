import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.models import DocumentFile, FdrDocument, FdrRecord
from app.models.enums import AdminStatus, VerificationStatus

from .conftest import audits, events, sign_in

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 20 + b"IEND\xaeB`\x82"
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 20 + b"\xff\xd9"
BODY = {"bank_name": "State Bank", "branch": "Pune", "reference_number": "ab 123", "amount": "1500000.50",
        "issue_date": "2025-01-10", "maturity_date": "2028-01-10", "interest_rate": "7.10"}


def new(client, h, **over):
    r = client.post("/api/fdr", headers=h, json={**BODY, **over})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, h, fdr_id, data=PDF, name="receipt.pdf", mime="application/pdf"):
    return client.post(f"/api/fdr/{fdr_id}/documents", headers=h, files={"file": (name, data, mime)})


def test_full_submission_flow(client, db, world):
    h, officer = sign_in(client, world.a_admin), sign_in(client, world.officer)
    f = new(client, h)
    assert f["fdr_code"].startswith("FDR-") and f["reference_number"] == "AB123" and f["amount"] == "1500000.50"
    assert f["verification_status"] == "draft" and f["institution"]["id"] == str(world.a.id)
    url = f"/api/fdr/{f['id']}"
    assert client.post(f"{url}/submit", headers=h).json()["error"]["code"] == "document_required"
    assert client.get(url, headers=officer).status_code == 404  # drafts are private
    doc = upload(client, h, f["id"]).json()
    r = client.post(f"{url}/submit", headers=h).json()
    assert r["verification_status"] == "pending_verification" and r["submitted_at"]
    assert client.get(url, headers=officer).status_code == 200
    got = client.get(f"/api/documents/{doc['id']}/download", headers=officer)
    assert got.content == PDF and got.headers["content-disposition"].startswith("attachment")
    # Locked after submission.
    assert client.put(url, headers=h, json=BODY).json()["error"]["code"] == "not_editable"
    assert upload(client, h, f["id"], PNG, "a.png", "image/png").status_code == 409
    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 409
    assert client.post(f"{url}/submit", headers=h).json()["error"]["code"] == "invalid_transition"
    for action in ("fdr.create", "fdr.submit", "document.upload"):
        assert audits(db, action, actor_id=world.a_admin.id)


def test_rejected_fdr_can_be_corrected_and_resubmitted(client, db, world):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    upload(client, h, f["id"])
    client.post(f"/api/fdr/{f['id']}/submit", headers=h)
    row = db.get(FdrRecord, uuid.UUID(f["id"]))
    row.verification_status = VerificationStatus.REJECTED
    db.commit()
    assert client.put(f"/api/fdr/{f['id']}", headers=h, json={**BODY, "amount": "99"}).json()["amount"] == "99.00"
    assert audits(db, "fdr.update", target_id=f["id"])[0].detail["amount"] == {"from": "1500000.50", "to": "99"}
    assert client.post(f"/api/fdr/{f['id']}/submit", headers=h).status_code == 200


def test_simultaneous_submits_succeed_once(client, world):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    upload(client, h, f["id"])
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: client.post(f"/api/fdr/{f['id']}/submit", headers=h).status_code, range(4)))
    assert codes == [200, 409, 409, 409]


def test_other_institution_is_shut_out_of_everything(client, db, world):
    a, b = sign_in(client, world.a_admin), sign_in(client, world.b_admin)
    f = new(client, a)
    doc = upload(client, a, f["id"]).json()
    url = f"/api/fdr/{f['id']}"
    tries = [client.get(url, headers=b), client.put(url, headers=b, json=BODY), client.post(f"{url}/submit", headers=b),
             client.get(f"{url}/documents", headers=b), upload(client, b, f["id"]),
             client.get(f"/api/documents/{doc['id']}/download", headers=b),
             client.delete(f"/api/documents/{doc['id']}", headers=b)]
    assert [r.status_code for r in tries] == [404] * 7
    assert len(events(db, "access.cross_tenant", world.b_admin)) == 7
    for q in ("", f"?institution_id={world.a.id}", "?search=State", "?verification_status=draft"):
        assert client.get(f"/api/fdr{q}", headers=b).json()["total"] == 0
    assert client.get("/api/fdr", headers=a).json()["total"] == 1


def test_only_institutions_can_write_and_bank_cannot_read(client, world):
    f = new(client, sign_in(client, world.a_admin))
    for user in (world.officer, world.root, world.bank):
        h = sign_in(client, user)
        assert client.post("/api/fdr", headers=h, json=BODY).status_code == 403
        assert client.put(f"/api/fdr/{f['id']}", headers=h, json=BODY).status_code == 403
        assert client.post(f"/api/fdr/{f['id']}/submit", headers=h).status_code == 403
        assert upload(client, h, f["id"]).status_code == 403
    assert client.get("/api/fdr", headers=h).status_code == 403


@pytest.mark.parametrize("extra", [
    {"verification_status": "verified"}, {"admin_status": "active"}, {"institution_id": str(uuid.uuid4())},
    {"submitted_at": "2026-01-01T00:00:00Z"}, {"amount": "0"}, {"amount": "-5"}, {"amount": "1.001"},
    {"amount": "NaN"}, {"amount": "1e20"}, {"maturity_date": "2024-01-01"}, {"issue_date": "2090-01-01"},
    {"interest_rate": "101"}, {"bank_name": "a\x00b"}, {"reference_number": "<script>"}])
def test_invalid_or_smuggled_fields_rejected(client, world, extra):
    assert client.post("/api/fdr", headers=sign_in(client, world.a_admin), json={**BODY, **extra}).status_code == 422


def test_duplicate_receipt_is_per_institution(client, world):
    a = sign_in(client, world.a_admin)
    new(client, a)
    r = client.post("/api/fdr", headers=a, json={**BODY, "bank_name": "STATE BANK", "reference_number": "AB123"})
    assert r.json()["error"]["code"] == "duplicate_fdr"
    new(client, sign_in(client, world.b_admin))  # allowed, and reveals nothing


@pytest.mark.parametrize("name,mime,data", [
    ("shell.php", "application/x-php", b"<?php ?>"), ("shell.php", "application/pdf", PDF),
    ("page.html", "text/html", b"<script>"), ("x.svg", "image/svg+xml", b"<svg/>"),
    ("fake.pdf", "application/pdf", b"MZ\x90\x00"), ("fake.pdf", "application/pdf", PNG),
    ("cut.pdf", "application/pdf", b"%PDF-1.4 no end"), ("a.pdf", "image/png", PDF), ("a.png", "image/png", PDF),
    (".pdf", "application/pdf", PDF), ("empty.pdf", "application/pdf", b"")])
def test_bad_files_refused(client, db, world, name, mime, data):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    assert upload(client, h, f["id"], data, name, mime).status_code == 422
    assert client.get(f"/api/fdr/{f['id']}/documents", headers=h).json() == []
    assert events(db, "document.rejected", world.a_admin)


@pytest.mark.parametrize("payload", [
    b"X5O!P%@AP-EICAR-STANDARD-ANTIVIRUS-TEST-FILE!", b"<</S/JavaScript/JS(app.alert(1))>>",
    b"<</S/J#61vaScript>>", b"<</S/Launch>>", b"<</EmbeddedFiles 3 0 R>>"])
def test_prototype_scanner_refuses(client, db, world, payload):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    r = upload(client, h, f["id"], PDF.replace(b"trailer", payload + b"\ntrailer"))
    assert r.json()["error"]["code"] == "file_rejected"
    assert events(db, "document.rejected", world.a_admin)[0].severity == "high"


@pytest.mark.parametrize("name,shown", [
    ("../../../etc/cron.d/x.pdf", "x.pdf"), ("..\\..\\windows\\y.PDF", "y.pdf"), ("a b\u0930.pdf", "a b\u0930.pdf")])
def test_client_filename_never_reaches_the_disk(client, db, world, name, shown):
    h = sign_in(client, world.a_admin)
    doc = upload(client, h, new(client, h)["id"], name=name).json()
    assert doc["original_name"] == shown and "stored_name" not in doc
    stored = db.get(FdrDocument, uuid.UUID(doc["id"])).stored_name
    assert len(stored) == 32 and (settings.storage_dir / stored).read_bytes() == PDF
    for path in (f"/storage/{stored}", f"/{stored}", "/storage/../.env"):
        assert client.get(path).status_code == 404


def test_images_accepted_duplicates_refused_and_draft_delete(client, db, world):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    assert upload(client, h, f["id"], PNG, "a.png", "image/png").status_code == 201
    doc = upload(client, h, f["id"], JPG, "a.jpg", "image/jpeg").json()
    assert upload(client, h, f["id"], JPG, "b.jpg", "image/jpeg").json()["error"]["code"] == "duplicate_document"
    stored = db.get(FdrDocument, uuid.UUID(doc["id"])).stored_name
    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 204
    assert not (settings.storage_dir / stored).exists()
    assert len(client.get(f"/api/fdr/{f['id']}/documents", headers=h).json()) == 1


def test_altered_file_is_not_served(client, db, world):
    h = sign_in(client, world.a_admin)
    doc = upload(client, h, new(client, h)["id"]).json()
    row = db.scalar(select(FdrDocument).where(FdrDocument.id == uuid.UUID(doc["id"])))
    (settings.storage_dir / row.stored_name).write_bytes(PDF + b"tampered")
    assert client.get(f"/api/documents/{doc['id']}/download", headers=h).status_code == 409
    assert events(db, "document.integrity_failure", world.a_admin)[0].severity == "critical"
    row.stored_name = "../../.env"  # even an altered database row cannot reach other files
    db.commit()
    assert client.get(f"/api/documents/{doc['id']}/download", headers=h).status_code == 409


def test_files_can_live_in_the_database(client, db, world, monkeypatch):
    monkeypatch.setattr(settings, "document_storage", "database")
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    doc = upload(client, h, f["id"]).json()
    url = f"/api/documents/{doc['id']}/download"
    assert client.get(url, headers=h).content == PDF
    stored = db.get(FdrDocument, uuid.UUID(doc["id"])).stored_name
    assert not (settings.storage_dir / stored).exists()
    assert client.get(url, headers=sign_in(client, world.b_admin)).status_code == 404
    db.execute(update(DocumentFile).where(DocumentFile.stored_name == stored).values(content=PDF + b"tampered"))
    db.commit()
    assert client.get(url, headers=h).status_code == 409
    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 204
    assert db.scalar(select(DocumentFile.stored_name).where(DocumentFile.stored_name == stored)) is None


def test_size_limits(client, world):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    pad = lambda n: PDF[:9] + b"%" + b"0" * n + b"\n" + PDF[9:]  # noqa: E731
    assert upload(client, h, f["id"], pad(9 * 1024 * 1024)).status_code == 201
    assert upload(client, h, f["id"], pad(10 * 1024 * 1024)).status_code == 413
    assert upload(client, h, f["id"], pad(12 * 1024 * 1024)).status_code == 413
    # Without a genuine token the small limit applies before the body is read.
    assert upload(client, {"Authorization": "Bearer junk"}, f["id"], pad(2 * 1024 * 1024)).status_code == 413


def test_upload_rate_limit(client, world):
    h = sign_in(client, world.a_admin)
    f = new(client, h)
    codes = [upload(client, h, f["id"], b"x").status_code for _ in range(21)]
    assert codes == [422] * 20 + [429]


def test_every_status_is_reachable():
    from app.services.workflow import ADMIN, VERIFICATION
    assert set(VERIFICATION) == set(VerificationStatus) and set(ADMIN) == {None, *AdminStatus}
    assert set().union(*VERIFICATION.values()) == set(VerificationStatus) - {VerificationStatus.DRAFT}
    assert set().union(*ADMIN.values()) == set(AdminStatus)
