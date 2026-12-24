"""Tamper-evident audit trail.

Every entry stores HMAC-SHA256(key, previous hash + its own content). Changing, removing
or reordering earlier entries breaks the chain, and rebuilding it needs AUDIT_HMAC_KEY,
which is not in the database. Removal of the *newest* entries cannot be seen from the
chain alone: compare the head hash with a copy kept elsewhere.
"""
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.context import client_ip, request_id
from app.models import AuditLog, User
from app.models.enums import Outcome

GENESIS = "0" * 64
_LOCK_KEY = 0x5FD2_A0D1


def _digest(prev_hash: str, e: AuditLog) -> str:
    content = json.dumps([
        prev_hash, e.created_at.astimezone(UTC).isoformat(timespec="microseconds"),
        str(e.actor_id) if e.actor_id else None, e.actor_role, e.action, str(e.outcome),
        e.target_type, e.target_id, e.ip, e.request_id, e.detail,
    ], sort_keys=True, separators=(",", ":"))
    return hmac.new(settings.audit_hmac_key.get_secret_value().encode(), content.encode(), hashlib.sha256).hexdigest()


def record(db: Session, action: str, *, actor: User | None = None, outcome: Outcome = Outcome.SUCCESS,
           target: tuple[str, Any] | None = None, detail: dict[str, Any] | None = None) -> None:
    """Append an entry in the caller's transaction, so the change and its record commit together.

    Call it last before commit: it holds a lock that serialises audit writers.
    Never pass passwords, tokens or document contents in detail.
    """
    db.execute(select(func.pg_advisory_xact_lock(_LOCK_KEY)))
    prev = db.scalar(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)) or GENESIS
    entry = AuditLog(
        created_at=datetime.now(UTC), actor_id=actor.id if actor else None,
        actor_role=actor.role.name if actor else None, action=action, outcome=outcome,
        target_type=target[0] if target else None, target_id=str(target[1]) if target else None,
        ip=client_ip.get(), request_id=request_id.get(),
        # Round-trip through JSON so the hashed form is exactly what JSONB gives back.
        detail=json.loads(json.dumps(detail or {}, default=str)), prev_hash=prev,
    )
    entry.entry_hash = _digest(prev, entry)
    db.add(entry)
    db.flush()


@dataclass(frozen=True)
class ChainReport:
    valid: bool
    entries_checked: int
    first_invalid_id: int | None
    head_hash: str


def verify_chain(db: Session) -> ChainReport:
    prev, count = GENESIS, 0
    for entry in db.scalars(select(AuditLog).order_by(AuditLog.id).execution_options(yield_per=1000)):
        if entry.prev_hash != prev or not hmac.compare_digest(entry.entry_hash, _digest(prev, entry)):
            return ChainReport(False, count, entry.id, prev)
        prev, count = entry.entry_hash, count + 1
    return ChainReport(True, count, None, prev)
