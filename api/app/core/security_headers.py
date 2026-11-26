from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Sent on every response. None of these can break the app; each closes a common browser-side hole.
HEADERS = {
    b"x-content-type-options": b"nosniff",  # the browser must trust our content types
    b"x-frame-options": b"DENY",  # nobody can put the API in a frame
    b"referrer-policy": b"strict-origin-when-cross-origin",
    # The ticket scanner needs the camera; nothing else needs a sensor.
    b"permissions-policy": b"camera=(self), microphone=(), geolocation=()",
}


class SecurityHeaders:
    """Pure ASGI middleware, so it adds no overhead to streaming or uploads."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message["headers"]}
                message["headers"] = [
                    *message["headers"],
                    *((k, v) for k, v in HEADERS.items() if k not in present),
                ]
            await send(message)

        await self.app(scope, receive, send_with_headers)
