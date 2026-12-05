import importlib
import pkgutil
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.adapters.storage import get_storage
from app.core.body_limit import BodyLimit
from app.core.config import get_settings
from app.core.db import DbSession
from app.core.errors import ApiError, install_error_handlers
from app.core.logging import AccessLog, configure_logging, request_id_var
from app.core.monitoring import init_monitoring
from app.core.security_headers import SecurityHeaders
from app.workers.runner import lifespan

_dev = get_settings().environment == "dev"
configure_logging(json_lines=not _dev, level=get_settings().log_level)
init_monitoring()
app = FastAPI(
    title="Project Party API",
    version="0.1.0",
    lifespan=lifespan,
    # The route list and schemas are for developers: not served in production.
    docs_url="/docs" if _dev else None,
    redoc_url="/redoc" if _dev else None,
    openapi_url="/openapi.json" if _dev else None,
)
app.mount("/media", StaticFiles(directory=get_storage().public_dir), name="media")
install_error_handlers(app)
app.add_middleware(SecurityHeaders)
app.add_middleware(BodyLimit)
app.add_middleware(AccessLog)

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
    rid = (request.headers.get("X-Request-ID") or "")[:64] or uuid.uuid4().hex
    request.state.request_id = rid
    token = request_id_var.set(rid)  # every log line in this request carries it
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = rid
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/ready")
async def ready(session: DbSession) -> dict[str, str]:
    """Readiness: the database answers. Deploy platforms route traffic on this."""
    try:
        await session.execute(text("select 1"))
    except Exception as exc:
        raise ApiError(503, "db_unavailable", "Database is not reachable.") from exc
    return {"status": "ready"}
