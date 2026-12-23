# Manav Rachna University (MRU) — Standalone Python Portal

A complete, pure-Python (**Flask + Jinja2**) version of the **Manav Rachna University AI Helpdesk, Campus Events & Student Life Portal** with all 19 campus blocks (Block A through Block S), the 4-Clan Championship ecosystem, the 75% Attendance Rule Planner, CGPA Forecaster, Grievance Ticket Desk, Knowledge Base & Forms, Campus Visual Archive (all 9 authentic campus photos), and optional Gemini AI Assistant powered by the `google-genai` Python SDK.

---

## Features Included

1. **Home & Campus Visual Archive (`/`)**
   - Editorial overview of Manav Rachna University (Sector 43, Aravalli Hills, Faridabad).
   - 4 Student Welfare pillars.
   - **Interactive Attendance 75% Rule Planner** (calculated server-side in Python — shows exact lectures needed to reach 75% or safe lectures you can miss).
   - Daily Campus Pulse (Badkhal Mor Metro feeder shuttles, Block H Central Library timings, Food & Courtyard outlets).
   - **9 Authentic Campus Photographs** with category filters and full-screen detail view.
   - **4-Clan Championship Leaderboard** (*Air Falcons*, *Wild Cats*, *Forest Rhinos*, *Water Sharks*).

2. **Campus Events Directory (`/events`)**
   - Filter by any individual block from **Block A through Block S**, event category, or keyword search.
   - Displays exact Date, Time, Block, Venue, Organizing Body, **Faculty Coordinator**, **Student Coordinator**, Capacity, and Clan Points.
   - **RSVP & Digital E-Pass Generator** (`/pass/<code>`) — persists passes in `data/rsvps.json`.
   - **Propose / Schedule Event Form** — saves new events in `data/events.json` for any block A–S.

3. **Grievances & Tickets (`/tickets`)**
   - File new grievances with optional server-side AI triage.
   - Filter by status or category, view full update threads, post replies, and update status.
   - Persists all tickets in `data/tickets.json`.

4. **24/7 AI Campus Desk (`/ai-desk`)**
   - Powered by the official `google-genai` Python SDK on the server side (`gemini-helium`).
   - Grounded with MRU Blocks A–S, Clans, fests, iCloudEMS, and emergency contacts.
   - Suggested prompt buttons, multi-turn chat history, and one-click "Convert to Ticket".

5. **Interactive Blocks Map (`/map`)**
   - All 19 blocks (**Block A through Block S**) with map pins, verified campus photographs, access hours, and floor-by-floor department directories.

6. **Knowledge Base & Forms (`/kb`)**
   - Searchable and category-filterable university regulations & FAQs.
   - Institutional form templates with printable full-detail views.

7. **CGPA Forecaster (`/gpa`)**
   - Manav Rachna **10.0 CGPA grading scale** (`O`, `A+`, `A`, `B+`, `B`, `C`, `P`, `F`).
   - Add, update, remove, or reset courses, plus target CGPA projection — computed in Python.

8. **Department Directory (`/directory`)**
   - Contact details, room numbers, hours, lead officers, and services for MRU offices.

9. **24/7 Emergency SOS Overlay (`?sos=1` on any page)**
   - Security Control Room `(0129) 4259-111 · Ext. 4111`, DSW Helpline `(0129) 4259-251`, Anti-Ragging Toll-Free `1800-180-5522`, and silent location alert logging.

---

## How to Run Locally

1. Open a terminal inside the `python_app` folder:
   ```bash
   cd python_app
   ```

2. (Recommended) Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate      # On Windows: venv\Scripts\activate
   ```

3. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. (Optional) Configure your Gemini API key for the live AI Assistant:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set `GEMINI_API_KEY` (and a strong `FLASK_SECRET_KEY`).

5. Start the app:
   ```bash
   python app.py
   ```

6. Open your browser at:
   ```
   http://localhost:5000
   ```

---

## Folder Structure

```text
python_app/
├── app.py                 # Main Flask application & routes
├── campus_data.py         # Complete MRU dataset (Blocks A–S, events, clans, FAQs, photos)
├── requirements.txt       # Python packages
├── .env.example           # Environment variable template
├── data/                  # Auto-created JSON files for tickets, events, RSVPs & alerts
├── static/
│   ├── css/style.css      # Editorial theme stylesheet
│   └── images/            # 9 authentic MRU campus photographs
└── templates/             # Jinja2 HTML templates (zero JavaScript required)
```
