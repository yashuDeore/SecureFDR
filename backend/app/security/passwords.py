"""Argon2id hashing (RFC 9106 low-memory profile) and the password policy."""
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings

_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=4)
# Each hash uses 64 MiB. The cap stops a burst of logins from exhausting memory.
_slots = BoundedSemaphore(settings.password_slots)

MIN_LENGTH, MAX_LENGTH = 12, 128
_COMMON = ("password", "qwerty", "letmein", "welcome", "admin", "securefdr", "aicte",
           "123456", "abc123", "iloveyou", "changeme")


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


# Verified when an account does not exist, so response time does not reveal that.
_DUMMY_HASH = hash_password("timing-equaliser")


def verify_password(password: str, stored_hash: str | None) -> bool:
    with _slots:
        try:
            ok = _hasher.verify(stored_hash or _DUMMY_HASH, password)
        except (VerificationError, InvalidHashError):
            return False
    return ok and stored_hash is not None


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


def policy_problem(password: str, email: str) -> str | None:
    """Return why a password is unacceptable, or None. Favours length over composition rules."""
    lowered = password.lower()
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return f"Password must be {MIN_LENGTH} to {MAX_LENGTH} characters long"
    if len(set(lowered)) < 6:
        return "Password must use at least 6 different characters"
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in lowered:
        return "Password must not contain your email name"
    # Reject when little is left once well-known words are removed ("Password1234!").
    rest = lowered
    for word in _COMMON:
        rest = rest.replace(word, "")
    if len(rest) < 8:
        return "Password is too easy to guess"
    return None
