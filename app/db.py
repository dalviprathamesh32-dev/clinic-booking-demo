"""SQLite (WAL) database layer with atomic overlap-safe booking and demo auto-reset."""

from __future__ import annotations

import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.clinic_config import CLINIC_CONFIG, get_treatment_by_id
from app.security import (
    build_whatsapp_url,
    generate_reference_code,
    generate_tracking_token,
    hash_token,
    mask_phone,
)
from app.slots import (
    ACTIVE_STATUSES,
    format_hhmm_24,
    format_time_12h,
    get_booking_bounds,
    get_now_local,
    get_sessions_minutes,
    intervals_overlap,
    is_closed_weekday,
    is_within_any_session,
    parse_hhmm,
    treatment_buffer,
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"confirmed", "cancelled"},
    "confirmed": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


class BookingError(Exception):
    """Domain error mapped directly to an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: Path) -> None:
    """Create tables if missing and seed demo records on first boot."""
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_code TEXT NOT NULL UNIQUE,
                tracking_token_hash TEXT NOT NULL UNIQUE,
                treatment_id TEXT NOT NULL,
                treatment_name TEXT NOT NULL,
                duration_min INTEGER NOT NULL,
                fee_inr INTEGER NOT NULL,
                patient_name TEXT NOT NULL,
                patient_phone_norm TEXT NOT NULL,
                appt_date TEXT NOT NULL,
                start_min INTEGER NOT NULL,
                end_min INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending','confirmed','completed','cancelled')),
                source TEXT NOT NULL CHECK(source IN ('online','walk_in')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_appts_date_status
            ON appointments(appt_date, status);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_appts_phone_status
            ON appointments(patient_phone_norm, status);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS slot_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_date TEXT NOT NULL,
                start_min INTEGER NOT NULL,
                end_min INTEGER NOT NULL,
                reason TEXT NOT NULL,
                block_type TEXT NOT NULL DEFAULT 'slots',
                group_id TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        # Safe schema migration for existing local demo DB files
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(slot_blocks);").fetchall()
        }
        if "block_type" not in existing_cols:
            conn.execute(
                "ALTER TABLE slot_blocks ADD COLUMN block_type TEXT NOT NULL DEFAULT 'slots';"
            )
        if "group_id" not in existing_cols:
            conn.execute("ALTER TABLE slot_blocks ADD COLUMN group_id TEXT;")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_blocks_date
            ON slot_blocks(block_date);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_blocks_group
            ON slot_blocks(group_id);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_reset_at'").fetchone()
        if row is None:
            _seed_locked(conn)
    finally:
        conn.close()


def _next_open_day(start_date: date) -> date:
    candidate = start_date
    while is_closed_weekday(candidate):
        candidate += timedelta(days=1)
    return candidate


def _seed_locked(conn: sqlite3.Connection) -> None:
    """Clear all rows and insert clean realistic demo seed data inside a transaction."""
    now_iso = _utc_now_iso()
    today = get_now_local().date()
    day1 = _next_open_day(today)
    day2 = _next_open_day(day1 + timedelta(days=1))

    treatments = CLINIC_CONFIG["treatments"]
    t_checkup = treatments[0]
    t_scaling = treatments[1]
    t_filling = treatments[2]
    t_rct = treatments[3]

    sample_appointments = [
        (
            "PDS-DEMO01",
            hash_token("demo-track-token-01"),
            t_scaling,
            "Ananya Demo",
            "9000000001",
            day1.isoformat(),
            parse_hhmm("10:00"),
            "confirmed",
            "online",
        ),
        (
            "PDS-DEMO02",
            hash_token("demo-track-token-02"),
            t_filling,
            "Vikram Demo",
            "9000000002",
            day1.isoformat(),
            parse_hhmm("17:30"),
            "pending",
            "online",
        ),
        (
            "PDS-DEMO03",
            hash_token("demo-track-token-03"),
            t_checkup,
            "Meera Demo",
            "9000000003",
            day1.isoformat(),
            parse_hhmm("18:45"),
            "confirmed",
            "walk_in",
        ),
        (
            "PDS-DEMO04",
            hash_token("demo-track-token-04"),
            t_rct,
            "Kabir Demo",
            "9000000004",
            day2.isoformat(),
            parse_hhmm("11:00"),
            "pending",
            "online",
        ),
    ]

    conn.execute("BEGIN IMMEDIATE;")
    try:
        conn.execute("DELETE FROM appointments;")
        conn.execute("DELETE FROM slot_blocks;")
        for ref, tok_hash, tr, name, phone, appt_date, start_min, status, source in sample_appointments:
            end_min = start_min + int(tr["duration_min"]) + treatment_buffer(tr)
            conn.execute(
                """
                INSERT INTO appointments (
                    reference_code, tracking_token_hash, treatment_id, treatment_name,
                    duration_min, fee_inr, patient_name, patient_phone_norm,
                    appt_date, start_min, end_min, status, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ref,
                    tok_hash,
                    tr["id"],
                    tr["name"],
                    int(tr["duration_min"]),
                    int(tr["fee_inr"]),
                    name,
                    phone,
                    appt_date,
                    start_min,
                    end_min,
                    status,
                    source,
                    now_iso,
                    now_iso,
                ),
            )

        # Sample clinic break block on day1 morning
        conn.execute(
            """
            INSERT INTO slot_blocks (block_date, start_min, end_min, reason, block_type, group_id, created_at)
            VALUES (?, ?, ?, ?, 'slots', ?, ?);
            """,
            (
                day1.isoformat(),
                parse_hhmm("12:00"),
                parse_hhmm("12:30"),
                "Sanitization Break (Sample)",
                "grp-sample-break",
                now_iso,
            ),
        )
        conn.execute(
            """
            INSERT INTO meta (key, value) VALUES ('last_reset_at', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """,
            (now_iso,),
        )
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise


