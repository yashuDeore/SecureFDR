"""Settings a super administrator can change while the application runs."""
from sqlalchemy.orm import Session

from app.core.errors import conflict
from app.models import SystemSettings, User
from app.models.enums import EventCategory, RoleName, Severity
from app.schemas.settings import SettingsInput
from app.services import audit, mfa, security_events


def current(db: Session) -> SystemSettings:
    return db.get_one(SystemSettings, 1)


def two_step_missing(db: Session, user: User) -> bool:
    """True if this user must set up two-step sign-in before doing anything else. Staff is everyone but institutions."""
    return (user.role.name != RoleName.INSTITUTION_ADMIN and not user.mfa_enabled
            and current(db).require_staff_mfa)


def update(db: Session, actor: User, body: SettingsInput) -> SystemSettings:
    row = db.get_one(SystemSettings, 1, with_for_update=True, populate_existing=True)
    changes = {k: {"from": getattr(row, k), "to": v} for k, v in body.model_dump().items() if getattr(row, k) != v}
    if row.require_staff_mfa < body.require_staff_mfa and not mfa.enabled(db, actor.id):
        # Proves that it works for at least one administrator before everyone depends on it.
        raise conflict("Turn on two-step sign-in for your own account first", "own_two_step_first")
    if changes:
        for name, change in changes.items():
            setattr(row, name, change["to"])
        security_events.record(db, "settings.update", EventCategory.PRIVILEGED, Severity.MEDIUM, user_id=actor.id,
                               detail=changes)
        audit.record(db, "settings.update", actor=actor, detail=changes)
        db.commit()
    return row
