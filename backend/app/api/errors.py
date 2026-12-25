"""One error shape for the whole API (Task 9): {"error": "<code>", "message": "<text>"}.

Codes: not_found (the page's "Error"), expired, busy, rate_limited, too_large,
bad_audio, itunes_unavailable, starting, invalid (and `error` for anything else).
The message is written for the page.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)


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


class UnhandledErrorMiddleware:
    """A bug becomes a 500 in the error shape instead of plain text.

    Starlette's own catch-all sits outside every middleware, so its answer would miss the
    CORS header and the site (another origin) couldn't read it: it would look like a
    sleeping server. This middleware is added before CORS, so CORS wraps its answer.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            if started:  # half an answer is already on its way: nothing to replace
                raise
            logger.exception("unhandled_error", extra={"path": scope.get("path")})
            response = error_response(
                500, "error", "Something went wrong on our side. Try again in a minute."
            )
            await response(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(StarletteHTTPException, _http_error)


def itunes_limited() -> ApiError:
    """429 for a visitor over their share of the iTunes budget (searches, lookups)."""
    return ApiError(
        429, "rate_limited", "You've asked iTunes a lot in the last minute. Wait a moment."
    )
