from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request, status

from app.config import settings


class InMemoryRateLimiter:
    """Fixed-window process-local limiter for small deployments and development."""

    def __init__(self) -> None:
        self._requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, scope: str, client: str, limit: int) -> None:
        now = monotonic()
        cutoff = now - settings.RATE_LIMIT_WINDOW_SECONDS
        key = (scope, client)
        with self._lock:
            requests = self._requests[key]
            while requests and requests[0] <= cutoff:
                requests.popleft()
            if len(requests) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Try again later.",
                    headers={"Retry-After": str(settings.RATE_LIMIT_WINDOW_SECONDS)},
                )
            requests.append(now)

    def reset(self) -> None:
        with self._lock:
            self._requests.clear()


rate_limiter = InMemoryRateLimiter()


def limit_auth_requests(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    rate_limiter.check("auth", client, settings.AUTH_RATE_LIMIT)


def limit_upload_requests(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    rate_limiter.check("upload", client, settings.UPLOAD_RATE_LIMIT)
