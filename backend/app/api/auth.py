from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Request, Response

from app.core.config import settings
from app.core.errors import ApiError
from app.schemas.identity import (BackupCodes, ChangePasswordRequest, ForgotPasswordRequest, LoginRequest,
                                  LoginResponse, Me, MfaCodeRequest, MfaConfirmRequest, MfaSetup, MfaSetupRequest,
                                  MfaStatus, ResetPasswordRequest, TokenResponse)
from app.security.dependencies import Authenticated, Db, Principal
from app.services import auth, mfa, mfa_setup, system

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

COOKIE = "sfdr_refresh"
COOKIE_ATTRS = {"path": "/api/auth", "httponly": True, "secure": settings.cookie_secure, "samesite": "strict"}
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def check_origin(request: Request) -> None:
    """CSRF defence for the cookie routes, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins and urlsplit(origin).netloc != request.headers.get("host"):
        raise ApiError(403, "bad_origin", "Cross-site request refused")


def _set_cookie(response: Response, token: str, ends: datetime) -> None:
    left = max(0, int((ends - datetime.now(UTC)).total_seconds()))
    response.set_cookie(COOKIE, token, max_age=left, **COOKIE_ATTRS)


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(check_origin)])
def login(body: LoginRequest, response: Response, db: Db):
    """Returns a short-lived access token; the refresh token is set as an HttpOnly cookie.

    With two-step sign-in on, a request without a code gets 401 `code_required`: send it again with one."""
    access, refresh, user, ends = auth.login(db, body.email, body.password.get_secret_value(),
                                             body.code.get_secret_value() if body.code else None)
    _set_cookie(response, refresh, ends)
    return {"access_token": access, "expires_in": settings.access_token_minutes * 60,
            "must_change_password": user.must_change_password}


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(check_origin)])
def refresh(response: Response, db: Db, token: RefreshCookie = None):
    """Rotates the refresh token. Using an old one again ends the whole session."""
    access, new_token, ends = auth.refresh(db, token)
    _set_cookie(response, new_token, ends)
    return {"access_token": access, "expires_in": settings.access_token_minutes * 60}


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(response: Response, db: Db, token: RefreshCookie = None):
    """Ends the session on the server, which also invalidates its access tokens."""
    auth.logout(db, token)
    response.delete_cookie(COOKIE, **COOKIE_ATTRS)


@router.get("/me", response_model=Me)
def me(principal: Authenticated, db: Db):
    u = principal.user
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role.name,
            "permissions": sorted(principal.permissions), "institution": u.institution,
            "must_change_password": u.must_change_password,
            "two_step_missing": system.two_step_missing(db, u)}


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordRequest, response: Response, principal: Authenticated, db: Db):
    """Ends every session, including this one."""
    auth.change_password(db, principal.user, body.current_password.get_secret_value(),
                         body.new_password.get_secret_value())
    response.delete_cookie(COOKIE, **COOKIE_ATTRS)


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotPasswordRequest, tasks: BackgroundTasks) -> None:
    """Always the same reply, whether or not the account exists."""
    tasks.add_task(auth.send_reset_link, body.email)


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetPasswordRequest, db: Db):
    """Uses up the link, unlocks the account and ends every session."""
    auth.reset_password(db, body.token.get_secret_value(), body.new_password.get_secret_value())


def _own_password_set(principal: Authenticated) -> Principal:
    if principal.user.must_change_password:
        raise ApiError(403, "password_change_required", "Change your temporary password first")
    return principal


Owner = Annotated[Principal, Depends(_own_password_set)]


@router.get("/mfa", response_model=MfaStatus)
def mfa_status(principal: Owner, db: Db):
    return mfa.status(db, principal.user)


@router.post("/mfa/setup", response_model=MfaSetup)
def start_mfa_setup(body: MfaSetupRequest, principal: Owner, db: Db):
    """Creates the secret for the authenticator app. Nothing changes at sign-in until it is enabled."""
    return mfa_setup.setup(db, principal.user, body.password.get_secret_value())


@router.post("/mfa/enable", response_model=BackupCodes)
def mfa_enable(body: MfaCodeRequest, principal: Owner, db: Db):
    """Needs a code from the app, which proves that it works. Ends the user's other sessions."""
    return {"backup_codes": mfa_setup.enable(db, principal.user, principal.session_id, body.code.get_secret_value())}


@router.post("/mfa/backup-codes", response_model=BackupCodes)
def mfa_backup_codes(body: MfaConfirmRequest, principal: Owner, db: Db):
    """Replaces all earlier backup codes."""
    return {"backup_codes": mfa_setup.renew_backup_codes(db, principal.user, body.password.get_secret_value(),
                                                   body.code.get_secret_value())}


@router.post("/mfa/disable", status_code=204)
def mfa_disable(body: MfaConfirmRequest, principal: Owner, db: Db):
    mfa_setup.disable(db, principal.user, body.password.get_secret_value(), body.code.get_secret_value())
