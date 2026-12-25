import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserMfa(Base):
    """Two-step sign-in. It counts only once enabled_at is set, after the user proved that their app works."""
    __tablename__ = "user_mfa"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret: Mapped[bytes] = mapped_column(LargeBinary)  # encrypted, see security/totp.py
    last_step: Mapped[int] = mapped_column(BigInteger, default=0)  # time step of the last accepted code
    created_at: Mapped[datetime]
    enabled_at: Mapped[datetime | None]


class MfaBackupCode(Base):
    """One row per unused code. Using a code deletes its row."""
    __tablename__ = "mfa_backup_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
