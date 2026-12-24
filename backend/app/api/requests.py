import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select

from app.models import FdrRecord, FdrRenewal, ReleaseRequest
from app.models.enums import RequestStatus
from app.schemas.common import Page, PageParams
from app.schemas.requests import DecisionInput, ReleaseInput, ReleaseOut, RenewalInput, RenewalOut
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import requests as service
from app.services.fdr import visible

router = APIRouter(prefix="/api", tags=["Renewals and releases"])
Reader = Annotated[Principal, Depends(require(P.FDR_READ_OWN, P.FDR_READ_ALL))]


def _page(model, principal, db, paging, status, match):
    stmt = visible(select(model).join(FdrRecord, FdrRecord.id == model.fdr_id), principal)
    if status:
        stmt = stmt.where(model.status == status)
    if match is not None:
        stmt = stmt.where(match)
    # Open requests: longest waiting first. Everything else: newest first.
    newest = model.created_at if status == RequestStatus.PENDING else model.created_at.desc()
    return paging.run(db, stmt, newest, model.id)


@router.get("/renewals", response_model=Page[RenewalOut])
def list_renewals(principal: Reader, db: Db, paging: Annotated[PageParams, Depends()],
                  status: RequestStatus | None = None, fdr_id: uuid.UUID | None = None):
    """fdr_id matches the deposit that was renewed and the one that replaced it."""
    match = or_(FdrRenewal.fdr_id == fdr_id, FdrRenewal.new_fdr_id == fdr_id) if fdr_id else None
    return _page(FdrRenewal, principal, db, paging, status, match)


@router.post("/fdr/{fdr_id}/renewal", response_model=RenewalOut, status_code=201)
def request_renewal(fdr_id: uuid.UUID, body: RenewalInput, db: Db,
                    principal: Annotated[Principal, Depends(require(P.RENEWAL_REQUEST))]):
    return service.request_renewal(db, principal, fdr_id, body)


@router.post("/renewals/{request_id}/decision", response_model=RenewalOut)
def decide_renewal(request_id: uuid.UUID, body: DecisionInput, db: Db,
                   principal: Annotated[Principal, Depends(require(P.RENEWAL_DECIDE))]):
    """Approval marks the old deposit renewed and creates a draft for the new receipt."""
    return service.decide_renewal(db, principal, request_id, body)


@router.get("/releases", response_model=Page[ReleaseOut])
def list_releases(principal: Reader, db: Db, paging: Annotated[PageParams, Depends()],
                  status: RequestStatus | None = None, fdr_id: uuid.UUID | None = None):
    return _page(ReleaseRequest, principal, db, paging, status, ReleaseRequest.fdr_id == fdr_id if fdr_id else None)


@router.post("/fdr/{fdr_id}/release-request", response_model=ReleaseOut, status_code=201)
def request_release(fdr_id: uuid.UUID, body: ReleaseInput, db: Db,
                    principal: Annotated[Principal, Depends(require(P.RELEASE_REQUEST))]):
    return service.request_release(db, principal, fdr_id, body)


@router.post("/releases/{request_id}/decision", response_model=ReleaseOut)
def decide_release(request_id: uuid.UUID, body: DecisionInput, db: Db,
                   principal: Annotated[Principal, Depends(require(P.RELEASE_DECIDE))]):
    """Records the decision only. SecureFDR never moves money."""
    return service.decide_release(db, principal, request_id, body)
