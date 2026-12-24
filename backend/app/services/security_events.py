"""Security events feed the monitoring dashboard. The audit log is the evidential record."""
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.context import client_ip, request_id, request_line, user_agent
from app.core.database import SessionLocal
from app.models import SecurityEvent, User
from app.models.enums import EventCategory, Outcome, Severity
from app.services import audit


def record(db: Session, event_type: str, category: EventCategory, severity: Severity, *,
           user_id: uuid.UUID | None = None, detail: dict[str, Any] | None = None) -> None:
    db.add(SecurityEvent(
        event_type=event_type, category=category, severity=severity, user_id=user_id,
        ip=client_ip.get(), user_agent=user_agent.get(), request_line=request_line.get(),
        request_id=request_id.get(), detail=detail or {},
    ))


def record_now(event_type: str, category: EventCategory, severity: Severity, *,
               user_id: uuid.UUID | None = None, detail: dict[str, Any] | None = None) -> None:
    """Commit on a separate session, for requests that are about to be refused."""
    with SessionLocal() as db:
        record(db, event_type, category, severity, user_id=user_id, detail=detail)
        db.commit()


def record_denial(actor: User, event_type: str, severity: Severity, *,
                  target: tuple[str, Any] | None = None, detail: dict[str, Any] | None = None) -> None:
    """Store an unauthorized access attempt as both a security event and an audit entry."""
    with SessionLocal() as db:
        full = {**(detail or {}), **({"target_type": target[0], "target_id": str(target[1])} if target else {})}
        record(db, event_type, EventCategory.AUTHORIZATION, severity, user_id=actor.id, detail=full)
        audit.record(db, event_type, actor=actor, outcome=Outcome.DENIED, target=target, detail=detail)
        db.commit()
