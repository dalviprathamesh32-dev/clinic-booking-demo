"""Tests for standalone /doctor portfolio and strict v1 content guardrails."""

from __future__ import annotations

import html as html_lib
import re

from fastapi.testclient import TestClient

from app.clinic_config import CLINIC_CONFIG

FORBIDDEN_GLOBAL_PATTERNS = [
    r"Want this for your clinic",
    r"RBAC",
    r"audit log",
    r"MMC-",
    r"DCI-",
    r"patients? treated",
    r"2,400\+",
]


def test_doctor_page_renders_with_portfolio_content(client: TestClient) -> None:
    res = client.get("/doctor")
    assert res.status_code == 200
    html = res.text

    assert "DEMO ONLY" in html
    assert "Dr. Priya" in html
    assert "BDS" in html
    assert "DP" in html
    assert "WhatsApp Enquiry" in html
    assert "https://wa.me/910000000000" in html
    assert "Morning Session" in html
    assert "Evening Session" in html
    assert "Built by Paddy" in html
    assert "https://buildwithpaddy.dev/services.html" in html

    plain_html = html_lib.unescape(html)
    for treatment in CLINIC_CONFIG["treatments"]:
        assert treatment["name"] in plain_html
        assert f"{treatment['duration_min']} min" in plain_html


def test_doctor_page_has_only_website_back_link_no_admin_track_or_booking(client: TestClient) -> None:
    res = client.get("/doctor")
    assert res.status_code == 200
    html = res.text

    hrefs = re.findall(r'href="([^"]+)"', html)
    for href in hrefs:
        assert not href.startswith("/admin"), f"Unexpected admin link on /doctor: {href}"
        assert not href.startswith("/track"), f"Unexpected track link on /doctor: {href}"
        assert "booking" not in href.lower(), f"Unexpected booking link on /doctor: {href}"

    assert 'href="/" data-replace-nav' in html
    assert "Clinic Website" in html
    assert "Book Appointment" not in html
    assert "Book Slot" not in html

    # Verify home page links to /doctor using history-replacing navigation & has mobile quick-nav
    home_html = client.get("/").text
    assert 'href="/doctor" data-replace-nav' in home_html
    assert "mobile-subnav" in home_html
    assert "/static/js/nav.js" in home_html


def test_reviews_and_ratings_are_labeled_sample_on_all_pages(client: TestClient) -> None:
    for route in ("/doctor", "/"):
        res = client.get(route)
        assert res.status_code == 200
        html = res.text
        assert "Sample Rating" in html
        assert html.count("Sample Review") >= len(CLINIC_CONFIG["sample_reviews"])
        assert html.count("(Sample)") >= len(CLINIC_CONFIG["sample_reviews"])


def test_no_forbidden_claims_or_non_placeholder_whatsapp(client: TestClient) -> None:
    expected_wa = CLINIC_CONFIG["clinic"]["whatsapp_number"]
    for route in ("/doctor", "/", "/track", "/admin"):
        res = client.get(route)
        assert res.status_code == 200
        html = res.text
        for pattern in FORBIDDEN_GLOBAL_PATTERNS:
            assert re.search(pattern, html, flags=re.IGNORECASE) is None, (
                f"Forbidden pattern '{pattern}' found on {route}"
            )
        for wa_num in re.findall(r"https://wa\.me/(\d+)", html):
            assert wa_num == expected_wa, f"Non-placeholder WhatsApp number on {route}: {wa_num}"


def test_security_headers_present(client: TestClient) -> None:
    res = client.get("/doctor")
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert "content-security-policy" in res.headers


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["demo_mode"] is True
