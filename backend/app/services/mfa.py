"""Checking the second step of a sign-in.

Callers of use_code() hold the user's row lock, so one code cannot be used twice at once."""
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import MfaBackupCode, User, UserMfa
from app.models.enums import EventCategory, Severity
from app.security import totp
from app.services import security_events


def _row(db: Session, user_id: uuid.UUID) -> UserMfa | None:
    return db.get(UserMfa, user_id, populate_existing=True)


def enabled(db: Session, user_id: uuid.UUID) -> bool:
    row = _row(db, user_id)
    return bool(row and row.enabled_at)


def status(db: Session, user: User) -> dict:
    left = db.scalar(select(func.count()).select_from(MfaBackupCode).where(MfaBackupCode.user_id == user.id))
    return {"enabled": enabled(db, user.id), "backup_codes_left": left}


def use_code(db: Session, user_id: uuid.UUID, code: str) -> bool:
    """True if the code is right. It is then used up."""
    code, row = totp.normalise(code), _row(db, user_id)
    step = totp.matching_step(totp.decrypt(row.secret, user_id), code, row.last_step)
    if step:
        row.last_step = step
        return True
    used = db.execute(delete(MfaBackupCode).where(MfaBackupCode.user_id == user_id,
                                                  MfaBackupCode.code_hash == totp.hash_backup_code(code)))
    if used.rowcount:
        security_events.record(db, "mfa.backup_code_used", EventCategory.AUTHENTICATION, Severity.MEDIUM,
                               user_id=user_id)
    return bool(used.rowcount)


def remove(db: Session, user_id: uuid.UUID) -> bool:
    db.execute(delete(MfaBackupCode).where(MfaBackupCode.user_id == user_id))
    return bool(db.execute(delete(UserMfa).where(UserMfa.user_id == user_id)).rowcount)
