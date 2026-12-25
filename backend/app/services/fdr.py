import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, conflict, not_found
from app.models import FdrDocument, FdrRecord
from app.models.enums import AdminStatus, EventCategory, Outcome, ScanStatus, Severity, VerificationStatus
from app.schemas.fdr import FdrInput
from app.security import files
from app.security.dependencies import Principal, get_scoped, scope
from app.security.permissions import P
from app.services import audit, security_events, workflow
from app.services.notifications import holders, notify

log = logging.getLogger("securefdr")
MAX_DOCUMENTS = 10


FINISHED = (AdminStatus.RENEWED, AdminStatus.RELEASED, AdminStatus.CLOSED)
OPEN = or_(FdrRecord.admin_status.is_(None), FdrRecord.admin_status.not_in(FINISHED))


def visible(stmt: Select, principal: Principal) -> Select:
    stmt = scope(stmt, principal, FdrRecord.institution_id, P.FDR_READ_ALL)
    if principal.can(P.FDR_VERIFY):  # officers see an FDR once it has been submitted
        stmt = stmt.where(FdrRecord.verification_status != VerificationStatus.DRAFT)
    return stmt


def get(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    fdr = get_scoped(db, FdrRecord, fdr_id, principal, FdrRecord.institution_id, P.FDR_READ_ALL)
    if principal.can(P.FDR_VERIFY) and fdr.verification_status == VerificationStatus.DRAFT:
        raise not_found()
    return fdr


def _get_editable(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    fdr = workflow.lock(db, get(db, principal, fdr_id))
    workflow.require_editable(fdr)
    return fdr


def check_duplicate(db: Session, institution_id: uuid.UUID, bank_name: str, reference: str,
                    ignore: uuid.UUID | None = None) -> None:
    if db.scalar(select(FdrRecord.id).where(
            FdrRecord.institution_id == institution_id, FdrRecord.id != (ignore or uuid.UUID(int=0)),
            func.lower(FdrRecord.bank_name) == bank_name.lower(),
            FdrRecord.reference_number == reference)):
        raise conflict("Your institution already has this receipt number for this bank", "duplicate_fdr")


def create(db: Session, principal: Principal, body: FdrInput) -> FdrRecord:
    if principal.institution_id is None:
        raise ApiError(403, "forbidden", "Only institution accounts can add FDRs")
    check_duplicate(db, principal.institution_id, body.bank_name, body.reference_number)
    # The institution comes from the session, never from the request.
    fdr = FdrRecord(**body.model_dump(), institution_id=principal.institution_id, created_by=principal.user.id)
    db.add(fdr)
    db.flush()
    audit.record(db, "fdr.create", actor=principal.user, target=("fdr_records", fdr.id))
    db.commit()
    db.refresh(fdr)
    return fdr


def update(db: Session, principal: Principal, fdr_id: uuid.UUID, body: FdrInput) -> FdrRecord:
    fdr = _get_editable(db, principal, fdr_id)
    check_duplicate(db, fdr.institution_id, body.bank_name, body.reference_number, ignore=fdr.id)
    changes = {k: v for k, v in body.model_dump().items() if getattr(fdr, k) != v}
    detail = {k: {"from": str(getattr(fdr, k)), "to": str(v)} for k, v in changes.items()}
    for name, value in changes.items():
        setattr(fdr, name, value)
    if changes:
        db.flush()
        audit.record(db, "fdr.update", actor=principal.user, target=("fdr_records", fdr.id), detail=detail)
    db.commit()
    db.refresh(fdr)
    return fdr


def submit(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    fdr = workflow.lock(db, get(db, principal, fdr_id))
    previous = str(fdr.verification_status)
    workflow.move_verification(fdr, VerificationStatus.SUBMITTED)
    fdr.reviewer_id = None  # a corrected FDR goes back to the shared queue
    fdr.submitted_at = datetime.now(UTC)  # set together: the next query flushes, and a constraint needs both
    if not db.scalar(select(FdrDocument.id).where(
            FdrDocument.fdr_id == fdr.id, FdrDocument.scan_status == ScanStatus.CLEAN).limit(1)):
        raise ApiError(422, "document_required", "Upload the FDR document before submitting")
    # Scanning finished at upload, so nothing holds the FDR in "submitted" and it joins the queue.
    workflow.move_verification(fdr, VerificationStatus.PENDING_VERIFICATION)
    db.flush()
    notify(db, holders(db, P.FDR_VERIFY), "submitted", f"{fdr.id}:{fdr.submitted_at.isoformat()}",
           f"{fdr.fdr_code} is ready to review", f"{fdr.institution.name} submitted it for verification.", fdr)
    audit.record(db, "fdr.submit", actor=principal.user, target=("fdr_records", fdr.id),
                 detail={"from": previous, "to": str(fdr.verification_status)})
    db.commit()
    db.refresh(fdr)
    return fdr


def add_document(db: Session, principal: Principal, fdr_id: uuid.UUID, filename: str | None,
                 mime: str | None, data: bytes) -> FdrDocument:
    fdr = _get_editable(db, principal, fdr_id)
    target = ("fdr_records", fdr.id)
    try:
        checked = files.check(filename, mime, data)
        threat = files.scan(data, checked.mime)
        if threat:
            raise ApiError(422, "file_rejected", "The file was refused by the security scan")
    except ApiError as exc:
        reason = threat if exc.code == "file_rejected" else exc.code
        db.rollback()
        security_events.record(db, "document.rejected", EventCategory.DOCUMENT,
                               Severity.HIGH if exc.code == "file_rejected" else Severity.MEDIUM,
                               user_id=principal.user.id, detail={"reason": reason, "fdr_id": str(target[1])})
        audit.record(db, "document.upload", actor=principal.user, outcome=Outcome.FAILURE, target=target,
                     detail={"reason": reason})
        db.commit()
        raise
    existing = db.scalars(select(FdrDocument.sha256).where(FdrDocument.fdr_id == fdr.id)).all()
    if checked.sha256 in existing:
        raise conflict("This file is already attached", "duplicate_document")
    if len(existing) >= MAX_DOCUMENTS:
        raise conflict(f"An FDR can have at most {MAX_DOCUMENTS} documents", "too_many_documents")

    stored = files.store(db, data)
    try:
        doc = FdrDocument(fdr_id=fdr.id, uploaded_by=principal.user.id, stored_name=stored,
                          original_name=checked.name, mime_type=checked.mime, size_bytes=len(data),
                          sha256=checked.sha256, scan_status=ScanStatus.CLEAN, scan_engine=files.SCAN_ENGINE)
        db.add(doc)
        db.flush()
        security_events.record(db, "document.uploaded", EventCategory.DOCUMENT, Severity.LOW,
                               user_id=principal.user.id, detail={"document_id": str(doc.id)})
        audit.record(db, "document.upload", actor=principal.user, target=("fdr_documents", doc.id),
                     detail={"fdr_id": str(fdr.id), "sha256": checked.sha256, "size": len(data)})
        db.commit()
    except BaseException:
        files.remove(stored)
        raise
    db.refresh(doc)
    return doc


def documents(db: Session, principal: Principal, fdr_id: uuid.UUID) -> list[FdrDocument]:
    fdr = get(db, principal, fdr_id)
    return db.scalars(select(FdrDocument).where(FdrDocument.fdr_id == fdr.id).order_by(FdrDocument.created_at)).all()


def _document(db: Session, principal: Principal, document_id: uuid.UUID) -> tuple[FdrDocument, FdrRecord]:
    """A document has no tenant of its own, so access always goes through its FDR."""
    doc = db.get(FdrDocument, document_id)
    if doc is None:
        raise not_found()
    return doc, get(db, principal, doc.fdr_id)


def read_document(db: Session, principal: Principal, document_id: uuid.UUID) -> tuple[FdrDocument, bytes]:
    doc, _ = _document(db, principal, document_id)
    data = files.load(db, doc.stored_name, doc.sha256)
    if data is None:
        security_events.record(db, "document.integrity_failure", EventCategory.DOCUMENT, Severity.CRITICAL,
                               user_id=principal.user.id, detail={"document_id": str(doc.id)})
        audit.record(db, "document.download", actor=principal.user, outcome=Outcome.FAILURE,
                     target=("fdr_documents", doc.id), detail={"reason": "integrity"})
        db.commit()
        raise ApiError(409, "document_unavailable", "The stored document is missing or was altered")
    audit.record(db, "document.download", actor=principal.user, target=("fdr_documents", doc.id))
    db.commit()
    return doc, data


def delete_document(db: Session, principal: Principal, document_id: uuid.UUID) -> None:
    doc, fdr = _document(db, principal, document_id)
    workflow.lock(db, fdr)
    if fdr.verification_status != VerificationStatus.DRAFT:
        raise conflict("Documents can only be removed while the FDR is a draft", "not_editable")
    db.delete(doc)
    db.flush()
    audit.record(db, "document.delete", actor=principal.user, target=("fdr_documents", doc.id),
                 detail={"fdr_id": str(fdr.id), "sha256": doc.sha256})
    db.commit()
    try:
        files.remove(doc.stored_name)
    except OSError:
        log.warning("could not remove stored file for document %s", doc.id)
