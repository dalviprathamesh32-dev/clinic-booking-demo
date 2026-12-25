"""Security, masking, session signing, rate-limiting, and WhatsApp URL helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from typing import Any
from urllib.parse import quote, urlparse

from fastapi import Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SESSION_COOKIE_NAME = "pds_admin_session"


def hash_token(raw_token: str) -> str:
    """Hash a magic tracking token before storing it in SQLite."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_tracking_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash)."""
    raw = secrets.token_urlsafe(24)
    return raw, hash_token(raw)


def generate_reference_code(prefix: str) -> str:
    """Generate a compact human-readable appointment reference code."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{prefix}-{suffix}"


def mask_phone(phone_norm: str) -> str:
    """Mask a 10-digit Indian mobile number, showing only the last 4 digits."""
    digits = "".join(ch for ch in phone_norm if ch.isdigit())
    if len(digits) < 4:
        return "••••••"
    return f"+91 ••••••{digits[-4:]}"


def build_whatsapp_url(number_digits: str, message: str) -> str:
    """Build a safe wa.me link with URL-encoded pre-filled text."""
    clean_num = "".join(ch for ch in number_digits if ch.isdigit())
    return f"https://wa.me/{clean_num}?text={quote(message, safe='')}"


def verify_admin_credentials(
    username: str,
    password: str,
    expected_username: str,
    expected_password: str,
) -> bool:
    """Constant-time check for single-admin demo credentials."""
    user_ok = hmac.compare_digest(username.strip(), expected_username)
    pass_ok = hmac.compare_digest(password, expected_password)
    return user_ok and pass_ok


class SessionManager:
    """HMAC-signed stateless session cookie manager."""

    def __init__(self, secret_key: str, max_age_seconds: int = 8 * 60 * 60) -> None:
        self._serializer = URLSafeTimedSerializer(secret_key, salt="pds-admin-v1")
        self.max_age_seconds = max_age_seconds

    def create_token(self, username: str) -> str:
        payload = {"u": username, "n": secrets.token_hex(8)}
        return self._serializer.dumps(payload)

    def verify_token(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        try:
            data = self._serializer.loads(token, max_age=self.max_age_seconds)
        except (BadSignature, SignatureExpired):
            return None
        if not isinstance(data, dict) or not data.get("u"):
            return None
        return data


class RateLimiter:
    """Simple per-key sliding-window rate limiter suitable for single-process demos."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self._buckets.clear()


def client_ip(request: Request) -> str:
    """Best-effort client IP respecting reverse-proxy X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def is_origin_allowed(request: Request, allowed_origins: tuple[str, ...]) -> bool:
    """Basic CSRF/Origin check for browser state-changing requests."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    normalized = origin.rstrip("/")
    if allowed_origins and normalized in allowed_origins:
        return True
    parsed_origin = urlparse(normalized)
    host_header = request.headers.get("host", "").split(":")[0].lower()
    origin_host = (parsed_origin.hostname or "").lower()
    if host_header and origin_host == host_header:
        return True
    return False
