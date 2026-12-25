"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    demo_mode: bool
    demo_reset_minutes: int
    admin_username: str
    admin_password: str
    secret_key: str
    db_path: Path
    timezone: str
    cookie_secure: bool
    allowed_origins: tuple[str, ...]
    session_max_age_seconds: int = 8 * 60 * 60


def load_settings() -> Settings:
    """Build immutable runtime Settings from environment variables."""
    db_raw = os.getenv("DB_PATH", "./data/clinic_demo.db").strip()
    origins_raw = os.getenv("ALLOWED_ORIGINS", "").strip()
    allowed_origins = tuple(
        origin.strip().rstrip("/")
        for origin in origins_raw.split(",")
        if origin.strip()
    )
    reset_raw = os.getenv("DEMO_RESET_MINUTES", "180").strip()
    try:
        reset_minutes = max(5, int(reset_raw))
    except ValueError:
        reset_minutes = 180

    secret_key = os.getenv("SECRET_KEY", "").strip()
    if not secret_key:
        # Ephemeral fallback suitable for local dev/tests; set SECRET_KEY in prod.
        secret_key = secrets.token_urlsafe(32)

    return Settings(
        demo_mode=_parse_bool(os.getenv("DEMO_MODE"), default=True),
        demo_reset_minutes=reset_minutes,
        admin_username=os.getenv("ADMIN_USERNAME", "admin").strip() or "admin",
        admin_password=os.getenv("ADMIN_PASSWORD", "ClinicDemo@123"),
        secret_key=secret_key,
        db_path=Path(db_raw),
        timezone=os.getenv("TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata",
        cookie_secure=_parse_bool(os.getenv("COOKIE_SECURE"), default=False),
        allowed_origins=allowed_origins,
    )