def reset_demo_db(db_path: Path) -> str:
    """Restore clean demo seed data and return the reset ISO timestamp."""
    conn = _connect(db_path)
    try:
        _seed_locked(conn)
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_reset_at'").fetchone()
        return row["value"] if row else _utc_now_iso()
    finally:
        conn.close()


def get_last_reset_at(db_path: Path) -> str | None:
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_reset_at'").fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def maybe_auto_reset(db_path: Path, reset_minutes: int) -> bool:
    """Reset demo DB if elapsed time since last reset meets reset_minutes."""
    last_iso = get_last_reset_at(db_path)
    if not last_iso:
        reset_demo_db(db_path)
        return True
    try:
        last_dt = datetime.fromisoformat(last_iso)
    except ValueError:
        reset_demo_db(db_path)
        return True
    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - last_dt >= timedelta(minutes=reset_minutes):
        reset_demo_db(db_path)
        return True
    return False


def get_day_busy_and_blocks(
    db_path: Path,
    target_date: date,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    conn = _connect(db_path)
    try:
        date_str = target_date.isoformat()
        appt_rows = conn.execute(
            """
            SELECT start_min, end_min FROM appointments
            WHERE appt_date = ? AND status IN ('pending', 'confirmed');
            """,
            (date_str,),
        ).fetchall()
        block_rows = conn.execute(
            """
            SELECT start_min, end_min FROM slot_blocks
            WHERE block_date = ?;
            """,
            (date_str,),
        ).fetchall()
        busy = [(int(r["start_min"]), int(r["end_min"])) for r in appt_rows]
        blocks = [(int(r["start_min"]), int(r["end_min"])) for r in block_rows]
        return busy, blocks
    finally:
        conn.close()


def _serialize_appointment(
    row: sqlite3.Row,
    *,
    include_admin_contact: bool = False,
    tracking_token: str | None = None,
    base_url: str = "",
) -> dict[str, Any]:
    clinic = CLINIC_CONFIG["clinic"]
    start_min = int(row["start_min"])
    duration = int(row["duration_min"])
    end_display_min = start_min + duration
    start_label = format_time_12h(start_min)
    end_label = format_time_12h(end_display_min)
    phone_norm = row["patient_phone_norm"]
    masked = mask_phone(phone_norm)

    track_url = f"{base_url.rstrip('/')}/track?token={tracking_token}" if tracking_token else ""
    wa_summary_lines = [
        f"Hello {clinic['name']} (Demo),",
        f"Appointment Ref: {row['reference_code']}",
        f"Treatment: {row['treatment_name']} ({duration} min)",
        f"Date: {row['appt_date']} at {start_label}",
        f"Name: {row['patient_name']}",
    ]
    if track_url:
        wa_summary_lines.append(f"Track / Cancel: {track_url}")

    data: dict[str, Any] = {
        "reference_code": row["reference_code"],
        "treatment_id": row["treatment_id"],
        "treatment_name": row["treatment_name"],
        "duration_min": duration,
        "fee_inr": int(row["fee_inr"]),
        "patient_name": row["patient_name"],
        "patient_phone_masked": masked,
        "appt_date": row["appt_date"],
        "start_time": f"{start_min // 60:02d}:{start_min % 60:02d}",
        "start_label": start_label,
        "end_label": end_label,
        "status": row["status"],
        "source": row["source"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "whatsapp_summary_url": build_whatsapp_url(
            clinic["whatsapp_number"], "\n".join(wa_summary_lines)
        ),
    }
    if tracking_token:
        data["tracking_token"] = tracking_token
        data["track_path"] = f"/track?token={tracking_token}"

    if include_admin_contact:
        # Demo action URLs keep UI display strictly masked while keeping Call/WA buttons functional.
        cancel_msg = (
            f"Hello {row['patient_name']}, this is a message from {clinic['name']} (Demo). "
            f"Your appointment {row['reference_code']} for {row['treatment_name']} on "
            f"{row['appt_date']} at {start_label} has been cancelled. "
            f"Please reply here if you would like to reschedule."
        )
        confirm_msg = (
            f"Hello {row['patient_name']}, your appointment {row['reference_code']} at "
            f"{clinic['name']} (Demo) for {row['treatment_name']} on {row['appt_date']} "
            f"at {start_label} is confirmed. Please arrive 5 minutes early."
        )
        data["call_url"] = f"tel:+91{phone_norm}"
        data["admin_whatsapp_url"] = build_whatsapp_url(f"91{phone_norm}", confirm_msg)
        data["cancel_whatsapp_url"] = build_whatsapp_url(f"91{phone_norm}", cancel_msg)

    return data


def create_appointment(
    db_path: Path,
    *,
    treatment_id: str,
    appt_date: date,
    start_time: str,
    patient_name: str,
    patient_phone_norm: str,
    source: str = "online",
    initial_status: str = "pending",
    base_url: str = "",
) -> dict[str, Any]:
    """Atomically validate rules and insert a new single-chair appointment."""
    treatment = get_treatment_by_id(treatment_id)
    if not treatment:
        raise BookingError("Selected treatment was not found.", status_code=404)

    min_date, max_date = get_booking_bounds()
    if appt_date < min_date or appt_date > max_date:
        raise BookingError("Please choose a date within the available booking window.", status_code=400)

    if is_closed_weekday(appt_date):
        raise BookingError(CLINIC_CONFIG["timings"]["closed_day_label"], status_code=400)

    start_min = parse_hhmm(start_time)
    step = int(CLINIC_CONFIG["rules"]["slot_step_min"])
    if start_min % step != 0:
        raise BookingError("Please select one of the listed appointment time slots.", status_code=400)

    duration = int(treatment["duration_min"])
    end_min = start_min + duration + treatment_buffer(treatment)
    if not is_within_any_session(start_min, end_min):
        raise BookingError("That treatment does not fit inside the selected clinic session.", status_code=400)

    now_local = get_now_local()
    lead_min = int(CLINIC_CONFIG["rules"]["min_lead_minutes"])
    if source == "online" and appt_date == now_local.date():
        if start_min < now_local.hour * 60 + now_local.minute + lead_min:
            raise BookingError("That time slot has already passed. Please choose an upcoming slot.", status_code=400)

    max_active = int(CLINIC_CONFIG["rules"]["max_active_per_phone"])
    date_str = appt_date.isoformat()
    prefix = CLINIC_CONFIG["clinic"]["reference_prefix"]
    now_iso = _utc_now_iso()

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            active_count_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM appointments
                WHERE patient_phone_norm = ? AND status IN ('pending', 'confirmed');
                """,
                (patient_phone_norm,),
            ).fetchone()
            if int(active_count_row["cnt"]) >= max_active:
                raise BookingError(
                    f"Maximum {max_active} active appointments are allowed per phone number. "
                    "Please cancel or complete an existing visit first.",
                    status_code=409,
                )

            conflict_appt = conn.execute(
                """
                SELECT 1 FROM appointments
                WHERE appt_date = ?
                  AND status IN ('pending', 'confirmed')
                  AND start_min < ?
                  AND end_min > ?
                LIMIT 1;
                """,
                (date_str, end_min, start_min),
            ).fetchone()
            if conflict_appt:
                raise BookingError(
                    "That time slot was just reserved. Please pick another available time.",
                    status_code=409,
                )

            conflict_block = conn.execute(
                """
                SELECT 1 FROM slot_blocks
                WHERE block_date = ?
                  AND start_min < ?
                  AND end_min > ?
                LIMIT 1;
                """,
                (date_str, end_min, start_min),
            ).fetchone()
            if conflict_block:
                raise BookingError(
                    "That time slot is currently blocked by the clinic. Please pick another slot.",
                    status_code=409,
                )

            # Generate unique ref code & magic token
            raw_token, token_hash = generate_tracking_token()
            ref_code = generate_reference_code(prefix)
            while conn.execute(
                "SELECT 1 FROM appointments WHERE reference_code = ?;",
                (ref_code,),
            ).fetchone():
                ref_code = generate_reference_code(prefix)

            cur = conn.execute(
                """
                INSERT INTO appointments (
                    reference_code, tracking_token_hash, treatment_id, treatment_name,
                    duration_min, fee_inr, patient_name, patient_phone_norm,
                    appt_date, start_min, end_min, status, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    ref_code,
                    token_hash,
                    treatment["id"],
                    treatment["name"],
                    duration,
                    int(treatment["fee_inr"]),
                    patient_name,
                    patient_phone_norm,
                    date_str,
                    start_min,
                    end_min,
                    initial_status,
                    source,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM appointments WHERE id = ?;", (cur.lastrowid,)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _serialize_appointment(
            row,
            include_admin_contact=(source == "walk_in"),
            tracking_token=raw_token,
            base_url=base_url,
        )
    finally:
        conn.close()


def lookup_appointment(
    db_path: Path,
    *,
    token: str | None = None,
    reference_code: str | None = None,
    patient_phone_norm: str | None = None,
) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        row: sqlite3.Row | None
        if token:
            row = conn.execute(
                "SELECT * FROM appointments WHERE tracking_token_hash = ?;",
                (hash_token(token),),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM appointments
                WHERE reference_code = ? AND patient_phone_norm = ?;
                """,
                ((reference_code or "").upper(), patient_phone_norm or ""),
            ).fetchone()
        if not row:
            raise BookingError("No matching appointment found. Please check your details.", status_code=404)
        return _serialize_appointment(row)
    finally:
        conn.close()


def cancel_appointment_by_patient(
    db_path: Path,
    *,
    token: str | None = None,
    reference_code: str | None = None,
    patient_phone_norm: str | None = None,
) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            if token:
                row = conn.execute(
                    "SELECT * FROM appointments WHERE tracking_token_hash = ?;",
                    (hash_token(token),),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM appointments
                    WHERE reference_code = ? AND patient_phone_norm = ?;
                    """,
                    ((reference_code or "").upper(), patient_phone_norm or ""),
                ).fetchone()
            if not row:
                raise BookingError("No matching appointment found.", status_code=404)
            if row["status"] not in ACTIVE_STATUSES:
                raise BookingError(
                    f"This appointment is already {row['status']} and cannot be cancelled.",
                    status_code=400,
                )
            now_iso = _utc_now_iso()
            conn.execute(
                "UPDATE appointments SET status = 'cancelled', updated_at = ? WHERE id = ?;",
                (now_iso, row["id"]),
            )
            updated = conn.execute("SELECT * FROM appointments WHERE id = ?;", (row["id"],)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _serialize_appointment(updated)
    finally:
        conn.close()


def list_admin_appointments(
    db_path: Path,
    *,
    appt_date: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if appt_date:
        clauses.append("appt_date = ?")
        params.append(appt_date)
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            f"""
            SELECT * FROM appointments
            {where_sql}
            ORDER BY appt_date ASC, start_min ASC;
            """,
            tuple(params),
        ).fetchall()
        return [_serialize_appointment(r, include_admin_contact=True) for r in rows]
    finally:
        conn.close()


def get_admin_stats(db_path: Path, today_str: str) -> dict[str, int]:
    conn = _connect(db_path)
    try:
        today_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE appt_date = ? AND status != 'cancelled';",
            (today_str,),
        ).fetchone()["c"]
        pending_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE status = 'pending';"
        ).fetchone()["c"]
        confirmed_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE status = 'confirmed';"
        ).fetchone()["c"]
        completed_cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE status = 'completed';"
        ).fetchone()["c"]
        return {
            "today": int(today_cnt),
            "pending": int(pending_cnt),
            "confirmed": int(confirmed_cnt),
            "completed": int(completed_cnt),
        }
    finally:
        conn.close()


