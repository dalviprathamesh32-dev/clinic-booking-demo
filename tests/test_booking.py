"""Tests for online booking rules, max 2 active per phone, magic link, and self-cancel."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient


def test_home_form_has_name_and_phone_only(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert 'name="patient_name"' in html
    assert 'name="patient_phone"' in html
    assert 'name="notes"' not in html
    assert 'name="email"' not in html
    assert 'href="/doctor"' in html
    assert "Built by Paddy" in html
    assert "https://buildwithpaddy.dev/services.html" in html


def test_extra_form_field_is_rejected(client: TestClient, open_future_date: date) -> None:
    res = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "10:00",
            "patient_name": "Extra Test",
            "patient_phone": "9876543210",
            "notes": "should not be accepted",
        },
    )
    assert res.status_code == 422


def test_create_lookup_magic_link_and_cancel_frees_slot(
    client: TestClient,
    open_future_date: date,
) -> None:
    payload = {
        "treatment_id": "scaling-polishing",
        "appt_date": open_future_date.isoformat(),
        "start_time": "10:00",
        "patient_name": "Asha Test",
        "patient_phone": "+91 98765-43210",
    }
    res = client.post("/api/appointments", json=payload)
    assert res.status_code == 201, res.text
    created = res.json()
    ref = created["reference_code"]
    token = created["tracking_token"]
    assert ref.startswith("PDS-")
    assert created["patient_phone_masked"] == "+91 ••••••3210"
    assert "https://wa.me/910000000000" in created["whatsapp_summary_url"]

    # Overlapping double booking must fail with 409
    dup = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "10:15",
            "patient_name": "Overlap Test",
            "patient_phone": "9876500001",
        },
    )
    assert dup.status_code == 409

    # Lookup via magic token
    tr_tok = client.post("/api/track", json={"token": token})
    assert tr_tok.status_code == 200
    assert tr_tok.json()["reference_code"] == ref

    # Lookup via ref + phone
    tr_ref = client.post(
        "/api/track",
        json={"reference_code": ref, "patient_phone": "9876543210"},
    )
    assert tr_ref.status_code == 200
    assert tr_ref.json()["status"] == "pending"

    # Self-cancel via magic token
    cancel_res = client.post("/api/track/cancel", json={"token": token})
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    # Same slot is now free again
    rebook = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "10:00",
            "patient_name": "Next Patient",
            "patient_phone": "9876500002",
        },
    )
    assert rebook.status_code == 201


def test_max_two_active_bookings_per_phone(client: TestClient, open_future_date: date) -> None:
    phone = "9820011223"
    r1 = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "09:30",
            "patient_name": "Quota User",
            "patient_phone": phone,
        },
    )
    r2 = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "17:00",
            "patient_name": "Quota User",
            "patient_phone": phone,
        },
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    # 3rd active booking with same phone must be blocked
    r3 = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "18:00",
            "patient_name": "Quota User",
            "patient_phone": phone,
        },
    )
    assert r3.status_code == 409
    assert "Maximum 2 active" in r3.json()["detail"]

    # Cancelling one frees the quota for a new appointment
    c1 = client.post("/api/track/cancel", json={"token": r1.json()["tracking_token"]})
    assert c1.status_code == 200
    r4 = client.post(
        "/api/appointments",
        json={
            "treatment_id": "dental-checkup",
            "appt_date": open_future_date.isoformat(),
            "start_time": "18:00",
            "patient_name": "Quota User",
            "patient_phone": phone,
        },
    )
    assert r4.status_code == 201
