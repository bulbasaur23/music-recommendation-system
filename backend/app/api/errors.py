"""One error shape for the whole API (Task 9): {"error": "<code>", "message": "<text>"}.

Codes: not_found (the page's "Error"), expired, busy, rate_limited, too_large,
bad_audio, itunes_unavailable, starting, invalid (and `error` for anything else).
The message is written for the page.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status, exc.code, exc.message)


async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    parts = []
    for err in exc.errors():
        where = ".".join(str(p) for p in err.get("loc", ()) if p not in ("query", "path", "body"))
        parts.append(f"{where}: {err.get('msg', 'invalid')}" if where else err.get("msg", ""))
    return error_response(422, "invalid", "; ".join(parts) or "Invalid request.")


# Errors raised by FastAPI/Starlette themselves (unknown route, body over the size cap...)
_HTTP_CODES = {
    404: ("not_found", "Not found."),
    405: ("invalid", "Method not allowed."),
    413: ("too_large", "That file is too big."),
}


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code, message = _HTTP_CODES.get(exc.status_code, ("error", str(exc.detail)))
    response = error_response(exc.status_code, code, message)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(StarletteHTTPException, _http_error)


def itunes_limited() -> ApiError:
    """429 for a visitor over their share of the iTunes budget (searches, lookups)."""
    return ApiError(
        429, "rate_limited", "You've asked iTunes a lot in the last minute. Wait a moment."
    )