def update_appointment_status(
    db_path: Path,
    reference_code: str,
    new_status: str,
) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT * FROM appointments WHERE reference_code = ?;",
                (reference_code.upper(),),
            ).fetchone()
            if not row:
                raise BookingError("Appointment not found.", status_code=404)
            current = row["status"]
            if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
                raise BookingError(
                    f"Cannot change appointment from {current} to {new_status}.",
                    status_code=400,
                )
            now_iso = _utc_now_iso()
            conn.execute(
                "UPDATE appointments SET status = ?, updated_at = ? WHERE id = ?;",
                (new_status, now_iso, row["id"]),
            )
            updated = conn.execute("SELECT * FROM appointments WHERE id = ?;", (row["id"],)).fetchone()
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return _serialize_appointment(updated, include_admin_contact=True)
    finally:
        conn.close()


def merge_adjacent_slot_ranges(slot_times: list[str], step_min: int) -> list[tuple[int, int]]:
    """Merge sorted HH:MM slot starts into minimal contiguous [start_min, end_min) ranges."""
    starts = sorted({parse_hhmm(st) for st in slot_times})
    if not starts:
        return []
    ranges: list[tuple[int, int]] = []
    cur_start = starts[0]
    cur_end = starts[0] + step_min
    for st in starts[1:]:
        if st <= cur_end:
            cur_end = max(cur_end, st + step_min)
        else:
            ranges.append((cur_start, cur_end))
            cur_start = st
            cur_end = st + step_min
    ranges.append((cur_start, cur_end))
    return ranges


