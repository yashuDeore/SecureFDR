"""Access tokens are short-lived JWTs. Refresh tokens are random strings stored only as hashes."""
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings

ALGORITHM = "HS256"
ISSUER = "securefdr"
AUDIENCE = "securefdr-api"


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    # No role in the token: it is read from the database on every request, so a
    # role change or deactivation applies at once.
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER, "aud": AUDIENCE, "typ": "access", "sub": str(user_id), "sid": str(session_id),
        "jti": str(uuid.uuid4()), "iat": now, "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> AccessClaims:
    """Raise jwt.InvalidTokenError for anything but a current token we issued."""
    claims = jwt.decode(
        token, settings.jwt_secret.get_secret_value(),
        algorithms=[ALGORITHM],  # never taken from the token header
        issuer=ISSUER, audience=AUDIENCE,
        options={"require": ["iss", "aud", "sub", "sid", "jti", "iat", "nbf", "exp"]},
    )
    if claims.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    try:
        return AccessClaims(uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"]))
    except (ValueError, TypeError, AttributeError):
        raise jwt.InvalidTokenError("malformed claims") from None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    # Plain SHA-256 is enough: the input already has 384 bits of entropy.
    return hashlib.sha256(token.encode()).hexdigest()
