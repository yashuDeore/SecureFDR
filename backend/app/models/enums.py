from enum import StrEnum


class RoleName(StrEnum):
    INSTITUTION_ADMIN = "institution_admin"
    VERIFICATION_OFFICER = "verification_officer"
    SUPER_ADMIN = "super_admin"
    BANK_VERIFIER = "bank_verifier"


class VerificationStatus(StrEnum):
    """Where the submission stands in document verification."""
    DRAFT = "draft"
    SUBMITTED = "submitted"
    PENDING_VERIFICATION = "pending_verification"
    UNDER_REVIEW = "under_review"
    VERIFIED = "verified"
    REJECTED = "rejected"


class AdminStatus(StrEnum):
    """Lifecycle of a deposit once it has been verified."""
    ACTIVE = "active"
    EXPIRING_SOON = "expiring_soon"
    MATURED = "matured"
    RENEWAL_PENDING = "renewal_pending"
    RENEWED = "renewed"
    RELEASE_REQUESTED = "release_requested"
    RELEASED = "released"
    CLOSED = "closed"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ReleaseType(StrEnum):
    RELEASE = "release"
    REFUND = "refund"


class ScanStatus(StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"
    ERROR = "error"


class OcrStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class VerificationDecision(StrEnum):
    VERIFIED = "verified"
    REJECTED = "rejected"
    FLAGGED = "flagged"


class BankCheckStatus(StrEnum):
    PENDING = "pending"
    ANSWERED = "answered"
    CANCELLED = "cancelled"


class BankCheckResult(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    NOT_FOUND = "not_found"


class Outcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventCategory(StrEnum):
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    SESSION = "session"
    RATE_LIMIT = "rate_limit"
    DOCUMENT = "document"
    PRIVILEGED = "privileged"
