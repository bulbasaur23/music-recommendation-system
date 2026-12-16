"""Cap the size of request bodies before anything parses them (Task 9: uploads).

FastAPI parses a multipart upload (spooling it to disk) before the endpoint runs, so
the endpoint is too late to enforce "25 MB". This middleware sits in front:

- a `Content-Length` over the cap is answered 413 at once, before reading any body;
- a body without one (chunked) is counted while it's read; past the cap, reading stops
  with a 413 `HTTPException`, which the app's handler turns into the error shape.

FastAPI's own `max_body_size` does the same counting but answers an over-long
`Content-Length` with plain text, outside our `{"error", "message"}` shape.
"""

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.errors import error_response


class BodyTooLargeError(HTTPException):
    def __init__(self) -> None:
        super().__init__(status_code=413, detail="That file is too big.")


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            response = error_response(413, "too_large", "That file is too big.")
            await response(scope, receive, send)
            return

        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLargeError
            return message

        await self.app(scope, counting_receive, send)
