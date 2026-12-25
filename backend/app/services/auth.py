import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.context import clean, client_ip, user_agent
from app.core.database import SessionLocal
from app.core.errors import ApiError
from app.models import PasswordReset, RefreshToken, SystemSettings, User
from app.models.enums import EventCategory, Outcome, Severity
from app.security import passwords
from app.security.dependencies import account_usable
from app.security.tokens import create_access_token, hash_refresh_token, new_refresh_token
from app.services import audit, mail, mfa, security_events, system

log = logging.getLogger("securefdr")
WRONG_CODE = "That code is not right, or it was already used. Each code works once: wait for the next one"
RESEND_AFTER = timedelta(minutes=2)


def _mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return clean(f"{local[:1]}***@{domain}", 100)


def _bad_credentials() -> ApiError:
    # One message for unknown, locked, disabled and wrong-password, so none can be told apart.
    return ApiError(401, "invalid_credentials", "Incorrect email or password, or the account is unavailable")


def _session_expired() -> ApiError:
    return ApiError(401, "session_expired", "Your session has ended. Sign in again")


def _issue(db: Session, user: User, family_id: uuid.UUID, expires_at: datetime) -> str:
    raw = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, family_id=family_id, token_hash=hash_refresh_token(raw),
                        created_at=datetime.now(UTC), expires_at=expires_at,
                        ip=client_ip.get(), user_agent=user_agent.get()))
    return raw


def _count_failure(db: Session, user: User, rules: SystemSettings) -> bool:
    """Wrong passwords and wrong codes share one counter. True if this one locked the account."""
    user.failed_logins += 1
    if user.failed_logins < rules.login_max_failures:
        return False
    user.failed_logins = 0
    user.locked_until = datetime.now(UTC) + timedelta(minutes=rules.login_lock_minutes)
    security_events.record(db, "login.account_locked", EventCategory.AUTHENTICATION, Severity.HIGH,
                           user_id=user.id, detail={"minutes": rules.login_lock_minutes})
    return True


def login(db: Session, email: str, password: str, code: str | None = None) -> tuple[str, str, User, datetime]:
    now = datetime.now(UTC)
    rules = system.current(db)
    # The row lock makes parallel guesses count one by one.
    user = db.scalar(select(User).where(User.email == email.lower()).with_for_update(of=User))
    password_ok = passwords.verify_password(password, user.password_hash if user else None)
    locked = bool(user and user.locked_until and user.locked_until > now)

    allowed = user is not None and not locked and password_ok and account_usable(user)
    second_step = allowed and mfa.enabled(db, user.id)
    if second_step and not code:
        # Only someone who knows the password gets here. Failures are not reset until the code is right too.
        raise ApiError(401, "code_required", "Enter the code from your authenticator app")

    if not allowed or (second_step and not mfa.use_code(db, user.id, code)):
        reason = ("wrong_code" if allowed else "unknown_account" if user is None else "locked" if locked
                  else "wrong_password" if not password_ok else "inactive")
        if reason in ("wrong_password", "wrong_code"):
            _count_failure(db, user, rules)
        detail = {"reason": reason, "email": _mask(email)}
        security_events.record(db, "login.failed", EventCategory.AUTHENTICATION,
                               Severity.MEDIUM if locked or allowed else Severity.LOW,
                               user_id=user.id if user else None, detail=detail)
        audit.record(db, "auth.login", outcome=Outcome.FAILURE,
                     target=("users", user.id) if user else None, detail=detail)
        db.commit()
        if allowed:
            raise ApiError(401, "invalid_code", WRONG_CODE)
        raise _bad_credentials()

    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    session_id = uuid.uuid4()
    ends = now + timedelta(hours=rules.session_hours)
    refresh = _issue(db, user, session_id, ends)
    security_events.record(db, "login.succeeded", EventCategory.AUTHENTICATION, Severity.LOW, user_id=user.id)
    audit.record(db, "auth.login", actor=user, target=("users", user.id))
    db.commit()
    return create_access_token(user.id, session_id), refresh, user, ends


def lock_user(db: Session, user_id: uuid.UUID) -> User:
    """Every change to a user's sessions holds this lock first. Otherwise a refresh running
    beside a revocation could insert a token that the revocation does not see."""
    return db.scalar(select(User).where(User.id == user_id).with_for_update(of=User)
                     .execution_options(populate_existing=True))


def _lock_token(db: Session, raw: str | None) -> RefreshToken | None:
    if not raw:
        return None
    match = RefreshToken.token_hash == hash_refresh_token(raw)
    user_id = db.scalar(select(RefreshToken.user_id).where(match))
    if user_id is None:
        return None
    lock_user(db, user_id)
    return db.scalar(select(RefreshToken).where(match))


def refresh(db: Session, raw: str | None) -> tuple[str, str, datetime]:
    """Swap a refresh token for a new pair. Each token works once."""
    token = _lock_token(db, raw)
    if token is None:
        raise _session_expired()
    now = datetime.now(UTC)
    if token.used_at is not None:
        # A spent token came back: it was copied. End the session for thief and owner alike.
        if token.revoked_at is None:
            user = db.get(User, token.user_id)
            revoke_session(db, token.family_id, "reuse_detected")
            security_events.record(db, "session.refresh_reuse", EventCategory.SESSION, Severity.CRITICAL,
                                   user_id=token.user_id)
            audit.record(db, "auth.refresh_reuse", actor=user, outcome=Outcome.DENIED,
                         target=("sessions", token.family_id))
            db.commit()
        raise _session_expired()
    user = db.get(User, token.user_id)
    if token.revoked_at is not None or token.expires_at <= now or not account_usable(user):
        raise _session_expired()
    token.used_at = now
    # The expiry carries over, so refreshing cannot extend a session past SESSION_HOURS.
    new_raw = _issue(db, user, token.family_id, token.expires_at)
    db.commit()
    return create_access_token(user.id, token.family_id), new_raw, token.expires_at


