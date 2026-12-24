import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from app.models.enums import AdminStatus, OcrStatus, ScanStatus, VerificationStatus
from app.schemas.common import Line, RequestModel, ResponseModel
from app.schemas.identity import InstitutionRef


def normalise_reference(value: str) -> str:
    """Normalise so that 'ab 123' and 'AB123' count as the same receipt."""
    value = re.sub(r"\s+", "", value).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9/\-]{2,63}", value):
        raise ValueError("use 3 to 64 letters, digits, '/' or '-'")
    return value


class FdrInput(RequestModel):
    """Used to create and to replace. Status fields are absent on purpose: only the workflow sets them."""
    bank_name: Annotated[Line, Field(max_length=120)]
    branch: Annotated[Line, Field(max_length=120)]
    reference_number: Annotated[str, Field(max_length=100), AfterValidator(normalise_reference)]
    amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)]
    issue_date: date
    maturity_date: date
    interest_rate: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None

    @model_validator(mode="after")
    def _dates(self):
        # One day of slack: India is ahead of UTC.
        if self.issue_date > datetime.now(UTC).date() + timedelta(days=1):
            raise ValueError("issue_date cannot be in the future")
        if self.issue_date.year < 1950 or self.maturity_date.year > 2100:
            raise ValueError("dates must fall between 1950 and 2100")
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be after issue_date")
        return self


class FdrOut(ResponseModel):
    id: uuid.UUID
    fdr_code: str
    institution: InstitutionRef
    bank_name: str
    branch: str
    reference_number: str
    amount: Decimal
    issue_date: date
    maturity_date: date
    interest_rate: Decimal | None
    verification_status: VerificationStatus
    admin_status: AdminStatus | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentOut(ResponseModel):
    id: uuid.UUID
    fdr_id: uuid.UUID
    original_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    scan_status: ScanStatus
    scan_engine: str | None
    ocr_status: OcrStatus
    created_at: datetime


class ComparedField(ResponseModel):
    field: str
    entered: str | None
    found: str | None
    confidence: float | None
    result: Literal["match", "differs", "not_found", "not_entered"]


class DocumentComparison(ResponseModel):
    """A hint for people. It never decides anything."""
    document_id: uuid.UUID
    document_name: str
    status: OcrStatus
    engine: Literal["pdf-text", "tesseract"] | None
    rows: list[ComparedField]
