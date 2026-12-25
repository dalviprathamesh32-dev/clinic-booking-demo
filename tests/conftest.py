"""Pytest fixtures providing isolated temporary SQLite databases."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.slots import get_now_local, is_closed_weekday


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        demo_mode=True,
        demo_reset_minutes=180,
        admin_username="admin",
        admin_password="TestPassword@123",
        secret_key="test-secret-key-for-pytest-only-do-not-use-in-prod",
        db_path=tmp_path / "clinic_test.db",
        timezone="Asia/Kolkata",
        cookie_secure=False,
        allowed_origins=(),
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    app = create_app(settings_override=test_settings)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def open_future_date() -> date:
    """Return an open (non-Sunday) date 4–6 days in the future so seeded days don't interfere."""
    candidate = get_now_local().date() + timedelta(days=4)
    while is_closed_weekday(candidate):
        candidate += timedelta(days=1)
    return candidate


@pytest.fixture()
def next_sunday() -> date:
    candidate = get_now_local().date() + timedelta(days=1)
    while candidate.weekday() != 6:
        candidate += timedelta(days=1)
    return candidate


def admin_login(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "TestPassword@123"},
    )
    assert res.status_code == 200, res.text
