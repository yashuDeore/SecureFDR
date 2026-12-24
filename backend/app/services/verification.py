"""Officer review and the SIMULATED bank check.

Approval always needs a person, and three separate accounts: the institution that entered
the FDR, the officer who decides, and the simulated bank that confirmed it.
Every function locks the FDR row first, so concurrent decisions queue up behind each other.
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.clock import today
from app.core.errors import ApiError, conflict, not_found
from app.models import BankCheck, FdrDocument, FdrRecord, FdrVerification
from app.models.enums import (BankCheckResult, BankCheckStatus, VerificationDecision, VerificationStatus)
from app.schemas.verification import ApproveInput, BankAnswerInput, RejectInput
from app.security.dependencies import Principal
from app.security.permissions import P
from app.services import audit, workflow
from app.services import fdr as fdrs
from app.services.notifications import holders, notify, tell_institution

OPEN = (VerificationStatus.PENDING_VERIFICATION, VerificationStatus.UNDER_REVIEW)


def latest_checks(db: Session, records: list[FdrRecord]) -> dict[uuid.UUID, BankCheck]:
    """The newest check of each FDR's current submission."""
    rows = db.scalars(select(BankCheck).join(FdrRecord, FdrRecord.id == BankCheck.fdr_id).where(
        BankCheck.fdr_id.in_([f.id for f in records]), BankCheck.submission_at == FdrRecord.submitted_at)
        .order_by(BankCheck.created_at))
    return {c.fdr_id: c for c in rows}


