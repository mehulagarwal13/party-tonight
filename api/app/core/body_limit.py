from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

JSON_LIMIT = 256 * 1024  # no JSON request here is anywhere near this
UPLOAD_LIMIT = 6 * 1024 * 1024  # one photo is at most 5 MB, plus form overhead


class BodyLimit:
    """Refuses oversized request bodies before they are read into memory or onto disk: by the
    declared Content-Length, and by counting bytes when the sender does not declare one."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope["headers"]}
        upload = headers.get(b"content-type", b"").startswith(b"multipart/")
        limit = UPLOAD_LIMIT if upload else JSON_LIMIT
        too_big = JSONResponse(
            {"code": "body_too_large", "message": "That request is too large."}, status_code=413
        )
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await too_big(scope, receive, send)
            return
        seen = 0
        started = False

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _TooLarge
            return message

        async def tracking(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted, tracking)
        except _TooLarge:
            if not started:
                await too_big(scope, receive, send)


class _TooLarge(Exception):
    pass
