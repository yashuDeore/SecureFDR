import uuid
from datetime import datetime
from typing import Any

from app.models.enums import EventCategory, Outcome, Severity
from app.schemas.common import ResponseModel


class AuditOut(ResponseModel):
    id: int
    created_at: datetime
    actor_id: uuid.UUID | None
    actor_role: str | None
    action: str
    outcome: Outcome
    target_type: str | None
    target_id: str | None
    ip: str | None
    request_id: str | None
    detail: dict[str, Any]
    entry_hash: str


class ChainOut(ResponseModel):
    valid: bool
    entries_checked: int
    first_invalid_id: int | None
    head_hash: str


class SecurityEventOut(ResponseModel):
    id: uuid.UUID
    created_at: datetime
    event_type: str
    category: EventCategory
    severity: Severity
    user_id: uuid.UUID | None
    ip: str | None
    user_agent: str | None
    request_line: str | None
    request_id: str | None
    detail: dict[str, Any]
