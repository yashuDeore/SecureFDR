import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, str_enum
from app.models.enums import EventCategory, Outcome, Severity


class AuditLog(Base):
    """Append-only and hash-chained. A database trigger rejects UPDATE, DELETE and TRUNCATE."""
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(index=True)
    # No foreign key: history must stay valid whatever happens to the user row.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    actor_role: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64), index=True)
    outcome: Mapped[Outcome] = mapped_column(str_enum(Outcome, "outcome"))
    target_type: Mapped[str | None] = mapped_column(String(32))
    target_id: Mapped[str | None] = mapped_column(String(64), index=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(36))
    detail: Mapped[dict] = mapped_column(JSONB)
    prev_hash: Mapped[str] = mapped_column(String(64), unique=True)
    entry_hash: Mapped[str] = mapped_column(String(64), unique=True)


class SecurityEvent(IdMixin, Base):
    __tablename__ = "security_events"
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[EventCategory] = mapped_column(str_enum(EventCategory, "category"), index=True)
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "severity"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    request_line: Mapped[str | None] = mapped_column(String(300))
    request_id: Mapped[str | None] = mapped_column(String(36))
    detail: Mapped[dict] = mapped_column(JSONB)
