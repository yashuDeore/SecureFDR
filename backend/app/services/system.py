"""Settings a super administrator can change while the application runs."""
from sqlalchemy.orm import Session

from app.models import SystemSettings, User
from app.models.enums import EventCategory, Severity
from app.schemas.settings import SettingsInput
from app.services import audit, security_events


def current(db: Session) -> SystemSettings:
    return db.get_one(SystemSettings, 1)


def update(db: Session, actor: User, body: SettingsInput) -> SystemSettings:
    row = db.get_one(SystemSettings, 1, with_for_update=True, populate_existing=True)
    changes = {k: {"from": getattr(row, k), "to": v} for k, v in body.model_dump().items() if getattr(row, k) != v}
    if changes:
        for name, change in changes.items():
            setattr(row, name, change["to"])
        security_events.record(db, "settings.update", EventCategory.PRIVILEGED, Severity.MEDIUM, user_id=actor.id,
                               detail=changes)
        audit.record(db, "settings.update", actor=actor, detail=changes)
        db.commit()
    return row
