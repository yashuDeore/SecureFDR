import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from app.models.enums import ReleaseType, RequestStatus
from app.schemas.common import Paragraph, RequestModel, ResponseModel
from app.schemas.fdr import FdrOut, normalise_reference


class RenewalInput(RequestModel):
    new_reference_number: Annotated[str, Field(max_length=100), AfterValidator(normalise_reference)]
    new_amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)]
    new_issue_date: date
    new_maturity_date: date
    new_interest_rate: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.new_maturity_date <= self.new_issue_date:
            raise ValueError("The new maturity date must be after the new issue date")
        if self.new_maturity_date.year > 2100:
            raise ValueError("Dates must fall before 2100")
        return self


class ReleaseInput(RequestModel):
    request_type: ReleaseType
    reason: Annotated[Paragraph, Field(min_length=10)]


class DecisionInput(RequestModel):
    decision: Literal[RequestStatus.APPROVED, RequestStatus.REJECTED]
    note: Paragraph = ""

    @model_validator(mode="after")
    def _explain(self):
        if self.decision == RequestStatus.REJECTED and len(self.note) < 10:
            raise ValueError("Give a reason of at least 10 characters when you refuse")
        return self


class _RequestOut(ResponseModel):
    """Seen by the institution too, so it does not name the officer."""
    id: uuid.UUID
    fdr: FdrOut
    status: RequestStatus
    decision_note: str | None
    decided_at: datetime | None
    created_at: datetime


class RenewalOut(_RequestOut):
    new_reference_number: str
    new_amount: Decimal
    new_issue_date: date
    new_maturity_date: date
    new_interest_rate: Decimal | None
    new_fdr_id: uuid.UUID | None


class ReleaseOut(_RequestOut):
    request_type: ReleaseType
    reason: str
