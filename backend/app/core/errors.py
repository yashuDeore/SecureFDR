"""Uniform error responses that never expose internals or echo submitted values."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException

from app.core.context import request_id

log = logging.getLogger("securefdr")


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        super().__init__(status, message, headers)
        self.code = code


def not_found(what: str = "Resource") -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


def conflict(message: str, code: str = "conflict") -> ApiError:
    return ApiError(409, code, message)


def error_body(code: str, message: str, **extra) -> dict:
    return {"error": {"code": code, "message": message, "request_id": request_id.get(), **extra}}


def install(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        code = getattr(exc, "code", None) or f"http_{exc.status_code}"
        return JSONResponse(error_body(code, str(exc.detail)), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        # FastAPI's default response echoes the rejected input, which could be a password.
        fields = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(error_body("validation_error", "The request is invalid", fields=fields), 422)

    @app.exception_handler(DBAPIError)
    async def _database(_: Request, exc: DBAPIError):
        # pg8000 raises one generic class, so classify by SQLSTATE. Class 23 is a constraint violation.
        info = exc.orig.args[0] if exc.orig.args and isinstance(exc.orig.args[0], dict) else {}
        if not str(info.get("C", "")).startswith("23"):
            raise exc  # becomes a generic 500 in RequestContextMiddleware
        log.warning("constraint violation rid=%s sqlstate=%s constraint=%s", request_id.get(), info["C"], info.get("n"))
        return JSONResponse(error_body("conflict", "The change conflicts with existing data"), 409)
