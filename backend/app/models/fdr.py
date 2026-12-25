import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (CheckConstraint, ForeignKey, Identity, Index, Integer, LargeBinary, Numeric, String, Text,
                        UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import (AdminStatus, BankCheckResult, BankCheckStatus, OcrStatus, ReleaseType, RequestStatus, ScanStatus,
                              VerificationDecision, VerificationStatus)
from app.models.identity import Institution, User


class FdrRecord(IdMixin, TimestampMixin, Base):
    __tablename__ = "fdr_records"
    __table_args__ = (
        # Unique per institution only. A global constraint would tell one institution
        # that another already registered a receipt; officers see such duplicates instead.
        UniqueConstraint("institution_id", "bank_name", "reference_number"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("maturity_date > issue_date", name="maturity_after_issue"),
        CheckConstraint("interest_rate IS NULL OR interest_rate BETWEEN 0 AND 100", name="interest_range"),
        CheckConstraint("admin_status IS NULL OR verification_status = 'verified'", name="admin_requires_verified"),
        CheckConstraint("verification_status = 'draft' OR submitted_at IS NOT NULL", name="submitted_has_date"),
        CheckConstraint("verification_status <> 'under_review' OR reviewer_id IS NOT NULL", name="review_has_reviewer"),
        Index("ix_fdr_records_institution_status", "institution_id", "verification_status"),
    )
    serial: Mapped[int] = mapped_column(Integer, Identity(always=True), unique=True)
    institution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("institutions.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    bank_name: Mapped[str] = mapped_column(String(120))
    branch: Mapped[str] = mapped_column(String(120))
    reference_number: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    issue_date: Mapped[date]
    maturity_date: Mapped[date] = mapped_column(index=True)
    interest_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus, "verification_status"), default=VerificationStatus.DRAFT, index=True)
    admin_status: Mapped[AdminStatus | None] = mapped_column(str_enum(AdminStatus, "admin_status"), index=True)
    submitted_at: Mapped[datetime | None]
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    institution: Mapped[Institution] = relationship(lazy="joined", innerjoin=True)
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewer_id])

    @property
    def fdr_code(self) -> str:
        return f"FDR-{self.serial:06d}"


class FdrDocument(IdMixin, TimestampMixin, Base):
    __tablename__ = "fdr_documents"
    __table_args__ = (CheckConstraint("size_bytes > 0", name="size_positive"),)
    fdr_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)
    original_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    scan_status: Mapped[ScanStatus] = mapped_column(str_enum(ScanStatus, "scan_status"), default=ScanStatus.PENDING)
    scan_engine: Mapped[str | None] = mapped_column(String(64))
    ocr_status: Mapped[OcrStatus] = mapped_column(str_enum(OcrStatus, "ocr_status"), default=OcrStatus.PENDING)
    ocr_fields: Mapped[dict | None] = mapped_column(JSONB)


class DocumentFile(Base):
    """File contents, only used with DOCUMENT_STORAGE=database. Removed together with the document."""
    __tablename__ = "document_files"
    stored_name: Mapped[str] = mapped_column(
        ForeignKey("fdr_documents.stored_name", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class FdrVerification(IdMixin, TimestampMixin, Base):
    __tablename__ = "fdr_verifications"
    fdr_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    officer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    decision: Mapped[VerificationDecision] = mapped_column(str_enum(VerificationDecision, "decision"))
    observations: Mapped[str] = mapped_column(Text)
    discrepancies: Mapped[list | None] = mapped_column(JSONB)
    simulated_bank_check: Mapped[dict | None] = mapped_column(JSONB)


class BankCheck(IdMixin, TimestampMixin, Base):
    """SIMULATED. A demo account plays the bank; no real bank is ever contacted."""
    __tablename__ = "bank_checks"
    __table_args__ = (
        CheckConstraint("answered_by IS NULL OR answered_by <> requested_by", name="no_self_answer"),
        CheckConstraint("status <> 'answered' OR "
                        "(result IS NOT NULL AND answered_by IS NOT NULL AND answered_at IS NOT NULL)",
                        name="answer_recorded"),
        Index("uq_bank_checks_one_pending", "fdr_id", unique=True, postgresql_where=text("status = 'pending'")),
    )
    fdr_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    # Copy of the FDR's submitted_at. An answer about an earlier submission never counts for a later one.
    submission_at: Mapped[datetime]
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[BankCheckStatus] = mapped_column(
        str_enum(BankCheckStatus, "status"), default=BankCheckStatus.PENDING, index=True)
    result: Mapped[BankCheckResult | None] = mapped_column(str_enum(BankCheckResult, "result"))
    note: Mapped[str | None] = mapped_column(Text)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]

    fdr: Mapped[FdrRecord] = relationship(lazy="joined", innerjoin=True)


class FdrRenewal(IdMixin, TimestampMixin, Base):
    __tablename__ = "fdr_renewals"
    __table_args__ = (
        CheckConstraint("new_amount > 0", name="amount_positive"),
        CheckConstraint("new_maturity_date > new_issue_date", name="maturity_after_issue"),
        CheckConstraint("decided_by IS NULL OR decided_by <> requested_by", name="no_self_approval"),
        CheckConstraint("status = 'pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
                        name="decision_recorded"),
        Index("uq_fdr_renewals_one_pending", "fdr_id", unique=True, postgresql_where=text("status = 'pending'")),
    )
    fdr_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    new_reference_number: Mapped[str] = mapped_column(String(64))
    new_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    new_issue_date: Mapped[date]
    new_maturity_date: Mapped[date]
    new_interest_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    new_fdr_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fdr_records.id"), unique=True)
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus, "status"), default=RequestStatus.PENDING, index=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str | None] = mapped_column(Text)

    fdr: Mapped[FdrRecord] = relationship(foreign_keys=[fdr_id], lazy="joined", innerjoin=True)


class ReleaseRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "release_requests"
    __table_args__ = (
        CheckConstraint("decided_by IS NULL OR decided_by <> requested_by", name="no_self_approval"),
        CheckConstraint("status = 'pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
                        name="decision_recorded"),
        Index("uq_release_requests_one_pending", "fdr_id", unique=True, postgresql_where=text("status = 'pending'")),
    )
    fdr_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    request_type: Mapped[ReleaseType] = mapped_column(str_enum(ReleaseType, "request_type"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus, "status"), default=RequestStatus.PENDING, index=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str | None] = mapped_column(Text)

    fdr: Mapped[FdrRecord] = relationship(lazy="joined", innerjoin=True)


class Notification(IdMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),
                      Index("ix_notifications_user_created", "user_id", "created_at"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    fdr_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fdr_records.id"), index=True)
    kind: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(160))
    read_at: Mapped[datetime | None]
    emailed_at: Mapped[datetime | None]
