"""Document reading. It helps people compare; it never approves, rejects or changes an FDR."""
import json
import logging
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from threading import BoundedSemaphore

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError, conflict, not_found
from app.models import FdrDocument, FdrRecord
from app.models.enums import OcrStatus, ScanStatus
from app.security import files
from app.security.dependencies import Principal
from app.services import audit
from app.services import fdr as fdrs
from app.services.receipt_text import compare, find_fields

log = logging.getLogger("securefdr")
WORKER = Path(__file__).with_name("read_worker.py")
_slots = BoundedSemaphore(2)  # parsing is the most expensive thing a user can trigger
_KEEP = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "TMPDIR", "LD_LIBRARY_PATH")


def find_tesseract() -> str:
    default = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Tesseract-OCR" / "tesseract.exe"
    return settings.tesseract_path or shutil.which("tesseract") or (str(default) if default.is_file() else "")


def extract(data: bytes, mime: str) -> dict:
    """Run the worker. Returns status, engine and fields; the full text is not kept."""
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(WORKER), mime, find_tesseract()], input=data, capture_output=True,
            timeout=settings.read_timeout_seconds, env={k: os.environ[k] for k in _KEEP if k in os.environ})
        result = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        result = {"status": "failed", "reason": "timeout"}
    except (OSError, ValueError):
        result = {"status": "failed", "reason": "reader_crashed"}
    if result["status"] == "failed":
        log.warning("document reading failed: %s", result.get("reason"))
        return {"status": OcrStatus.FAILED, "reason": result.get("reason")}
    if result["status"] == "unavailable":
        return {"status": OcrStatus.UNAVAILABLE}
    return {"status": OcrStatus.COMPLETED, "engine": result["engine"], "fields": find_fields(result["rows"])}


def read(db: Session, principal: Principal, document_id: uuid.UUID) -> FdrDocument:
    doc = db.get(FdrDocument, document_id)
    if doc is None:
        raise not_found()
    fdrs.get(db, principal, doc.fdr_id)  # access always goes through the FDR
    if doc.scan_status != ScanStatus.CLEAN:
        raise conflict("Only files that passed the check can be read", "not_clean")
    if doc.ocr_status == OcrStatus.COMPLETED:
        return doc
    data, mime = files.load(db, doc.stored_name, doc.sha256), doc.mime_type
    if data is None:
        raise ApiError(409, "document_unavailable", "The stored document is missing or was altered")
    db.commit()  # give the database connection back while the worker runs
    if not _slots.acquire(timeout=5):
        raise ApiError(503, "reader_busy", "Other documents are being read. Try again in a moment", {"Retry-After": "5"})
    try:
        result = extract(data, mime)
    finally:
        _slots.release()
    doc = db.get(FdrDocument, document_id, with_for_update=True, populate_existing=True)
    if doc is None:  # removed while it was being read
        raise not_found()
    status = result.pop("status")
    doc.ocr_status, doc.ocr_fields = status, result or None
    db.flush()
    audit.record(db, "document.read", actor=principal.user, target=("fdr_documents", doc.id),
                 detail={"fdr_id": str(doc.fdr_id), "status": str(status), "engine": result.get("engine")})
    db.commit()
    db.refresh(doc)
    return doc


def comparison(db: Session, principal: Principal, fdr_id: uuid.UUID) -> list[dict]:
    """Computed on request, so it always reflects the details as they are now."""
    fdr: FdrRecord = fdrs.get(db, principal, fdr_id)
    entered = {name: getattr(fdr, name) for name in (
        "bank_name", "branch", "reference_number", "amount", "issue_date", "maturity_date", "interest_rate")}
    entered["institution"] = fdr.institution.name
    docs = db.scalars(select(FdrDocument).where(FdrDocument.fdr_id == fdr.id).order_by(FdrDocument.created_at.desc()))
    return [{"document_id": d.id, "document_name": d.original_name, "status": d.ocr_status,
             "engine": (d.ocr_fields or {}).get("engine"),
             "rows": compare(entered, (d.ocr_fields or {}).get("fields", {})) if d.ocr_status == OcrStatus.COMPLETED else []}
            for d in docs]
