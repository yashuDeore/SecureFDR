import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import auth, dashboard, fdr, institutions, monitoring, notifications, reports, requests, settings as system_settings, users, verification
from app.core import errors, website
from app.core.config import settings
from app.middleware.http import BodyLimitMiddleware, RateLimitMiddleware, RequestContextMiddleware
from app.security.dependencies import Db
from app.services import checks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = checks.start() if settings.app_env != "test" else None
    yield
    if stop:
        stop.set()


app = FastAPI(
    lifespan=lifespan,
    title="SecureFDR API", version="0.1.0", redirect_slashes=False, redoc_url=None,
    docs_url=None if settings.is_production else "/docs",
    openapi_url=None if settings.is_production else "/openapi.json",
)
errors.install(app)

# The last one added runs first: context, CORS, host check, rate limit, body limit.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"], expose_headers=["X-Request-ID", "Retry-After"])
app.add_middleware(RequestContextMiddleware)

for module in (auth, institutions, users, fdr, verification, requests, notifications, reports, system_settings, dashboard, monitoring):
    app.include_router(module.router)


@app.get("/api/health", tags=["Health"])
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


if settings.website_dir:
    website.install(app, settings.website_dir)
