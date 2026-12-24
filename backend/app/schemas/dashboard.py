from decimal import Decimal

from app.models.enums import VerificationStatus
from app.schemas.common import ResponseModel


class Maturity(ResponseModel):
    """Counts of unfinished deposits by time left until maturity."""
    matured: int
    within_7_days: int
    within_30_days: int
    within_90_days: int
    later: int


class Summary(ResponseModel):
    total_fdrs: int
    total_amount: Decimal
    by_status: dict[VerificationStatus, int]
    maturity: Maturity
    # Present only when the caller's role may see them.
    institutions: int | None = None
    users: int | None = None
    security_alerts_24h: int | None = None


class MonthPoint(ResponseModel):
    month: str
    count: int
    amount: Decimal


class Analytics(ResponseModel):
    maturing_by_month: list[MonthPoint]
