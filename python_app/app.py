"""Standalone pure-Python Flask portal for Manav Rachna University (MRU).

Features:
- SQLite relational database with foreign keys and parameterized SQL queries
- Student & DSW Admin authentication with scrypt password hashing
- First-run Admin setup flow when MRU_ADMIN_PASSWORD is not set in .env
- Event E-Passes with QR/Verification Matrix SVG & idempotent check-in
- Live 4-Clan Championship leaderboard updated automatically on check-in
- Pure-Python SVG analytics dashboard & formula-safe CSV exports
- REST JSON API endpoints (/api/*) alongside zero-JS Jinja2 HTML pages
- Gemini AI Campus Desk & ticket auto-triage via official google-genai SDK
"""

from __future__ import annotations

import copy
import csv
import io
import json
import logging
import math
import os
import re
import secrets
import threading
import time
from datetime import datetime
from functools import wraps
from typing import Any, Callable
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import database as db
import event_sync
from analytics import compute_admin_analytics, generate_pass_qr_svg
from campus_data import (
    ALL_BLOCKS,
    CAMPUS_BUILDINGS,
    CAMPUS_DEPARTMENTS,
    CAMPUS_FORMS,
    CAMPUS_PHOTOS,
    CAMPUS_SYSTEM_INSTRUCTION,
    EMERGENCY_CONTACTS,
    EVENT_CATEGORIES,
    FAQ_DATA,
    GRADE_SCALE,
    INITIAL_COURSES,
    PHOTO_CATEGORIES,
    SUGGESTED_PROMPTS,
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
    TICKET_STATUSES,
)

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = "gemini-helium"

ALLOWED_BLOCKS = set(ALL_BLOCKS)
ALLOWED_EVENT_CATS = set(EVENT_CATEGORIES) - {"All"}
ALLOWED_TICKET_CATS = set(TICKET_CATEGORIES)
ALLOWED_PRIORITIES = set(TICKET_PRIORITIES)
ALLOWED_STATUSES = set(TICKET_STATUSES)
ALLOWED_GRADES = set(GRADE_SCALE.keys())
MAX_GPA_COURSES = 20
logger = logging.getLogger(__name__)

DEPARTMENT_BY_CATEGORY = {
    "Academic": "Office of Academic Advising & Registrar (Block A)",
    "Finance": "Finance & Accounts Division (Block A, Rm 104)",
    "Housing & Mess": "Estate & Hostel Operations (Block J & Hostels)",
    "IT Services": "Central IT Network Hub (Block H, Lower Level)",
    "Library": "Dr. O.P. Bhalla Central Library (Block H)",
    "Health & Counseling": "Student Wellness & Counseling Centre (Block N)",
}

# Ensure SQLite schema and reference records exist before serving requests.
db.init_db()


# ---------- Security & Helper Functions ----------

def get_current_user() -> dict[str, Any] | None:
    """Return active signed-in user dict stored in Flask session, if any."""
    user = session.get("user")
    return user if isinstance(user, dict) and user.get("role") in {"student", "admin"} else None


