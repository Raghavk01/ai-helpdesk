"""Standalone pure-Python Flask portal for Manav Rachna University (MRU)."""

from __future__ import annotations

import copy
import json
import math
import os
import random
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for

from campus_data import (
    ALL_BLOCKS,
    CAMPUS_BUILDINGS,
    CAMPUS_CLANS,
    CAMPUS_DEPARTMENTS,
    CAMPUS_FORMS,
    CAMPUS_PHOTOS,
    CAMPUS_SYSTEM_INSTRUCTION,
    EMERGENCY_CONTACTS,
    EVENT_CATEGORIES,
    FAQ_DATA,
    GRADE_SCALE,
    INITIAL_COURSES,
    INITIAL_EVENTS,
    INITIAL_TICKETS,
    PHOTO_CATEGORIES,
    SUGGESTED_PROMPTS,
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
    TICKET_STATUSES,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

EVENTS_FILE = DATA_DIR / "events.json"
TICKETS_FILE = DATA_DIR / "tickets.json"
RSVPS_FILE = DATA_DIR / "rsvps.json"
ALERTS_FILE = DATA_DIR / "sos_alerts.json"

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(24)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = "gemini-helium"

ALLOWED_BLOCKS = set(ALL_BLOCKS)
ALLOWED_EVENT_CATS = set(EVENT_CATEGORIES) - {"All"}
ALLOWED_TICKET_CATS = set(TICKET_CATEGORIES)
ALLOWED_PRIORITIES = set(TICKET_PRIORITIES)
ALLOWED_STATUSES = set(TICKET_STATUSES)
ALLOWED_GRADES = set(GRADE_SCALE.keys())
ALLOWED_CLANS = {c["name"] for c in CAMPUS_CLANS}

DEPARTMENT_BY_CATEGORY = {
    "Academic": "Office of Academic Advising & Registrar (Block A)",
    "Finance": "Finance & Accounts Division (Block A, Rm 104)",
    "Housing & Mess": "Estate & Hostel Operations (Block J & Hostels)",
    "IT Services": "Central IT Network Hub (Block H, Lower Level)",
    "Library": "Dr. O.P. Bhalla Central Library (Block H)",
    "Health & Counseling": "Student Wellness & Counseling Centre (Block N)",
}


def load_json(path: Path, default: Any) -> Any:
    """Load JSON data from disk, creating the file with defaults if absent."""
    if not path.exists():
        data = copy.deepcopy(default)
        save_json(path, data)
        return data
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return copy.deepcopy(default)


def save_json(path: Path, data: Any) -> None:
    """Persist JSON data safely to disk."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def safe_redirect_target(target: str | None, fallback: str = "/") -> str:
    """Allow only relative single-slash local redirect targets."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return fallback


def calculate_attendance(total: int, attended: int) -> dict[str, Any]:
    """Calculate attendance percentage and exact MRU 75% rule projections."""
    total = max(1, min(500, total))
    attended = max(0, min(total, attended))
    rate = (attended / total) * 100.0
    needed_for_75 = max(0, math.ceil(3 * total - 4 * attended))
    safe_to_miss = max(0, math.floor((4 * attended - 3 * total) / 3))
    return {
        "total": total,
        "attended": attended,
        "rate": rate,
        "eligible": rate >= 75.0,
        "needed_for_75": needed_for_75,
        "safe_to_miss": safe_to_miss,
    }


def identify_sources(message: str) -> list[str]:
    """Match relevant MRU campus offices based on query keywords."""
    lower = message.lower()
    sources: list[str] = []
    if any(w in lower for w in ("fee", "tuition", "scholarship", "aid", "finance")):
        sources.append("Finance & Accounts Division (Block A)")
    if any(w in lower for w in ("grade", "cgpa", "course", "transcript", "exam", "icloudems")):
        sources.append("Office of the Registrar (Block A)")
    if any(w in lower for w in ("hostel", "dorm", "room", "mess", "housing")):
        sources.append("Estate & Hostel Operations (Block J)")
    if any(w in lower for w in ("book", "library", "journal", "study", "block h")):
        sources.append("Dr. O.P. Bhalla Central Library (Block H)")
    if any(w in lower for w in ("wifi", "eduroam", "email", "login", "password", "it")):
        sources.append("Central IT Network Hub (Block H)")
    if any(w in lower for w in ("clan", "resurrection", "innoskill", "hustle", "event", "dsw")):
        sources.append("Department of Student Welfare (Block J)")
    if any(w in lower for w in ("law", "moot", "block k")):
        sources.append("Faculty of Law & Moot Court (Block K)")
    if any(w in lower for w in ("shooting", "sports", "gym", "block g")):
        sources.append("Sports Academy & Shooting Range (Block G)")
    return sources or ["Manav Rachna University Student Services (Block A & Block J)"]


def ask_gemini(message: str, history: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    """Call Gemini via the official google-genai Python SDK.

    Returns (reply_text, error_message).
    """
    if not GEMINI_API_KEY:
        return (
            None,
            "GEMINI_API_KEY is not configured in .env. Add it to enable live AI replies, "
            "or browse the Knowledge Base and Directory tabs for verified MRU information.",
        )

    try:
        from google import genai
    except ImportError:
        return (
            None,
            "The google-genai package is not installed. Run: pip install -r requirements.txt",
        )

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt_parts: list[str] = []
        for turn in history[-6:]:
            role_label = "Student" if turn.get("role") == "user" else "MRU Assistant"
            text = str(turn.get("text", "")).strip()
            if text:
                prompt_parts.append(f"{role_label}: {text}")
        prompt_parts.append(f"Student: {message}")
        full_prompt = "\n".join(prompt_parts)

        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=full_prompt,
            system_instruction=CAMPUS_SYSTEM_INSTRUCTION,
            store=False,
        )
        reply = getattr(interaction, "output_text", None)
        if reply and reply.strip():
            return reply.strip(), None
        return None, "The AI service returned an empty response. Please try rephrasing your question."
    except Exception as exc:  # pragma: no cover - runtime network/API error
        return None, f"Unable to reach Gemini API: {exc}"


def triage_ticket_with_ai(title: str, description: str) -> dict[str, str]:
    """Suggest ticket category and priority using Gemini when configured."""
    if not GEMINI_API_KEY:
        return {
            "suggestedCategory": "Academic",
            "suggestedPriority": "Medium",
            "summary": title or "Student grievance submission",
        }
    try:
        from google import genai

        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = (
            "Analyze this college student grievance and respond strictly with JSON containing keys "
            '"suggestedCategory" (one of Academic, Finance, Housing & Mess, IT Services, Library, Health & Counseling), '
            '"suggestedPriority" (one of Low, Medium, High, Urgent), and '
            '"summary" (1 concise sentence).\n'
            f"Title: {title}\nDetails: {description}"
        )
        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=prompt,
            response_format={"type": "text", "mime_type": "application/json"},
            store=False,
        )
        raw = (getattr(interaction, "output_text", None) or "").strip()
        parsed = json.loads(raw) if raw else {}
        cat = parsed.get("suggestedCategory", "Academic")
        pri = parsed.get("suggestedPriority", "Medium")
        return {
            "suggestedCategory": cat if cat in ALLOWED_TICKET_CATS else "Academic",
            "suggestedPriority": pri if pri in ALLOWED_PRIORITIES else "Medium",
            "summary": str(parsed.get("summary") or title)[:200],
        }
    except Exception:
        return {
            "suggestedCategory": "Academic",
            "suggestedPriority": "Medium",
            "summary": title or "Student grievance submission",
        }