def _for_officer(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    fdr = workflow.lock(db, fdrs.get(db, principal, fdr_id))
    if fdr.created_by == principal.user.id:  # possible when an account changed role
        raise ApiError(403, "own_fdr", "You entered this FDR, so another officer must review it")
    return fdr


def _reviewing(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    fdr = _for_officer(db, principal, fdr_id)
    if fdr.verification_status != VerificationStatus.UNDER_REVIEW:
        raise conflict("Start the review first. This FDR is not under review", "not_under_review")
    if fdr.reviewer_id != principal.user.id:
        raise conflict("Another officer is reviewing this FDR. Take over the review first", "not_reviewer")
    return fdr


def start(db: Session, principal: Principal, fdr_id: uuid.UUID) -> FdrRecord:
    """Claim an FDR, or take over a review that another officer left open."""
    fdr = _for_officer(db, principal, fdr_id)
    previous = fdr.reviewer_id
    if fdr.verification_status == VerificationStatus.UNDER_REVIEW:
        if previous == principal.user.id:
            return fdr
        action = "fdr.review_takeover"
    else:
        workflow.move_verification(fdr, VerificationStatus.UNDER_REVIEW)
        previous, action = None, "fdr.review_start"
    fdr.reviewer_id = principal.user.id
    db.flush()
    audit.record(db, action, actor=principal.user, target=("fdr_records", fdr.id),
                 detail={"previous_reviewer": str(previous)} if previous else None)
    db.commit()
    db.refresh(fdr)
    return fdr


def request_check(db: Session, principal: Principal, fdr_id: uuid.UUID) -> BankCheck:
    fdr = _reviewing(db, principal, fdr_id)
    current = latest_checks(db, [fdr]).get(fdr.id)
    if current and current.status == BankCheckStatus.PENDING:
        raise conflict("The simulated bank has not answered the last request yet", "check_pending")
    check = BankCheck(fdr_id=fdr.id, submission_at=fdr.submitted_at, requested_by=principal.user.id)
    db.add(check)
    db.flush()
    notify(db, holders(db, P.BANK_SIMULATE), "bank_check.request", check.id, f"{fdr.fdr_code} needs a bank check",
           "An officer asked for a simulated bank check.", fdr)
    audit.record(db, "bank_check.request", actor=principal.user, target=("bank_checks", check.id),
                 detail={"fdr_id": str(fdr.id), "simulated": True})
    db.commit()
    db.refresh(check)
    return check


def answer_check(db: Session, principal: Principal, check_id: uuid.UUID, body: BankAnswerInput) -> BankCheck:
    check = db.get(BankCheck, check_id)
    if check is None:
        raise not_found()
    workflow.lock(db, check.fdr)
    db.refresh(check)
    if check.status != BankCheckStatus.PENDING:
        raise conflict("This request was already answered or cancelled", "check_closed")
    if principal.user.id in (check.requested_by, check.fdr.created_by):
        raise ApiError(403, "own_request", "You entered or are reviewing this FDR, so another account must answer")
    check.status, check.result, check.note = BankCheckStatus.ANSWERED, body.result, body.note or None
    check.answered_by, check.answered_at = principal.user.id, datetime.now(UTC)
    db.flush()
    notify(db, [check.fdr.reviewer_id], "bank_check.answer", check.id, f"The bank answered about {check.fdr.fdr_code}",
           "Open it to see the simulated reply and decide.", check.fdr)
    audit.record(db, "bank_check.answer", actor=principal.user, target=("bank_checks", check.id),
                 detail={"fdr_id": str(check.fdr_id), "result": str(body.result), "simulated": True})
    db.commit()
    db.refresh(check)
    return check


def _decide(db: Session, principal: Principal, fdr: FdrRecord, decision: VerificationDecision,
            observations: str, discrepancies: list[str] | None, check: BankCheck | None) -> FdrRecord:
    row = FdrVerification(
        fdr_id=fdr.id, officer_id=principal.user.id, decision=decision, observations=observations,
        discrepancies=discrepancies,
        simulated_bank_check={"id": str(check.id), "status": str(check.status),
                              "result": check.result and str(check.result)} if check else None)
    db.add(row)
    db.flush()
    approved = decision == VerificationDecision.VERIFIED
    tell_institution(db, fdr, "decision", row.id, f"{fdr.fdr_code} was {'approved' if approved else 'rejected'}",
                     "The deposit is now active." if approved else "Open it to read the reason and correct it.")
    detail = {"bank_check": check.result and str(check.result)} if check else {}
    if discrepancies:
        detail["discrepancies"] = discrepancies
    audit.record(db, "fdr.verify" if approved else "fdr.reject",
                 actor=principal.user, target=("fdr_records", fdr.id), detail=detail)
    db.commit()
    db.refresh(fdr)
    return fdr


def approve(db: Session, principal: Principal, fdr_id: uuid.UUID, body: ApproveInput) -> FdrRecord:
    fdr = _reviewing(db, principal, fdr_id)
    check = latest_checks(db, [fdr]).get(fdr.id)
    if check is None or check.result != BankCheckResult.MATCH:
        raise conflict("Approval needs a matching reply from the simulated bank", "bank_check_required")
    workflow.move_verification(fdr, VerificationStatus.VERIFIED)
    workflow.move_admin(fdr, workflow.status_for_dates(fdr.maturity_date, today()))
    return _decide(db, principal, fdr, VerificationDecision.VERIFIED, body.observations, None, check)


def reject(db: Session, principal: Principal, fdr_id: uuid.UUID, body: RejectInput) -> FdrRecord:
    fdr = _reviewing(db, principal, fdr_id)
    check = latest_checks(db, [fdr]).get(fdr.id)
    if check and check.status == BankCheckStatus.PENDING:
        db.execute(update(BankCheck).where(BankCheck.id == check.id).values(status=BankCheckStatus.CANCELLED))
        db.refresh(check)
    workflow.move_verification(fdr, VerificationStatus.REJECTED)
    return _decide(db, principal, fdr, VerificationDecision.REJECTED, body.observations,
                   [str(d) for d in dict.fromkeys(body.discrepancies)], check)


def possible_duplicates(db: Session, fdr: FdrRecord) -> list[dict]:
    """Other submitted FDRs with the same receipt number or the same file. A hint, never a decision."""
    hashes = select(FdrDocument.sha256).where(FdrDocument.fdr_id == fdr.id)
    same_file = FdrRecord.id.in_(select(FdrDocument.fdr_id).where(FdrDocument.sha256.in_(hashes)))
    same_number = FdrRecord.reference_number == fdr.reference_number
    rows = db.execute(select(FdrRecord, same_number, same_file).where(
        FdrRecord.id != fdr.id, FdrRecord.verification_status != VerificationStatus.DRAFT,
        or_(same_number, same_file)).order_by(same_number.desc(), FdrRecord.serial.desc()).limit(20)).all()
    return [{"id": f.id, "fdr_code": f.fdr_code, "institution_name": f.institution.name,
             "same": [name for name, hit in (("receipt_number", number), ("document", file)) if hit]}
            for f, number, file in rows]


def decisions(db: Session, principal: Principal, fdr_id: uuid.UUID) -> list[FdrVerification]:
    fdr = fdrs.get(db, principal, fdr_id)
    return db.scalars(select(FdrVerification).where(FdrVerification.fdr_id == fdr.id)
                      .order_by(FdrVerification.created_at.desc())).all()
