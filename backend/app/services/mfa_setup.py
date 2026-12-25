"""Turning two-step sign-in on and off for one's own account."""
import uuid
from datetime import UTC, datetime

import segno
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.errors import ApiError, conflict
from app.models import MfaBackupCode, User, UserMfa
from app.models.enums import EventCategory, RoleName, Severity
from app.security import totp
from app.services import audit, auth, mfa, security_events, system

BACKUP_CODES = 10


def _new_backup_codes(db: Session, user_id: uuid.UUID) -> list[str]:
    codes = [totp.new_backup_code() for _ in range(BACKUP_CODES)]
    db.execute(delete(MfaBackupCode).where(MfaBackupCode.user_id == user_id))
    db.add_all(MfaBackupCode(user_id=user_id, code_hash=totp.hash_backup_code(c)) for c in codes)
    return codes


def setup(db: Session, user: User, password: str) -> dict:
    """Asks for the password, so that a borrowed browser cannot lock the owner out."""
    user = auth.confirm(db, user, password, "auth.mfa_setup")
    if mfa.enabled(db, user.id):
        raise conflict("Two-step sign-in is already on")
    secret = totp.new_secret()
    db.merge(UserMfa(user_id=user.id, secret=totp.encrypt(secret, user.id), last_step=0, created_at=datetime.now(UTC),
                     enabled_at=None))
    db.commit()
    uri = totp.uri(secret, user.email)
    return {"secret": totp.base32(secret), "uri": uri, "qr": segno.make(uri, error="m").svg_data_uri(scale=5, border=4)}


def enable(db: Session, user: User, session_id: uuid.UUID, code: str) -> list[str]:
    auth.lock_user(db, user.id)
    row = db.get(UserMfa, user.id, populate_existing=True)
    if row is None or row.enabled_at:
        raise conflict("Start the setup again")
    if not mfa.use_code(db, user.id, code):
        raise ApiError(400, "invalid_code", "That code is not right. Enter the newest code from your app")
    row.enabled_at = datetime.now(UTC)
    codes = _new_backup_codes(db, user.id)
    # Other sessions were opened with the password alone.
    auth.revoke_user_sessions(db, user.id, "mfa_enabled", keep=session_id)
    security_events.record(db, "mfa.enabled", EventCategory.AUTHENTICATION, Severity.LOW, user_id=user.id)
    audit.record(db, "auth.mfa_enable", actor=user, target=("users", user.id))
    db.commit()
    return codes


def _confirm_both(db: Session, user: User, password: str, code: str, action: str) -> User:
    if not mfa.enabled(db, user.id):
        raise conflict("Two-step sign-in is off")
    return auth.confirm(db, user, password, action, code)


def renew_backup_codes(db: Session, user: User, password: str, code: str) -> list[str]:
    user = _confirm_both(db, user, password, code, "auth.mfa_backup_codes")
    codes = _new_backup_codes(db, user.id)
    audit.record(db, "auth.mfa_backup_codes", actor=user, target=("users", user.id))
    db.commit()
    return codes


def disable(db: Session, user: User, password: str, code: str) -> None:
    if user.role.name != RoleName.INSTITUTION_ADMIN and system.current(db).require_staff_mfa:
        raise ApiError(403, "two_step_required", "Your role needs two-step sign-in, so it cannot be turned off")
    user = _confirm_both(db, user, password, code, "auth.mfa_disable")
    mfa.remove(db, user.id)
    security_events.record(db, "mfa.disabled", EventCategory.AUTHENTICATION, Severity.MEDIUM, user_id=user.id)
    audit.record(db, "auth.mfa_disable", actor=user, target=("users", user.id))
    db.commit()
