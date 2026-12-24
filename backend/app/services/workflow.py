"""The only place that changes an FDR's status. Anything not listed is refused."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.errors import conflict
from app.models import FdrRecord
from app.models.enums import AdminStatus as A
from app.models.enums import VerificationStatus as V

VERIFICATION: dict[V, frozenset[V]] = {
    V.DRAFT: frozenset({V.SUBMITTED}),
    V.SUBMITTED: frozenset({V.PENDING_VERIFICATION}),
    V.PENDING_VERIFICATION: frozenset({V.UNDER_REVIEW}),
    V.UNDER_REVIEW: frozenset({V.VERIFIED, V.REJECTED}),
    V.REJECTED: frozenset({V.SUBMITTED}),
    V.VERIFIED: frozenset(),
}
ADMIN: dict[A | None, frozenset[A]] = {
    None: frozenset({A.ACTIVE, A.EXPIRING_SOON, A.MATURED}),
    A.ACTIVE: frozenset({A.EXPIRING_SOON, A.MATURED, A.RENEWAL_PENDING, A.RELEASE_REQUESTED}),
    A.EXPIRING_SOON: frozenset({A.MATURED, A.RENEWAL_PENDING, A.RELEASE_REQUESTED}),
    A.MATURED: frozenset({A.RENEWAL_PENDING, A.RELEASE_REQUESTED}),
    # A refused request returns the deposit to whichever state its dates imply.
    A.RENEWAL_PENDING: frozenset({A.RENEWED, A.ACTIVE, A.EXPIRING_SOON, A.MATURED}),
    A.RELEASE_REQUESTED: frozenset({A.RELEASED, A.ACTIVE, A.EXPIRING_SOON, A.MATURED}),
    A.RENEWED: frozenset({A.CLOSED}),
    A.RELEASED: frozenset({A.CLOSED}),
    A.CLOSED: frozenset(),
}
EXPIRING_DAYS = 90
EDITABLE = frozenset({V.DRAFT, V.REJECTED})


def lock(db: Session, fdr: FdrRecord) -> FdrRecord:
    """Re-read under a row lock, so two requests cannot both act on the same old status."""
    db.refresh(fdr, with_for_update={"of": FdrRecord})
    return fdr


def move_verification(fdr: FdrRecord, to: V) -> None:
    if to not in VERIFICATION[fdr.verification_status]:
        raise conflict(f"An FDR that is {fdr.verification_status} cannot become {to}", "invalid_transition")
    fdr.verification_status = to


def move_admin(fdr: FdrRecord, to: A) -> None:
    if fdr.verification_status != V.VERIFIED or to not in ADMIN[fdr.admin_status]:
        raise conflict(f"A deposit that is {fdr.admin_status or 'not active'} cannot become {to}",
                       "invalid_transition")
    fdr.admin_status = to


def status_for_dates(maturity: date, today: date) -> A:
    if maturity <= today:
        return A.MATURED
    return A.EXPIRING_SOON if maturity <= today + timedelta(EXPIRING_DAYS) else A.ACTIVE


def require_editable(fdr: FdrRecord) -> None:
    if fdr.verification_status not in EDITABLE:
        raise conflict("Only draft or rejected FDRs can be changed", "not_editable")