def get_admin_day_slot_states(db_path: Path, target_date: date) -> dict[str, Any]:
    """Return all raw 15-min Morning/Evening slots for the admin multi-slot blocker UI."""
    if is_closed_weekday(target_date):
        return {
            "date": target_date.isoformat(),
            "closed": True,
            "reason": CLINIC_CONFIG["timings"]["closed_day_label"],
            "sessions": [],
        }

    step = int(CLINIC_CONFIG["rules"]["slot_step_min"])
    date_str = target_date.isoformat()
    conn = _connect(db_path)
    try:
        appts = conn.execute(
            """
            SELECT reference_code, start_min, end_min FROM appointments
            WHERE appt_date = ? AND status IN ('pending', 'confirmed');
            """,
            (date_str,),
        ).fetchall()
        blocks = conn.execute(
            """
            SELECT id, start_min, end_min, reason, block_type FROM slot_blocks
            WHERE block_date = ?;
            """,
            (date_str,),
        ).fetchall()
    finally:
        conn.close()

    full_day_blocked = any(int(b["start_min"]) <= 0 and int(b["end_min"]) >= 1440 for b in blocks)
    sessions_out: list[dict[str, Any]] = []
    for session in get_sessions_minutes():
        slots_out: list[dict[str, Any]] = []
        cursor = session["start_min"]
        while cursor + step <= session["end_min"]:
            s_end = cursor + step
            booked_row = next(
                (a for a in appts if intervals_overlap(cursor, s_end, int(a["start_min"]), int(a["end_min"]))),
                None,
            )
            blocked_row = next(
                (b for b in blocks if intervals_overlap(cursor, s_end, int(b["start_min"]), int(b["end_min"]))),
                None,
            )
            if booked_row:
                status = "booked"
                note = f"Booked ({booked_row['reference_code']})"
            elif blocked_row:
                status = "blocked"
                note = f"Blocked ({blocked_row['reason']})"
            else:
                status = "open"
                note = "Available to block"
            slots_out.append(
                {
                    "start_time": format_hhmm_24(cursor),
                    "label": format_time_12h(cursor),
                    "status": status,
                    "note": note,
                }
            )
            cursor += step
        sessions_out.append(
            {
                "id": session["id"],
                "label": session["label"],
                "display": session["display"],
                "slots": slots_out,
            }
        )

    return {
        "date": date_str,
        "closed": False,
        "full_day_blocked": full_day_blocked,
        "sessions": sessions_out,
    }


