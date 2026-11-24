from collections import defaultdict, deque

from app.core import clock
from app.core.errors import ApiError

_registry: list["RateLimiter"] = []


class RateLimiter:
    """In-memory sliding window: at most `limit` hits per `window` seconds for each key.

    Fine for one API process (our zero-cost setup); a shared store replaces it if we scale out.
    """

    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        _registry.append(self)

    def hit(self, key: str) -> None:
        now = clock.utcnow().timestamp()
        q = self._hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise ApiError(429, "rate_limited", "Too many attempts. Try again in a minute.")
        q.append(now)
        if len(self._hits) > 10_000:  # drop idle keys so memory stays bounded
            for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
                del self._hits[k]


def reset_all() -> None:
    """For tests."""
    for limiter in _registry:
        limiter._hits.clear()
