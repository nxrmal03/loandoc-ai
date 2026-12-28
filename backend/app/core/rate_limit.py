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
        self._swept = time.monotonic()

    def _sweep(self) -> None:
        """Drop keys that have expired, so that one-off keys cannot pile up."""
        now = time.monotonic()
        if now - self._swept < min(self._window, 60):
            return
        self._swept = now
        cutoff = now - self._window
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[key]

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

    def allow(self, key: str) -> bool:
        """Count one use. Returns False, without counting, when over the limit."""
        with self._lock:
            self._sweep()
            if self._prune(key) >= self._limit:
                return False
            self._hits[key].append(time.monotonic())
            return True

    def refund(self, key: str) -> None:
        """Take back the latest use, for an attempt that was never carried out."""
        with self._lock:
            hits = self._hits.get(key)
            if hits:
                hits.pop()
                if not hits:
                    del self._hits[key]

    def forget(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()
