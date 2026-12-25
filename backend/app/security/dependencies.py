"""Authentication and authorization. Every protected route goes through these."""
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Select, false, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ApiError, not_found
from app.models import RefreshToken, User
from app.models.enums import EventCategory, Severity
from app.security.permissions import P
from app.security.tokens import decode_access_token
from app.services import security_events, system

Db = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False, description="Access token from POST /api/auth/login")


@dataclass(frozen=True)
class Principal:
    user: User
    session_id: uuid.UUID
    permissions: frozenset[str]

    @property
    def institution_id(self) -> uuid.UUID | None:
        return self.user.institution_id

    def can(self, permission: P) -> bool:
        return permission in self.permissions


def _unauthenticated() -> ApiError:
    return ApiError(401, "not_authenticated", "Authentication is required", {"WWW-Authenticate": "Bearer"})


def account_usable(user: User) -> bool:
    return user.is_active and (user.institution is None or user.institution.is_active)


def current_principal(db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
                      ) -> Principal:
    """Authenticate only. Use require() unless the route must work before a forced password change."""
    if credentials is None:
        raise _unauthenticated()
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthenticated() from None
    except jwt.InvalidTokenError as exc:
        security_events.record_now("token.invalid", EventCategory.SESSION, Severity.MEDIUM,
                                   detail={"reason": type(exc).__name__})
        raise _unauthenticated() from None

    # The session must still be live, so logout and revocation also stop access tokens.
    live = db.scalar(select(RefreshToken.id).where(
        RefreshToken.family_id == claims.session_id, RefreshToken.user_id == claims.user_id,
        RefreshToken.used_at.is_(None), RefreshToken.revoked_at.is_(None),
        RefreshToken.expires_at > func.now()).limit(1))
    user = db.get(User, claims.user_id) if live else None
    if user is None or not account_usable(user):
        raise _unauthenticated()
    return Principal(user, claims.session_id, frozenset(p.code for p in user.role.permissions))


Authenticated = Annotated[Principal, Depends(current_principal)]


def ready_principal(principal: Authenticated, db: Db) -> Principal:
    """Signed in, with a password of their own, and with two-step sign-in where it is required."""
    if principal.user.must_change_password:
        raise ApiError(403, "password_change_required", "Change your temporary password first")
    if system.two_step_missing(db, principal.user):
        raise ApiError(403, "two_step_required", "Set up two-step sign-in first")
    return principal


Ready = Annotated[Principal, Depends(ready_principal)]


def require(*any_of: P) -> Callable[..., Principal]:
    """Dependency allowing a principal that holds at least one of the permissions."""
    def check(principal: Ready) -> Principal:
        if not principal.permissions.intersection(any_of):
            security_events.record_denial(principal.user, "access.function_denied", Severity.MEDIUM,
                                          detail={"required": [str(p) for p in any_of]})
            raise ApiError(403, "forbidden", "You do not have permission to do this")
        return principal
    return check


def scope(stmt: Select, principal: Principal, tenant_column: Any, all_permission: P) -> Select:
    """Restrict a query to the caller's institution unless they may read every institution.

    Fails closed: a caller with neither gets no rows.
    """
    if principal.can(all_permission):
        return stmt
    if principal.institution_id is None:
        return stmt.where(false())
    return stmt.where(tenant_column == principal.institution_id)


def get_scoped(db: Session, model: Any, object_id: uuid.UUID, principal: Principal, tenant_column: Any,
               all_permission: P) -> Any:
    """Load one object the caller may see. Another tenant's object looks exactly like a missing one."""
    row = db.scalar(scope(select(model).where(model.id == object_id), principal, tenant_column, all_permission))
    if row is not None:
        return row
    name = model.__tablename__
    if db.scalar(select(model.id).where(model.id == object_id)) is not None:
        security_events.record_denial(principal.user, "access.cross_tenant", Severity.HIGH, target=(name, object_id))
    raise not_found()
