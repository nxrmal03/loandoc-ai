"""In-memory sliding-window limiter. The app runs as one process, so this is enough."""
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self._limit = limit
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str) -> int:
        cutoff = time.monotonic() - self._window
        hits = self._hits.get(key)
        if hits is None:
            return 0
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return 0
        return len(hits)

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return self._prune(key) >= self._limit

    def record(self, key: str) -> None:
        with self._lock:
            self._hits[key].append(time.monotonic())

    def allow(self, key: str) -> bool:
        """Count one use. Returns False, without counting, when over the limit."""
        with self._lock:
            if self._prune(key) >= self._limit:
                return False
            self._hits[key].append(time.monotonic())
            return True

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()
