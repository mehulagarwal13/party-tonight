"""Background jobs leave a heartbeat, so the admin can see when one stopped or keeps failing."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from factories.users import auth, make_user
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.enums import Role
from app.models.job_status import JobStatus
from app.services.admin_console import job_state
from app.workers import runner
from app.workers.__main__ import run

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen(freeze_time):
    freeze_time(NOW)


async def one_turn(job, every=60.0):
    """Run the loop for exactly one turn of the job."""
    task = asyncio.create_task(runner.run_forever(every, job))
    for _ in range(200):
        await asyncio.sleep(0.01)
        async with SessionLocal() as s:
            if (await s.scalars(select(JobStatus))).first():
                break
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def rows():
    async with SessionLocal() as s:
        return {r.name: r for r in await s.scalars(select(JobStatus))}


async def test_a_job_that_works_leaves_a_heartbeat():
    async def mail_job():
        return None

    mail_job.__module__ = "app.workers.mailer"
    await one_turn(mail_job)
    row = (await rows())["mailer.mail_job"]
    assert (row.runs, row.failures, row.last_error) == (1, 0, None)
    assert row.last_ok_at == NOW and row.every_seconds == 60.0


async def test_a_job_that_crashes_is_noted_and_the_loop_keeps_going():
    async def broken_job():
        raise RuntimeError("smtp is down")

    broken_job.__module__ = "app.workers.mailer"
    await one_turn(broken_job)
    row = (await rows())["mailer.broken_job"]
    assert row.failures == 1 and row.last_ok_at is None
    assert row.last_error == "RuntimeError: smtp is down" and row.last_error_at == NOW


async def test_the_state_of_a_job_in_plain_terms():
    def row(ok=None, err=None):
        return JobStatus(
            name="x", every_seconds=60, last_ok_at=ok, last_error_at=err, runs=1, failures=0
        )

    assert job_state(None, 60, NOW) == "never"
    assert job_state(row(ok=NOW - timedelta(seconds=30)), 60, NOW) == "ok"
    assert job_state(row(ok=NOW - timedelta(minutes=10)), 60, NOW) == "late"
    assert job_state(row(ok=NOW - timedelta(minutes=1), err=NOW), 60, NOW) == "failing"
    assert job_state(row(ok=NOW, err=NOW - timedelta(minutes=1)), 60, NOW) == "ok"  # recovered
    assert job_state(row(err=NOW), 60, NOW) == "failing"  # never worked


async def test_the_admin_sees_every_job_and_which_ones_have_not_reported(client):
    admin = await make_user(role=Role.admin)
    names = [job_name for _, j in runner.discover_jobs() for job_name in [runner.job_name(j)]]
    first = names[0]
    async with SessionLocal() as s:
        s.add(JobStatus(name=first, every_seconds=60, last_ok_at=NOW, runs=5, failures=0))
        await s.commit()
    r = await client.get("/api/v1/admin/health", headers=auth(admin))
    assert r.status_code == 200, r.text
    jobs = {j["name"]: j for j in r.json()["jobs"]}
    assert set(jobs) == set(names)  # all of them, not only the ones that reported
    assert jobs[first]["state"] == "ok" and jobs[first]["runs"] == 5
    assert {j["state"] for n, j in jobs.items() if n != first} == {"never"}


async def test_the_worker_process_starts_every_job_and_stops_cleanly():
    stop = asyncio.Event()
    task = asyncio.create_task(run(stop))
    await asyncio.sleep(0.2)  # jobs start at once
    stop.set()
    await asyncio.wait_for(task, timeout=5)  # and it ends when told to
    # a job-less file (like the worker's own entry point) is never mistaken for a job
    assert all(not j.__module__.endswith("__main__") for _, j in runner.discover_jobs())
