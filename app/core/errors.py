"""One error format for the whole API:
{ "timestamp", "status", "error", "message", "path" }"""
from datetime import datetime, timezone
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app.errors")

_CODES = {400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
          405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 429: "TOO_MANY_REQUESTS"}


class ApiException(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def _body(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "error": code,
            "message": message,
            "path": request.url.path,
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiException)
    async def api_exc(request: Request, exc: ApiException):
        return _body(request, exc.status, exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def http_exc(request: Request, exc: StarletteHTTPException):
        code = _CODES.get(exc.status_code, "ERROR")
        msg = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return _body(request, exc.status_code, code, msg)

    @app.exception_handler(RequestValidationError)
    async def validation_exc(request: Request, exc: RequestValidationError):
        parts = []
        for e in exc.errors():
            field = ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path"))
            parts.append(f"{field}: {e['msg']}" if field else e["msg"])
        return _body(request, 400, "VALIDATION_FAILED", "; ".join(parts))

    @app.exception_handler(IntegrityError)
    async def integrity_exc(request: Request, exc: IntegrityError):
        # e.g. two simultaneous requests breaking a UNIQUE constraint
        return _body(request, 409, "DATA_CONFLICT", "Request conflicts with existing data")

    @app.exception_handler(Exception)
    async def unhandled_exc(request: Request, exc: Exception):
        log.exception("Unhandled error on %s", request.url.path)
        return _body(request, 500, "INTERNAL_ERROR", "Something went wrong")
