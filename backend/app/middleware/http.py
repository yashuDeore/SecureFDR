"""ASGI middleware: request context, safe 500s, security headers, body limit, rate limits."""
import ipaddress
import logging
import re
import time
import uuid
from collections import OrderedDict, deque

import jwt
from anyio import to_thread
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders

from app.core.config import settings
from app.core.context import clean, client_ip, request_id, request_line, user_agent
from app.core.errors import ApiError, error_body
from app.models.enums import EventCategory, Severity
from app.security.tokens import decode_access_token
from app.services import security_events

log = logging.getLogger("securefdr")

DOC_PATHS = ("/docs", "/openapi.json")
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
_DOCS_CSP = ("default-src 'none'; frame-ancestors 'none'; connect-src 'self'; img-src 'self' data: "
             "https://fastapi.tiangolo.com; style-src https://cdn.jsdelivr.net; "
             "script-src 'unsafe-inline' https://cdn.jsdelivr.net")


# The rules for scripts and styles are in the page itself; this one only works as a header.
_SITE_CSP = "frame-ancestors 'none'"


def _visitor(scope) -> str | None:
    """The socket's address, or the one from the host's own proxy when CLIENT_IP_HEADER names its header.
    Any other forwarded header is ignored, because clients can forge it."""
    if settings.client_ip_header:
        try:
            return str(ipaddress.ip_address(Headers(scope=scope).get(settings.client_ip_header, "").strip()))
        except ValueError:
            pass
    return scope["client"][0] if scope.get("client") else None


def _csp(path: str) -> str:
    if path in DOC_PATHS and not settings.is_production:
        return _DOCS_CSP
    return _SITE_CSP if settings.website_dir and not path.startswith("/api") else _API_CSP


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid = str(uuid.uuid4())
        request_id.set(rid)
        client_ip.set(clean(_visitor(scope), 64))
        user_agent.set(clean(Headers(scope=scope).get("user-agent"), 255))
        request_line.set(clean(f"{scope['method']} {scope['path']}", 300))
        started = False

        async def send_with_headers(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                h = MutableHeaders(scope=message)
                h["X-Request-ID"] = rid
                h["X-Content-Type-Options"] = "nosniff"
                h["X-Frame-Options"] = "DENY"
                h["Referrer-Policy"] = "no-referrer"
                h["Cross-Origin-Resource-Policy"] = "same-site"
                h["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
                h["Content-Security-Policy"] = _csp(scope["path"])
                h.setdefault("Cache-Control", "no-store")
                if settings.demo_mode:
                    h["X-Robots-Tag"] = "noindex, nofollow"
                if settings.is_production:
                    h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            log.exception("unhandled error rid=%s %s", rid, request_line.get())
            if started:
                raise
            body = error_body("internal_error", "Something went wrong. Quote the request ID to support")
            await JSONResponse(body, 500)(scope, receive, send_with_headers)


def _is_upload(scope) -> bool:
    return scope["method"] == "POST" and re.fullmatch(r"/api/fdr/[^/]+/documents", scope["path"]) is not None


def _body_limit(scope) -> int:
    """Only uploads carrying a genuine access token get the larger limit. The framework reads the
    body before the route checks who is calling, so strangers must be stopped here."""
    if _is_upload(scope):
        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        try:
            if scheme.lower() == "bearer" and decode_access_token(token):
                return settings.max_upload_bytes + 64 * 1024  # room for multipart framing
        except jwt.InvalidTokenError:
            pass
    return settings.max_body_bytes


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = _body_limit(scope)
        declared = Headers(scope=scope).get("content-length", "0")
        if not declared.isdigit() or int(declared) > limit:
            return await JSONResponse(error_body("body_too_large", "Request body is too large"), 413)(
                scope, receive, send)
        seen = 0

        async def counted():  # chunked bodies declare no length
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:
                raise ApiError(413, "body_too_large", "Request body is too large")
            return message

        await self.app(scope, counted, send)


class SlidingWindow:
    """In-process counter: right for one API process. Several would need a shared store such as Redis."""
    WINDOW = 60.0
    MAX_KEYS = 50_000

    def __init__(self):
        self.hits: OrderedDict[tuple, deque] = OrderedDict()
        self.reported: dict[tuple, float] = {}

    def retry_after(self, key: tuple, limit: int) -> int | None:
        now = time.monotonic()
        q = self.hits.setdefault(key, deque())
        self.hits.move_to_end(key)
        while len(self.hits) > self.MAX_KEYS:
            self.hits.popitem(last=False)
        while q and q[0] <= now - self.WINDOW:
            q.popleft()
        if len(q) >= limit:
            return max(1, int(q[0] + self.WINDOW - now) + 1)
        q.append(now)
        return None

    def should_report(self, key: tuple) -> bool:
        """At most one event per client and bucket per window, so a flood cannot fill the table."""
        now = time.monotonic()
        self.reported = {k: t for k, t in self.reported.items() if t > now - self.WINDOW}
        if key in self.reported:
            return False
        self.reported[key] = now
        return True

    def reset(self):
        self.hits.clear()
        self.reported.clear()


limiter = SlidingWindow()


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        ip = client_ip.get()
        rules = [("global", settings.rate_limit_global)]
        if scope["path"] == "/api/auth/login":
            rules.append(("login", settings.rate_limit_login))
        elif scope["path"] == "/api/auth/refresh":
            rules.append(("refresh", settings.rate_limit_refresh))
        elif scope["path"] in ("/api/auth/forgot-password", "/api/auth/reset-password"):
            rules.append(("reset", settings.rate_limit_reset))
        elif _is_upload(scope):
            rules.append(("upload", settings.rate_limit_upload))
        for bucket, limit in rules:
            wait = limiter.retry_after((bucket, ip), limit)
            if wait is None:
                continue
            if limiter.should_report((bucket, ip)):
                await to_thread.run_sync(lambda: security_events.record_now(
                    "rate_limit.exceeded", EventCategory.RATE_LIMIT, Severity.MEDIUM, detail={"bucket": bucket}))
            return await JSONResponse(error_body("rate_limited", "Too many requests. Try again shortly"), 429,
                                      headers={"Retry-After": str(wait)})(scope, receive, send)
        await self.app(scope, receive, send)
