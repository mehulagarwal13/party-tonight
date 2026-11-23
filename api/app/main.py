import importlib
import pkgutil
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import ApiError, install_error_handlers

app = FastAPI(title="Project Party API", version="0.1.0")
install_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


from app import routers  # noqa: E402

# Every module in app/routers that defines `router` is mounted under /api/v1,
# so adding an endpoint file never needs an edit here (keeps three devs out of this file).
for _m in pkgutil.iter_modules(routers.__path__):
    _router = getattr(importlib.import_module(f"app.routers.{_m.name}"), "router", None)
    if _router is not None:
        app.include_router(_router, prefix="/api/v1")


@app.middleware("http")
async def request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
    # Reuse the caller's id when present so one id traces a request end to end.
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = rid
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/ready")
async def ready(session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Readiness: the database answers. Deploy platforms route traffic on this."""
    try:
        await session.execute(text("select 1"))
    except Exception as exc:
        raise ApiError(503, "db_unavailable", "Database is not reachable.") from exc
    return {"status": "ready"}
