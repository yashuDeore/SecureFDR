from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Cookie, Depends, Request, Response

from app.core.config import settings
from app.core.errors import ApiError
from app.schemas.identity import ChangePasswordRequest, LoginRequest, LoginResponse, Me, TokenResponse
from app.security.dependencies import Authenticated, Db
from app.services import auth

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

COOKIE = "sfdr_refresh"
COOKIE_ATTRS = {"path": "/api/auth", "httponly": True, "secure": settings.cookie_secure, "samesite": "strict"}
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def check_origin(request: Request) -> None:
    """CSRF defence for the cookie routes, on top of SameSite=Strict."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins and urlsplit(origin).netloc != request.headers.get("host"):
        raise ApiError(403, "bad_origin", "Cross-site request refused")


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=settings.session_hours * 3600, **COOKIE_ATTRS)


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(check_origin)])
def login(body: LoginRequest, response: Response, db: Db):
    """Returns a short-lived access token; the refresh token is set as an HttpOnly cookie."""
    access, refresh, user = auth.login(db, body.email, body.password.get_secret_value())
    _set_cookie(response, refresh)
    return {"access_token": access, "expires_in": settings.access_token_minutes * 60,
            "must_change_password": user.must_change_password}


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(check_origin)])
def refresh(response: Response, db: Db, token: RefreshCookie = None):
    """Rotates the refresh token. Using an old one again ends the whole session."""
    access, new_token = auth.refresh(db, token)
    _set_cookie(response, new_token)
    return {"access_token": access, "expires_in": settings.access_token_minutes * 60}


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(response: Response, db: Db, token: RefreshCookie = None):
    """Ends the session on the server, which also invalidates its access tokens."""
    auth.logout(db, token)
    response.delete_cookie(COOKIE, **COOKIE_ATTRS)


@router.get("/me", response_model=Me)
def me(principal: Authenticated):
    u = principal.user
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role.name,
            "permissions": sorted(principal.permissions), "institution": u.institution,
            "must_change_password": u.must_change_password}


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordRequest, response: Response, principal: Authenticated, db: Db):
    """Ends every session, including this one."""
    auth.change_password(db, principal.user, body.current_password.get_secret_value(),
                         body.new_password.get_secret_value())
    response.delete_cookie(COOKIE, **COOKIE_ATTRS)
