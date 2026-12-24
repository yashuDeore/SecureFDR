from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import settings
from app.models import SystemSettings
from app.schemas.settings import SettingsInput, SettingsOut
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import system
from app.services.reading import find_tesseract

router = APIRouter(prefix="/api/settings", tags=["Settings"])
Manager = Annotated[Principal, Depends(require(P.SETTINGS_MANAGE))]


def _out(row: SystemSettings) -> dict:
    return {**{name: getattr(row, name) for name in SettingsInput.model_fields},
            "email_enabled": bool(settings.smtp_host), "scan_reading_enabled": bool(find_tesseract())}


@router.get("", response_model=SettingsOut)
def read_settings(_: Manager, db: Db):
    return _out(system.current(db))


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsInput, principal: Manager, db: Db):
    """Applies to the next sign-in. Sessions that are already open keep their end time."""
    return _out(system.update(db, principal.user, body))
