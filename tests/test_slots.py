"""Tests for split Morning/Evening OPD slot generation and overlap blocking."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.clinic_config import get_treatment_by_id
from app.slots import compute_day_slots, parse_hhmm


def test_split_morning_evening_sessions_and_no_afternoon_gap(open_future_date: date) -> None:
    tr = get_treatment_by_id("dental-checkup")
    assert tr is not None
    result = compute_day_slots(open_future_date, tr, busy_intervals=[], blocked_intervals=[])
    assert result["closed"] is False
    assert [s["id"] for s in result["sessions"]] == ["morning", "evening"]

    morning_starts = [s["start_time"] for s in result["sessions"][0]["slots"]]
    evening_starts = [s["start_time"] for s in result["sessions"][1]["slots"]]
    assert morning_starts[0] == "09:30"
    assert morning_starts[-1] == "13:00"  # 13:00 + 20m + 5m = 13:25 <= 13:30
    assert evening_starts[0] == "17:00"
    assert evening_starts[-1] == "20:00"  # 20:00 + 20m + 5m = 20:25 <= 20:30
    # Ensure afternoon gap (13:30–17:00) never appears
    all_starts = morning_starts + evening_starts
    assert "14:00" not in all_starts
    assert "16:30" not in all_starts


def test_sunday_is_closed(client: TestClient, next_sunday: date) -> None:
    res = client.get(f"/api/slots?date={next_sunday.isoformat()}&treatment_id=dental-checkup")
    assert res.status_code == 200
    data = res.json()
    assert data["closed"] is True
    assert data["sessions"] == []


def test_duration_plus_buffer_overlap_blocks_adjacent_slots(open_future_date: date) -> None:
    # Root Canal: 60m + 10m buffer = 70m block at 10:00 => [10:00, 11:10)
    rct = get_treatment_by_id("root-canal")
    checkup = get_treatment_by_id("dental-checkup")
    assert rct is not None and checkup is not None

    busy = [(parse_hhmm("10:00"), parse_hhmm("11:10"))]
    res = compute_day_slots(open_future_date, checkup, busy_intervals=busy, blocked_intervals=[])
    morning = {s["start_time"]: s for s in res["sessions"][0]["slots"]}

    # 09:30 + 25m = 09:55 <= 10:00 -> available
    assert morning["09:30"]["available"] is True
    # 09:45 + 25m = 10:10 overlaps 10:00 -> unavailable
    assert morning["09:45"]["available"] is False
    assert morning["10:00"]["available"] is False
    assert morning["11:00"]["available"] is False
    # 11:15 starts after 11:10 -> available
    assert morning["11:15"]["available"] is True


def test_blocked_interval_marks_slots_blocked(open_future_date: date) -> None:
    tr = get_treatment_by_id("scaling-polishing")
    assert tr is not None
    blocks = [(parse_hhmm("17:30"), parse_hhmm("18:30"))]
    res = compute_day_slots(open_future_date, tr, busy_intervals=[], blocked_intervals=blocks)
    evening = {s["start_time"]: s for s in res["sessions"][1]["slots"]}
    assert evening["17:30"]["available"] is False
    assert evening["17:30"]["reason"] == "blocked"
    assert evening["18:00"]["available"] is False
    assert evening["18:30"]["available"] is True


def test_full_day_block_closes_date_neutrally(open_future_date: date) -> None:
    tr = get_treatment_by_id("dental-checkup")
    assert tr is not None
    res = compute_day_slots(open_future_date, tr, busy_intervals=[], blocked_intervals=[(0, 1440)])
    assert res["closed"] is True
    assert res["sessions"] == []
    assert "unavailable" in res["reason"].lower()
