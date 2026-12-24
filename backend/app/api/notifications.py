import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update

from app.core.errors import not_found
from app.models import Notification
from app.schemas.common import Page, PageParams, ResponseModel
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])
AnyUser = Annotated[Principal, Depends(require(*P))]


class NotificationOut(ResponseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    fdr_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime


class UnreadCount(ResponseModel):
    unread: int


def _mine(principal: Principal):
    return Notification.user_id == principal.user.id


@router.get("", response_model=Page[NotificationOut])
def list_notifications(principal: AnyUser, db: Db, paging: Annotated[PageParams, Depends()], unread: bool = False):
    stmt = select(Notification).where(_mine(principal))
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    return paging.run(db, stmt, Notification.created_at.desc(), Notification.id)


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(principal: AnyUser, db: Db):
    return {"unread": db.scalar(select(func.count()).select_from(Notification).where(
        _mine(principal), Notification.read_at.is_(None)))}


@router.post("/read-all", response_model=UnreadCount)
def read_all(principal: AnyUser, db: Db):
    db.execute(update(Notification).where(_mine(principal), Notification.read_at.is_(None))
               .values(read_at=datetime.now(UTC)))
    db.commit()
    return {"unread": 0}


@router.post("/{notification_id}/read", response_model=NotificationOut)
def read_one(notification_id: uuid.UUID, principal: AnyUser, db: Db):
    """Someone else's notice looks exactly like a missing one."""
    row = db.scalar(select(Notification).where(Notification.id == notification_id, _mine(principal)))
    if row is None:
        raise not_found()
    row.read_at = row.read_at or datetime.now(UTC)
    db.commit()
    return row
