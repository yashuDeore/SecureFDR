from typing import Annotated, Generic, TypeVar

from fastapi import Query
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")


def _printable(value: str) -> str:
    if not value.isprintable():
        raise ValueError("must not contain control characters")
    return value


# One line of trimmed text without control characters (NUL would be a database error).
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_printable)]


def _readable(value: str) -> str:
    value = value.replace("\r\n", "\n")
    if not value.replace("\n", "").replace("\t", "").isprintable():
        raise ValueError("must not contain control characters")
    return value


# Several lines of trimmed text.
Paragraph = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000), AfterValidator(_readable)]


class RequestModel(BaseModel):
    """Unknown fields are rejected, which is the defence against mass assignment."""
    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    """Only declared fields leave the API, whatever the ORM object holds."""
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class PageParams:
    def __init__(self, page: Annotated[int, Query(ge=1, le=100_000)] = 1,
                 page_size: Annotated[int, Query(ge=1, le=100)] = 20):
        self.page, self.page_size = page, page_size

    def run(self, db: Session, stmt: Select, *order) -> dict:
        total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        rows = db.scalars(stmt.order_by(*order).limit(self.page_size).offset((self.page - 1) * self.page_size))
        return {"items": rows.unique().all(), "total": total, "page": self.page, "page_size": self.page_size}


Search = Annotated[Annotated[str, AfterValidator(_printable)] | None, Query(max_length=100)]


def contains(text: str) -> str:
    """LIKE pattern matching text literally, so % and _ typed by a user are not wildcards."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
