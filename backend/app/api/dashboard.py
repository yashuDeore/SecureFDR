from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.clock import today as current_day
from app.models import FdrRecord, Institution, SecurityEvent, User
from app.models.enums import Severity, VerificationStatus
from app.schemas.dashboard import Analytics, Summary
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services.fdr import OPEN, visible

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])
Reader = Annotated[Principal, Depends(require(P.FDR_READ_OWN, P.FDR_READ_ALL))]


@router.get("/summary", response_model=Summary)
def summary(principal: Reader, db: Db):
    """Figures cover only the FDRs the caller may see. The amount leaves out deposits that have ended."""
    today = current_day()
    due = FdrRecord.maturity_date
    count = func.count()
    rows = db.execute(visible(select(FdrRecord.verification_status, count,
                                     func.coalesce(func.sum(FdrRecord.amount).filter(OPEN), 0))
                              .select_from(FdrRecord), principal).group_by(FdrRecord.verification_status)).all()
    matured, d7, d30, d90, later = db.execute(visible(select(
        count.filter(due <= today),
        count.filter(due > today, due <= today + timedelta(7)),
        count.filter(due > today + timedelta(7), due <= today + timedelta(30)),
        count.filter(due > today + timedelta(30), due <= today + timedelta(90)),
        count.filter(due > today + timedelta(90))).select_from(FdrRecord).where(OPEN), principal)).one()
    counts = {status: n for status, n, _ in rows}
    result = {
        "total_fdrs": sum(counts.values()), "total_amount": sum((a for *_, a in rows), 0),
        "by_status": {s: counts.get(s, 0) for s in VerificationStatus},
        "maturity": {"matured": matured, "within_7_days": d7, "within_30_days": d30, "within_90_days": d90,
                     "later": later},
    }
    if principal.can(P.INSTITUTION_READ_ALL):
        result["institutions"] = db.scalar(select(count).select_from(Institution).where(Institution.is_active))
    if principal.can(P.USER_MANAGE):
        result["users"] = db.scalar(select(count).select_from(User).where(User.is_active))
    if principal.can(P.SECURITY_READ):
        result["security_alerts_24h"] = db.scalar(select(count).select_from(SecurityEvent).where(
            SecurityEvent.severity.in_([Severity.HIGH, Severity.CRITICAL]),
            SecurityEvent.created_at > datetime.now(UTC) - timedelta(days=1)))
    return result


@router.get("/analytics", response_model=Analytics)
def analytics(principal: Reader, db: Db):
    """Value maturing in this month and the eleven after it. Months without any are included as zero."""
    today = current_day()
    first = today.year * 12 + today.month - 1
    months = [f"{m // 12:04d}-{m % 12 + 1:02d}" for m in range(first, first + 12)]
    key = func.to_char(FdrRecord.maturity_date, "YYYY-MM").label("month")
    rows = db.execute(visible(
        select(key, func.count(), func.sum(FdrRecord.amount)).where(OPEN, FdrRecord.maturity_date >= today),
        principal).group_by("month"))
    found = {month: (n, amount) for month, n, amount in rows}
    return {"maturing_by_month": [{"month": m, "count": found.get(m, (0, 0))[0], "amount": found.get(m, (0, 0))[1]}
                                  for m in months]}
