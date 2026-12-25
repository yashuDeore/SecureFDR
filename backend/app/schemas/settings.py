from typing import Annotated

from pydantic import Field

from app.schemas.common import RequestModel, ResponseModel


class SettingsInput(RequestModel):
    login_max_failures: Annotated[int, Field(ge=3, le=10)]
    login_lock_minutes: Annotated[int, Field(ge=5, le=1440)]
    session_hours: Annotated[int, Field(ge=1, le=24)]
    review_reminder_days: Annotated[int, Field(ge=1, le=30)]
    require_staff_mfa: bool


class SettingsOut(ResponseModel):
    login_max_failures: int
    login_lock_minutes: int
    session_hours: int
    review_reminder_days: int
    require_staff_mfa: bool
    # Set in the .env file, shown for information.
    email_enabled: bool
    scan_reading_enabled: bool
