# Priya Dental Studio — Demo Clinic v1

Mobile-first **single-chair dental clinic appointment demo** built with **FastAPI + Jinja2 + SQLite (WAL) + Vanilla HTML/CSS/JS**. Styled in a calm **Warm Porcelain & Deep Sapphire Navy** boutique dental palette.

> **Demo only:** Fictional clinic (`Dr. Priya, BDS`). All reviews, star ratings, timings, addresses, and phone numbers are placeholders. Sample data resets automatically every 180 minutes.

## Routes

| Route | Description |
| :--- | :--- |
| `/doctor` | Standalone dentist portfolio (about, qualifications, services, timings, location, sample reviews, WhatsApp enquiry). No booking or admin links. |
| `/` | Clinic homepage with hero (`Book Appointment` + `WhatsApp Enquiry`), Dr. Priya intro + link to `/doctor`, treatments (duration + fee), inline 3-step booking (name & phone only), timings, and sample reviews. |
| `/track` | Patient tracking via magic link (`?token=...`) OR reference code + phone lookup with status progress and self-cancel. |
| `/admin` | Single-login dashboard: Confirm, Complete, Cancel, Walk-in, Block Slot, Call / WhatsApp buttons, pre-filled cancel message, and Demo Reset. |
| `/health` | Health check endpoint for Render. |

## Single Config File

Edit **`app/clinic_config.py`** to customize clinic name, doctor profile, qualifications, treatments, durations, fees, split morning/evening timings, location, demo WhatsApp placeholder, and sample reviews.

## Local Setup & Testing (Isolated `.venv`)

```powershell
# 1. Create & activate local virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run automated tests
pytest -v

# 4. Run local dev server
uvicorn app.main:app --reload --port 8000
```

Open in your browser:
- `http://127.0.0.1:8000/doctor`
- `http://127.0.0.1:8000/`
- `http://127.0.0.1:8000/track` (sample lookup: `PDS-DEMO01` / `9000000001`)
- `http://127.0.0.1:8000/admin` (demo login: `admin` / `ClinicDemo@123`)

## Deploy to Render (Free Tier)

1. Push this repo to GitHub.
2. In Render Dashboard, choose **New → Blueprint** and select the repo (uses `render.yaml` automatically).
   - Or create a **Web Service** manually:
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
     - Health Check Path: `/health`
3. Environment variables are pre-defined in `render.yaml` (using `DB_PATH=/tmp/clinic_demo.db` for Render's ephemeral free tier with automatic startup seeding and reset).
4. Set `COOKIE_SECURE=true` in production HTTPS (already set in `render.yaml`).

---

Built by Paddy — [buildwithpaddy.dev/services.html](https://buildwithpaddy.dev/services.html)
