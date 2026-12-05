"""The background-job process: `python -m app.workers`.

In production the API runs with RUN_JOBS=false and this runs next to it (see
deploy/project-party-worker.service), so a slow job can never slow a web request and a restart of
one does not restart the other. Safe to run more than once: every job is idempotent.
"""

import asyncio
import logging
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.monitoring import init_monitoring
from app.workers.runner import discover_jobs, job_name, run_forever

log = logging.getLogger("worker")


async def run(stop: asyncio.Event) -> None:
    jobs = discover_jobs()
    log.info("worker started with %d jobs: %s", len(jobs), ", ".join(job_name(j) for _, j in jobs))
    tasks = [asyncio.create_task(run_forever(every, job)) for every, job in jobs]
    await stop.wait()
    log.info("worker stopping")
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def main() -> None:
    s = get_settings()
    configure_logging(json_lines=s.environment != "dev", level=s.log_level)
    init_monitoring()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):  # systemd stops with SIGTERM
        loop.add_signal_handler(sig, stop.set)
    await run(stop)


if __name__ == "__main__":
    asyncio.run(main())
