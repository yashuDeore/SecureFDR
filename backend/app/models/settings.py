import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PasswordReset(Base):
    """At most one open link per user. Only a hash is stored, so reading this table gives no way in."""
    __tablename__ = "password_resets"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class SystemSettings(Base):
    """A single row. The limits are also enforced here, so nobody can switch a protection off."""
    __tablename__ = "system_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("login_max_failures BETWEEN 3 AND 10", name="login_max_failures"),
        CheckConstraint("login_lock_minutes BETWEEN 5 AND 1440", name="login_lock_minutes"),
        CheckConstraint("session_hours BETWEEN 1 AND 24", name="session_hours"),
        CheckConstraint("review_reminder_days BETWEEN 1 AND 30", name="review_reminder_days"),
    )
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    login_max_failures: Mapped[int]
    login_lock_minutes: Mapped[int]
    session_hours: Mapped[int]
    review_reminder_days: Mapped[int]
    require_staff_mfa: Mapped[bool] = mapped_column(server_default=false())
