from collections import defaultdict, deque
import time
from typing import Deque, Dict

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "RATE_LIMITED",
                    "message": f"Too many requests. Limit is {self.max_requests} per {self.window_seconds}s.",
                },
            )
        q.append(now)


auth_limiter = SlidingWindowLimiter(max_requests=60, window_seconds=60)
chat_limiter = SlidingWindowLimiter(max_requests=120, window_seconds=60)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def rate_limit_auth(request: Request) -> None:
    auth_limiter.check(f"auth:{_client_ip(request)}")


def rate_limit_chat(request: Request) -> None:
    chat_limiter.check(f"chat:{_client_ip(request)}")
