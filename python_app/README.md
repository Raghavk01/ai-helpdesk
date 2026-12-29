# Manav Rachna University (MRU) — Pure Python Portal

A standalone, **100% Python (Flask + SQLite + Jinja2, zero JavaScript)** campus helpdesk, events, attendance, and analytics portal built for Manav Rachna University, Faridabad (Blocks A–S).

## Key Features
- **SQLite Relational Database (`database.py`)** — Normalized schema with foreign keys and parameterized SQL queries (`users`, `clans`, `events`, `rsvps`, `tickets`, `ticket_updates`, `sos_alerts`, `clan_point_log`). Auto-created and seeded on first run at `data/mru_portal.db`.
- **Role-Based Auth & First-Run Admin Setup** — Student self-registration (`/register`), sign-in (`/login`), scrypt password hashing, and a one-time `/admin/setup` page that locks itself once the administrator account is created (or set `MRU_ADMIN_PASSWORD` in `.env`).
- **Event E-Passes with QR / Verification Matrix & Live Clan Points** — RSVP to any approved event to receive a printable pass with a scannable SVG QR code (via `qrcode`, with automatic pure-Python matrix fallback). Admin check-in at `/verify/<pass_code>` is **idempotent** (prevents double-counting) and credits the student's Clan (*Air Falcons*, *Wild Cats*, *Forest Rhinos*, *Water Sharks*) live.
- **DSW Admin & Analytics Portal (`/admin`)** — Pure-Python inline SVG bar charts (Clan standings, tickets by status/category, events by block A–S), pending event approval queue, official grievance status desk, SOS alert log, Clan point audit log, and one-click formula-safe CSV exports.
- **REST JSON API (`/api/*`)** — Clean backend endpoints alongside the HTML UI:
  - `GET /api/health`
  - `GET /api/events?block=Block+M`
  - `GET /api/clans`
  - `GET /api/attendance?total=45&attended=33`
  - `POST /api/gpa`
  - `GET /api/tickets` *(Admin session required)*
- **Student Utilities** — 75% Attendance Rule Planner, 10-point MRU CGPA Forecaster, Blocks A–S visual map & directory, Knowledge Base & Forms, authentic 9-photo MRU Gallery, and 24/7 SOS overlay.
- **Gemini AI Desk & Ticket Auto-Triage** — Powered by the official `google-genai` Python SDK (`gemini-helium`).

## Quick Start (Local)
```bash
cd python_app
python3 -m venv .venv
source .venv/bin/activate      # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Add GEMINI_API_KEY (and optional MRU_ADMIN_PASSWORD)
python app.py
```
Open `http://127.0.0.1:5000`.

## Running Automated Tests
```bash
cd python_app
python3 -m unittest discover -s tests -v
```

## Suggested 5-Minute Presentation Demo Flow
1. **Home & Student Utility (`/`)** — Show real MRU photos, the 75% Attendance Planner, and the 4-Clan leaderboard.
2. **Events & E-Pass (`/events`)** — Filter Blocks A–S, RSVP to an event, and open the generated QR E-Pass (`/pass/...`).
3. **First-Run Admin Setup & Live Check-In (`/admin/setup` → `/verify/...`)** — Claim your Admin account, check in the E-Pass, show the duplicate-scan safeguard, and watch the Clan score rise live.
4. **Tickets & AI Assistant (`/tickets`, `/ai-desk`)** — File a grievance ticket (with optional AI auto-triage) and ask the AI Desk an MRU-specific question.
5. **Admin Analytics, CSV Export & Tests (`/admin`)** — Display the pure-Python SVG charts, approve a student-proposed event, export a CSV report, and run `unittest` in the terminal.

## Folder Structure
```text
python_app/
├── app.py                  # Flask routes, auth, CSV exports & REST API
├── database.py             # SQLite schema, hashing & parameterized queries
├── analytics.py            # Pure-Python SVG charts & QR/matrix generator
├── campus_data.py          # Static MRU reference data (Blocks A-S, Clans, Photos)
├── requirements.txt
├── .env.example
├── tests/test_app.py       # unittest suite (DB/logic + Flask HTTP routes)
├── static/
│   ├── css/style.css       # Variation 3 editorial stylesheet
│   └── images/             # 9 authentic MRU campus photographs
└── templates/              # Zero-JS Jinja2 HTML templates
```
