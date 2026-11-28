from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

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
        self.hsts = get_settings().environment != "dev"  # the API is served over https there

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message["headers"]}
                extra = dict(HEADERS)
                if scope["path"].startswith("/api/"):  # personal data must not sit in shared caches
                    extra[b"cache-control"] = b"no-store"
                if self.hsts:
                    extra[b"strict-transport-security"] = b"max-age=31536000; includeSubDomains"
                message["headers"] = [
                    *message["headers"],
                    *((k, v) for k, v in extra.items() if k not in present),
                ]
            await send(message)

        await self.app(scope, receive, send_with_headers)
