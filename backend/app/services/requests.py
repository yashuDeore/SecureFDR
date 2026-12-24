"""Renewal and release requests: an institution asks, an officer decides.

Every function locks the FDR row first. One deposit can have only one open request of either kind,
because opening one moves the deposit out of the states that allow another.
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.clock import today
from app.core.errors import ApiError, conflict, not_found
from app.models import FdrRecord, FdrRenewal, ReleaseRequest
from app.models.enums import AdminStatus, RequestStatus
from app.schemas.requests import DecisionInput, ReleaseInput, RenewalInput
from app.security.dependencies import Principal
from app.security.permissions import P
from app.services import audit, workflow
from app.services import fdr as fdrs
from app.services.notifications import holders, notify, tell_institution


def _save(db: Session, principal: Principal, action: str, row, detail: dict):
    db.flush()
    audit.record(db, action, actor=principal.user, target=(row.__tablename__, row.id),
                 detail={"fdr_id": str(row.fdr_id), **detail})
    db.commit()
    db.refresh(row)
    return row


def _asked(db: Session, row, fdr: FdrRecord, name: str, permission: P) -> None:
    db.flush()
    notify(db, holders(db, permission), f"{name}.request", row.id, f"{fdr.fdr_code}: {name} requested",
           f"{fdr.institution.name} is waiting for your decision.", fdr)


def request_renewal(db: Session, principal: Principal, fdr_id: uuid.UUID, body: RenewalInput) -> FdrRenewal:
    fdr = workflow.lock(db, fdrs.get(db, principal, fdr_id))
    workflow.move_admin(fdr, AdminStatus.RENEWAL_PENDING)
    if body.new_issue_date < fdr.maturity_date:
        raise ApiError(422, "renewal_too_early", "The new issue date cannot be before the current maturity date")
    fdrs.check_duplicate(db, fdr.institution_id, fdr.bank_name, body.new_reference_number)
    row = FdrRenewal(**body.model_dump(), fdr_id=fdr.id, requested_by=principal.user.id)
    db.add(row)
    _asked(db, row, fdr, "renewal", P.RENEWAL_DECIDE)
    return _save(db, principal, "renewal.request", row, {})


def request_release(db: Session, principal: Principal, fdr_id: uuid.UUID, body: ReleaseInput) -> ReleaseRequest:
    fdr = workflow.lock(db, fdrs.get(db, principal, fdr_id))
    workflow.move_admin(fdr, AdminStatus.RELEASE_REQUESTED)
    row = ReleaseRequest(**body.model_dump(), fdr_id=fdr.id, requested_by=principal.user.id)
    db.add(row)
    _asked(db, row, fdr, "release", P.RELEASE_DECIDE)
    return _save(db, principal, "release.request", row, {"type": str(body.request_type)})


def _open(db: Session, principal: Principal, model, request_id: uuid.UUID):
    row = db.get(model, request_id)
    if row is None:
        raise not_found()
    fdr = workflow.lock(db, fdrs.get(db, principal, row.fdr_id))
    db.refresh(row)
    if row.status != RequestStatus.PENDING:
        raise conflict("This request was already decided", "already_decided")
    if principal.user.id in (row.requested_by, fdr.created_by):  # possible when an account changed role
        raise ApiError(403, "own_request", "You made this request or entered this FDR, so another officer must decide")
    return row, fdr


def _decide(db: Session, principal: Principal, action: str, row, body: DecisionInput, detail: dict):
    row.status, row.decision_note = body.decision, body.note or None
    row.decided_by, row.decided_at = principal.user.id, datetime.now(UTC)
    name = action.split(".")[0]
    approved = body.decision == RequestStatus.APPROVED
    tell_institution(db, row.fdr, action, row.id, f"{row.fdr.fdr_code}: {name} {'approved' if approved else 'refused'}",
                     "Open it to see the decision." if name == "release" or not approved
                     else "Open it to find the new deposit and upload its receipt.")
    return _save(db, principal, action, row, {"decision": str(body.decision), **detail})


def decide_renewal(db: Session, principal: Principal, request_id: uuid.UUID, body: DecisionInput) -> FdrRenewal:
    row, fdr = _open(db, principal, FdrRenewal, request_id)
    if body.decision == RequestStatus.REJECTED:
        workflow.move_admin(fdr, workflow.status_for_dates(fdr.maturity_date, today()))
        return _decide(db, principal, "renewal.decide", row, body, {})
    fdrs.check_duplicate(db, fdr.institution_id, fdr.bank_name, row.new_reference_number)
    workflow.move_admin(fdr, AdminStatus.RENEWED)
    # The renewed deposit is a new receipt. It starts as a draft and is verified like any other.
    new = FdrRecord(institution_id=fdr.institution_id, created_by=row.requested_by, bank_name=fdr.bank_name,
                    branch=fdr.branch, reference_number=row.new_reference_number, amount=row.new_amount,
                    issue_date=row.new_issue_date, maturity_date=row.new_maturity_date,
                    interest_rate=row.new_interest_rate)
    db.add(new)
    db.flush()
    row.new_fdr_id = new.id
    return _decide(db, principal, "renewal.decide", row, body, {"new_fdr_id": str(new.id)})


def decide_release(db: Session, principal: Principal, request_id: uuid.UUID, body: DecisionInput) -> ReleaseRequest:
    row, fdr = _open(db, principal, ReleaseRequest, request_id)
    approved = body.decision == RequestStatus.APPROVED
    workflow.move_admin(fdr, AdminStatus.RELEASED if approved
                        else workflow.status_for_dates(fdr.maturity_date, today()))
    return _decide(db, principal, "release.decide", row, body, {"type": str(row.request_type)})
