"""Regular check: keeps deposit statuses in step with the calendar and sends reminders.

Safe to run at any time, any number of times and from several processes: each FDR is handled under its
row lock, and notices are unique.
"""
import logging
import threading
import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import today
from app.core.database import SessionLocal
from app.models import FdrRecord
from app.models.enums import AdminStatus, VerificationStatus
from app.security.permissions import P
from app.services import audit, system, workflow
from app.services.notifications import holders, notify, send_emails, tell_institution

log = logging.getLogger("securefdr")
INTERVAL_SECONDS = 600
LIVE = (AdminStatus.ACTIVE, AdminStatus.EXPIRING_SOON, AdminStatus.MATURED)
OPEN = (VerificationStatus.PENDING_VERIFICATION, VerificationStatus.UNDER_REVIEW)


def _maturity(db: Session, fdr: FdrRecord, day: date) -> None:
    wanted = workflow.status_for_dates(fdr.maturity_date, day)
    previous = fdr.admin_status
    left = (fdr.maturity_date - day).days
    # Only the closest step, so an FDR approved five days before maturity gets one notice, not three.
    step = next((s for s in (0, 7, 30, 90) if left <= s), None)
    if step is not None:
        title = f"{fdr.fdr_code} has matured" if step == 0 else f"{fdr.fdr_code} matures within {step} days"
        body = f"The deposit {'matured' if left <= 0 else 'matures'} on {fdr.maturity_date:%d-%m-%Y}. Renew it or request its release."
        tell_institution(db, fdr, "maturity", f"{fdr.id}:{fdr.maturity_date}:{step}", title, body)
    if LIVE.index(wanted) > LIVE.index(previous):  # forward only, even if the clock was set back
        workflow.move_admin(fdr, wanted)
        db.flush()
        audit.record(db, "fdr.status_change", target=("fdr_records", fdr.id),
                     detail={"from": str(previous), "to": str(wanted), "by": "daily check"})


def _each(db: Session, ids: Iterable[uuid.UUID], job: Callable[[FdrRecord], None]) -> None:
    """One FDR per transaction, so a problem with one cannot stop the others."""
    for fdr_id in ids:
        try:
            job(workflow.lock(db, db.get_one(FdrRecord, fdr_id)))
            db.commit()
        except Exception as exc:
            db.rollback()
            log.error("Regular check failed for FDR %s: %s", fdr_id, type(exc).__name__)


def run(db: Session, day: date | None = None) -> None:
    day = day or today()
    due = db.scalars(select(FdrRecord.id).where(
        FdrRecord.admin_status.in_(LIVE), FdrRecord.maturity_date <= day + timedelta(workflow.EXPIRING_DAYS))).all()
    wait = system.current(db).review_reminder_days
    late = datetime.now(UTC) - timedelta(days=wait)
    waiting = db.scalars(select(FdrRecord.id).where(
        FdrRecord.verification_status.in_(OPEN), FdrRecord.submitted_at < late)).all()
    db.commit()

    # Both re-check the state under the lock: it may have changed since the lists were made.
    def maturity(fdr: FdrRecord) -> None:
        if fdr.admin_status in LIVE:
            _maturity(db, fdr, day)

    def late_review(fdr: FdrRecord) -> None:
        if fdr.verification_status in OPEN and fdr.submitted_at < late:
            notify(db, holders(db, P.FDR_VERIFY), "waiting", f"{fdr.id}:{fdr.submitted_at.isoformat()}",
                   f"{fdr.fdr_code} is still waiting", f"It was submitted more than {wait} {'day' if wait == 1 else 'days'} ago.", fdr)

    _each(db, due, maturity)
    _each(db, waiting, late_review)


def _loop(stop: threading.Event) -> None:
    while True:
        for job in (run, send_emails):
            try:
                with SessionLocal() as db:
                    job(db)
            except Exception as exc:  # try again next time; the type is enough and leaks nothing
                log.error("%s failed: %s", job.__name__, type(exc).__name__)
        if stop.wait(INTERVAL_SECONDS):
            return


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="regular-check", daemon=True).start()
    return stop