def list_slot_blocks(db_path: Path, block_date: str | None = None) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        if block_date:
            rows = conn.execute(
                "SELECT * FROM slot_blocks WHERE block_date = ? ORDER BY block_date, start_min;",
                (block_date,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM slot_blocks ORDER BY block_date ASC, start_min ASC;"
            ).fetchall()
        return [_serialize_block(r) for r in rows]
    finally:
        conn.close()


def _serialize_block(r: sqlite3.Row) -> dict[str, Any]:
    s_min = int(r["start_min"])
    e_min = int(r["end_min"])
    is_full = s_min <= 0 and e_min >= 1440
    return {
        "id": int(r["id"]),
        "block_date": r["block_date"],
        "start_time": format_hhmm_24(s_min),
        "end_time": "23:59" if is_full else format_hhmm_24(e_min),
        "start_label": "Full Day" if is_full else format_time_12h(s_min),
        "end_label": "" if is_full else format_time_12h(e_min),
        "reason": r["reason"],
        "block_type": r["block_type"] or ("full_day" if is_full else "slots"),
        "group_id": r["group_id"],
        "created_at": r["created_at"],
    }


def list_slot_blocks_grouped(db_path: Path, block_date: str | None = None) -> list[dict[str, Any]]:
    """Group multi-day leaves and multi-slot batches into clean admin cards."""
    items = list_slot_blocks(db_path, block_date=block_date)
    grouped: dict[str, list[dict[str, Any]]] = {}
    ungrouped: list[dict[str, Any]] = []
    for item in items:
        gid = item.get("group_id")
        if gid:
            grouped.setdefault(gid, []).append(item)
        else:
            ungrouped.append(item)

    result: list[dict[str, Any]] = []
    for item in ungrouped:
        btype = item["block_type"]
        result.append(
            {
                "id": item["id"],
                "group_id": None,
                "block_type": btype,
                "date_label": item["block_date"],
                "time_label": "Full Day Off" if btype in {"full_day", "multi_day"} else f"{item['start_label']}–{item['end_label']}",
                "reason": item["reason"],
                "count": 1,
                "sort_date": item["block_date"],
                "sort_time": item["start_time"],
            }
        )

    for gid, rows in grouped.items():
        rows.sort(key=lambda r: (r["block_date"], r["start_time"]))
        first = rows[0]
        last = rows[-1]
        btype = first["block_type"]
        if btype == "multi_day":
            unique_days = sorted({r["block_date"] for r in rows})
            date_label = (
                f"{unique_days[0]} → {unique_days[-1]}"
                if len(unique_days) > 1
                else unique_days[0]
            )
            time_label = f"{len(unique_days)} open day{'s' if len(unique_days) != 1 else ''} off"
        elif btype == "slots":
            date_label = first["block_date"]
            time_label = ", ".join(f"{r['start_label']}–{r['end_label']}" for r in rows)
        else:
            date_label = first["block_date"]
            time_label = "Full Day Off" if btype == "full_day" else f"{first['start_label']}–{first['end_label']}"

        result.append(
            {
                "id": first["id"],
                "group_id": gid,
                "block_type": btype,
                "date_label": date_label,
                "time_label": time_label,
                "reason": first["reason"],
                "count": len(rows),
                "sort_date": first["block_date"],
                "sort_time": first["start_time"],
            }
        )

    result.sort(key=lambda x: (x["sort_date"], x["sort_time"]))
    return result


def create_availability_block(
    db_path: Path,
    *,
    mode: str,
    reason: str,
    block_date: date | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    slot_times: list[str] | None = None,
) -> dict[str, Any]:
    """Atomically block a full day, shift, specific multi-selected slots, or multi-day leave."""
    sessions_map = {s["id"]: s for s in get_sessions_minutes()}
    step = int(CLINIC_CONFIG["rules"]["slot_step_min"])
    now_iso = _utc_now_iso()
    group_id = f"grp-{secrets.token_hex(6)}"

    # Build list of (date_str, start_min, end_min, block_type)
    targets: list[tuple[str, int, int, str]] = []
    if mode in {"full_day", "morning", "evening", "slots"}:
        if not block_date:
            raise BookingError("Please pick a date.", status_code=400)
        if is_closed_weekday(block_date):
            raise BookingError("Clinic is already closed on Sundays.", status_code=400)
        d_str = block_date.isoformat()

        if mode == "full_day":
            targets.append((d_str, 0, 1440, "full_day"))
        elif mode == "morning":
            s = sessions_map["morning"]
            targets.append((d_str, s["start_min"], s["end_min"], "morning"))
        elif mode == "evening":
            s = sessions_map["evening"]
            targets.append((d_str, s["start_min"], s["end_min"], "evening"))
        elif mode == "slots":
            if not slot_times:
                raise BookingError("Please pick at least one slot.", status_code=400)
            ranges = merge_adjacent_slot_ranges(slot_times, step)
            for s_min, e_min in ranges:
                if not is_within_any_session(s_min, e_min):
                    raise BookingError("Selected slots must fall within Morning or Evening OPD hours.", status_code=400)
                targets.append((d_str, s_min, e_min, "slots"))
    elif mode == "multi_day":
        if not start_date or not end_date:
            raise BookingError("Please select both start and end dates.", status_code=400)
        if end_date < start_date:
            raise BookingError("End date must be on or after start date.", status_code=400)
        cursor = start_date
        while cursor <= end_date:
            if not is_closed_weekday(cursor):
                targets.append((cursor.isoformat(), 0, 1440, "multi_day"))
            cursor += timedelta(days=1)
        if not targets:
            raise BookingError("No open clinic days in that range (Sundays are already closed).", status_code=400)
    else:
        raise BookingError("Unsupported block mode.", status_code=400)

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            # Check ALL conflicts across target dates before inserting anything
            conflicts: list[str] = []
            for d_str, s_min, e_min, _btype in targets:
                rows = conn.execute(
                    """
                    SELECT reference_code, appt_date, start_min FROM appointments
                    WHERE appt_date = ?
                      AND status IN ('pending', 'confirmed')
                      AND start_min < ?
                      AND end_min > ?
                    ORDER BY start_min ASC;
                    """,
                    (d_str, e_min, s_min),
                ).fetchall()
                for r in rows:
                    tag = f"{r['reference_code']} ({r['appt_date']} {format_time_12h(int(r['start_min']))})"
                    if tag not in conflicts:
                        conflicts.append(tag)

            if conflicts:
                preview = ", ".join(conflicts[:4])
                extra = f" +{len(conflicts) - 4} more" if len(conflicts) > 4 else ""
                raise BookingError(
                    f"Cannot block — active appointment(s) overlap: {preview}{extra}. Cancel or reschedule them first.",
                    status_code=409,
                )

            created_rows: list[sqlite3.Row] = []
            for d_str, s_min, e_min, btype in targets:
                # Skip exact duplicate full-day block if already exists
                dup = conn.execute(
                    """
                    SELECT 1 FROM slot_blocks
                    WHERE block_date = ? AND start_min = ? AND end_min = ?
                    LIMIT 1;
                    """,
                    (d_str, s_min, e_min),
                ).fetchone()
                if dup:
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO slot_blocks (block_date, start_min, end_min, reason, block_type, group_id, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (d_str, s_min, e_min, reason, btype, group_id, now_iso),
                )
                row = conn.execute("SELECT * FROM slot_blocks WHERE id = ?;", (cur.lastrowid,)).fetchone()
                created_rows.append(row)

            if not created_rows:
                raise BookingError("Those dates or slots are already blocked.", status_code=409)
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return {
            "group_id": group_id,
            "mode": mode,
            "created_count": len(created_rows),
            "blocks": [_serialize_block(r) for r in created_rows],
        }
    finally:
        conn.close()


def delete_block_group(db_path: Path, group_id: str) -> int:
    conn = _connect(db_path)
    try:
        cur = conn.execute("DELETE FROM slot_blocks WHERE group_id = ?;", (group_id,))
        if cur.rowcount == 0:
            raise BookingError("Block group not found.", status_code=404)
        return cur.rowcount
    finally:
        conn.close()


def delete_slot_block(db_path: Path, block_id: int) -> None:
    conn = _connect(db_path)
    try:
        cur = conn.execute("DELETE FROM slot_blocks WHERE id = ?;", (block_id,))
        if cur.rowcount == 0:
            raise BookingError("Slot block not found.", status_code=404)
    finally:
        conn.close()
