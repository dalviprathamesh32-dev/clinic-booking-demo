"""FastAPI application for Priya Dental Studio (Demo Clinic)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.clinic_config import (
    CLINIC_CONFIG,
    get_treatment_by_id,
    get_treatment_categories,
)
from app.config import Settings, load_settings
from app.db import (
    BookingError,
    cancel_appointment_by_patient,
    create_appointment,
    create_availability_block,
    delete_block_group,
    delete_slot_block,
    get_admin_day_slot_states,
    get_admin_stats,
    get_day_busy_and_blocks,
    get_last_reset_at,
    init_db,
    list_admin_appointments,
    list_slot_blocks,
    list_slot_blocks_grouped,
    lookup_appointment,
    maybe_auto_reset,
    reset_demo_db,
    update_appointment_status,
)
from app.schemas import (
    AdminLoginRequest,
    AppointmentCreate,
    AvailabilityBlockRequest,
    StatusUpdateRequest,
    TrackLookupRequest,
)
from app.security import (
    SESSION_COOKIE_NAME,
    RateLimiter,
    SessionManager,
    build_whatsapp_url,
    client_ip,
    is_origin_allowed,
    verify_admin_credentials,
)
from app.slots import (
    compute_day_slots,
    get_booking_bounds,
    get_now_local,
)

BASE_DIR = Path(__file__).resolve().parent.parent


def _base_template_context(settings: Settings) -> dict[str, Any]:
    clinic = CLINIC_CONFIG["clinic"]
    wa_url = build_whatsapp_url(
        clinic["whatsapp_number"],
        clinic["whatsapp_enquiry_text"],
    )
    treatments_with_wa = []
    for item in CLINIC_CONFIG["treatments"]:
        msg = (
            f"Hello {clinic['name']} (Demo), I would like to enquire about "
            f"{item['name']} ({item['duration_min']} min)."
        )
        treatments_with_wa.append(
            {
                **item,
                "whatsapp_url": build_whatsapp_url(clinic["whatsapp_number"], msg),
            }
        )
    return {
        "clinic": clinic,
        "doctor": CLINIC_CONFIG["doctor"],
        "timings": CLINIC_CONFIG["timings"],
        "rules": CLINIC_CONFIG["rules"],
        "treatments": treatments_with_wa,
        "categories": get_treatment_categories(),
        "sample_rating": CLINIC_CONFIG["sample_rating"],
        "sample_reviews": CLINIC_CONFIG["sample_reviews"],
        "whatsapp_enquiry_url": wa_url,
        "demo_mode": settings.demo_mode,
        "demo_reset_minutes": settings.demo_reset_minutes,
    }


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or load_settings()
    sessions = SessionManager(settings.secret_key, settings.session_max_age_seconds)
    booking_limiter = RateLimiter(max_requests=25, window_seconds=60)
    track_limiter = RateLimiter(max_requests=40, window_seconds=60)
    login_limiter = RateLimiter(max_requests=10, window_seconds=60)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(settings.db_path)
        if settings.demo_mode:
            maybe_auto_reset(settings.db_path, settings.demo_reset_minutes)
        yield

    application = FastAPI(
        title=f"{CLINIC_CONFIG['clinic']['name']} (Demo)",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.login_limiter = login_limiter
    application.state.booking_limiter = booking_limiter
    application.state.track_limiter = track_limiter

    application.mount(
        "/static",
        StaticFiles(directory=str(BASE_DIR / "static")),
        name="static",
    )
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

    # Initialize immediately so TestClient works even without manual lifespan startup.
    init_db(settings.db_path)

    def _refresh_demo_if_due() -> None:
        if settings.demo_mode:
            maybe_auto_reset(settings.db_path, settings.demo_reset_minutes)

    def _check_origin(request: Request) -> None:
        if not is_origin_allowed(request, settings.allowed_origins):
            raise HTTPException(status_code=403, detail="Origin not allowed.")

    def require_admin(request: Request) -> str:
        token = request.cookies.get(SESSION_COOKIE_NAME)
        data = sessions.verify_token(token)
        if not data:
            raise HTTPException(status_code=401, detail="Please sign in to access admin.")
        return str(data["u"])

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "script-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none';",
        )
        return response

    @application.exception_handler(BookingError)
    async def booking_error_handler(_request: Request, exc: BookingError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    # ------------------------------------------------------------------
    # HTML Views
    # ------------------------------------------------------------------

    @application.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "clinic": CLINIC_CONFIG["clinic"]["name"],
            "demo_mode": settings.demo_mode,
        }

    @application.get("/doctor", response_class=HTMLResponse)
    def doctor_portfolio(request: Request):
        ctx = _base_template_context(settings)
        return templates.TemplateResponse(request, "doctor.html", ctx)

    @application.get("/", response_class=HTMLResponse)
    def home(request: Request):
        _refresh_demo_if_due()
        min_date, max_date = get_booking_bounds(settings.timezone)
        ctx = _base_template_context(settings)
        ctx["min_date"] = min_date.isoformat()
        ctx["max_date"] = max_date.isoformat()
        return templates.TemplateResponse(request, "index.html", ctx)

    @application.get("/track", response_class=HTMLResponse)
    def track_page(request: Request):
        _refresh_demo_if_due()
        ctx = _base_template_context(settings)
        return templates.TemplateResponse(request, "track.html", ctx)

    @application.get("/admin", response_class=HTMLResponse)
    def admin_page(request: Request):
        _refresh_demo_if_due()
        min_date, max_date = get_booking_bounds(settings.timezone)
        ctx = _base_template_context(settings)
        ctx["today_date"] = get_now_local(settings.timezone).date().isoformat()
        ctx["min_date"] = min_date.isoformat()
        ctx["max_date"] = max_date.isoformat()
        ctx["demo_admin_username"] = settings.admin_username if settings.demo_mode else ""
        ctx["demo_admin_password"] = settings.admin_password if settings.demo_mode else ""
        return templates.TemplateResponse(request, "admin.html", ctx)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @application.get("/api/treatments")
    def api_treatments() -> dict[str, Any]:
        return {
            "treatments": CLINIC_CONFIG["treatments"],
            "categories": get_treatment_categories(),
            "rules": CLINIC_CONFIG["rules"],
            "timings": CLINIC_CONFIG["timings"],
        }

    @application.get("/api/slots")
    def api_slots(
        date_str: str = Query(..., alias="date"),
        treatment_id: str = Query(...),
    ) -> dict[str, Any]:
        _refresh_demo_if_due()
        try:
            target_date = date.fromisoformat(date_str)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date format (use YYYY-MM-DD).") from exc

        min_date, max_date = get_booking_bounds(settings.timezone)
        if target_date < min_date or target_date > max_date:
            raise HTTPException(status_code=400, detail="Selected date is outside the booking window.")

        treatment = get_treatment_by_id(treatment_id)
        if not treatment:
            raise HTTPException(status_code=404, detail="Treatment not found.")

        busy, blocks = get_day_busy_and_blocks(settings.db_path, target_date)
        return compute_day_slots(target_date, treatment, busy, blocks)

    @application.post("/api/appointments", status_code=201)
    def api_create_appointment(payload: AppointmentCreate, request: Request) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        if not booking_limiter.allow(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many requests. Please try again in a minute.")

        base_url = str(request.base_url).rstrip("/")
        created = create_appointment(
            settings.db_path,
            treatment_id=payload.treatment_id,
            appt_date=payload.appt_date,
            start_time=payload.start_time,
            patient_name=payload.patient_name,
            patient_phone_norm=payload.patient_phone,
            source="online",
            initial_status="pending",
            base_url=base_url,
        )
        return created

    @application.post("/api/track")
    def api_track_lookup(payload: TrackLookupRequest, request: Request) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        if not track_limiter.allow(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many lookup attempts. Please wait a moment.")

        return lookup_appointment(
            settings.db_path,
            token=payload.token,
            reference_code=payload.reference_code,
            patient_phone_norm=payload.patient_phone,
        )

    @application.post("/api/track/cancel")
    def api_track_cancel(payload: TrackLookupRequest, request: Request) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        if not track_limiter.allow(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.")

        return cancel_appointment_by_patient(
            settings.db_path,
            token=payload.token,
            reference_code=payload.reference_code,
            patient_phone_norm=payload.patient_phone,
        )

    # ------------------------------------------------------------------
    # Single-Login Admin API
    # ------------------------------------------------------------------

    @application.post("/api/auth/login")
    def api_auth_login(
        payload: AdminLoginRequest,
        request: Request,
        response: Response,
    ) -> dict[str, Any]:
        _check_origin(request)
        if not login_limiter.allow(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many login attempts. Please wait a minute.")

        if not verify_admin_credentials(
            payload.username,
            payload.password,
            settings.admin_username,
            settings.admin_password,
        ):
            raise HTTPException(status_code=401, detail="Invalid username or password.")

        token = sessions.create_token(settings.admin_username)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            max_age=settings.session_max_age_seconds,
            path="/",
        )
        return {"authenticated": True, "username": settings.admin_username}

    @application.post("/api/auth/logout")
    def api_auth_logout(request: Request, response: Response) -> dict[str, Any]:
        _check_origin(request)
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        return {"authenticated": False}

    @application.get("/api/auth/me")
    def api_auth_me(request: Request) -> dict[str, Any]:
        data = sessions.verify_token(request.cookies.get(SESSION_COOKIE_NAME))
        if not data:
            return {"authenticated": False}
        return {"authenticated": True, "username": str(data["u"])}

    @application.get("/api/admin/overview")
    def api_admin_overview(
        date_filter: str | None = Query(default=None, alias="date"),
        status_filter: str | None = Query(default="all", alias="status"),
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _refresh_demo_if_due()
        today_str = get_now_local(settings.timezone).date().isoformat()
        clean_date = date_filter.strip() if date_filter and date_filter.strip() else None
        if clean_date:
            try:
                date.fromisoformat(clean_date)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid date filter.") from exc
        return {
            "appointments": list_admin_appointments(
                settings.db_path,
                appt_date=clean_date,
                status=status_filter,
            ),
            "stats": get_admin_stats(settings.db_path, today_str),
            "blocks": list_slot_blocks(settings.db_path, block_date=clean_date),
            "block_groups": list_slot_blocks_grouped(settings.db_path, block_date=clean_date),
            "last_reset_at": get_last_reset_at(settings.db_path),
            "demo_mode": settings.demo_mode,
            "demo_reset_minutes": settings.demo_reset_minutes,
        }

    @application.get("/api/admin/block-slots")
    def api_admin_block_slots(
        date_str: str = Query(..., alias="date"),
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _refresh_demo_if_due()
        try:
            target_date = date.fromisoformat(date_str)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date format (use YYYY-MM-DD).") from exc
        return get_admin_day_slot_states(settings.db_path, target_date)

    @application.post("/api/admin/appointments/walk-in", status_code=201)
    def api_admin_walk_in(
        payload: AppointmentCreate,
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        return create_appointment(
            settings.db_path,
            treatment_id=payload.treatment_id,
            appt_date=payload.appt_date,
            start_time=payload.start_time,
            patient_name=payload.patient_name,
            patient_phone_norm=payload.patient_phone,
            source="walk_in",
            initial_status="confirmed",
            base_url=str(request.base_url).rstrip("/"),
        )

    @application.patch("/api/admin/appointments/{reference_code}/status")
    def api_admin_update_status(
        reference_code: str,
        payload: StatusUpdateRequest,
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        return update_appointment_status(
            settings.db_path,
            reference_code=reference_code,
            new_status=payload.status,
        )

    @application.post("/api/admin/blocks", status_code=201)
    def api_admin_create_block(
        payload: AvailabilityBlockRequest,
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        _refresh_demo_if_due()
        return create_availability_block(
            settings.db_path,
            mode=payload.mode,
            reason=payload.reason,
            block_date=payload.block_date,
            start_date=payload.start_date,
            end_date=payload.end_date,
            slot_times=payload.slot_times,
        )

    @application.delete("/api/admin/blocks/group/{group_id}")
    def api_admin_delete_block_group(
        group_id: str,
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        deleted = delete_block_group(settings.db_path, group_id)
        return {"deleted": True, "group_id": group_id, "count": deleted}

    @application.delete("/api/admin/blocks/{block_id}")
    def api_admin_delete_block(
        block_id: int,
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        delete_slot_block(settings.db_path, block_id)
        return {"deleted": True, "id": block_id}

    @application.post("/api/admin/reset-demo")
    def api_admin_reset_demo(
        request: Request,
        _admin: str = Depends(require_admin),
    ) -> dict[str, Any]:
        _check_origin(request)
        if not settings.demo_mode:
            raise HTTPException(status_code=403, detail="Reset is only enabled in demo mode.")
        reset_at = reset_demo_db(settings.db_path)
        return {"reset": True, "last_reset_at": reset_at}

    return application


app = create_app()
