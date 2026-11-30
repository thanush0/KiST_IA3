"""Small in-memory fixed-window rate limiter.

Per-process only: run a single worker, or swap this for a shared store
(e.g. Redis) when scaling horizontally.
"""

import threading
import time

WINDOW_SECONDS = 60

# (method, path prefix, bucket name, requests per window) - first match wins
RULES: list[tuple[str, str, str, int]] = [
    ("POST", "/api/auth/login", "auth", 10),
    ("POST", "/api/auth/register", "auth", 10),
    ("POST", "/api/auth/change-password", "auth", 10),
    ("POST", "/api/colleges/register", "auth", 10),
    ("POST", "/api/merchants/register", "auth", 10),
    ("POST", "/api/verifier/checks", "check-create", 60),
    ("POST", "/api/shops", "check-create", 60),
    ("POST", "/api/checks", "proof", 40),
    ("POST", "/api/auth/verify-email", "auth", 10),
    ("POST", "/api/auth/resend-verification", "auth", 10),
    ("POST", "/api/invitations", "claim", 20),
    ("POST", "/api/issuer/credentials/bulk", "bulk", 10),
    ("POST", "/api/wallet/offers", "claim", 20),
    ("POST", "/api/requests", "proof", 40),
    ("GET", "/api/receipts", "receipt", 30),
]
DEFAULT_LIMIT = 300


class RateLimiter:
    def __init__(self) -> None:
        self.enabled = True
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str, int], int] = {}
        self._last_sweep = 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, ip: str, method: str, path: str) -> int | None:
        """Returns None when allowed, else seconds until the window resets."""
        if not self.enabled or not path.startswith("/api/"):
            return None
        bucket, limit = "default", DEFAULT_LIMIT
        for rule_method, prefix, name, rule_limit in RULES:
            if method == rule_method and path.startswith(prefix):
                bucket, limit = name, rule_limit
                break
        now = int(time.time())
        window = now // WINDOW_SECONDS
        with self._lock:
            if window != self._last_sweep:
                self._hits = {k: v for k, v in self._hits.items() if k[2] == window}
                self._last_sweep = window
            key = (ip, bucket, window)
            count = self._hits.get(key, 0) + 1
            self._hits[key] = count
        if count > limit:
            return WINDOW_SECONDS - now % WINDOW_SECONDS
        return None


limiter = RateLimiter()
