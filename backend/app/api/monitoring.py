from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy import select

from app.models import AuditLog, SecurityEvent
from app.models.enums import EventCategory, Outcome, Severity
from app.schemas.common import Page, PageParams
from app.schemas.logs import AuditOut, ChainOut, SecurityEventOut
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import audit

router = APIRouter(prefix="/api", tags=["Security monitoring"])

AuditReader = Annotated[Principal, Depends(require(P.AUDIT_READ))]
SecurityReader = Annotated[Principal, Depends(require(P.SECURITY_READ))]
Name = Annotated[str | None, Query(max_length=64, pattern=r"^[a-z_.]+$")]


def _between(stmt, column, since: datetime | None, until: datetime | None):
    if since:
        stmt = stmt.where(column >= since)
    if until:
        stmt = stmt.where(column < until)
    return stmt


@router.get("/audit-logs", response_model=Page[AuditOut])
def list_audit_logs(_: AuditReader, db: Db, paging: Annotated[PageParams, Depends()], action: Name = None,
                    outcome: Outcome | None = None, since: AwareDatetime | None = None,
                    until: AwareDatetime | None = None):
    stmt = _between(select(AuditLog), AuditLog.created_at, since, until)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome)
    return paging.run(db, stmt, AuditLog.id.desc())


@router.get("/audit-logs/verify", response_model=ChainOut)
def verify_audit_chain(_: AuditReader, db: Db):
    """Recomputes the hash chain. Keep a copy of head_hash elsewhere to detect removed newest entries."""
    return audit.verify_chain(db)


@router.get("/security/events", response_model=Page[SecurityEventOut])
def list_security_events(_: SecurityReader, db: Db, paging: Annotated[PageParams, Depends()],
                         event_type: Name = None, category: EventCategory | None = None,
                         severity: Severity | None = None, since: AwareDatetime | None = None,
                         until: AwareDatetime | None = None):
    stmt = _between(select(SecurityEvent), SecurityEvent.created_at, since, until)
    for column, value in ((SecurityEvent.event_type, event_type), (SecurityEvent.category, category),
                          (SecurityEvent.severity, severity)):
        if value:
            stmt = stmt.where(column == value)
    return paging.run(db, stmt, SecurityEvent.created_at.desc(), SecurityEvent.id)
