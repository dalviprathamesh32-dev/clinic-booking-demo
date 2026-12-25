"""Duration-aware, overlap-safe slot generator for split Morning/Evening OPD sessions."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.clinic_config import CLINIC_CONFIG

ACTIVE_STATUSES = ("pending", "confirmed")


def parse_hhmm(value: str) -> int:
    """Convert 'HH:MM' 24-hour string to minutes from midnight."""
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format: {value}")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {value}")
    return hour * 60 + minute


def format_hhmm_24(minutes: int) -> str:
    """Convert minutes from midnight to 'HH:MM'."""
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}"


def format_time_12h(minutes: int) -> str:
    """Convert minutes from midnight to clean 12-hour format like '9:30 AM'."""
    hour, minute = divmod(minutes, 60)
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12
    if display_hour == 0:
        display_hour = 12
    return f"{display_hour}:{minute:02d} {suffix}"


def get_now_local(tz_name: str | None = None) -> datetime:
    """Return current timezone-aware datetime in clinic timezone."""
    tz = ZoneInfo(tz_name or CLINIC_CONFIG["clinic"]["timezone"])
    return datetime.now(tz)


def get_booking_bounds(tz_name: str | None = None) -> tuple[date, date]:
    """Return inclusive (min_date, max_date) allowed for appointments."""
    today = get_now_local(tz_name).date()
    window_days = int(CLINIC_CONFIG["rules"]["booking_window_days"])
    return today, today + timedelta(days=window_days)


def is_closed_weekday(target_date: date) -> bool:
    return target_date.weekday() in CLINIC_CONFIG["timings"]["closed_weekdays"]


def get_sessions_minutes() -> list[dict[str, Any]]:
    """Return configured OPD sessions enriched with start_min and end_min."""
    sessions: list[dict[str, Any]] = []
    for session in CLINIC_CONFIG["timings"]["sessions"]:
        sessions.append(
            {
                **session,
                "start_min": parse_hhmm(session["start"]),
                "end_min": parse_hhmm(session["end"]),
            }
        )
    return sessions


def intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    """True when half-open intervals [a_start, a_end) and [b_start, b_end) overlap."""
    return a_start < b_end and a_end > b_start


def treatment_buffer(treatment: dict[str, Any]) -> int:
    return int(treatment.get("buffer_min", CLINIC_CONFIG["rules"]["default_buffer_min"]))


def is_within_any_session(start_min: int, end_min: int) -> bool:
    """True when [start_min, end_min] fits completely inside a configured OPD session."""
    for session in get_sessions_minutes():
        if start_min >= session["start_min"] and end_min <= session["end_min"]:
            return True
    return False


def compute_day_slots(
    target_date: date,
    treatment: dict[str, Any],
    busy_intervals: list[tuple[int, int]],
    blocked_intervals: list[tuple[int, int]],
    now_local: datetime | None = None,
) -> dict[str, Any]:
    """Compute Morning and Evening availability for one day and one treatment."""
    rules = CLINIC_CONFIG["rules"]
    step = int(rules["slot_step_min"])
    duration = int(treatment["duration_min"])
    buffer_min = treatment_buffer(treatment)
    total_block = duration + buffer_min
    lead_min = int(rules["min_lead_minutes"])

    now = now_local or get_now_local()
    today = now.date()
    now_min_cutoff = (now.hour * 60 + now.minute + lead_min) if target_date == today else -1

    if is_closed_weekday(target_date):
        return {
            "date": target_date.isoformat(),
            "closed": True,
            "reason": CLINIC_CONFIG["timings"]["closed_day_label"],
            "treatment_id": treatment["id"],
            "duration_min": duration,
            "buffer_min": buffer_min,
            "sessions": [],
        }

    # Neutral public message when doctor has blocked the entire day / multi-day leave
    if any(bl_s <= 0 and bl_e >= 1440 for bl_s, bl_e in blocked_intervals):
        return {
            "date": target_date.isoformat(),
            "closed": True,
            "reason": "Doctor unavailable on this date — please choose another day.",
            "treatment_id": treatment["id"],
            "duration_min": duration,
            "buffer_min": buffer_min,
            "sessions": [],
        }

    session_results: list[dict[str, Any]] = []
    for session in get_sessions_minutes():
        slots: list[dict[str, Any]] = []
        cursor = session["start_min"]
        while cursor + total_block <= session["end_min"]:
            cand_start = cursor
            cand_end = cursor + total_block
            is_past = target_date == today and cand_start < now_min_cutoff
            overlaps_appt = any(
                intervals_overlap(cand_start, cand_end, b_s, b_e)
                for b_s, b_e in busy_intervals
            )
            overlaps_block = any(
                intervals_overlap(cand_start, cand_end, bl_s, bl_e)
                for bl_s, bl_e in blocked_intervals
            )

            reason = None
            if is_past:
                reason = "past"
            elif overlaps_block:
                reason = "blocked"
            elif overlaps_appt:
                reason = "booked"

            slots.append(
                {
                    "start_time": format_hhmm_24(cand_start),
                    "end_time": format_hhmm_24(cand_start + duration),
                    "label": format_time_12h(cand_start),
                    "start_min": cand_start,
                    "end_min": cand_end,
                    "available": reason is None,
                    "reason": reason,
                }
            )
            cursor += step

        session_results.append(
            {
                "id": session["id"],
                "label": session["label"],
                "display": session["display"],
                "slots": slots,
            }
        )

    return {
        "date": target_date.isoformat(),
        "closed": False,
        "reason": None,
        "treatment_id": treatment["id"],
        "duration_min": duration,
        "buffer_min": buffer_min,
        "sessions": session_results,
    }
