import secrets
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, conflict
from app.models import Institution, InstitutionUser, Role, User
from app.models.enums import EventCategory, RoleName, Severity
from app.schemas.identity import RoleAssignment, UserCreate, UserUpdate
from app.security.passwords import hash_password
from app.services import audit, mfa, security_events
from app.services.auth import revoke_user_sessions

_ADMIN_LOCK = 0x5FD2_AD31


def _role(db: Session, name: RoleName) -> Role:
    return db.scalars(select(Role).where(Role.name == name)).one()


def _check_institution(db: Session, institution_id: uuid.UUID | None) -> None:
    if institution_id is not None and db.get(Institution, institution_id) is None:
        raise ApiError(422, "unknown_institution", "The institution does not exist")


def _not_self(actor: User, user: User) -> None:
    if actor.id == user.id:
        raise ApiError(403, "self_change_forbidden", "Another administrator must make this change to your account")


def _keep_one_super_admin(db: Session) -> None:
    """Call after the change, before commit. The lock stops two admins removing each other at once."""
    db.flush()
    db.execute(select(func.pg_advisory_xact_lock(_ADMIN_LOCK)))
    count = db.scalar(select(func.count()).select_from(User).join(Role)
                      .where(Role.name == RoleName.SUPER_ADMIN, User.is_active))
    if not count:
        db.rollback()
        raise conflict("At least one active super administrator must remain", "last_super_admin")


def _privileged(db: Session, actor: User, event: str, user: User, detail: dict | None = None) -> None:
    security_events.record(db, event, EventCategory.PRIVILEGED, Severity.LOW, user_id=actor.id,
                           detail={"target_id": str(user.id), **(detail or {})})
    audit.record(db, event, actor=actor, target=("users", user.id), detail=detail)
    db.commit()
    db.refresh(user)


def create(db: Session, actor: User | None, body: UserCreate, password: str | None = None) -> tuple[User, str]:
    """Without a password, a random one is generated that must be changed at first sign-in."""
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise conflict("A user with this email already exists")
    _check_institution(db, body.institution_id)
    temporary = password is None
    password = password or secrets.token_urlsafe(16)
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(password),
                role=_role(db, body.role), must_change_password=temporary)
    if body.institution_id:
        user.membership = InstitutionUser(institution_id=body.institution_id)
    db.add(user)
    db.flush()
    audit.record(db, "user.create", actor=actor, target=("users", user.id),
                 detail={"role": body.role, "institution_id": body.institution_id})
    db.commit()
    db.refresh(user)
    return user, password


def update(db: Session, actor: User, user: User, body: UserUpdate) -> User:
    changes = body.model_dump(exclude_unset=True)
    if "is_active" in changes:
        _not_self(actor, user)
    for name, value in changes.items():
        setattr(user, name, value)
    if body.is_active is False:
        _keep_one_super_admin(db)
        revoke_user_sessions(db, user.id, "deactivated")
    detail = {"fields": sorted(changes), **({"is_active": body.is_active} if "is_active" in changes else {})}
    _privileged(db, actor, "user.update", user, detail)
    return user


def assign_role(db: Session, actor: User, user: User, body: RoleAssignment) -> User:
    _not_self(actor, user)
    _check_institution(db, body.institution_id)
    old = user.role.name
    user.role = _role(db, body.role)
    if body.institution_id is None:
        user.membership = None
    elif user.membership is None:
        user.membership = InstitutionUser(institution_id=body.institution_id)
    else:
        user.membership.institution_id = body.institution_id
    _keep_one_super_admin(db)
    revoke_user_sessions(db, user.id, "role_changed")
    _privileged(db, actor, "user.role_change", user,
                {"from": old, "to": str(body.role), "institution_id": str(body.institution_id or "") or None})
    return user


def unlock(db: Session, actor: User, user: User) -> User:
    user.locked_until, user.failed_logins = None, 0
    _privileged(db, actor, "user.unlock", user)
    return user


def reset_password(db: Session, actor: User, user: User) -> tuple[User, str]:
    _not_self(actor, user)
    password = secrets.token_urlsafe(16)
    user.password_hash, user.must_change_password = hash_password(password), True
    user.locked_until, user.failed_logins = None, 0
    db.flush()
    revoke_user_sessions(db, user.id, "password_reset")
    _privileged(db, actor, "user.password_reset", user)
    return user, password


def turn_off_mfa(db: Session, actor: User, user: User) -> User:
    """For someone who lost both their phone and their backup codes."""
    _not_self(actor, user)
    if not mfa.remove(db, user.id):
        raise conflict("Two-step sign-in is already off")
    revoke_user_sessions(db, user.id, "mfa_removed")
    _privileged(db, actor, "user.mfa_off", user)
    return user