def is_admin() -> bool:
    user = get_current_user()
    return bool(user and user.get("role") == "admin")


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Restrict access to any authenticated Student or Admin session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not get_current_user():
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            flash("Please sign in to access your tickets.", "error")
            return redirect(url_for("login_page", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Restrict access to authenticated DSW Admin sessions."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not is_admin():
            if request.path.startswith("/api/"):
                return jsonify({"error": "Administrator authentication required."}), 401
            flash("Please sign in with an administrator account to access that page.", "error")
            return redirect(url_for("admin_login_page", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@app.before_request
def check_same_origin_for_mutations() -> Any:
    """Verify Origin matches Host/X-Forwarded-Host on cookie-authenticated mutations."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("Origin")
        if origin:
            origin_host = urlparse(origin).netloc.lower()
            expected_host = (
                request.headers.get("X-Forwarded-Host") or request.host or ""
            ).split(",")[0].strip().lower()
            if origin_host and expected_host and origin_host != expected_host:
                abort(403, description="Cross-origin state-changing request rejected.")


def safe_redirect_target(target: str | None, fallback: str = "/") -> str:
    """Allow only relative single-slash local redirect targets."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return fallback


def csv_safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula prefixes in exported CSV fields."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def make_csv_response(filename: str, headers: list[str], rows: list[list[Any]]) -> Response:
    """Build a downloadable UTF-8 CSV HTTP response."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([csv_safe_cell(v) for v in row])
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def get_allowed_clans() -> set[str]:
    return {c["name"] for c in db.list_clans()}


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


def compute_gpa_summary(
    courses: list[dict[str, Any]],
    prior_credits: float,
    prior_cgpa: float,
    target_cgpa: float,
) -> dict[str, Any]:
    """Compute MRU 10.0 scale SGPA, projected CGPA, and target advice."""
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


def get_gpa_state() -> dict[str, Any]:
    """Retrieve and validate CGPA calculator state stored in session."""
    if "gpa_courses" not in session:
        session["gpa_courses"] = copy.deepcopy(INITIAL_COURSES)
    return compute_gpa_summary(
        courses=session.get("gpa_courses", INITIAL_COURSES),
        prior_credits=float(session.get("gpa_prior_credits", 45)),
        prior_cgpa=float(session.get("gpa_prior_cgpa", 8.20)),
        target_cgpa=float(session.get("gpa_target_cgpa", 8.60)),
    )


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
    """Call Gemini via the official google-genai Python SDK."""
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
    except Exception:  # pragma: no cover - runtime network/API error
        logger.exception("Gemini chat request failed")
        return None, "Unable to reach the AI assistant right now. Please try again later or browse the Knowledge Base."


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


@app.context_processor
def inject_globals() -> dict[str, Any]:
    """Inject shared emergency overlay state, user session, and year into all templates."""
    show_sos = request.args.get("sos") == "1"
    sos_sent = session.pop("sos_sent", False)
    sos_failed = session.pop("sos_failed", False)
    return {
        "current_year": datetime.now().year,
        "emergency_contacts": EMERGENCY_CONTACTS,
        "show_sos": show_sos,
        "sos_sent": sos_sent,
        "sos_failed": sos_failed,
        "current_user": get_current_user(),
        "is_admin": is_admin(),
    }


# ---------- Public Campus Pages ----------

@app.route("/", methods=["GET"])
def home() -> str:
    """Home page: MRU brief, Attendance 75% Planner, Campus Pulse, Gallery & live Clans."""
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

    events = db.list_events(include_unapproved=False)
    clans = db.list_clans()

    return render_template(
        "home.html",
        active_tab="home",
        attendance=attendance,
        photo_categories=PHOTO_CATEGORIES,
        active_photo_cat=photo_cat,
        photos=filtered_photos,
        selected_photo=selected_photo,
        clans=clans,
        upcoming_events=events[:3],
        total_events=len(events),
    )


@app.route("/sos/dispatch", methods=["POST"])
def dispatch_sos() -> Any:
    """Log an emergency note in SQLite and prompt the caller to dial MRU directly."""
    location_note = request.form.get("location", "Campus Area (Unverified)").strip()[:160]
    user = get_current_user()
    reporter = user["full_name"] if user else "Anonymous"
    try:
        db.create_sos_alert(location_note or "Campus Area", reported_by=reporter)
        session["sos_sent"] = True
    except Exception:
        logger.exception("Failed to write SOS alert to SQLite")
        session["sos_failed"] = True
    next_url = safe_redirect_target(request.form.get("next"), "/")
    if "sos=1" not in next_url:
        sep = "&" if "?" in next_url else "?"
        next_url = f"{next_url}{sep}sos=1"
    return redirect(next_url)


@app.route("/events", methods=["GET"])
def events_page() -> str:
    """Approved Campus Events directory covering Blocks A through S."""
    events = db.list_events(include_unapproved=False)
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
        clans=db.list_clans(),
        last_sync=db.get_last_sync_log(),
    )


@app.route("/events/propose", methods=["POST"])
def propose_event() -> Any:
    """Save a proposed campus event. Admins publish immediately; others enter review queue."""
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

    approval_status = "approved" if is_admin() else "pending"
    new_event = {
        "id": f"EVT-MRU-{datetime.now().strftime('%H%M%S')}-{secrets.randbelow(900) + 100}",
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
            "Clan Points Credited upon E-Pass Check-In",
        ],
        "registrationStatus": "Open",
        "approvalStatus": approval_status,
        "capacity": 200,
        "registeredCount": 0,
        "clanPointsAwarded": 250,
        "entryFee": "Free (Student ID Required)",
    }
    db.create_event(new_event)
    if approval_status == "approved":
        flash(f'Event "{title}" published live in {block}.', "success")
        return redirect(url_for("events_page", block=block))
    flash(
        f'Event "{title}" submitted for DSW review. Sign in to the Admin Portal to approve and publish it.',
        "success",
    )
    return redirect(url_for("events_page"))


@app.route("/events/<event_id>/rsvp", methods=["POST"])
def rsvp_event_submit(event_id: str) -> Any:
    """Create a digital admission E-Pass in SQLite for an approved event."""
    user = get_current_user()
    student_name = (
        request.form.get("studentName", "").strip()[:100]
        or (user["full_name"] if user else "MRU Student")
    )
    student_id = (
        request.form.get("studentId", "").strip()[:40]
        or (user["student_id"] if user and user.get("student_id") else "2024MRUCS0881")
    )
    clan = request.form.get("clan", user["clan"] if user else "Wild Cats")
    if clan not in get_allowed_clans():
        clan = "Wild Cats"

    rsvp, err = db.create_rsvp(
        event_id=event_id,
        student_name=student_name,
        student_id=student_id,
        clan=clan,
        user_id=user["id"] if user else None,
    )
    if err == "duplicate":
        flash("You have already RSVPed for this event with that Student ID or account.", "error")
        return redirect(url_for("events_page"))
    if err == "full":
        flash("This event has reached full capacity and is no longer accepting RSVPs.", "error")
        return redirect(url_for("events_page"))
    if not rsvp:
        flash("Event not found or not yet approved.", "error")
        return redirect(url_for("events_page"))

    return redirect(url_for("view_pass", pass_code=rsvp["passCode"]))


@app.route("/pass/<pass_code>", methods=["GET"])
def view_pass(pass_code: str) -> Any:
    """Printable digital Event Admission E-Pass with QR/verification SVG."""
    ticket_pass = db.get_rsvp(pass_code)
    if not ticket_pass:
        flash("Event pass not found.", "error")
        return redirect(url_for("events_page"))
    verify_url = url_for("verify_pass", pass_code=pass_code, _external=True)
    qr_svg, is_real_qr = generate_pass_qr_svg(verify_url)
    return render_template(
        "pass.html",
        active_tab="events",
        ticket_pass=ticket_pass,
        qr_svg=qr_svg,
        is_real_qr=is_real_qr,
        verify_url=verify_url,
    )


@app.route("/verify/<pass_code>", methods=["GET"])
def verify_pass(pass_code: str) -> Any:
    """Pass Verification Desk displaying attendance status and Admin check-in button."""
    ticket_pass = db.get_rsvp(pass_code)
    if not ticket_pass:
        flash("Invalid or unknown pass code.", "error")
        return redirect(url_for("events_page"))
    return render_template("verify.html", active_tab="events", ticket_pass=ticket_pass)


@app.route("/verify/<pass_code>/checkin", methods=["POST"])
@admin_required
def checkin_pass(pass_code: str) -> Any:
    """Idempotent Admin check-in that awards Clan points exactly once."""
    admin_user = get_current_user()
    checked_by = admin_user["full_name"] if admin_user else "DSW Admin"
    outcome, rsvp = db.check_in_rsvp(pass_code, checked_by=checked_by)
    if outcome == "not_found" or not rsvp:
        flash("Pass code not found.", "error")
        return redirect(url_for("admin_portal"))
    if outcome == "already_checked_in":
        flash(
            f"Pass {pass_code} was already checked in at {rsvp['checkedInAt']}. No duplicate Clan points awarded.",
            "error",
        )
    else:
        flash(
            f"Verified! {rsvp['studentName']} checked in and +{rsvp['clanPoints']} PTS credited live to {rsvp['clan']}.",
            "success",
        )
    next_url = safe_redirect_target(request.form.get("next"), url_for("verify_pass", pass_code=pass_code))
    return redirect(next_url)


# ---------- Tickets & Grievances ----------

@app.route("/tickets", methods=["GET"])
@login_required
def tickets_page() -> str:
    """Grievances & Tickets tracker: admins see all, students see only their own."""
    user = get_current_user()
    assert user is not None
    all_tickets = db.list_tickets()
    tickets = (
        all_tickets
        if user["role"] == "admin"
        else [t for t in all_tickets if t.get("userId") == user["id"]]
    )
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
@login_required
def create_ticket() -> Any:
    """Create a new campus grievance ticket owned by the signed-in user."""
    user = get_current_user()
    assert user is not None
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

    department = DEPARTMENT_BY_CATEGORY.get(category, "Department of Student Welfare (Block J)")
    ticket_id = db.create_ticket(
        {
            "title": title,
            "description": description,
            "category": category,
            "priority": priority,
            "user_id": user["id"],
            "studentName": user["full_name"],
            "studentId": user.get("student_id") or user["username"],
            "studentEmail": user.get("email") or "not-provided@mru.edu.in",
            "departmentAssigned": department,
        }
    )
    flash(f"Ticket {ticket_id} logged and assigned to {department}.", "success")
    return redirect(url_for("tickets_page", ticket=ticket_id))


@app.route("/tickets/<ticket_id>/reply", methods=["POST"])
@login_required
def reply_ticket(ticket_id: str) -> Any:
    """Append a reply; restricted to the ticket owner or Admin, always using session identity."""
    user = get_current_user()
    assert user is not None
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        flash("Ticket not found.", "error")
        return redirect(url_for("tickets_page"))

    admin_mode = is_admin()
    if not admin_mode and ticket.get("userId") != user["id"]:
        abort(403, description="You do not have permission to reply to this ticket.")

    text = request.form.get("text", "").strip()[:1000]
    official_flag = admin_mode and (request.form.get("isOfficial") == "1")
    author = f"{user['full_name']} (Official)" if official_flag else user["full_name"]
    new_status = request.form.get("status", ticket["status"]) if admin_mode else None
    if new_status and new_status not in ALLOWED_STATUSES:
        new_status = None

    db.add_ticket_update(
        ticket_id=ticket_id,
        author=author,
        text=text,
        new_status=new_status,
        is_official=official_flag,
    )
    flash(f"Ticket {ticket_id} updated.", "success")
    return redirect(url_for("tickets_page", ticket=ticket_id))


# ---------- Authentication & First-Run Admin Setup ----------

@app.route("/register", methods=["GET", "POST"])
def register_page() -> Any:
    """Student self-registration with scrypt password hashing."""
    clans = db.list_clans()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        student_id = request.form.get("student_id", "").strip()
        email = request.form.get("email", "").strip()
        clan = request.form.get("clan", "Wild Cats")
        password = request.form.get("password", "")
        if clan not in {c["name"] for c in clans}:
            clan = "Wild Cats"

        ok, msg = db.create_user(
            username=username,
            full_name=full_name,
            password=password,
            role="student",
            student_id=student_id,
            email=email,
            clan=clan,
        )
        if not ok:
            flash(msg, "error")
            return render_template("auth.html", mode="register", clans=clans, next_url="/")

        user = db.authenticate_user(username, password)
        if user:
            session["user"] = user
            session.modified = True
        flash(f"Welcome to Manav Rachna University, {full_name or username}!", "success")
        return redirect(url_for("home"))

    return render_template("auth.html", mode="register", clans=clans, next_url="/")


@app.route("/login", methods=["GET", "POST"])
def login_page() -> Any:
    """Dedicated Student Login page."""
    next_url = safe_redirect_target(request.values.get("next"), "/")

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.authenticate_user(username, password)
        if not user:
            flash("Invalid username or password.", "error")
            return render_template("auth.html", mode="login", next_url=next_url)
        if user["role"] == "admin":
            flash("That is an Administrator account. Please sign in on the dedicated Admin Login page.", "error")
            return redirect(url_for("admin_login_page"))
        session["user"] = user
        session.modified = True
        flash(f"Welcome back, {user['full_name']}!", "success")
        return redirect(next_url)

    return render_template("auth.html", mode="login", next_url=next_url)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login_page() -> Any:
    """Dedicated DSW Administrator Login page (admin provisioned via MRU_ADMIN_PASSWORD)."""
    next_url = safe_redirect_target(request.values.get("next"), url_for("admin_portal"))
    admin_missing = not db.has_admin_account()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.authenticate_user(username, password)
        if not user:
            flash("Invalid administrator username or password.", "error")
            return render_template(
                "admin_login.html",
                next_url=next_url,
                admin_missing=admin_missing,
            )
        if user["role"] != "admin":
            flash("That account is a Student account, not an Administrator. Please use an Admin account here.", "error")
            return render_template(
                "admin_login.html",
                next_url=next_url,
                admin_missing=admin_missing,
            )
        session["user"] = user
        session.modified = True
        flash(f"Signed in as {user['full_name']} (Admin).", "success")
        return redirect(next_url)

    return render_template(
        "admin_login.html",
        next_url=next_url,
        admin_missing=admin_missing,
    )


@app.route("/logout", methods=["POST"])
def logout() -> Any:
    """Clear current user session and redirect to the matching login page."""
    was_admin = is_admin()
    session.pop("user", None)
    flash("You have been logged out successfully.", "success")
    return redirect(url_for("admin_login_page" if was_admin else "login_page"))


# ---------- Protected Admin / DSW Command Portal ----------

@app.route("/admin", methods=["GET"])
@admin_required
def admin_portal() -> str:
    """DSW Admin Dashboard with pure-Python SVG analytics, approvals & check-ins."""
    events = db.list_events(include_unapproved=True)
    tickets = db.list_tickets()
    clans = db.list_clans()
    rsvps = db.list_rsvps(limit=50)
    sos_alerts = db.list_sos_alerts(limit=30)
    clan_log = db.list_clan_point_log(limit=15)

    analytics = compute_admin_analytics(events, tickets, clans, rsvps, sos_alerts)
    pending_events = [e for e in events if e.get("approvalStatus") == "pending"]

    return render_template(
        "admin.html",
        active_tab="admin",
        analytics=analytics,
        pending_events=pending_events,
        events=events,
        tickets=tickets,
        ticket_statuses=TICKET_STATUSES,
        clans=clans,
        clan_log=clan_log,
        rsvps=rsvps,
        sos_alerts=sos_alerts,
        last_sync=db.get_last_sync_log(),
    )


@app.route("/admin/events/sync", methods=["POST"])
@admin_required
def admin_sync_events() -> Any:
    """Fetch newly announced official events from manavrachna.edu.in into SQLite."""
    result = event_sync.sync_official_mru_events(db)
    flash(result["message"], "success" if result["status"] in {"ok", "partial"} else "error")
    return redirect(url_for("admin_portal"))


@app.route("/admin/events/<event_id>/approve", methods=["POST"])
@admin_required
def admin_approve_event(event_id: str) -> Any:
    decision = request.form.get("decision", "approved")
    if decision not in {"approved", "rejected", "pending"}:
        decision = "approved"
    if db.set_event_approval(event_id, decision):
        flash(f"Event {event_id} marked as {decision}.", "success")
    else:
        flash("Event not found.", "error")
    return redirect(url_for("admin_portal"))


@app.route("/admin/tickets/<ticket_id>/update", methods=["POST"])
@admin_required
def admin_update_ticket(ticket_id: str) -> Any:
    admin_user = get_current_user()
    new_status = request.form.get("status", "In Progress")
    if new_status not in ALLOWED_STATUSES:
        new_status = "In Progress"
    note = request.form.get("note", "").strip()[:600]
    resolution = note if new_status in {"Resolved", "Closed"} and note else None

    ok = db.add_ticket_update(
        ticket_id=ticket_id,
        author=f"{admin_user['full_name'] if admin_user else 'DSW Admin'} (Official)",
        text=note or f"Status updated to {new_status} by DSW Administrator.",
        new_status=new_status,
        is_official=True,
        resolution_notes=resolution,
    )
    flash(f"Ticket {ticket_id} updated to {new_status}." if ok else "Ticket not found.", "success" if ok else "error")
    return redirect(url_for("admin_portal"))


@app.route("/admin/sos/<alert_id>/status", methods=["POST"])
@admin_required
def admin_update_sos(alert_id: str) -> Any:
    status = request.form.get("status", "Acknowledged")
    ok = db.set_sos_status(alert_id, status)
    flash(f"SOS alert {alert_id} marked {status}." if ok else "SOS alert not found.", "success" if ok else "error")
    return redirect(url_for("admin_portal"))


@app.route("/admin/clans/adjust", methods=["POST"])
@admin_required
def admin_adjust_clan() -> Any:
    clan_name = request.form.get("clan_name", "")
    reason = request.form.get("reason", "").strip()[:200] or "Manual DSW championship award"
    try:
        delta = max(-2000, min(2000, int(request.form.get("delta", 0))))
    except ValueError:
        delta = 0

    if delta == 0:
        flash("Point adjustment must be a non-zero integer.", "error")
        return redirect(url_for("admin_portal"))

    admin_user = get_current_user()
    ok = db.adjust_clan_points(clan_name, delta, reason, admin_user["full_name"] if admin_user else "Admin")
    if ok:
        sign = "+" if delta > 0 else ""
        flash(f"Applied {sign}{delta} PTS to {clan_name}.", "success")
    else:
        flash("Clan not found.", "error")
    return redirect(url_for("admin_portal"))


# ---------- One-Click CSV Reports (Formula-Safe) ----------

@app.route("/admin/export/events.csv", methods=["GET"])
@admin_required
def export_events_csv() -> Response:
    events = db.list_events(include_unapproved=True)
    rows = [
        [
            e["id"], e["title"], e["category"], e["date"], e["time"], e["block"],
            e["venueDetails"], e["organizer"], e["approvalStatus"],
            e["registeredCount"], e["capacity"], e["clanPointsAwarded"],
        ]
        for e in events
    ]
    return make_csv_response(
        "mru_events_report.csv",
        ["ID", "Title", "Category", "Date", "Time", "Block", "Venue", "Organizer", "Approval", "Registered", "Capacity", "ClanPoints"],
        rows,
    )


@app.route("/admin/export/tickets.csv", methods=["GET"])
@admin_required
def export_tickets_csv() -> Response:
    tickets = db.list_tickets()
    rows = [
        [
            t["id"], t["title"], t["category"], t["priority"], t["status"],
            t["studentName"], t["studentId"], t["departmentAssigned"],
            t["createdAt"], t["updatedAt"],
        ]
        for t in tickets
    ]
    return make_csv_response(
        "mru_tickets_report.csv",
        ["ID", "Title", "Category", "Priority", "Status", "Student", "RollNumber", "Department", "CreatedAt", "UpdatedAt"],
        rows,
    )


@app.route("/admin/export/rsvps.csv", methods=["GET"])
@admin_required
def export_rsvps_csv() -> Response:
    rsvps = db.list_rsvps(limit=500)
    rows = [
        [
            r["passCode"], r["eventId"], r["eventTitle"], r["block"], r["studentName"],
            r["studentId"], r["clan"], r["clanPoints"], r["issuedAt"],
            "Yes" if r["checkedIn"] else "No", r["checkedInAt"] or "",
        ]
        for r in rsvps
    ]
    return make_csv_response(
        "mru_rsvps_report.csv",
        ["PassCode", "EventID", "EventTitle", "Block", "Student", "RollNumber", "Clan", "ClanPoints", "IssuedAt", "CheckedIn", "CheckedInAt"],
        rows,
    )


# ---------- REST JSON API Endpoints ----------

@app.route("/api/health", methods=["GET"])
def api_health() -> Response:
    return jsonify(
        {
            "status": "ok",
            "database": "sqlite",
            "eventsCount": len(db.list_events(include_unapproved=False)),
            "clansCount": len(db.list_clans()),
            "aiConfigured": bool(GEMINI_API_KEY),
        }
    )


@app.route("/api/events", methods=["GET"])
def api_events() -> Response:
    block = request.args.get("block", "")
    category = request.args.get("category", "")
    events = db.list_events(include_unapproved=False)
    if block and block in ALLOWED_BLOCKS:
        events = [e for e in events if e["block"] == block]
    if category and category in ALLOWED_EVENT_CATS:
        events = [e for e in events if e["category"] == category]
    return jsonify({"count": len(events), "events": events})


@app.route("/api/clans", methods=["GET"])
def api_clans() -> Response:
    clans = db.list_clans()
    return jsonify({"clans": clans})


@app.route("/api/attendance", methods=["GET"])
def api_attendance() -> Response:
    try:
        total = int(request.args.get("total", 45))
        attended = int(request.args.get("attended", 33))
    except ValueError:
        return jsonify({"error": "Parameters 'total' and 'attended' must be integers."}), 400
    return jsonify(calculate_attendance(total, attended))


@app.route("/api/gpa", methods=["POST"])
def api_gpa() -> Any:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Expected JSON request body."}), 400
    courses_raw = payload.get("courses", INITIAL_COURSES)
    if not isinstance(courses_raw, list):
        return jsonify({"error": "'courses' must be a list."}), 400
    try:
        prior_credits = float(payload.get("prior_credits", 45))
        prior_cgpa = float(payload.get("prior_cgpa", 8.20))
        target_cgpa = float(payload.get("target_cgpa", 8.60))
        if not (math.isfinite(prior_credits) and math.isfinite(prior_cgpa) and math.isfinite(target_cgpa)):
            return jsonify({"error": "Numeric fields must be finite numbers."}), 400
        prior_credits = max(0.0, min(300.0, prior_credits))
        prior_cgpa = max(0.0, min(10.0, prior_cgpa))
        target_cgpa = max(0.0, min(10.0, target_cgpa))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric credit or CGPA values."}), 400

    courses = []
    for c in courses_raw[:MAX_GPA_COURSES]:
        if not isinstance(c, dict):
            continue
        grade_raw = c.get("grade", "A")
        grade = grade_raw if isinstance(grade_raw, str) and grade_raw in ALLOWED_GRADES else "A"
        try:
            cred = float(c.get("credits", 3.0))
            if not math.isfinite(cred):
                cred = 3.0
            cred = max(0.5, min(10.0, cred))
        except (TypeError, ValueError):
            cred = 3.0
        courses.append({"code": str(c.get("code", "CRS"))[:20], "credits": cred, "grade": grade})

    return jsonify(compute_gpa_summary(courses, prior_credits, prior_cgpa, target_cgpa))


@app.route("/api/tickets", methods=["GET"])
@admin_required
def api_tickets() -> Response:
    tickets = db.list_tickets()
    return jsonify({"count": len(tickets), "tickets": tickets})


# ---------- AI Desk, Map, Knowledge Base, GPA & Directory ----------

def _get_chat_session_key() -> str:
    """Return a short SQLite key for chat history so the cookie stays tiny."""
    user = get_current_user()
    if user:
        return f"user:{user['id']}"
    sid = session.get("chat_sid")
    if not isinstance(sid, str) or len(sid) < 12:
        sid = secrets.token_hex(16)
        session["chat_sid"] = sid
    return f"anon:{sid}"


def _ensure_chat_greeting(session_key: str) -> list[dict[str, Any]]:
    history = db.get_chat_history(session_key)
    if not history:
        db.append_chat_message(
            session_key=session_key,
            role="model",
            text=(
                "Namaste! I am Manav Rachna University's 24/7 AI Desk Assistant. "
                "I can assist you with campus events, navigating Blocks A through S, the Clan system "
                "(Wild Cats, Forest Rhinos, Air Falcons, Water Sharks), course registrations on iCloudEMS, "
                "library hours in Block H, or DSW initiatives. How can I assist you today?"
            ),
            timestamp="Just now",
            sources=["Manav Rachna University Catalog", "Department of Student Welfare (Block J)"],
        )
        history = db.get_chat_history(session_key)
    return history


@app.route("/ai-desk", methods=["GET"])
def ai_desk() -> str:
    """24/7 AI Campus Desk chat interface (history persisted in SQLite, not cookies)."""
    session.pop("chat_history", None)
    chat_key = _get_chat_session_key()
    messages = _ensure_chat_greeting(chat_key)
    return render_template(
        "ai_desk.html",
        active_tab="ai-desk",
        messages=messages,
        suggested_prompts=SUGGESTED_PROMPTS,
        api_configured=bool(GEMINI_API_KEY),
    )


@app.route("/ai-desk/send", methods=["POST"])
def ai_desk_send() -> Any:
    message = request.form.get("message", "").strip()[:1200]
    if not message:
        return redirect(url_for("ai_desk"))

    session.pop("chat_history", None)
    chat_key = _get_chat_session_key()
    history = _ensure_chat_greeting(chat_key)
    now_label = datetime.now().strftime("%I:%M %p")
    db.append_chat_message(chat_key, "user", message, now_label)

    reply, error = ask_gemini(message, history)
    if reply:
        db.append_chat_message(
            chat_key,
            "model",
            reply,
            datetime.now().strftime("%I:%M %p"),
            sources=identify_sources(message),
        )
    else:
        db.append_chat_message(
            chat_key,
            "model",
            error or "Unable to complete request.",
            datetime.now().strftime("%I:%M %p"),
            sources=["System Notice"],
            is_error=True,
        )
    return redirect(url_for("ai_desk"))


@app.route("/ai-desk/reset", methods=["POST"])
def ai_desk_reset() -> Any:
    session.pop("chat_history", None)
    db.clear_chat_history(_get_chat_session_key())
    return redirect(url_for("ai_desk"))


def _get_photos_for_block(block_letter: str) -> list[dict[str, Any]]:
    """Return every archived campus photo belonging to ``block_letter`` (including ranges like Blocks A–B)."""
    target = re.sub(r"^Block\s+", "", block_letter, flags=re.IGNORECASE).strip().upper()
    seen: set[str] = set()
    matches: list[dict[str, Any]] = []
    for photo in CAMPUS_PHOTOS:
        raw = str(photo.get("block", "")).strip()
        is_exact = raw.upper() == block_letter.upper()
        range_match = re.match(r"^Blocks\s+([A-Z])\s*[–-]\s*([A-Z])$", raw, flags=re.IGNORECASE)
        in_range = False
        if range_match and len(target) == 1:
            start = ord(range_match.group(1).upper())
            end = ord(range_match.group(2).upper())
            code = ord(target)
            in_range = min(start, end) <= code <= max(start, end)
        if (is_exact or in_range) and photo["id"] not in seen:
            seen.add(photo["id"])
            matches.append(photo)
    return matches


MAP_HOTSPOTS: list[dict[str, Any]] = [
    {"blockLetter": "Block A", "label": "A Block", "left": 20.9, "top": 20.2, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block B", "label": "B Block", "left": 21.6, "top": 48.6, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block C", "label": "C Block", "left": 20.2, "top": 67.0, "width": 6.5, "height": 6.6},
    {"blockLetter": "Block E", "label": "E Block", "left": 30.9, "top": 10.0, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block F", "label": "F Block", "left": 37.6, "top": 10.0, "width": 6.3, "height": 6.6},
    {"blockLetter": "Block M", "label": "M Block", "left": 53.3, "top": 7.2, "width": 6.6, "height": 6.6},
    {"blockLetter": "Block N", "label": "N Block", "left": 54.6, "top": 16.2, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block L", "label": "L Block", "left": 43.6, "top": 32.6, "width": 6.3, "height": 6.6},
    {"blockLetter": "Block K", "label": "K Block", "left": 43.5, "top": 43.4, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block G", "label": "G Block", "left": 43.6, "top": 56.8, "width": 6.6, "height": 6.6},
    {"blockLetter": "Block H", "label": "H Block", "left": 51.7, "top": 55.5, "width": 6.4, "height": 6.6},
    {"blockLetter": "Block I", "label": "I Block", "left": 60.5, "top": 55.5, "width": 6.0, "height": 6.6},
    {"blockLetter": "Block Q", "label": "Dental College (Q)", "left": 72.5, "top": 18.8, "width": 12.8, "height": 7.4},
]


@app.route("/map", methods=["GET"])
def campus_map() -> str:
    """Interactive isometric campus map with side-by-side block photo showcase."""
    selected_block = request.args.get("block", "Block A")
    if selected_block not in ALLOWED_BLOCKS:
        selected_block = "Block A"

    selected_building = next(
        (b for b in CAMPUS_BUILDINGS if b["blockLetter"] == selected_block),
        CAMPUS_BUILDINGS[0],
    )

    block_photos = _get_photos_for_block(selected_building["blockLetter"])
    photo_counts = {b["blockLetter"]: len(_get_photos_for_block(b["blockLetter"])) for b in CAMPUS_BUILDINGS}
    is_on_map = any(h["blockLetter"] == selected_building["blockLetter"] for h in MAP_HOTSPOTS)

    try:
        raw_idx = int(request.args.get("photo", "0"))
    except ValueError:
        raw_idx = 0
    active_photo_idx = raw_idx % len(block_photos) if block_photos else 0
    active_photo = block_photos[active_photo_idx] if block_photos else None

    return render_template(
        "map.html",
        active_tab="map",
        all_blocks=ALL_BLOCKS,
        all_buildings=CAMPUS_BUILDINGS,
        selected_building=selected_building,
        block_photos=block_photos,
        active_photo=active_photo,
        active_photo_idx=active_photo_idx,
        photo_counts=photo_counts,
        map_hotspots=MAP_HOTSPOTS,
        is_on_map=is_on_map,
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
    return render_template("gpa.html", active_tab="gpa", grade_scale=GRADE_SCALE, **state)


@app.route("/gpa/update", methods=["POST"])
def gpa_update() -> Any:
    action = request.form.get("action", "calculate")

    if action == "reset":
        session["gpa_courses"] = copy.deepcopy(INITIAL_COURSES)
        session["gpa_prior_credits"] = 45.0
        session["gpa_prior_cgpa"] = 8.20
        session["gpa_target_cgpa"] = 8.60
        session.modified = True
        return redirect(url_for("gpa_page"))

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
    for idx, code in enumerate(codes[:MAX_GPA_COURSES]):
        grade = grades[idx] if idx < len(grades) and grades[idx] in ALLOWED_GRADES else "A"
        try:
            cred = max(0.5, min(10.0, float(credits_list[idx]))) if idx < len(credits_list) else 3.0
            if not math.isfinite(cred):
                cred = 3.0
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
        if len(courses) < MAX_GPA_COURSES:
            courses.append(
                {
                    "id": f"c-{len(courses) + 1}",
                    "code": f"CRS-{100 + len(courses) + 1}",
                    "title": "Elective Course",
                    "credits": 3.0,
                    "grade": "A",
                }
            )
        else:
            flash(f"You can forecast up to {MAX_GPA_COURSES} courses per term.", "error")
    elif action.startswith("remove:"):
        try:
            rm_idx = int(action.split(":", 1)[1])
            if len(courses) > 1 and 0 <= rm_idx < len(courses):
                courses.pop(rm_idx)
        except ValueError:
            pass

    if not courses:
        courses = copy.deepcopy(INITIAL_COURSES)

    session["gpa_courses"] = courses[:MAX_GPA_COURSES]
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


def _start_auto_sync_loop() -> None:
    """Run a non-blocking background thread syncing official MRU web events."""
    try:
        interval_hours = max(1.0, float(os.getenv("MRU_SYNC_INTERVAL_HOURS", "6")))
    except ValueError:
        interval_hours = 6.0
    interval_secs = interval_hours * 3600.0

    def _worker() -> None:
        while True:
            try:
                event_sync.sync_official_mru_events(db)
            except Exception:
                pass
            time.sleep(interval_secs)

    thread = threading.Thread(target=_worker, name="mru-event-sync", daemon=True)
    thread.start()


if __name__ == "__main__":
    if os.getenv("MRU_AUTO_SYNC", "1") == "1":
        _start_auto_sync_loop()
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)
