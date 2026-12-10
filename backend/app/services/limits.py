from collections import OrderedDict
from threading import BoundedSemaphore, Lock
from time import monotonic

from fastapi import Request

from app.engine.errors import GameError


class RateLimits:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()
        self.password_checks = BoundedSemaphore(3)

    def check(self, key: tuple, burst: int, per_minute: int):
        with self.lock:
            now = monotonic()
            tokens, last = self.buckets.pop(key, (burst, now))
            tokens = min(burst, tokens + (now - last) * per_minute / 60)
            self.buckets[key] = (tokens - 1 if tokens >= 1 else tokens, now)
            if len(self.buckets) > 32768:
                self.buckets.popitem(last=False)
            if tokens < 1:
                raise GameError(
                    429, "rate_limited", "Too many requests.", {"Retry-After": "2"}
                )


def client_ip(request: Request):
    return request.client.host if request.client else "unknown"


def limit(request, namespace, key, burst, per_minute):
    request.app.state.limits.check((namespace, key), burst, per_minute)
