import uuid
from datetime import date
from decimal import Decimal

from app.models.enums import Severity
from app.schemas.common import ResponseModel


class ReportRow(ResponseModel):
    name: str
    institution_id: uuid.UUID | None = None
    receipts: int
    current_amount: Decimal
    verified: int
    waiting: int
    matured: int


class Report(ResponseModel):
    rows: list[ReportRow]
    more: bool


class SecurityDay(ResponseModel):
    day: date
    low: int
    medium: int
    high: int
    critical: int


class EventCount(ResponseModel):
    event_type: str
    severity: Severity
    count: int


class AddressCount(ResponseModel):
    ip: str
    count: int


class SecuritySummary(ResponseModel):
    by_severity: dict[Severity, int]
    failed_logins: int
    refused_requests: int
    locked_accounts: int
    by_day: list[SecurityDay]
    top_events: list[EventCount]
    top_addresses: list[AddressCount]
