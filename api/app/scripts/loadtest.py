"""A quick load test against a RUNNING server (never run it against production data you care about).

    python -m app.scripts.loadtest --base http://localhost:8000 --users 30 --seconds 20

Each virtual visitor browses like a person would: the home feed, a search, a party page, the
sitemap. It prints requests per second and how long the slowest requests took."""

import argparse
import asyncio
import random
import statistics
import time

import httpx


async def visitor(
    base: str, slugs: list[str], stop: float, times: dict[str, list[float]], errors: list[str]
) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:
        while time.monotonic() < stop:
            paths = [
                "/api/v1/parties?limit=12",
                "/api/v1/parties?q=party&limit=12",
                "/api/v1/seo/sitemap.xml",
            ]
            if slugs:
                paths.append(f"/api/v1/parties/{random.choice(slugs)}")
            path = random.choice(paths)
            started = time.monotonic()
            try:
                r = await c.get(path)
                if r.status_code >= 500:
                    errors.append(f"{r.status_code} {path}")
            except httpx.HTTPError as exc:
                errors.append(f"{type(exc).__name__} {path}")
                continue
            label = "/api/v1/parties/{slug}" if "/parties/" in path else path
            times.setdefault(label, []).append(time.monotonic() - started)
            await asyncio.sleep(random.uniform(0.05, 0.3))  # a person thinks


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=15)
    args = ap.parse_args()
    async with httpx.AsyncClient(base_url=args.base, timeout=30) as c:
        feed = (await c.get("/api/v1/parties?limit=50")).json()
    slugs = [i["slug"] for i in feed["items"]]
    times: dict[str, list[float]] = {}
    errors: list[str] = []
    stop = time.monotonic() + args.seconds
    await asyncio.gather(
        *(visitor(args.base, slugs, stop, times, errors) for _ in range(args.users))
    )
    total = sum(len(v) for v in times.values())
    rate = total / args.seconds
    print(f"{total} requests, {rate:.0f}/s, {args.users} visitors, {len(errors)} errors")
    for path, ts in sorted(times.items()):
        ts.sort()
        p95 = ts[max(0, int(len(ts) * 0.95) - 1)]
        median = statistics.median(ts) * 1000
        print(f"  {path:<32} n={len(ts):<5} median {median:6.0f} ms  p95 {p95 * 1000:6.0f} ms")
    for e in errors[:5]:
        print("  error:", e)


if __name__ == "__main__":
    asyncio.run(main())
