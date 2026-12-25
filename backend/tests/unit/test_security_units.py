"""No database needed."""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.main import app
from app.middleware.http import SlidingWindow
from app.schemas.common import contains
from app.schemas.identity import InstitutionCreate, UserCreate
from app.security import passwords, tokens

KEY = settings.jwt_secret.get_secret_value()


def test_argon2id_hash_and_verify():
    h = passwords.hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert passwords.verify_password("correct horse battery", h)
    assert not passwords.verify_password("wrong", h)
    assert not passwords.verify_password("timing-equaliser", None)  # the dummy hash never grants access


@pytest.mark.parametrize("bad", ["short", "Password1234!", "aaaaaaaaaaaaaaaa", "ravi.kumar-2026!x", "x" * 129])
def test_password_policy_rejects(bad):
    assert passwords.policy_problem(bad, "ravi.kumar@example.com")


def test_password_policy_accepts_passphrase():
    assert passwords.policy_problem("violet tractor umbrella", "ravi@example.com") is None


def _claims(**over):
    now = datetime.now(UTC)
    return {"iss": "securefdr", "aud": "securefdr-api", "typ": "access", "sub": str(uuid.uuid4()),
            "sid": str(uuid.uuid4()), "jti": "x", "iat": now, "nbf": now, "exp": now + timedelta(minutes=5), **over}


def test_jwt_round_trip():
    u, s = uuid.uuid4(), uuid.uuid4()
    assert tokens.decode_access_token(tokens.create_access_token(u, s)) == tokens.AccessClaims(u, s)


@pytest.mark.parametrize("token", [
    jwt.encode(_claims(), None, algorithm="none"),
    jwt.encode(_claims(), "attacker-controlled-key-of-enough-length", algorithm="HS256"),
    jwt.encode(_claims(), KEY, algorithm="HS384"),
    jwt.encode(_claims(iss="other"), KEY, algorithm="HS256"),
    jwt.encode(_claims(aud="other"), KEY, algorithm="HS256"),
    jwt.encode(_claims(typ="refresh"), KEY, algorithm="HS256"),
    jwt.encode(_claims(exp=datetime.now(UTC) - timedelta(seconds=1)), KEY, algorithm="HS256"),
    jwt.encode({k: v for k, v in _claims().items() if k != "exp"}, KEY, algorithm="HS256"),
    jwt.encode(_claims(sub="not-a-uuid"), KEY, algorithm="HS256"),
    "garbage",
], ids=["alg-none", "wrong-key", "other-alg", "issuer", "audience", "type", "expired", "no-exp", "bad-sub", "garbage"])
def test_jwt_rejects(token):
    with pytest.raises(jwt.InvalidTokenError):
        tokens.decode_access_token(token)


def _settings(**over):
    base = dict(_env_file=None, db_password="x", jwt_secret="j" * 40, audit_hmac_key="a" * 40, mfa_key="m" * 40)
    return Settings(**{**base, **over})


@pytest.mark.parametrize("over", [
    {"jwt_secret": "short"}, {"mfa_key": "short"}, {"mfa_key": "j" * 40}, {"audit_hmac_key": "j" * 40},
    {"app_env": "production", "cookie_secure": False}, {"app_env": "production", "cors_origins": ["*"]}])
def test_unsafe_settings_refused(over):
    with pytest.raises(ValidationError):
        _settings(**over)


def test_settings_repr_hides_secrets():
    assert "j" * 40 not in repr(_settings())


def test_role_and_institution_must_match():
    with pytest.raises(ValidationError):
        UserCreate(email="a@example.com", full_name="A", role="institution_admin")
    with pytest.raises(ValidationError):
        UserCreate(email="a@example.com", full_name="A", role="super_admin", institution_id=uuid.uuid4())


def test_control_characters_rejected():
    with pytest.raises(ValidationError):
        InstitutionCreate(name="A\x00B", aicte_code="ABC-1", state="S", city="C", contact_email="a@example.com")


def test_like_wildcards_are_literal():
    assert contains("50%_\\") == "%50\\%\\_\\\\%"


def test_sliding_window(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.middleware.http.time.monotonic", lambda: clock[0])
    w = SlidingWindow()
    assert [w.retry_after(("k",), 2) for _ in range(2)] == [None, None]
    assert w.retry_after(("k",), 2) > 0
    assert w.retry_after(("other",), 2) is None
    clock[0] += 61
    assert w.retry_after(("k",), 2) is None


def test_only_expected_routes_are_public():
    """A route added without an authorization dependency fails here."""
    from app.security.dependencies import current_principal

    def calls(dep):
        yield dep.call
        for d in dep.dependencies:
            yield from calls(d)

    def leaves(routes):
        for r in routes:
            if hasattr(r, "dependant"):
                yield r
            else:
                inner = getattr(r, "original_router", None) or getattr(r, "router", None)
                yield from leaves(getattr(inner, "routes", []))

    found = [r for r in leaves(app.routes)]
    assert len(found) >= 19
    public = {r.path for r in found if current_principal not in set(calls(r.dependant))}
    assert public == {"/api/auth/login", "/api/auth/refresh", "/api/auth/logout", "/api/auth/forgot-password",
                      "/api/auth/reset-password", "/api/health"}


def _asgi(path, headers=(), body=b"", method="POST"):
    sent, chunks = [], [body[i:i + 65536] for i in range(0, len(body), 65536)] or [b""]

    async def receive():
        chunk = chunks.pop(0) if chunks else b""
        return {"type": "http.request", "body": chunk, "more_body": bool(chunks)}

    async def send(m):
        sent.append(m)
    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": [(b"host", b"localhost"), *headers], "client": ("10.9.9.9", 1), "server": ("localhost", 80),
             "scheme": "http", "http_version": "1.1", "root_path": ""}
    asyncio.run(app(scope, receive, send))
    return sent[0]["status"], {k.decode(): v.decode() for k, v in sent[0]["headers"]}, b"".join(
        m.get("body", b"") for m in sent[1:])


def test_body_limit_declared_and_chunked():
    big = b"[" + b"1," * 600_000 + b"1]"
    ct = (b"content-type", b"application/json")
    assert _asgi("/api/auth/login", [ct, (b"content-length", str(len(big)).encode())], big)[0] == 413
    assert _asgi("/api/auth/login", [ct], big)[0] == 413


def test_validation_error_does_not_echo_input():
    status, headers, body = _asgi("/api/auth/login", [(b"content-type", b"application/json")],
                                  b'{"email":"a@example.com","password":"hunter2-secret","is_admin":true}')
    assert status == 422 and b"hunter2" not in body and b"is_admin" in body


def test_security_headers_and_unknown_host():
    status, headers, _ = _asgi("/nope", method="GET")
    assert status == 404
    assert headers["x-content-type-options"] == "nosniff" and headers["x-frame-options"] == "DENY"
    assert headers["cache-control"] == "no-store" and "default-src 'none'" in headers["content-security-policy"]


@pytest.mark.parametrize("sqlstate,expected", [("23505", 409), ("42P01", 500)])
def test_database_errors_do_not_leak(monkeypatch, sqlstate, expected):
    from sqlalchemy.exc import DatabaseError

    from app.core.database import get_db

    class Broken:
        def execute(self, *_):
            raise DatabaseError("SELECT secret_sql", {}, Exception({"C": sqlstate, "M": "secret detail"}))

    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: Broken())
    status, headers, body = _asgi("/api/health", method="GET")
    assert status == expected and b"secret" not in body and "x-request-id" in headers
