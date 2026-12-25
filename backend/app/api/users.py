import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select

from app.core.errors import not_found
from app.models import Role, User
from app.models.enums import RoleName
from app.schemas.common import Page, PageParams, Search, contains
from app.schemas.identity import RoleAssignment, RoleOut, UserCreate, UserOut, UserUpdate, UserWithPassword
from app.security.dependencies import Db, Principal, require
from app.security.permissions import P
from app.services import users

router = APIRouter(prefix="/api", tags=["Users"])

Manager = Annotated[Principal, Depends(require(P.USER_MANAGE))]
RoleAssigner = Annotated[Principal, Depends(require(P.ROLE_ASSIGN))]


def _load(db: Db, user_id: uuid.UUID) -> User:
    return db.get(User, user_id) or _missing()


def _missing():
    raise not_found("User")


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: Manager, db: Db):
    return db.scalars(select(Role).order_by(Role.id)).all()


@router.get("/users", response_model=Page[UserOut])
def list_users(_: Manager, db: Db, paging: Annotated[PageParams, Depends()], search: Search = None,
               role: RoleName | None = None, institution_id: uuid.UUID | None = None):
    stmt = select(User)
    if search:
        stmt = stmt.where(or_(User.email.ilike(contains(search)), User.full_name.ilike(contains(search))))
    if role:
        stmt = stmt.where(User.role.has(Role.name == role))
    if institution_id:
        stmt = stmt.where(User.membership.has(institution_id=institution_id))
    return paging.run(db, stmt, User.email)


@router.post("/users", response_model=UserWithPassword, status_code=201)
def create_user(body: UserCreate, principal: RoleAssigner, db: Db):
    user, password = users.create(db, principal.user, body)
    return {"user": user, "temporary_password": password}


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, _: Manager, db: Db):
    return _load(db, user_id)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, principal: Manager, db: Db):
    return users.update(db, principal.user, _load(db, user_id), body)


@router.put("/users/{user_id}/role", response_model=UserOut)
def assign_role(user_id: uuid.UUID, body: RoleAssignment, principal: RoleAssigner, db: Db):
    """Ends the user's sessions. Nobody can change their own role."""
    return users.assign_role(db, principal.user, _load(db, user_id), body)


@router.post("/users/{user_id}/unlock", response_model=UserOut)
def unlock_user(user_id: uuid.UUID, principal: Manager, db: Db):
    return users.unlock(db, principal.user, _load(db, user_id))


@router.post("/users/{user_id}/reset-password", response_model=UserWithPassword)
def reset_password(user_id: uuid.UUID, principal: Manager, db: Db):
    user, password = users.reset_password(db, principal.user, _load(db, user_id))
    return {"user": user, "temporary_password": password}


@router.post("/users/{user_id}/mfa-off", response_model=UserOut)
def turn_off_mfa(user_id: uuid.UUID, principal: Manager, db: Db):
    """Ends the user's sessions. Nobody can do this to their own account."""
    return users.turn_off_mfa(db, principal.user, _load(db, user_id))
