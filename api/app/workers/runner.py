import asyncio
import importlib
import logging
import pkgutil
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.exc import IntegrityError

from app import workers
from app.core import clock
from app.core.config import get_settings
from app.core.db import create_schema, transaction
from app.models.job_status import JobStatus

log = logging.getLogger("jobs")
Job = Callable[[], Awaitable[None]]


def discover_jobs() -> list[tuple[float, Job]]:
    """Every app/workers/<name>.py may export JOBS = [(interval_seconds, async_fn), ...].

    A job opens its own transaction (core.db.transaction) and must be idempotent: it can run
    twice (two workers) or be retried after a crash.
    """
    jobs: list[tuple[float, Job]] = []
    for m in pkgutil.iter_modules(workers.__path__):
        if m.name.startswith("_"):  # __main__ is the worker's entry point, not a job file
            continue
        jobs += getattr(importlib.import_module(f"app.workers.{m.name}"), "JOBS", [])
    return jobs


def job_name(job: Job) -> str:
    """ "mailer.send_due": the file and the function, the same name the admin sees."""
    return f"{job.__module__.rsplit('.', 1)[-1]}.{getattr(job, '__name__', 'job')}"


async def _heartbeat(name: str, every: float, error: Exception | None) -> None:
    """Note that the job ran (and how it went). Never lets bookkeeping break the job loop."""
    try:
        async with transaction() as session:
            row = await session.get(JobStatus, name)
            if row is None:
                row = JobStatus(name=name, every_seconds=every, runs=0, failures=0)
                session.add(row)
            now = clock.utcnow()
            row.every_seconds, row.runs = every, row.runs + 1
            if error is None:
                row.last_ok_at = now
            else:
                row.last_error_at, row.failures = now, row.failures + 1
                row.last_error = f"{type(error).__name__}: {error}"[:300]
    except IntegrityError:
        pass  # two workers started the same job at the same moment: the other one recorded it
    except Exception:
        log.warning("could not record the heartbeat of %s", name, exc_info=True)


async def run_forever(interval: float, job: Job) -> None:
    name = job_name(job)
    while True:
        failure: Exception | None = None
        try:
            await job()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            failure = exc
            log.exception("job %s failed", name)
        await _heartbeat(name, interval, failure)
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
