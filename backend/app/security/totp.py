"""Six-digit codes from an authenticator app (TOTP, RFC 6238), and one-time backup codes."""
import base64
import hashlib
import hmac
import secrets
import time
import uuid
from urllib.parse import quote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

STEP = 30
_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"  # without look-alikes


def _key(purpose: str) -> bytes:
    return hmac.new(settings.mfa_key.get_secret_value().encode(), purpose.encode(), hashlib.sha256).digest()


def encrypt(secret: bytes, user_id: uuid.UUID) -> bytes:
    """The user id is bound in, so a secret copied to another user's row does not decrypt."""
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_key("secret")).encrypt(nonce, secret, user_id.bytes)


def decrypt(stored: bytes, user_id: uuid.UUID) -> bytes:
    return AESGCM(_key("secret")).decrypt(stored[:12], stored[12:], user_id.bytes)


def new_secret() -> bytes:
    return secrets.token_bytes(20)


def base32(secret: bytes) -> str:
    return base64.b32encode(secret).decode()


def uri(secret: bytes, email: str) -> str:
    return f"otpauth://totp/SecureFDR:{quote(email)}?secret={base32(secret)}&issuer=SecureFDR"


def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(int.from_bytes(digest[offset:offset + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(secret: bytes, code: str, after: int) -> int | None:
    """The time step the code belongs to, one step either side of now. Steps up to `after` are used up."""
    now = int(time.time()) // STEP
    found = None
    for step in (now - 1, now, now + 1):
        if hmac.compare_digest(code_at(secret, step).encode(), code.encode()) and step > after:
            found = step
    return found


def new_backup_code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def normalise(code: str) -> str:
    return "".join(c for c in code.upper() if c not in " -")


def hash_backup_code(code: str) -> str:
    # Keyed, because a ten-character code could be guessed from a plain hash.
    return hmac.new(_key("backup"), normalise(code).encode(), hashlib.sha256).hexdigest()
