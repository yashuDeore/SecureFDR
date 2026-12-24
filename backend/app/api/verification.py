import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.models import BankCheck, FdrRecord
from app.models.enums import BankCheckStatus
from app.schemas.common import Page, PageParams, Search, contains
from app.schemas.fdr import FdrOut
from app.schemas.verification import (ApproveInput, BankAnswerInput, BankTask, CheckOut, DecisionOut, QueueItem,
                                      RejectInput, ReviewOut)
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import fdr as fdrs
from app.services import verification as service

router = APIRouter(prefix="/api", tags=["Verification"])

Reader = Annotated[Principal, Depends(require(P.FDR_READ_OWN, P.FDR_READ_ALL))]
Officer = Annotated[Principal, Depends(require(P.FDR_VERIFY))]
Bank = Annotated[Principal, Depends(require(P.BANK_SIMULATE))]


@router.get("/verifications/pending", response_model=Page[QueueItem])
def queue(principal: Officer, db: Db, paging: Annotated[PageParams, Depends()], search: Search = None,
          verification_status: Literal["pending_verification", "under_review"] | None = None):
    """FDRs waiting for a decision, longest waiting first."""
    stmt = fdrs.visible(select(FdrRecord), principal).where(
        FdrRecord.verification_status.in_([verification_status] if verification_status else service.OPEN))
    if search:
        like = contains(search)
        stmt = stmt.where(or_(FdrRecord.bank_name.ilike(like), FdrRecord.reference_number.ilike(like)))
    page = paging.run(db, stmt.options(joinedload(FdrRecord.reviewer)), FdrRecord.submitted_at, FdrRecord.serial)
    checks = service.latest_checks(db, page["items"])
    page["items"] = [{"fdr": f, "reviewer": f.reviewer, "bank_check": checks.get(f.id)} for f in page["items"]]
    return page


@router.get("/fdr/{fdr_id}/review", response_model=ReviewOut)
def review(fdr_id: uuid.UUID, principal: Officer, db: Db):
    """What an officer needs besides the FDR itself: reviewer, bank reply and possible duplicates."""
    f = fdrs.get(db, principal, fdr_id)
    return {"fdr": f, "reviewer": f.reviewer, "bank_check": service.latest_checks(db, [f]).get(f.id),
            "duplicates": service.possible_duplicates(db, f)}


@router.get("/fdr/{fdr_id}/decisions", response_model=list[DecisionOut])
def list_decisions(fdr_id: uuid.UUID, principal: Reader, db: Db):
    return service.decisions(db, principal, fdr_id)


@router.post("/fdr/{fdr_id}/review", response_model=FdrOut)
def start_review(fdr_id: uuid.UUID, principal: Officer, db: Db):
    """Assigns the FDR to the caller. Also takes over a review another officer left open."""
    return service.start(db, principal, fdr_id)


@router.post("/fdr/{fdr_id}/bank-check", response_model=CheckOut, status_code=201)
def request_bank_check(fdr_id: uuid.UUID, principal: Officer, db: Db):
    """Asks the SIMULATED bank. No real bank is contacted."""
    return service.request_check(db, principal, fdr_id)


@router.post("/fdr/{fdr_id}/verify", response_model=FdrOut)
def approve(fdr_id: uuid.UUID, body: ApproveInput, principal: Officer, db: Db):
    """Needs a matching simulated bank reply for the current submission."""
    return service.approve(db, principal, fdr_id, body)


@router.post("/fdr/{fdr_id}/reject", response_model=FdrOut)
def reject(fdr_id: uuid.UUID, body: RejectInput, principal: Officer, db: Db):
    """Returns the FDR to the institution with the reason."""
    return service.reject(db, principal, fdr_id, body)


def _task(c: BankCheck) -> dict:
    f = c.fdr
    return {**{k: getattr(c, k) for k in ("id", "status", "result", "note", "created_at", "answered_at")},
            **{k: getattr(f, k) for k in ("fdr_code", "bank_name", "branch", "reference_number", "amount",
                                          "issue_date", "maturity_date", "interest_rate")},
            "institution_name": f.institution.name}


@router.get("/bank-checks", response_model=Page[BankTask])
def list_bank_checks(_: Bank, db: Db, paging: Annotated[PageParams, Depends()],
                     status: BankCheckStatus = BankCheckStatus.PENDING):
    """SIMULATED bank desk: requests from officers."""
    newest = BankCheck.created_at if status == BankCheckStatus.PENDING else BankCheck.created_at.desc()
    page = paging.run(db, select(BankCheck).where(BankCheck.status == status), newest, BankCheck.id)
    page["items"] = [_task(c) for c in page["items"]]
    return page


@router.post("/bank-checks/{check_id}/answer", response_model=BankTask)
def answer_bank_check(check_id: uuid.UUID, body: BankAnswerInput, principal: Bank, db: Db):
    return _task(service.answer_check(db, principal, check_id, body))