def get_gpa_state() -> dict[str, Any]:
    """Retrieve and validate the CGPA calculator state stored in session."""
    if "gpa_courses" not in session:
        session["gpa_courses"] = copy.deepcopy(INITIAL_COURSES)
    courses = session.get("gpa_courses", INITIAL_COURSES)
    prior_credits = float(session.get("gpa_prior_credits", 45))
    prior_cgpa = float(session.get("gpa_prior_cgpa", 8.20))
    target_cgpa = float(session.get("gpa_target_cgpa", 8.60))

    term_credits = sum(max(0.0, float(c.get("credits", 0))) for c in courses)
    term_points = sum(
        GRADE_SCALE.get(c.get("grade", "F"), 0.0) * max(0.0, float(c.get("credits", 0)))
        for c in courses
    )
    term_gpa = (term_points / term_credits) if term_credits > 0 else 0.0

    total_credits = prior_credits + term_credits
    total_points = prior_credits * prior_cgpa + term_points
    projected_cgpa = (total_points / total_credits) if total_credits > 0 else 0.0

    next_sem_credits = 15.0
    needed_points = target_cgpa * (total_credits + next_sem_credits) - total_points
    needed_avg = needed_points / next_sem_credits

    if projected_cgpa >= 9.0:
        standing = "First Class with Distinction (Honors)"
    elif projected_cgpa >= 7.5:
        standing = "First Class · Dean's Honor Roll"
    elif projected_cgpa >= 5.0:
        standing = "Good Academic Standing"
    else:
        standing = "Academic Advising Probation"

    return {
        "courses": courses,
        "prior_credits": prior_credits,
        "prior_cgpa": prior_cgpa,
        "target_cgpa": target_cgpa,
        "term_credits": term_credits,
        "term_points": term_points,
        "term_gpa": term_gpa,
        "total_credits": total_credits,
        "projected_cgpa": projected_cgpa,
        "needed_avg": needed_avg,
        "standing": standing,
    }


