"""Per-visitor limits for the public demo. Kept in memory, so they restart with the server."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from countersign.config import settings


class HourlyLimit:
    def __init__(self) -> None:
        self._seen: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, request: Request, kind: str, limit: int) -> None:
        who = request.client.host if request.client else "unknown"
        if settings.on_vercel:  # Vercel sets this header itself, so visitors cannot fake it
            who = request.headers.get("x-real-ip", who)
        now = time.monotonic()
        if len(self._seen) > 10_000:
            self._seen.clear()  # keep memory bounded, even under attack
        recent = self._seen[(who, kind)]
        while recent and recent[0] < now - 3600:
            recent.popleft()
        if len(recent) >= limit:
            raise HTTPException(429, "You have done a lot in the last hour. Try again later.")
        recent.append(now)
