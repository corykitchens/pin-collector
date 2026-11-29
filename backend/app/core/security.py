"""Password hashing, session tokens, login rate limiting, device labels."""

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # Argon2id with library defaults

# Verified when the email doesn't exist, so failed logins take the same time
# whether or not the account exists.
_DUMMY_HASH = _hasher.hash("not-a-real-password-" + secrets.token_hex(8))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginRateLimiter:
    """In-memory sliding window of failed logins. Fine for a single instance."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 15 * 60) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def retry_after(self, *keys: str) -> int | None:
        """Seconds until a blocked key is allowed again, or None if not blocked."""
        now = time.monotonic()
        with self._lock:
            waits = []
            for key in keys:
                q = self._prune(key, now)
                if len(q) >= self.max_failures:
                    waits.append(int(self.window - (now - q[0])) + 1)
            return max(waits) if waits else None

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._prune(key, now).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)


login_limiter = LoginRateLimiter()


def device_label(user_agent: str | None) -> str:
    ua = (user_agent or "").lower()
    if "iphone" in ua:
        os_ = "iPhone"
    elif "ipad" in ua:
        os_ = "iPad"
    elif "android" in ua:
        os_ = "Android"
    elif "mac os" in ua or "macintosh" in ua:
        os_ = "Mac"
    elif "windows" in ua:
        os_ = "Windows"
    elif "linux" in ua:
        os_ = "Linux"
    else:
        os_ = "Unknown device"

    if "edg/" in ua:
        browser = "Edge"
    elif "firefox" in ua or "fxios" in ua:
        browser = "Firefox"
    elif "samsungbrowser" in ua:
        browser = "Samsung Internet"
    elif "chrome" in ua or "crios" in ua:
        browser = "Chrome"
    elif "safari" in ua:
        browser = "Safari"
    else:
        browser = "Browser"
    return f"{os_} · {browser}"