@app.context_processor
def inject_globals() -> dict[str, Any]:
    """Inject shared emergency overlay state and year into all templates."""
    show_sos = request.args.get("sos") == "1"
    sos_sent = session.pop("sos_sent", False)
    return {
        "current_year": datetime.now().year,
        "emergency_contacts": EMERGENCY_CONTACTS,
        "show_sos": show_sos,
        "sos_sent": sos_sent,
    }


@app.route("/", methods=["GET"])
def home() -> str:
    """Home page: MRU brief, Attendance 75% Planner, Campus Pulse, Gallery & Clans."""
    try:
        total = int(request.args.get("total", 45))
    except ValueError:
        total = 45
    try:
        attended = int(request.args.get("attended", 33))
    except ValueError:
        attended = 33

    attendance = calculate_attendance(total, attended)
    photo_cat = request.args.get("photo_cat", "All")
    if photo_cat not in PHOTO_CATEGORIES:
        photo_cat = "All"

    filtered_photos = [
        p for p in CAMPUS_PHOTOS if photo_cat == "All" or p["category"] == photo_cat
    ]
    selected_photo_id = request.args.get("photo", "")
    selected_photo = next((p for p in CAMPUS_PHOTOS if p["id"] == selected_photo_id), None)

    events = load_json(EVENTS_FILE, INITIAL_EVENTS)

    return render_template(
        "home.html",
        active_tab="home",
        attendance=attendance,
        photo_categories=PHOTO_CATEGORIES,
        active_photo_cat=photo_cat,
        photos=filtered_photos,
        selected_photo=selected_photo,
        clans=CAMPUS_CLANS,
        upcoming_events=events[:3],
        total_events=len(events),
    )


