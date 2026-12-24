import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from app.models.enums import BankCheckResult, BankCheckStatus, VerificationDecision
from app.schemas.common import Paragraph, RequestModel, ResponseModel
from app.schemas.fdr import FdrOut


class Discrepancy(StrEnum):
    BANK_NAME = "bank_name"
    BRANCH = "branch"
    REFERENCE_NUMBER = "reference_number"
    AMOUNT = "amount"
    ISSUE_DATE = "issue_date"
    MATURITY_DATE = "maturity_date"
    INTEREST_RATE = "interest_rate"
    INSTITUTION = "institution"
    DOCUMENT = "document"
    OTHER = "other"


class ApproveInput(RequestModel):
    observations: Paragraph = ""


class RejectInput(RequestModel):
    observations: Annotated[Paragraph, Field(min_length=10)]
    discrepancies: Annotated[list[Discrepancy], Field(min_length=1, max_length=len(Discrepancy))]


class BankAnswerInput(RequestModel):
    result: BankCheckResult
    note: Paragraph = ""


class DecisionOut(ResponseModel):
    """Seen by the institution too, so it does not name the officer."""
    id: uuid.UUID
    decision: VerificationDecision
    observations: str
    discrepancies: list[str] | None
    created_at: datetime


class ReviewerRef(ResponseModel):
    id: uuid.UUID
    full_name: str


class CheckOut(ResponseModel):
    id: uuid.UUID
    status: BankCheckStatus
    result: BankCheckResult | None
    note: str | None
    created_at: datetime
    answered_at: datetime | None
    simulated: Literal[True] = True


class QueueItem(ResponseModel):
    fdr: FdrOut
    reviewer: ReviewerRef | None
    bank_check: CheckOut | None


class PossibleDuplicate(ResponseModel):
    id: uuid.UUID
    fdr_code: str
    institution_name: str
    same: list[Literal["receipt_number", "document"]]


class ReviewOut(QueueItem):
    duplicates: list[PossibleDuplicate]


class BankTask(CheckOut):
    """Only what a bank needs to look up a deposit. No documents, no officer names."""
    fdr_code: str
    institution_name: str
    bank_name: str
    branch: str
    reference_number: str
    amount: Decimal
    issue_date: date
    maturity_date: date
    interest_rate: Decimal | None