def revoke_session(db: Session, family_id: uuid.UUID, reason: str) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC), revoke_reason=reason))


def revoke_user_sessions(db: Session, user_id: uuid.UUID, reason: str, keep: uuid.UUID | None = None) -> None:
    """Also cancels an open reset link: whatever ended the sessions must not be undone by an old email."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user_id))
    stmt = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
    if keep:
        stmt = stmt.where(RefreshToken.family_id != keep)
    db.execute(stmt.values(revoked_at=datetime.now(UTC), revoke_reason=reason))


def logout(db: Session, raw: str | None) -> None:
    token = _lock_token(db, raw)
    if token is None or token.revoked_at is not None:
        return
    revoke_session(db, token.family_id, "logout")
    audit.record(db, "auth.logout", actor=db.get(User, token.user_id), target=("sessions", token.family_id))
    db.commit()


def confirm(db: Session, user: User, password: str, action: str, code: str | None = None) -> User:
    """Ask a signed-in user for their password again, and for a code if one is passed.

    Failures are counted under a lock, so a stolen session cannot be used to guess either."""
    user = lock_user(db, user.id)
    locked = user.locked_until and user.locked_until > datetime.now(UTC)
    password_ok = not locked and passwords.verify_password(password, user.password_hash)
    if password_ok and (code is None or mfa.use_code(db, user.id, code)):
        return user
    if _count_failure(db, user, system.current(db)):
        revoke_user_sessions(db, user.id, "locked")
    audit.record(db, action, actor=user, outcome=Outcome.FAILURE, target=("users", user.id))
    db.commit()
    if password_ok:
        raise ApiError(400, "invalid_code", WRONG_CODE)
    raise ApiError(400, "wrong_password", "The current password is incorrect")


def change_password(db: Session, user: User, current: str, new: str) -> None:
    user = confirm(db, user, current, "auth.password_change")
    if problem := passwords.policy_problem(new, user.email):
        raise ApiError(422, "weak_password", problem)
    if passwords.verify_password(new, user.password_hash):
        raise ApiError(422, "password_reused", "Choose a password different from the current one")
    user.password_hash, user.must_change_password, user.failed_logins = passwords.hash_password(new), False, 0
    revoke_user_sessions(db, user.id, "password_changed")
    audit.record(db, "auth.password_change", actor=user, target=("users", user.id))
    db.commit()


def send_reset_link(email: str) -> None:
    """Runs after the reply was sent, so neither the reply nor its timing shows whether the account exists."""
    try:
        with SessionLocal() as db:
            _send_reset_link(db, email)
    except Exception as exc:  # the type is enough; details could contain the link
        log.error("Password reset email failed: %s", type(exc).__name__)


def _send_reset_link(db: Session, email: str) -> None:
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == email.lower()).with_for_update(of=User))
    if user is None or not account_usable(user):
        security_events.record(db, "password_reset.unknown", EventCategory.AUTHENTICATION, Severity.LOW,
                               detail={"email": _mask(email)})
        db.commit()
        return
    open_link = db.get(PasswordReset, user.id)
    if open_link and open_link.created_at > now - RESEND_AFTER:
        return  # nobody can be flooded with emails
    raw = new_refresh_token()
    db.merge(PasswordReset(user_id=user.id, token_hash=hash_refresh_token(raw), created_at=now,
                           expires_at=now + timedelta(minutes=settings.reset_link_minutes)))
    security_events.record(db, "password_reset.requested", EventCategory.AUTHENTICATION, Severity.LOW, user_id=user.id)
    audit.record(db, "auth.password_reset_request", target=("users", user.id))
    db.commit()
    # The address comes from the configuration, never from the request's Host header. The token follows a #,
    # so browsers do not send it to servers or in the Referer header.
    link = f"{settings.cors_origins[0]}/reset-password#{raw}"
    mail.deliver(mail.message(user.email, "Reset your password", (
        f"Someone asked to reset the password of your SecureFDR account.\n\nChoose a new password here:\n{link}\n\n"
        f"The link works once, for {settings.reset_link_minutes} minutes. If this was not you, ignore this email.\n")))


def reset_password(db: Session, raw: str, new: str) -> None:
    match = PasswordReset.token_hash == hash_refresh_token(raw)
    user_id = db.scalar(select(PasswordReset.user_id).where(match))
    user = lock_user(db, user_id) if user_id else None
    link = db.scalar(select(PasswordReset).where(match).execution_options(populate_existing=True)) if user else None
    if link is None or link.expires_at <= datetime.now(UTC) or not account_usable(user):
        security_events.record(db, "password_reset.invalid_link", EventCategory.AUTHENTICATION, Severity.MEDIUM,
                               user_id=user_id)
        db.commit()
        raise ApiError(400, "invalid_link", "This link has expired or was already used. Ask for a new one")
    if problem := passwords.policy_problem(new, user.email):
        raise ApiError(422, "weak_password", problem)
    user.password_hash, user.must_change_password = passwords.hash_password(new), False
    if not mfa.enabled(db, user.id):  # otherwise each reset would buy more guesses at the code
        user.failed_logins, user.locked_until = 0, None
    db.flush()
    revoke_user_sessions(db, user.id, "password_reset")
    security_events.record(db, "password_reset.completed", EventCategory.AUTHENTICATION, Severity.LOW, user_id=user.id)
    audit.record(db, "auth.password_reset", actor=user, target=("users", user.id))
    db.commit()
