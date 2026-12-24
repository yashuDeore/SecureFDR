import uuid

import pymupdf
import pytest

from app.core.config import REPO_ROOT, settings
from app.models import FdrDocument, FdrRecord
from app.services import reading

from .conftest import audits, sign_in
from .test_fdr import PDF, PNG, new, upload

SAMPLE = (REPO_ROOT / "samples" / "sample-fdr-receipt.pdf").read_bytes()
TYPED = {"bank_name": "Bank of India", "branch": "Shivajinagar", "reference_number": "SAMPLE/2026/001", "amount": "500000",
         "issue_date": "2026-12-01", "maturity_date": "2027-11-01", "interest_rate": "6.75"}


@pytest.fixture
def draft(client, world):
    h = sign_in(client, world.a_admin)
    return h, new(client, h, **TYPED)


def read(client, h, doc):
    return client.post(f"/api/documents/{doc['id']}/read", headers=h)


def results(client, h, fdr):
    first = client.get(f"/api/fdr/{fdr['id']}/comparison", headers=h).json()[0]
    return first, {r["field"]: r["result"] for r in first["rows"]}


def test_real_pdf_is_read_and_compared(client, db, world, draft):
    h, f = draft
    doc = upload(client, h, f["id"], SAMPLE).json()
    assert results(client, h, f)[0]["status"] == "pending"
    assert read(client, h, doc).json()["ocr_status"] == "completed"
    _, got = results(client, h, f)
    assert got == {"bank_name": "differs", "branch": "match", "reference_number": "match", "amount": "match",
                   "issue_date": "match", "maturity_date": "differs", "interest_rate": "match", "institution": "differs"}
    # Correcting the form changes the comparison without reading the file again.
    fixed = {**TYPED, "bank_name": "Example Bank of India", "maturity_date": "2027-12-01"}
    assert client.put(f"/api/fdr/{f['id']}", headers=h, json=fixed).status_code == 200
    _, got = results(client, h, f)
    assert got["bank_name"] == got["maturity_date"] == "match"
    assert read(client, h, doc).status_code == 200 and len(audits(db, "document.read", target_id=doc["id"])) == 1
    row = db.get(FdrRecord, uuid.UUID(f["id"]))
    assert row.verification_status == "draft" and row.admin_status is None  # reading decides nothing
    assert "Fictional" not in str(db.get(FdrDocument, uuid.UUID(doc["id"])).ocr_fields)  # full text is not kept


def test_unreadable_files(client, draft, monkeypatch):
    h, f = draft
    monkeypatch.setattr(reading, "find_tesseract", lambda: "")
    with pymupdf.open(stream=SAMPLE, filetype="pdf") as pdf:
        locked = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    for data, name, mime, status in ((locked, "locked.pdf", "application/pdf", "failed"),
                                     (PDF.replace(b"%%EOF", b"broken %%EOF"), "bad.pdf", "application/pdf", None),
                                     (PNG, "photo.png", "image/png", "unavailable")):
        got = read(client, h, upload(client, h, f["id"], data, name, mime).json())
        assert got.status_code == 200 and (status is None or got.json()["ocr_status"] == status)
        assert results(client, h, f)[0]["rows"] == []


def test_access(client, world, draft):
    h, f = draft
    doc = upload(client, h, f["id"], SAMPLE).json()
    url = f"/api/fdr/{f['id']}/comparison"
    other, officer = sign_in(client, world.b_admin), sign_in(client, world.officer)
    for who in (other, officer):  # another institution, and an officer while it is a draft
        assert read(client, who, doc).status_code == 404 and client.get(url, headers=who).status_code == 404
    for user in (world.root, world.bank):
        assert read(client, sign_in(client, user), doc).status_code == 403
    client.post(f"/api/fdr/{f['id']}/submit", headers=h)
    assert read(client, officer, doc).json()["ocr_status"] == "completed"
    assert client.get(url, headers=officer).json()[0]["engine"] == "pdf-text"


def test_altered_file_is_not_read(client, db, draft):
    h, f = draft
    doc = upload(client, h, f["id"], SAMPLE).json()
    (settings.storage_dir / db.get(FdrDocument, uuid.UUID(doc["id"])).stored_name).write_bytes(PDF)
    assert read(client, h, doc).json()["error"]["code"] == "document_unavailable"


def test_busy_reader_says_so(client, draft, monkeypatch):
    h, f = draft
    doc = upload(client, h, f["id"], SAMPLE).json()

    class Full:
        def acquire(self, timeout):
            return False
    monkeypatch.setattr(reading, "_slots", Full())
    assert read(client, h, doc).json()["error"]["code"] == "reader_busy"
    assert client.get(f"/api/fdr/{f['id']}", headers=h).status_code == 200
