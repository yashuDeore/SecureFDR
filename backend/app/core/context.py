"""Per-request values that audit and security logging need."""
from contextvars import ContextVar

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
user_agent: ContextVar[str | None] = ContextVar("user_agent", default=None)
request_line: ContextVar[str | None] = ContextVar("request_line", default=None)


def clean(value: str | None, limit: int) -> str | None:
    """Drop control characters (log injection; NUL is also invalid in PostgreSQL text)."""
    if value is None:
        return None
    return "".join(c if c.isprintable() else "?" for c in value)[:limit]
