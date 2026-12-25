"""Tests for single-login admin actions, walk-ins, slot blocks, cancel WA msg, and demo reset."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from tests.conftest import admin_login


def test_admin_requires_auth(client: TestClient) -> None:
    assert client.get("/api/admin/overview").status_code == 401
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401


def test_admin_cookie_flags_and_lifecycle(client: TestClient, open_future_date: date) -> None:
    login_res = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "TestPassword@123"},
    )
    assert login_res.status_code == 200
    set_cookie = login_res.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    # Create a pending online appointment
    appt_res = client.post(
        "/api/appointments",
        json={
            "treatment_id": "tooth-filling",
            "appt_date": open_future_date.isoformat(),
            "start_time": "10:00",
            "patient_name": "Lifecycle Patient",
            "patient_phone": "9811122233",
        },
    )
    assert appt_res.status_code == 201
    ref = appt_res.json()["reference_code"]

    # Confirm -> Complete
    assert (
        client.patch(f"/api/admin/appointments/{ref}/status", json={"status": "confirmed"}).status_code
        == 200
    )
    assert (
        client.patch(f"/api/admin/appointments/{ref}/status", json={"status": "completed"}).status_code
        == 200
    )
    # Completed cannot transition back to cancelled
    assert (
        client.patch(f"/api/admin/appointments/{ref}/status", json={"status": "cancelled"}).status_code
        == 400
    )

    # Check admin overview exposes masked phone + Call/WA/Cancel pre-filled links
    overview = client.get(f"/api/admin/overview?date={open_future_date.isoformat()}")
    assert overview.status_code == 200
    item = overview.json()["appointments"][0]
    assert item["patient_phone_masked"] == "+91 ••••••2233"
    assert item["call_url"].startswith("tel:+91")
    assert item["admin_whatsapp_url"].startswith("https://wa.me/")
    assert "cancelled" in item["cancel_whatsapp_url"].lower()


def test_admin_walk_in_block_slot_and_reset_demo(
    client: TestClient,
    open_future_date: date,
) -> None:
    admin_login(client)

    # Walk-in confirmed immediately
    wi = client.post(
        "/api/admin/appointments/walk-in",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "09:30",
            "patient_name": "Walkin Demo",
            "patient_phone": "9833344455",
        },
    )
    assert wi.status_code == 201
    assert wi.json()["source"] == "walk_in"
    assert wi.json()["status"] == "confirmed"

    # Block overlapping the active walk-in must fail with 409
    bad_block = client.post(
        "/api/admin/blocks",
        json={
            "mode": "morning",
            "block_date": open_future_date.isoformat(),
            "reason": "Overlap check",
        },
    )
    assert bad_block.status_code == 409
    assert wi.json()["reference_code"] in bad_block.json()["detail"]

    # Admin slot-state picker reflects booked walk-in
    states = client.get(f"/api/admin/block-slots?date={open_future_date.isoformat()}").json()
    m_states = {s["start_time"]: s for s in states["sessions"][0]["slots"]}
    assert m_states["09:30"]["status"] == "booked"

    # Block multiple specific slots (adjacent 17:30 & 17:45 merge into one range + separate 19:00)
    ok_slots = client.post(
        "/api/admin/blocks",
        json={
            "mode": "slots",
            "block_date": open_future_date.isoformat(),
            "slot_times": ["17:30", "17:45", "19:00"],
            "reason": "Short break",
        },
    )
    assert ok_slots.status_code == 201
    assert ok_slots.json()["created_count"] == 2  # merged [17:30-18:00) and [19:00-19:15)
    slots_group = ok_slots.json()["group_id"]

    slots = client.get(f"/api/slots?date={open_future_date.isoformat()}&treatment_id=dental-checkup").json()
    ev = {s["start_time"]: s for s in slots["sessions"][1]["slots"]}
    assert ev["17:30"]["available"] is False
    assert ev["17:30"]["reason"] == "blocked"
    assert ev["18:00"]["available"] is True
    assert ev["19:00"]["available"] is False

    # Unblock entire slot group in 1 call
    assert client.delete(f"/api/admin/blocks/group/{slots_group}").status_code == 200
    slots_after = client.get(
        f"/api/slots?date={open_future_date.isoformat()}&treatment_id=dental-checkup"
    ).json()
    ev_after = {s["start_time"]: s for s in slots_after["sessions"][1]["slots"]}
    assert ev_after["17:30"]["available"] is True
    assert ev_after["19:00"]["available"] is True

    # Reset demo restores seed data cleanly
    reset_res = client.post("/api/admin/reset-demo")
    assert reset_res.status_code == 200
    ov = client.get("/api/admin/overview").json()
    refs = {a["reference_code"] for a in ov["appointments"]}
    assert "PDS-DEMO01" in refs
    assert wi.json()["reference_code"] not in refs


def test_admin_shift_full_day_and_multi_day_leave(
    client: TestClient,
    open_future_date: date,
) -> None:
    from datetime import timedelta

    from app.slots import is_closed_weekday

    admin_login(client)

    # Evening shift block keeps Morning open
    ev_res = client.post(
        "/api/admin/blocks",
        json={"mode": "evening", "block_date": open_future_date.isoformat(), "reason": "Evening off"},
    )
    assert ev_res.status_code == 201
    day_slots = client.get(f"/api/slots?date={open_future_date.isoformat()}&treatment_id=dental-checkup").json()
    assert any(s["available"] for s in day_slots["sessions"][0]["slots"])
    assert all(not s["available"] for s in day_slots["sessions"][1]["slots"])

    # Full day block closes another open day cleanly
    day2 = open_future_date + timedelta(days=2)
    while is_closed_weekday(day2):
        day2 += timedelta(days=1)
    fd_res = client.post(
        "/api/admin/blocks",
        json={"mode": "full_day", "block_date": day2.isoformat(), "reason": "Conference"},
    )
    assert fd_res.status_code == 201
    fd_slots = client.get(f"/api/slots?date={day2.isoformat()}&treatment_id=dental-checkup").json()
    assert fd_slots["closed"] is True
    assert "Conference" not in fd_slots["reason"]  # Neutral public message

    # Multi-day leave spanning 5 calendar days (auto-skips Sunday)
    leave_start = day2 + timedelta(days=1)
    leave_end = leave_start + timedelta(days=5)
    ml_res = client.post(
        "/api/admin/blocks",
        json={
            "mode": "multi_day",
            "start_date": leave_start.isoformat(),
            "end_date": leave_end.isoformat(),
            "reason": "Out of station",
        },
    )
    assert ml_res.status_code == 201
    ml_group = ml_res.json()["group_id"]
    assert ml_res.json()["created_count"] == 5  # 6 calendar days minus 1 Sunday

    # Grouped overview card collapses multi-day leave into 1 row
    ov = client.get("/api/admin/overview").json()
    leave_groups = [g for g in ov["block_groups"] if g["group_id"] == ml_group]
    assert len(leave_groups) == 1
    assert leave_groups[0]["block_type"] == "multi_day"
    assert "5 open days off" in leave_groups[0]["time_label"]

    # 1-click unblock restores the entire multi-day leave
    assert client.delete(f"/api/admin/blocks/group/{ml_group}").status_code == 200
    check_day = leave_start if not is_closed_weekday(leave_start) else leave_start + timedelta(days=1)
    after = client.get(f"/api/slots?date={check_day.isoformat()}&treatment_id=dental-checkup").json()
    assert after["closed"] is False


def test_auto_reset_triggers_when_elapsed(test_settings) -> None:
    import sqlite3
    from datetime import datetime, timedelta, timezone

    from app.db import init_db, maybe_auto_reset

    init_db(test_settings.db_path)
    old_ts = (datetime.now(timezone.utc) - timedelta(minutes=200)).replace(microsecond=0).isoformat()
    conn = sqlite3.connect(str(test_settings.db_path))
    conn.execute("UPDATE meta SET value = ? WHERE key = 'last_reset_at';", (old_ts,))
    conn.execute("DELETE FROM slot_blocks;")
    conn.commit()
    conn.close()

    assert maybe_auto_reset(test_settings.db_path, reset_minutes=180) is True
    conn = sqlite3.connect(str(test_settings.db_path))
    block_count = conn.execute("SELECT COUNT(*) FROM slot_blocks;").fetchone()[0]
    conn.close()
    assert block_count == 1
