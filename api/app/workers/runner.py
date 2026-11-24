import asyncio
import importlib
import logging
import pkgutil
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import workers
from app.core.config import get_settings
from app.core.db import create_schema

log = logging.getLogger("jobs")
Job = Callable[[], Awaitable[None]]


def discover_jobs() -> list[tuple[float, Job]]:
    """Every app/workers/<name>.py may export JOBS = [(interval_seconds, async_fn), ...].

    A job opens its own transaction (core.db.transaction) and must be idempotent: it can run
    twice (two workers) or be retried after a crash.
    """
    jobs: list[tuple[float, Job]] = []
    for m in pkgutil.iter_modules(workers.__path__):
        jobs += getattr(importlib.import_module(f"app.workers.{m.name}"), "JOBS", [])
    return jobs


async def run_forever(interval: float, job: Job) -> None:
    while True:
        try:
            await job()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("job %s failed", getattr(job, "__name__", job))
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if get_settings().environment == "dev":
        await create_schema()
    tasks = (
        [asyncio.create_task(run_forever(i, j)) for i, j in discover_jobs()]
        if get_settings().run_jobs
        else []
    )
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
