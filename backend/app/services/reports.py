"""Reports over the FDRs a caller may see, and the figures on the security dashboard."""
import csv
import io
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.clock import IST, today
from app.core.errors import ApiError
from app.models import FdrRecord, Institution, SecurityEvent, User
from app.models.enums import AdminStatus, EventCategory, Severity, VerificationStatus
from app.security.dependencies import Principal
from app.services import audit
from app.services.fdr import OPEN, visible

MAX_GROUPS = 200
MAX_ROWS = 10_000
ALERTS = (Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL)
HEAD = ("FDR", "Institution", "AICTE code", "Bank", "Branch", "Receipt number", "Amount (INR)", "Issue date",
        "Maturity date", "Interest rate (%)", "Verification", "Deposit status")


@dataclass
class ReportFilter:
    verification_status: VerificationStatus | None = None
    admin_status: AdminStatus | None = None
    institution_id: uuid.UUID | None = None
    matures_from: date | None = None
    matures_to: date | None = None

    def apply(self, stmt: Select, principal: Principal) -> Select:
        stmt = visible(stmt, principal)
        for column, value in ((FdrRecord.verification_status, self.verification_status),
                              (FdrRecord.admin_status, self.admin_status),
                              (FdrRecord.institution_id, self.institution_id)):
            if value is not None:
                stmt = stmt.where(column == value)
        if self.matures_from:
            stmt = stmt.where(FdrRecord.maturity_date >= self.matures_from)
        if self.matures_to:
            stmt = stmt.where(FdrRecord.maturity_date <= self.matures_to)
        return stmt


def grouped(db: Session, principal: Principal, by: Literal["institution", "bank"], chosen: ReportFilter) -> dict:
    n = func.count()
    amount = func.coalesce(func.sum(FdrRecord.amount).filter(OPEN), 0).label("current_amount")
    waiting = (VerificationStatus.PENDING_VERIFICATION, VerificationStatus.UNDER_REVIEW)
    figures = (n.label("receipts"), amount,
               n.filter(FdrRecord.verification_status == VerificationStatus.VERIFIED).label("verified"),
               n.filter(FdrRecord.verification_status.in_(waiting)).label("waiting"),
               n.filter(OPEN, FdrRecord.maturity_date <= today()).label("matured"))
    if by == "institution":
        stmt = (select(Institution.name, Institution.id.label("institution_id"), *figures).select_from(FdrRecord)
                .join(Institution, Institution.id == FdrRecord.institution_id).group_by(Institution.id))
    else:  # bank names are typed by hand, so ignore upper and lower case
        stmt = (select(func.min(FdrRecord.bank_name).label("name"), *figures).select_from(FdrRecord)
                .group_by(func.lower(FdrRecord.bank_name)))
    rows = db.execute(chosen.apply(stmt, principal).order_by(amount.desc(), n.desc()).limit(MAX_GROUPS + 1)).all()
    return {"rows": rows[:MAX_GROUPS], "more": len(rows) > MAX_GROUPS}


def _cell(value: object) -> str:
    """Spreadsheets run cells that start like a formula, and some of this text is typed by users."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.lstrip()[:1] in ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20") else text


def export(db: Session, principal: Principal, chosen: ReportFilter) -> bytes:
    rows = db.scalars(chosen.apply(select(FdrRecord), principal).order_by(FdrRecord.serial)
                      .limit(MAX_ROWS + 1)).unique().all()
    if len(rows) > MAX_ROWS:
        raise ApiError(422, "too_many_rows", f"This report has more than {MAX_ROWS:,} receipts. Narrow the filters")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEAD)
    for f in rows:
        writer.writerow([_cell(v) for v in (
            f.fdr_code, f.institution.name, f.institution.aicte_code, f.bank_name, f.branch, f.reference_number,
            f.amount, f.issue_date, f.maturity_date, f.interest_rate, f.verification_status, f.admin_status)])
    used = {k: str(v) for k, v in vars(chosen).items() if v is not None}
    audit.record(db, "report.download", actor=principal.user, detail={"rows": len(rows), "filters": used})
    db.commit()
    return out.getvalue().encode("utf-8-sig")  # the marker makes Excel read it as UTF-8


def security(db: Session, days: int) -> dict:
    first = today() - timedelta(days - 1)
    # Midnight in India, so the bars match the dates people see.
    since = datetime(first.year, first.month, first.day, tzinfo=UTC) - IST
    recent = SecurityEvent.created_at >= since
    n = func.count()
    day = func.date(func.timezone("Asia/Kolkata", SecurityEvent.created_at)).label("day")
    severity = SecurityEvent.severity
    grid = {first + timedelta(i): dict.fromkeys(map(str, Severity), 0) for i in range(days)}
    totals = dict.fromkeys(Severity, 0)
    for on, level, count in db.execute(select(day, severity, n).where(recent).group_by("day", severity)):
        totals[level] += count
        if on in grid:
            grid[on][str(level)] = count
    failed, refused = db.execute(select(
        n.filter(SecurityEvent.event_type == "login.failed"),
        n.filter(SecurityEvent.category == EventCategory.AUTHORIZATION)).where(recent)).one()
    alerts = select(SecurityEvent.event_type, severity, n.label("count")).where(recent, severity.in_(ALERTS))
    addresses = select(SecurityEvent.ip, n.label("count")).where(
        recent, severity.in_(ALERTS), SecurityEvent.ip.is_not(None))
    return {
        "by_severity": totals, "failed_logins": failed, "refused_requests": refused,
        "locked_accounts": db.scalar(select(n).select_from(User).where(User.locked_until > datetime.now(UTC))),
        "by_day": [{"day": d, **counts} for d, counts in grid.items()],
        "top_events": db.execute(alerts.group_by(SecurityEvent.event_type, severity)
                                 .order_by(n.desc(), SecurityEvent.event_type).limit(8)).all(),
        "top_addresses": db.execute(addresses.group_by(SecurityEvent.ip)
                                    .order_by(n.desc(), SecurityEvent.ip).limit(5)).all(),
    }
