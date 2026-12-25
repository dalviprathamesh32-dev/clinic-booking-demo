"""Single source of truth for clinic branding, doctor profile, treatments, timings, and sample content.

Edit ONLY this file to adapt the demo for any new dental clinic client.
"""

from __future__ import annotations

from typing import Any

CLINIC_CONFIG: dict[str, Any] = {
    "clinic": {
        "name": "Priya Dental Studio",
        "short_name": "Priya Dental",
        "label": "Demo Clinic",
        "tagline": "Gentle, unhurried dental care — one chair, focused attention.",
        "hero_title": "Calm, modern care for your smile.",
        "hero_subtitle": (
            "Preventive check-ups, gentle cleanings, and tooth-coloured restorations "
            "by Dr. Priya (BDS) in a quiet, single-chair dental studio."
        ),
        "address": "Demo Address, 2nd Floor, Linking Road, Bandra West, Mumbai 400050",
        "address_note": "Fictional demo location — not a real clinic.",
        "maps_url": "https://maps.google.com/?q=Bandra+West+Mumbai",
        "phone_display": "+91 00000 00000 (Demo)",
        "phone_tel": "+910000000000",
        "whatsapp_number": "910000000000",  # Safe demo placeholder only
        "whatsapp_enquiry_text": (
            "Hello Dr. Priya's Clinic (Demo), I would like to enquire about a dental appointment."
        ),
        "timezone": "Asia/Kolkata",
        "currency_symbol": "₹",
        "reference_prefix": "PDS",
        "footer_credit_label": "Built by Paddy",
        "footer_credit_url": "https://buildwithpaddy.dev/services.html",
    },
    "doctor": {
        "name": "Dr. Priya",
        "credential": "BDS",
        "title": "Dental Surgeon & Studio Founder",
        "avatar_initials": "DP",
        "intro_short": (
            "Dr. Priya (BDS) runs a calm, single-chair practice focused on clear explanations, "
            "gentle preventive care, and comfortable visits without rushed waiting rooms."
        ),
        "about_paragraphs": [
            (
                "Priya Dental Studio is built around a simple promise: every appointment gets "
                "one dedicated dental chair, unhurried time, and honest guidance before any "
                "procedure begins."
            ),
            (
                "Whether you are visiting for a routine check-up, a gentle cleaning, or relief "
                "from tooth discomfort, each step is explained clearly in plain language so you "
                "always feel informed and at ease."
            ),
        ],
        "care_principles": [
            {
                "title": "Explain Before Treating",
                "description": "Clear treatment options, expected duration, and transparent fees upfront.",
            },
            {
                "title": "One Chair at a Time",
                "description": "Focused, scheduled slots designed to keep the studio calm and uncrowded.",
            },
            {
                "title": "Comfort-First Hygiene",
                "description": "Sanitization buffer built after every visit for a clean, relaxed space.",
            },
        ],
        "qualifications": [
            {
                "degree": "BDS",
                "title": "Bachelor of Dental Surgery",
                "note": "Fictional demo profile credential for preview purposes.",
            },
            {
                "degree": "Focus",
                "title": "Preventive & Restorative Care",
                "note": "Routine exams, gentle scaling, composite fillings, and patient education.",
            },
            {
                "degree": "Focus",
                "title": "Calm Aesthetic Dentistry",
                "note": "Natural-shade tooth repairs and controlled in-clinic smile brightening.",
            },
        ],
        "languages": ["English", "Hindi", "Marathi"],
        "focus_areas": [
            "Preventive Check-ups",
            "Scaling & Polishing",
            "Tooth-Coloured Fillings",
            "Pain-Relief Consultations",
            "Smile Brightening",
            "Gentle Extractions",
        ],
    },
    # Split Morning & Evening OPD windows in 24-hour HH:MM (Asia/Kolkata)
    # Closed days: weekday numbers (0=Mon ... 6=Sun)
    "timings": {
        "days_label": "Monday – Saturday",
        "closed_day_label": "Sunday: Closed",
        "closed_weekdays": [6],  # Sunday
        "sessions": [
            {
                "id": "morning",
                "label": "Morning Session",
                "short_label": "Morning",
                "start": "09:30",
                "end": "13:30",
                "display": "9:30 AM – 1:30 PM",
            },
            {
                "id": "evening",
                "label": "Evening Session",
                "short_label": "Evening",
                "start": "17:00",
                "end": "20:30",
                "display": "5:00 PM – 8:30 PM",
            },
        ],
    },
    "rules": {
        "slot_step_min": 15,
        "default_buffer_min": 5,
        "max_active_per_phone": 2,
        "booking_window_days": 30,
        "min_lead_minutes": 15,
    },
    "treatments": [
        {
            "id": "dental-checkup",
            "name": "Dental Check-up & Consultation",
            "category": "Preventive",
            "short_description": "Full oral exam, gum check, and clear treatment plan tailored to you.",
            "duration_min": 20,
            "buffer_min": 5,
            "fee_inr": 400,
        },
        {
            "id": "scaling-polishing",
            "name": "Scaling & Polishing",
            "category": "Preventive",
            "short_description": "Gentle ultrasonic cleaning to lift plaque, tartar, and everyday stains.",
            "duration_min": 30,
            "buffer_min": 5,
            "fee_inr": 1200,
        },
        {
            "id": "tooth-filling",
            "name": "Tooth-Coloured Filling",
            "category": "Restorative",
            "short_description": "Natural-shade composite restoration designed to blend seamlessly.",
            "duration_min": 45,
            "buffer_min": 10,
            "fee_inr": 1500,
        },
        {
            "id": "root-canal",
            "name": "Root Canal Consultation & Care",
            "category": "Restorative",
            "short_description": "Dedicated single-chair evaluation and gentle pain-relief session.",
            "duration_min": 60,
            "buffer_min": 10,
            "fee_inr": 3500,
        },
        {
            "id": "smile-whitening",
            "name": "Smile Whitening Session",
            "category": "Aesthetic",
            "short_description": "Controlled in-clinic brightening designed for a natural refreshed tone.",
            "duration_min": 45,
            "buffer_min": 10,
            "fee_inr": 4500,
        },
        {
            "id": "simple-extraction",
            "name": "Simple Tooth Extraction",
            "category": "Care",
            "short_description": "Careful removal under local numbing with simple recovery instructions.",
            "duration_min": 30,
            "buffer_min": 10,
            "fee_inr": 1000,
        },
    ],
    "sample_rating": {
        "score": "4.9",
        "label": "Sample Rating",
        "note": "Illustrative sample rating shown for demo preview only.",
    },
    "sample_reviews": [
        {
            "id": "rev-1",
            "author": "Rohan M.",
            "label": "Sample Review",
            "rating": 5,
            "treatment": "Scaling & Polishing",
            "quote": (
                "The clinic felt genuinely calm and clean. Everything was explained calmly "
                "before the cleaning started, and my slot began right on time."
            ),
        },
        {
            "id": "rev-2",
            "author": "Sneha K.",
            "label": "Sample Review",
            "rating": 5,
            "treatment": "Tooth-Coloured Filling",
            "quote": (
                "I was nervous about getting a filling, but the appointment felt unhurried "
                "and very comfortable. The finished tooth looks completely natural."
            ),
        },
        {
            "id": "rev-3",
            "author": "Amit P.",
            "label": "Sample Review",
            "rating": 5,
            "treatment": "Dental Check-up & Consultation",
            "quote": (
                "Booked the evening slot in under a minute and got a clear summary. "
                "No crowded waiting area and very transparent about fees."
            ),
        },
    ],
}


def get_treatment_by_id(treatment_id: str) -> dict[str, Any] | None:
    """Return a treatment dict matching treatment_id, or None."""
    for treatment in CLINIC_CONFIG["treatments"]:
        if treatment["id"] == treatment_id:
            return treatment
    return None


def get_treatment_categories() -> list[str]:
    """Return unique treatment categories preserving config order."""
    seen: list[str] = []
    for treatment in CLINIC_CONFIG["treatments"]:
        cat = treatment["category"]
        if cat not in seen:
            seen.append(cat)
    return seen