@app.route("/sos/dispatch", methods=["POST"])
def dispatch_sos() -> Any:
    """Log a silent campus emergency alert and return to the calling page."""
    location_note = request.form.get("location", "Campus Area (Unverified)").strip()[:160]
    alerts = load_json(ALERTS_FILE, [])
    alerts.append(
        {
            "id": f"SOS-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "location": location_note or "Campus Area",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    save_json(ALERTS_FILE, alerts)
    session["sos_sent"] = True
    next_url = safe_redirect_target(request.form.get("next"), "/")
    if "sos=1" not in next_url:
        sep = "&" if "?" in next_url else "?"
        next_url = f"{next_url}{sep}sos=1"
    return redirect(next_url)


@app.route("/events", methods=["GET"])
def events_page() -> str:
    """Campus Events directory covering Blocks A through S."""
    events = load_json(EVENTS_FILE, INITIAL_EVENTS)
    selected_block = request.args.get("block", "All")
    selected_cat = request.args.get("category", "All")
    query = request.args.get("q", "").strip()
    q_lower = query.lower()

    if selected_block != "All" and selected_block not in ALLOWED_BLOCKS:
        selected_block = "All"
    if selected_cat != "All" and selected_cat not in ALLOWED_EVENT_CATS:
        selected_cat = "All"

    filtered = []
    for evt in events:
        if selected_block != "All" and evt.get("block") != selected_block:
            continue
        if selected_cat != "All" and evt.get("category") != selected_cat:
            continue
        if q_lower:
            haystack = " ".join(
                [
                    evt.get("title", ""),
                    evt.get("subtitle", ""),
                    evt.get("block", ""),
                    evt.get("venueDetails", ""),
                    evt.get("organizer", ""),
                    evt.get("facultyCoordinator", {}).get("name", ""),
                    evt.get("studentCoordinator", {}).get("name", ""),
                ]
            ).lower()
            if q_lower not in haystack:
                continue
        filtered.append(evt)

    rsvp_event_id = request.args.get("rsvp", "")
    rsvp_event = next((e for e in events if e["id"] == rsvp_event_id), None)
    show_propose = request.args.get("propose") == "1"

    return render_template(
        "events.html",
        active_tab="events",
        all_blocks=ALL_BLOCKS,
        categories=EVENT_CATEGORIES,
        selected_block=selected_block,
        selected_cat=selected_cat,
        search_query=query,
        events=filtered,
        total_events=len(events),
        rsvp_event=rsvp_event,
        show_propose=show_propose,
        clans=CAMPUS_CLANS,
    )


@app.route("/events/propose", methods=["POST"])
def propose_event() -> Any:
    """Save a newly proposed campus event for any block A through S."""
    title = request.form.get("title", "").strip()[:140]
    if not title:
        flash("Event title is required.", "error")
        return redirect(url_for("events_page", propose=1))

    block = request.form.get("block", "Block J")
    if block not in ALLOWED_BLOCKS:
        block = "Block J"
    category = request.form.get("category", "Cultural & Arts")
    if category not in ALLOWED_EVENT_CATS:
        category = "Cultural & Arts"

    events = load_json(EVENTS_FILE, INITIAL_EVENTS)
    new_event = {
        "id": f"EVT-MRU-{datetime.now().strftime('%H%M%S')}",
        "title": title,
        "subtitle": request.form.get("subtitle", "").strip()[:160] or "Campus Student Community Event",
        "category": category,
        "date": request.form.get("date", "2026-11-10").strip()[:20],
        "time": request.form.get("time", "11:00 AM - 04:00 PM").strip()[:60],
        "block": block,
        "venueDetails": request.form.get("venueDetails", "").strip()[:140] or f"{block} · Main Hall",
        "organizer": request.form.get("organizer", "").strip()[:140] or "Department of Student Welfare (DSW)",
        "facultyCoordinator": {
            "name": request.form.get("facultyName", "").strip()[:100] or "Faculty Advisor",
            "designation": request.form.get("facultyDesig", "").strip()[:100] or "Department Coordinator",
            "contact": request.form.get("facultyContact", "").strip()[:100] or "dsw@mru.edu.in",
        },
        "studentCoordinator": {
            "name": request.form.get("studentName", "").strip()[:100] or "Student Lead",
            "clanOrBranch": request.form.get("studentClan", "").strip()[:100] or "Clan Representative",
            "contact": request.form.get("studentContact", "").strip()[:40] or "+91 98101 22340",
        },
        "description": request.form.get("description", "").strip()[:600]
        or "An official event submitted on the Manav Rachna University academic & cultural calendar.",
        "highlights": [
            "Official University Attendance Recorded",
            "Clan Points Credited upon ID Barcode Scan",
        ],
        "registrationStatus": "Open",
        "capacity": 200,
        "registeredCount": 1,
        "clanPointsAwarded": 250,
        "entryFee": "Free (Student ID Required)",
    }
    events.insert(0, new_event)
    save_json(EVENTS_FILE, events)
    flash(f'Event "{title}" scheduled in {block}.', "success")
    return redirect(url_for("events_page", block=block))


@app.route("/events/<event_id>/rsvp", methods=["POST"])
def rsvp_event_submit(event_id: str) -> Any:
    """Create a digital admission E-Pass for an event."""
    events = load_json(EVENTS_FILE, INITIAL_EVENTS)
    event = next((e for e in events if e["id"] == event_id), None)
    if not event:
        flash("Event not found.", "error")
        return redirect(url_for("events_page"))

    student_name = request.form.get("studentName", "").strip()[:100] or "MRU Student"
    student_id = request.form.get("studentId", "").strip()[:40] or "2024MRUCS0881"
    clan = request.form.get("clan", "Wild Cats")
    if clan not in ALLOWED_CLANS:
        clan = "Wild Cats"

    pass_code = f"MRU-PASS-{random.randint(100000, 999999)}"
    rsvps = load_json(RSVPS_FILE, {})
    rsvps[pass_code] = {
        "passCode": pass_code,
        "eventId": event["id"],
        "eventTitle": event["title"],
        "date": event["date"],
        "time": event["time"],
        "block": event["block"],
        "venueDetails": event["venueDetails"],
        "studentName": student_name,
        "studentId": student_id,
        "clan": clan,
        "clanPoints": event.get("clanPointsAwarded", 250),
        "issuedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    save_json(RSVPS_FILE, rsvps)

    event["registeredCount"] = int(event.get("registeredCount", 0)) + 1
    save_json(EVENTS_FILE, events)
    return redirect(url_for("view_pass", pass_code=pass_code))


@app.route("/pass/<pass_code>", methods=["GET"])
def view_pass(pass_code: str) -> Any:
    """Printable digital Event Admission E-Pass."""
    rsvps = load_json(RSVPS_FILE, {})
    ticket_pass = rsvps.get(pass_code)
    if not ticket_pass:
        flash("Event pass not found.", "error")
        return redirect(url_for("events_page"))
    return render_template("pass.html", active_tab="events", ticket_pass=ticket_pass)


@app.route("/tickets", methods=["GET"])
def tickets_page() -> str:
    """Grievances & Tickets tracker."""
    tickets = load_json(TICKETS_FILE, INITIAL_TICKETS)
    status_filter = request.args.get("status", "All")
    cat_filter = request.args.get("category", "All")
    query = request.args.get("q", "").strip()
    q_lower = query.lower()

    if status_filter != "All" and status_filter not in ALLOWED_STATUSES:
        status_filter = "All"
    if cat_filter != "All" and cat_filter not in ALLOWED_TICKET_CATS:
        cat_filter = "All"

    filtered = []
    for t in tickets:
        if status_filter != "All" and t.get("status") != status_filter:
            continue
        if cat_filter != "All" and t.get("category") != cat_filter:
            continue
        if q_lower:
            haystack = f"{t.get('id', '')} {t.get('title', '')} {t.get('description', '')} {t.get('studentName', '')}".lower()
            if q_lower not in haystack:
                continue
        filtered.append(t)

    selected_id = request.args.get("ticket", "")
    selected_ticket = next((t for t in tickets if t["id"] == selected_id), None)
    if not selected_ticket and filtered:
        selected_ticket = filtered[0]

    show_new = request.args.get("new") == "1"
    prefill = request.args.get("prefill", "")[:500]

    counts = {
        "total": len(tickets),
        "open": sum(1 for t in tickets if t.get("status") == "Open"),
        "in_progress": sum(1 for t in tickets if t.get("status") == "In Progress"),
        "resolved": sum(1 for t in tickets if t.get("status") in {"Resolved", "Closed"}),
    }

    return render_template(
        "tickets.html",
        active_tab="tickets",
        tickets=filtered,
        selected_ticket=selected_ticket,
        statuses=["All", *TICKET_STATUSES],
        categories=["All", *TICKET_CATEGORIES],
        priorities=TICKET_PRIORITIES,
        status_filter=status_filter,
        cat_filter=cat_filter,
        search_query=query,
        show_new=show_new,
        prefill=prefill,
        counts=counts,
    )


@app.route("/tickets/create", methods=["POST"])
def create_ticket() -> Any:
    """Create a new campus grievance ticket."""
    title = request.form.get("title", "").strip()[:160]
    description = request.form.get("description", "").strip()[:1500]
    if not title or not description:
        flash("Both a title and description are required to submit a ticket.", "error")
        return redirect(url_for("tickets_page", new=1))

    use_ai = request.form.get("use_ai") == "1"
    category = request.form.get("category", "Academic")
    priority = request.form.get("priority", "Medium")

    if use_ai:
        suggestion = triage_ticket_with_ai(title, description)
        category = suggestion["suggestedCategory"]
        priority = suggestion["suggestedPriority"]

    if category not in ALLOWED_TICKET_CATS:
        category = "Academic"
    if priority not in ALLOWED_PRIORITIES:
        priority = "Medium"

    student_name = request.form.get("studentName", "").strip()[:100] or "Alex Rivera"
    student_id = request.form.get("studentId", "").strip()[:40] or "2024MRUCS0881"
    student_email = request.form.get("studentEmail", "").strip()[:120] or "student@mru.edu.in"

    tickets = load_json(TICKETS_FILE, INITIAL_TICKETS)
    next_num = 1043 + len(tickets)
    ticket_id = f"TKT-{next_num}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    new_ticket = {
        "id": ticket_id,
        "title": title,
        "description": description,
        "category": category,
        "priority": priority,
        "status": "Open",
        "studentName": student_name,
        "studentId": student_id,
        "studentEmail": student_email,
        "departmentAssigned": DEPARTMENT_BY_CATEGORY.get(category, "Department of Student Welfare (Block J)"),
        "createdAt": now,
        "updatedAt": now,
        "updates": [
            {
                "id": f"u-{datetime.now().strftime('%H%M%S')}",
                "author": student_name,
                "text": "Ticket submitted via the Manav Rachna University Helpdesk Portal.",
                "timestamp": now,
                "isOfficial": False,
            }
        ],
    }
    tickets.insert(0, new_ticket)
    save_json(TICKETS_FILE, tickets)
    flash(f"Ticket {ticket_id} logged and assigned to {new_ticket['departmentAssigned']}.", "success")
    return redirect(url_for("tickets_page", ticket=ticket_id))


@app.route("/tickets/<ticket_id>/reply", methods=["POST"])
def reply_ticket(ticket_id: str) -> Any:
    """Append a reply or official status update to an existing ticket."""
    tickets = load_json(TICKETS_FILE, INITIAL_TICKETS)
    ticket = next((t for t in tickets if t["id"] == ticket_id), None)
    if not ticket:
        flash("Ticket not found.", "error")
        return redirect(url_for("tickets_page"))

    text = request.form.get("text", "").strip()[:1000]
    author = request.form.get("author", "").strip()[:100] or "Student"
    new_status = request.form.get("status", ticket["status"])
    is_official = request.form.get("isOfficial") == "1"

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if new_status in ALLOWED_STATUSES and new_status != ticket["status"]:
        ticket["status"] = new_status
        ticket["updatedAt"] = now

    if text:
        ticket.setdefault("updates", []).append(
            {
                "id": f"u-{datetime.now().strftime('%H%M%S%f')}",
                "author": author,
                "text": text,
                "timestamp": now,
                "isOfficial": is_official,
            }
        )
        ticket["updatedAt"] = now

    save_json(TICKETS_FILE, tickets)
    flash(f"Ticket {ticket_id} updated.", "success")
    return redirect(url_for("tickets_page", ticket=ticket_id))


@app.route("/ai-desk", methods=["GET"])
def ai_desk() -> str:
    """24/7 AI Campus Desk chat interface."""
    if "chat_history" not in session:
        session["chat_history"] = [
            {
                "role": "model",
                "text": (
                    "Namaste! I am Manav Rachna University's 24/7 AI Desk Assistant. "
                    "I can assist you with campus events, navigating Blocks A through S, the Clan system "
                    "(Wild Cats, Forest Rhinos, Air Falcons, Water Sharks), course registrations on iCloudEMS, "
                    "library hours in Block H, or DSW initiatives. How can I assist you today?"
                ),
                "timestamp": "Just now",
                "sources": ["Manav Rachna University Catalog", "Department of Student Welfare (Block J)"],
            }
        ]
    return render_template(
        "ai_desk.html",
        active_tab="ai-desk",
        messages=session["chat_history"],
        suggested_prompts=SUGGESTED_PROMPTS,
        api_configured=bool(GEMINI_API_KEY),
    )


@app.route("/ai-desk/send", methods=["POST"])
def ai_desk_send() -> Any:
    """Handle a chat message submitted to the Python AI Campus Desk."""
    message = request.form.get("message", "").strip()[:1200]
    if not message:
        return redirect(url_for("ai_desk"))

    history = list(session.get("chat_history", []))
    now_label = datetime.now().strftime("%I:%M %p")
    history.append({"role": "user", "text": message, "timestamp": now_label})

    reply, error = ask_gemini(message, history[:-1])
    if reply:
        history.append(
            {
                "role": "model",
                "text": reply,
                "timestamp": datetime.now().strftime("%I:%M %p"),
                "sources": identify_sources(message),
            }
        )
    else:
        history.append(
            {
                "role": "model",
                "text": error or "Unable to complete request.",
                "timestamp": datetime.now().strftime("%I:%M %p"),
                "sources": ["System Notice"],
                "is_error": True,
            }
        )

    session["chat_history"] = history[-16:]
    session.modified = True
    return redirect(url_for("ai_desk"))


@app.route("/ai-desk/reset", methods=["POST"])
def ai_desk_reset() -> Any:
    """Reset the chat conversation stored in session."""
    session.pop("chat_history", None)
    return redirect(url_for("ai_desk"))


@app.route("/map", methods=["GET"])
def campus_map() -> str:
    """Interactive Blocks A–S directory and visual campus map."""
    selected_block = request.args.get("block", "Block A")
    filter_block = request.args.get("filter", "all")

    if filter_block != "all" and filter_block not in ALLOWED_BLOCKS:
        filter_block = "all"
    if filter_block != "all":
        selected_block = filter_block

    selected_building = next(
        (b for b in CAMPUS_BUILDINGS if b["blockLetter"] == selected_block),
        CAMPUS_BUILDINGS[0],
    )
    visible_buildings = [
        b for b in CAMPUS_BUILDINGS if filter_block == "all" or b["blockLetter"] == filter_block
    ]

    return render_template(
        "map.html",
        active_tab="map",
        all_blocks=ALL_BLOCKS,
        all_buildings=CAMPUS_BUILDINGS,
        visible_buildings=visible_buildings,
        selected_building=selected_building,
        filter_block=filter_block,
    )


@app.route("/kb", methods=["GET"])
def knowledge_base() -> str:
    """Knowledge Base & Institutional Forms."""
    cat = request.args.get("category", "All")
    query = request.args.get("q", "").strip()
    q_lower = query.lower()

    if cat != "All" and cat not in ALLOWED_TICKET_CATS:
        cat = "All"

    faqs = []
    for faq in FAQ_DATA:
        if cat != "All" and faq["category"] != cat:
            continue
        if q_lower:
            haystack = f"{faq['question']} {faq['answer']} {faq['department']} {faq['category']}".lower()
            if q_lower not in haystack:
                continue
        faqs.append(faq)

    form_id = request.args.get("form", "")
    selected_form = next((f for f in CAMPUS_FORMS if f["id"] == form_id), None)

    return render_template(
        "kb.html",
        active_tab="kb",
        categories=["All", *TICKET_CATEGORIES],
        active_category=cat,
        search_query=query,
        faqs=faqs,
        forms=CAMPUS_FORMS,
        selected_form=selected_form,
    )


@app.route("/gpa", methods=["GET"])
def gpa_page() -> str:
    """Manav Rachna 10.0 CGPA Forecaster."""
    state = get_gpa_state()
    return render_template(
        "gpa.html",
        active_tab="gpa",
        grade_scale=GRADE_SCALE,
        **state,
    )


@app.route("/gpa/update", methods=["POST"])
def gpa_update() -> Any:
    """Update courses and prior CGPA parameters purely in Python."""
    action = request.form.get("action", "calculate")

    if action == "reset":
        session["gpa_courses"] = copy.deepcopy(INITIAL_COURSES)
        session["gpa_prior_credits"] = 45.0
        session["gpa_prior_cgpa"] = 8.20
        session["gpa_target_cgpa"] = 8.60
        session.modified = True
        return redirect(url_for("gpa_page"))

    # Parse prior values safely
    try:
        prior_credits = max(0.0, min(300.0, float(request.form.get("prior_credits", 45))))
    except ValueError:
        prior_credits = 45.0
    try:
        prior_cgpa = max(0.0, min(10.0, float(request.form.get("prior_cgpa", 8.20))))
    except ValueError:
        prior_cgpa = 8.20
    try:
        target_cgpa = max(0.0, min(10.0, float(request.form.get("target_cgpa", 8.60))))
    except ValueError:
        target_cgpa = 8.60

    codes = request.form.getlist("code")
    titles = request.form.getlist("title")
    credits_list = request.form.getlist("credits")
    grades = request.form.getlist("grade")

    courses = []
    for idx, code in enumerate(codes):
        grade = grades[idx] if idx < len(grades) and grades[idx] in ALLOWED_GRADES else "A"
        try:
            cred = max(0.5, min(10.0, float(credits_list[idx]))) if idx < len(credits_list) else 3.0
        except ValueError:
            cred = 3.0
        title = titles[idx].strip()[:80] if idx < len(titles) else "Course"
        courses.append(
            {
                "id": f"c-{idx + 1}",
                "code": code.strip()[:20] or f"CRS-{idx + 101}",
                "title": title or "Course",
                "credits": cred,
                "grade": grade,
            }
        )

    if action == "add":
        courses.append(
            {
                "id": f"c-{len(courses) + 1}",
                "code": f"CRS-{100 + len(courses) + 1}",
                "title": "Elective Course",
                "credits": 3.0,
                "grade": "A",
            }
        )
    elif action.startswith("remove:"):
        try:
            rm_idx = int(action.split(":", 1)[1])
            if len(courses) > 1 and 0 <= rm_idx < len(courses):
                courses.pop(rm_idx)
        except ValueError:
            pass

    if not courses:
        courses = copy.deepcopy(INITIAL_COURSES)

    session["gpa_courses"] = courses
    session["gpa_prior_credits"] = prior_credits
    session["gpa_prior_cgpa"] = prior_cgpa
    session["gpa_target_cgpa"] = target_cgpa
    session.modified = True
    return redirect(url_for("gpa_page"))


@app.route("/directory", methods=["GET"])
def directory() -> str:
    """Manav Rachna University department offices & contacts."""
    query = request.args.get("q", "").strip()
    q_lower = query.lower()
    departments = [
        d
        for d in CAMPUS_DEPARTMENTS
        if not q_lower
        or q_lower in f"{d['name']} {d['building']} {d['leadOfficer']} {' '.join(d['services'])}".lower()
    ]
    return render_template(
        "directory.html",
        active_tab="directory",
        departments=departments,
        search_query=query,
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)
