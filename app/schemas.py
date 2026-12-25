"""Strict Pydantic V2 schemas and input normalizers."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")
REF_RE = re.compile(r"^[A-Za-z]{2,5}-[A-Za-z0-9]{4,10}$")


def normalize_indian_phone(raw: str) -> str:
    """Normalize input phone to a strict 10-digit Indian mobile number."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not PHONE_RE.match(digits):
        raise ValueError("Please enter a valid 10-digit mobile number (starts with 6–9).")
    return digits


def normalize_patient_name(raw: str) -> str:
    """Clean and validate patient name."""
    cleaned = " ".join((raw or "").strip().split())
    if len(cleaned) < 2:
        raise ValueError("Please enter your full name (at least 2 characters).")
    if len(cleaned) > 80:
        raise ValueError("Name must be 80 characters or fewer.")
    return cleaned


class AppointmentCreate(BaseModel):
    """Patient online appointment payload — strictly name and phone only."""

    model_config = ConfigDict(extra="forbid")

    treatment_id: str = Field(..., min_length=2, max_length=60)
    appt_date: date
    start_time: str = Field(..., pattern=TIME_RE.pattern)
    patient_name: str = Field(..., min_length=2, max_length=80)
    patient_phone: str = Field(..., min_length=10, max_length=20)

    @field_validator("patient_name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        return normalize_patient_name(v)

    @field_validator("patient_phone")
    @classmethod
    def _validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class TrackLookupRequest(BaseModel):
    """Lookup appointment via magic token OR reference code + phone."""

    model_config = ConfigDict(extra="forbid")

    token: str | None = Field(default=None, max_length=120)
    reference_code: str | None = Field(default=None, max_length=24)
    patient_phone: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def _check_lookup_mode(self) -> "TrackLookupRequest":
        if self.token and self.token.strip():
            self.token = self.token.strip()
            return self
        if not self.reference_code or not self.patient_phone:
            raise ValueError("Provide either a tracking link token or reference code + phone.")
        ref = self.reference_code.strip().upper()
        if not REF_RE.match(ref):
            raise ValueError("Invalid reference code format.")
        self.reference_code = ref
        self.patient_phone = normalize_indian_phone(self.patient_phone)
        return self


class AdminLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=1, max_length=120)


class StatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["confirmed", "completed", "cancelled"]


class AvailabilityBlockRequest(BaseModel):
    """Unified admin availability block request supporting day, shift, multi-slot & multi-day leave."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["full_day", "morning", "evening", "slots", "multi_day"]
    block_date: date | None = None
    start_date: date | None = None
    end_date: date | None = None
    slot_times: list[str] = Field(default_factory=list)
    reason: str = Field(default="Clinic unavailable", min_length=2, max_length=100)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        cleaned = " ".join((v or "").strip().split())
        if len(cleaned) < 2:
            raise ValueError("Please enter a short reason.")
        return cleaned

    @model_validator(mode="after")
    def _validate_mode_fields(self) -> "AvailabilityBlockRequest":
        if self.mode in {"full_day", "morning", "evening"}:
            if not self.block_date:
                raise ValueError("Please pick a date.")
        elif self.mode == "slots":
            if not self.block_date:
                raise ValueError("Please pick a date.")
            if not self.slot_times:
                raise ValueError("Please select at least one time slot to block.")
            for st in self.slot_times:
                if not TIME_RE.match(st):
                    raise ValueError(f"Invalid slot time: {st}")
            self.slot_times = sorted(set(self.slot_times))
        elif self.mode == "multi_day":
            if not self.start_date or not self.end_date:
                raise ValueError("Please pick both start and end dates.")
            if self.end_date < self.start_date:
                raise ValueError("End date must be on or after start date.")
            if (self.end_date - self.start_date).days > 30:
                raise ValueError("Multi-day leave cannot exceed 31 days at once.")
        return self
