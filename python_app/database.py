"""SQLite relational database layer for Manav Rachna University (MRU) Portal.

Uses Python's built-in ``sqlite3`` module with foreign keys enabled and
parameterized SQL queries throughout. Password hashing uses ``werkzeug.security``
(scrypt) when available, with a stdlib ``hashlib.scrypt`` fallback so database
helpers can also be tested without third-party packages.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from campus_data import CAMPUS_CLANS, INITIAL_EVENTS, INITIAL_TICKETS

try:
    from werkzeug.security import check_password_hash as _wk_check_hash
    from werkzeug.security import generate_password_hash as _wk_gen_hash
except ImportError:  # pragma: no cover - stdlib fallback for bare environments
    _wk_check_hash = None
    _wk_gen_hash = None

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "mru_portal.db"


def get_db_path() -> Path:
    """Resolve the active SQLite database file path."""
    override = os.getenv("MRU_DB_PATH", "").strip()
    path = Path(override) if override else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect_db(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row objects and foreign keys."""
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password: str) -> str:
    """Hash a plaintext password using scrypt."""
    if _wk_gen_hash is not None:
        return _wk_gen_hash(password, method="scrypt")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"stdlib_scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(stored_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    if not stored_hash or not password:
        return False
    if stored_hash.startswith("stdlib_scrypt$"):
        parts = stored_hash.split("$", 2)
        if len(parts) != 3:
            return False
        try:
            salt = base64.b64decode(parts[1])
            expected = base64.b64decode(parts[2])
        except ValueError:
            return False
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(expected, candidate)
    if _wk_check_hash is not None:
        return _wk_check_hash(stored_hash, password)
    return False


def now_str(fmt: str = "%Y-%m-%d %H:%M") -> str:
    """Return formatted local timestamp."""
    return datetime.now().strftime(fmt)


def init_db(db_path: Path | None = None) -> None:
    """Create all tables idempotently and seed initial MRU reference data."""
    conn = connect_db(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                student_id TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('student', 'admin')),
                clan TEXT NOT NULL DEFAULT 'Wild Cats',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS clans (
                id TEXT PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                mascot TEXT NOT NULL,
                element TEXT NOT NULL,
                text_color TEXT NOT NULL,
                bg_light TEXT NOT NULL,
                border_color TEXT NOT NULL,
                base_points INTEGER NOT NULL DEFAULT 0,
                bonus_points INTEGER NOT NULL DEFAULT 0,
                leader TEXT NOT NULL,
                motto TEXT NOT NULL,
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                block TEXT NOT NULL,
                venue_details TEXT NOT NULL,
                organizer TEXT NOT NULL,
                faculty_name TEXT NOT NULL,
                faculty_designation TEXT NOT NULL,
                faculty_contact TEXT NOT NULL,
                student_name TEXT NOT NULL,
                student_clan TEXT NOT NULL,
                student_contact TEXT NOT NULL,
                description TEXT NOT NULL,
                highlights_json TEXT NOT NULL DEFAULT '[]',
                registration_status TEXT NOT NULL DEFAULT 'Open',
                approval_status TEXT NOT NULL DEFAULT 'approved'
                    CHECK(approval_status IN ('approved', 'pending', 'rejected')),
                capacity INTEGER NOT NULL DEFAULT 200,
                registered_count INTEGER NOT NULL DEFAULT 0,
                clan_points_awarded INTEGER NOT NULL DEFAULT 250,
                entry_fee TEXT NOT NULL DEFAULT 'Free (Student ID Required)',
                source_type TEXT NOT NULL DEFAULT 'manual',
                source_url TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rsvps (
                pass_code TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                user_id INTEGER,
                student_name TEXT NOT NULL,
                student_id TEXT NOT NULL,
                clan TEXT NOT NULL,
                clan_points INTEGER NOT NULL DEFAULT 0,
                issued_at TEXT NOT NULL,
                checked_in INTEGER NOT NULL DEFAULT 0,
                checked_in_at TEXT,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL,
                status TEXT NOT NULL,
                user_id INTEGER,
                student_name TEXT NOT NULL,
                student_id TEXT NOT NULL,
                student_email TEXT NOT NULL,
                department_assigned TEXT NOT NULL,
                resolution_notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS ticket_updates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL,
                author TEXT NOT NULL,
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                is_official INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sos_alerts (
                id TEXT PRIMARY KEY,
                location TEXT NOT NULL,
                reported_by TEXT NOT NULL DEFAULT 'Anonymous',
                status TEXT NOT NULL DEFAULT 'Active'
                    CHECK(status IN ('Active', 'Acknowledged', 'Resolved')),
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS clan_point_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clan_name TEXT NOT NULL,
                delta INTEGER NOT NULL,
                reason TEXT NOT NULL,
                awarded_by TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('ok', 'partial', 'error')),
                events_seen INTEGER NOT NULL DEFAULT 0,
                events_added INTEGER NOT NULL DEFAULT 0,
                message TEXT NOT NULL,
                ran_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_key TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'model')),
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                is_error INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_chat_session_key ON chat_messages(session_key, id);
            """
        )

        # Safe migration for existing SQLite databases created before web sync
        existing_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(events)").fetchall()
        }
        if "source_type" not in existing_cols:
            conn.execute("ALTER TABLE events ADD COLUMN source_type TEXT NOT NULL DEFAULT 'manual'")
        if "source_url" not in existing_cols:
            conn.execute("ALTER TABLE events ADD COLUMN source_url TEXT NOT NULL DEFAULT ''")

        # Seed 4 MRU Student Clans if empty
        if conn.execute("SELECT COUNT(*) FROM clans").fetchone()[0] == 0:
            for clan in CAMPUS_CLANS:
                conn.execute(
                    """
                    INSERT INTO clans (
                        id, name, mascot, element, text_color, bg_light, border_color,
                        base_points, bonus_points, leader, motto, description
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        clan["id"],
                        clan["name"],
                        clan["mascot"],
                        clan["element"],
                        clan["textColor"],
                        clan["bgLight"],
                        clan["borderColor"],
                        int(clan["points"]),
                        clan["leader"],
                        clan["motto"],
                        clan["description"],
                    ),
                )

        # Seed initial campus events (Blocks A-S) if empty
        if conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
            ts = now_str()
            for evt in INITIAL_EVENTS:
                fac = evt.get("facultyCoordinator", {})
                stu = evt.get("studentCoordinator", {})
                conn.execute(
                    """
                    INSERT INTO events (
                        id, title, subtitle, category, date, time, block, venue_details,
                        organizer, faculty_name, faculty_designation, faculty_contact,
                        student_name, student_clan, student_contact, description,
                        highlights_json, registration_status, approval_status, capacity,
                        registered_count, clan_points_awarded, entry_fee, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', ?, ?, ?, ?, ?)
                    """,
                    (
                        evt["id"],
                        evt["title"],
                        evt.get("subtitle", ""),
                        evt["category"],
                        evt["date"],
                        evt["time"],
                        evt["block"],
                        evt["venueDetails"],
                        evt["organizer"],
                        fac.get("name", ""),
                        fac.get("designation", ""),
                        fac.get("contact", ""),
                        stu.get("name", ""),
                        stu.get("clanOrBranch", ""),
                        stu.get("contact", ""),
                        evt["description"],
                        json.dumps(evt.get("highlights", []), ensure_ascii=False),
                        evt.get("registrationStatus", "Open"),
                        int(evt.get("capacity", 200)),
                        int(evt.get("registeredCount", 0)),
                        int(evt.get("clanPointsAwarded", 250)),
                        evt.get("entryFee", "Free (Student ID Required)"),
                        ts,
                    ),
                )

        # Seed initial grievances & timelines if empty
        if conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0:
            for tkt in INITIAL_TICKETS:
                conn.execute(
                    """
                    INSERT INTO tickets (
                        id, title, description, category, priority, status,
                        student_name, student_id, student_email, department_assigned,
                        resolution_notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tkt["id"],
                        tkt["title"],
                        tkt["description"],
                        tkt["category"],
                        tkt["priority"],
                        tkt["status"],
                        tkt["studentName"],
                        tkt["studentId"],
                        tkt["studentEmail"],
                        tkt["departmentAssigned"],
                        tkt.get("resolutionNotes", ""),
                        tkt["createdAt"],
                        tkt["updatedAt"],
                    ),
                )
                for upd in tkt.get("updates", []):
                    conn.execute(
                        """
                        INSERT INTO ticket_updates (ticket_id, author, text, timestamp, is_official)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            tkt["id"],
                            upd["author"],
                            upd["text"],
                            upd["timestamp"],
                            1 if upd.get("isOfficial") else 0,
                        ),
                    )

        # If MRU_ADMIN_PASSWORD is supplied via environment, upsert the admin hash safely.
        env_admin_pw = os.getenv("MRU_ADMIN_PASSWORD", "").strip()
        if env_admin_pw:
            existing_admin = conn.execute(
                "SELECT id FROM users WHERE username = 'admin'"
            ).fetchone()
            pw_hash = hash_password(env_admin_pw)
            if existing_admin:
                conn.execute(
                    "UPDATE users SET password_hash = ?, role = 'admin' WHERE id = ?",
                    (pw_hash, existing_admin["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO users (username, full_name, student_id, email, password_hash, role, clan, created_at)
                    VALUES ('admin', 'DSW Portal Administrator', 'MRU-ADMIN-01', 'dsw@mru.edu.in', ?, 'admin', 'Wild Cats', ?)
                    """,
                    (pw_hash, now_str()),
                )

        conn.commit()
    finally:
        conn.close()


# ---------- Row Serializers ----------

def _event_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    try:
        highlights = json.loads(row["highlights_json"] or "[]")
    except json.JSONDecodeError:
        highlights = []
    return {
        "id": row["id"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "category": row["category"],
        "date": row["date"],
        "time": row["time"],
        "block": row["block"],
        "venueDetails": row["venue_details"],
        "organizer": row["organizer"],
        "facultyCoordinator": {
            "name": row["faculty_name"],
            "designation": row["faculty_designation"],
            "contact": row["faculty_contact"],
        },
        "studentCoordinator": {
            "name": row["student_name"],
            "clanOrBranch": row["student_clan"],
            "contact": row["student_contact"],
        },
        "description": row["description"],
        "highlights": highlights,
        "registrationStatus": row["registration_status"],
        "approvalStatus": row["approval_status"],
        "capacity": row["capacity"],
        "registeredCount": row["registered_count"],
        "clanPointsAwarded": row["clan_points_awarded"],
        "entryFee": row["entry_fee"],
        "sourceType": row["source_type"] if "source_type" in row.keys() else "manual",
        "sourceUrl": row["source_url"] if "source_url" in row.keys() else "",
        "createdAt": row["created_at"],
    }


def _clan_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "mascot": row["mascot"],
        "element": row["element"],
        "textColor": row["text_color"],
        "bgLight": row["bg_light"],
        "borderColor": row["border_color"],
        "basePoints": row["base_points"],
        "bonusPoints": row["bonus_points"],
        "points": int(row["base_points"]) + int(row["bonus_points"]),
        "leader": row["leader"],
        "motto": row["motto"],
        "description": row["description"],
    }


def _ticket_row_to_dict(row: sqlite3.Row, updates: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "title": row["title"],
        "description": row["description"],
        "category": row["category"],
        "priority": row["priority"],
        "status": row["status"],
        "studentName": row["student_name"],
        "studentId": row["student_id"],
        "studentEmail": row["student_email"],
        "departmentAssigned": row["department_assigned"],
        "resolutionNotes": row["resolution_notes"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "updates": updates,
    }


# ---------- Users & Auth ----------

def has_admin_account(db_path: Path | None = None) -> bool:
    conn = connect_db(db_path)
    try:
        row = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()
        return bool(row and row[0] > 0)
    finally:
        conn.close()


def create_user(
    username: str,
    full_name: str,
    password: str,
    role: str = "student",
    student_id: str = "",
    email: str = "",
    clan: str = "Wild Cats",
    db_path: Path | None = None,
) -> tuple[bool, str]:
    """Create a user account with a hashed password."""
    clean_username = username.strip().lower()
    if not clean_username or len(clean_username) < 3:
        return False, "Username must be at least 3 characters long."
    if len(password) < 6:
        return False, "Password must be at least 6 characters long."
    if role not in {"student", "admin"}:
        role = "student"

    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO users (username, full_name, student_id, email, password_hash, role, clan, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_username,
                full_name.strip()[:100] or clean_username,
                student_id.strip()[:40],
                email.strip()[:120],
                hash_password(password),
                role,
                clan,
                now_str(),
            ),
        )
        conn.commit()
        return True, "Account created."
    except sqlite3.IntegrityError:
        return False, "That username is already registered."
    finally:
        conn.close()


def claim_initial_admin(username: str, full_name: str, password: str, db_path: Path | None = None) -> tuple[bool, str]:
    """Atomically create the very first admin account if none exists yet."""
    clean_username = username.strip().lower() or "admin"
    if len(clean_username) < 3:
        return False, "Admin username must be at least 3 characters."
    if len(password) < 8:
        return False, "Admin password must be at least 8 characters."

    conn = connect_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]
        if existing > 0:
            conn.rollback()
            return False, "An administrator account is already configured."
        conn.execute(
            """
            INSERT INTO users (username, full_name, student_id, email, password_hash, role, clan, created_at)
            VALUES (?, ?, 'MRU-ADMIN-01', 'dsw@mru.edu.in', ?, 'admin', 'Wild Cats', ?)
            """,
            (clean_username, full_name.strip()[:100] or "DSW Administrator", hash_password(password), now_str()),
        )
        conn.commit()
        return True, "Administrator account configured."
    except sqlite3.IntegrityError:
        conn.rollback()
        return False, "That username is already taken. Choose another admin username."
    finally:
        conn.close()


def authenticate_user(username: str, password: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Verify credentials and return safe user dict without password hash."""
    clean_username = username.strip().lower()
    if not clean_username or not password:
        return None
    conn = connect_db(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (clean_username,)).fetchone()
        if not row or not verify_password(row["password_hash"], password):
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "student_id": row["student_id"],
            "email": row["email"],
            "role": row["role"],
            "clan": row["clan"],
        }
    finally:
        conn.close()


# ---------- Clans & Leaderboard ----------

def list_clans(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return live MRU clans sorted by total points (base + earned bonus)."""
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM clans ORDER BY (base_points + bonus_points) DESC, name ASC"
        ).fetchall()
        return [_clan_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def adjust_clan_points(
    clan_name: str,
    delta: int,
    reason: str,
    awarded_by: str,
    db_path: Path | None = None,
) -> bool:
    """Update a clan's bonus points and record an audit log entry."""
    conn = connect_db(db_path)
    try:
        cur = conn.execute(
            "UPDATE clans SET bonus_points = bonus_points + ? WHERE name = ?",
            (int(delta), clan_name),
        )
        if cur.rowcount == 0:
            return False
        conn.execute(
            """
            INSERT INTO clan_point_log (clan_name, delta, reason, awarded_by, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (clan_name, int(delta), reason.strip()[:200] or "Admin adjustment", awarded_by[:80], now_str()),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def list_clan_point_log(limit: int = 20, db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM clan_point_log ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------- Events ----------

def list_events(include_unapproved: bool = False, db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect_db(db_path)
    try:
        if include_unapproved:
            rows = conn.execute("SELECT * FROM events ORDER BY date ASC, created_at DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM events WHERE approval_status = 'approved' ORDER BY date ASC, created_at DESC"
            ).fetchall()
        return [_event_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def create_event(event: dict[str, Any], db_path: Path | None = None) -> None:
    fac = event.get("facultyCoordinator", {})
    stu = event.get("studentCoordinator", {})
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO events (
                id, title, subtitle, category, date, time, block, venue_details,
                organizer, faculty_name, faculty_designation, faculty_contact,
                student_name, student_clan, student_contact, description,
                highlights_json, registration_status, approval_status, capacity,
                registered_count, clan_points_awarded, entry_fee, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["id"],
                event["title"],
                event.get("subtitle", ""),
                event["category"],
                event["date"],
                event["time"],
                event["block"],
                event["venueDetails"],
                event["organizer"],
                fac.get("name", ""),
                fac.get("designation", ""),
                fac.get("contact", ""),
                stu.get("name", ""),
                stu.get("clanOrBranch", ""),
                stu.get("contact", ""),
                event["description"],
                json.dumps(event.get("highlights", []), ensure_ascii=False),
                event.get("registrationStatus", "Open"),
                event.get("approvalStatus", "pending"),
                int(event.get("capacity", 200)),
                int(event.get("registeredCount", 0)),
                int(event.get("clanPointsAwarded", 250)),
                event.get("entryFee", "Free (Student ID Required)"),
                now_str(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def set_event_approval(event_id: str, status: str, db_path: Path | None = None) -> bool:
    if status not in {"approved", "pending", "rejected"}:
        return False
    conn = connect_db(db_path)
    try:
        cur = conn.execute("UPDATE events SET approval_status = ? WHERE id = ?", (status, event_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def upsert_web_event(event: dict[str, Any], db_path: Path | None = None) -> bool:
    """Insert an official web-synced event once; returns True only if newly added."""
    fac = event.get("facultyCoordinator", {})
    stu = event.get("studentCoordinator", {})
    conn = connect_db(db_path)
    try:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO events (
                id, title, subtitle, category, date, time, block, venue_details,
                organizer, faculty_name, faculty_designation, faculty_contact,
                student_name, student_clan, student_contact, description,
                highlights_json, registration_status, approval_status, capacity,
                registered_count, clan_points_awarded, entry_fee,
                source_type, source_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, 'web_feed', ?, ?)
            """,
            (
                event["id"],
                event["title"],
                event.get("subtitle", ""),
                event["category"],
                event["date"],
                event.get("time", "See Official Notice"),
                event["block"],
                event["venueDetails"],
                event["organizer"],
                fac.get("name", ""),
                fac.get("designation", ""),
                fac.get("contact", ""),
                stu.get("name", ""),
                stu.get("clanOrBranch", ""),
                stu.get("contact", ""),
                event["description"],
                json.dumps(event.get("highlights", []), ensure_ascii=False),
                event.get("registrationStatus", "Open"),
                int(event.get("capacity", 200)),
                int(event.get("registeredCount", 0)),
                int(event.get("clanPointsAwarded", 250)),
                event.get("entryFee", "See Official Notice"),
                event.get("sourceUrl", ""),
                now_str(),
            ),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def record_sync_log(
    source: str,
    status: str,
    events_seen: int,
    events_added: int,
    message: str,
    db_path: Path | None = None,
) -> None:
    if status not in {"ok", "partial", "error"}:
        status = "error"
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO sync_logs (source, status, events_seen, events_added, message, ran_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (source[:120], status, int(events_seen), int(events_added), message[:400], now_str("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
    finally:
        conn.close()


def get_last_sync_log(db_path: Path | None = None) -> dict[str, Any] | None:
    conn = connect_db(db_path)
    try:
        row = conn.execute("SELECT * FROM sync_logs ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ---------- RSVPs & Idempotent QR Check-In ----------

def create_rsvp(
    event_id: str,
    student_name: str,
    student_id: str,
    clan: str,
    user_id: int | None = None,
    db_path: Path | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Create a unique Event E-Pass atomically, enforcing capacity and no duplicate RSVP.

    Returns ``(rsvp_dict, None)`` on success or ``(None, error_code)`` where
    ``error_code`` is one of ``'not_found'``, ``'full'``, or ``'duplicate'``.
    """
    norm_sid = student_id.strip().lower()
    conn = connect_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        evt = conn.execute(
            "SELECT * FROM events WHERE id = ? AND approval_status = 'approved'", (event_id,)
        ).fetchone()
        if not evt:
            conn.rollback()
            return None, "not_found"

        if user_id is not None:
            dup = conn.execute(
                "SELECT 1 FROM rsvps WHERE event_id = ? AND (user_id = ? OR LOWER(TRIM(student_id)) = ?)",
                (event_id, user_id, norm_sid),
            ).fetchone()
        else:
            dup = conn.execute(
                "SELECT 1 FROM rsvps WHERE event_id = ? AND LOWER(TRIM(student_id)) = ?",
                (event_id, norm_sid),
            ).fetchone()
        if dup:
            conn.rollback()
            return None, "duplicate"

        if int(evt["registered_count"]) >= int(evt["capacity"]):
            conn.rollback()
            return None, "full"

        pass_code = f"MRU-PASS-{secrets.randbelow(900000) + 100000}"
        while conn.execute("SELECT 1 FROM rsvps WHERE pass_code = ?", (pass_code,)).fetchone():
            pass_code = f"MRU-PASS-{secrets.randbelow(900000) + 100000}"

        issued_at = now_str()
        conn.execute(
            """
            INSERT INTO rsvps (
                pass_code, event_id, user_id, student_name, student_id, clan, clan_points, issued_at, checked_in
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (pass_code, event_id, user_id, student_name, student_id, clan, int(evt["clan_points_awarded"]), issued_at),
        )
        conn.execute(
            "UPDATE events SET registered_count = registered_count + 1 WHERE id = ?", (event_id,)
        )
        conn.commit()
        return {
            "passCode": pass_code,
            "eventId": evt["id"],
            "eventTitle": evt["title"],
            "date": evt["date"],
            "time": evt["time"],
            "block": evt["block"],
            "venueDetails": evt["venue_details"],
            "studentName": student_name,
            "studentId": student_id,
            "clan": clan,
            "clanPoints": int(evt["clan_points_awarded"]),
            "issuedAt": issued_at,
            "checkedIn": False,
            "checkedInAt": None,
        }, None
    finally:
        conn.close()


def get_rsvp(pass_code: str, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = connect_db(db_path)
    try:
        row = conn.execute(
            """
            SELECT r.*, e.title AS event_title, e.date AS event_date, e.time AS event_time,
                   e.block AS event_block, e.venue_details AS event_venue
            FROM rsvps r
            JOIN events e ON e.id = r.event_id
            WHERE r.pass_code = ?
            """,
            (pass_code,),
        ).fetchone()
        if not row:
            return None
        return {
            "passCode": row["pass_code"],
            "eventId": row["event_id"],
            "eventTitle": row["event_title"],
            "date": row["event_date"],
            "time": row["event_time"],
            "block": row["event_block"],
            "venueDetails": row["event_venue"],
            "studentName": row["student_name"],
            "studentId": row["student_id"],
            "clan": row["clan"],
            "clanPoints": int(row["clan_points"]),
            "issuedAt": row["issued_at"],
            "checkedIn": bool(row["checked_in"]),
            "checkedInAt": row["checked_in_at"],
        }
    finally:
        conn.close()


def list_rsvps(limit: int = 100, db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            """
            SELECT r.*, e.title AS event_title, e.block AS event_block, e.date AS event_date
            FROM rsvps r
            JOIN events e ON e.id = r.event_id
            ORDER BY r.issued_at DESC, r.pass_code DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [
            {
                "passCode": r["pass_code"],
                "eventId": r["event_id"],
                "eventTitle": r["event_title"],
                "block": r["event_block"],
                "date": r["event_date"],
                "studentName": r["student_name"],
                "studentId": r["student_id"],
                "clan": r["clan"],
                "clanPoints": int(r["clan_points"]),
                "issuedAt": r["issued_at"],
                "checkedIn": bool(r["checked_in"]),
                "checkedInAt": r["checked_in_at"],
            }
            for r in rows
        ]
    finally:
        conn.close()


def check_in_rsvp(pass_code: str, checked_by: str, db_path: Path | None = None) -> tuple[str, dict[str, Any] | None]:
    """Atomically verify an E-Pass and award Clan points exactly once.

    Returns a tuple of (status_code, rsvp_dict) where status_code is one of:
    'checked_in', 'already_checked_in', 'not_found'.
    """
    conn = connect_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """
            SELECT r.*, e.title AS event_title
            FROM rsvps r
            JOIN events e ON e.id = r.event_id
            WHERE r.pass_code = ?
            """,
            (pass_code,),
        ).fetchone()
        if not row:
            conn.rollback()
            return "not_found", None

        ts = now_str()
        cur = conn.execute(
            "UPDATE rsvps SET checked_in = 1, checked_in_at = ? WHERE pass_code = ? AND checked_in = 0",
            (ts, pass_code),
        )
        if cur.rowcount == 0:
            conn.rollback()
            return "already_checked_in", get_rsvp(pass_code, db_path)

        pts = int(row["clan_points"])
        conn.execute(
            "UPDATE clans SET bonus_points = bonus_points + ? WHERE name = ?",
            (pts, row["clan"]),
        )
        conn.execute(
            """
            INSERT INTO clan_point_log (clan_name, delta, reason, awarded_by, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                row["clan"],
                pts,
                f"Check-in: {row['event_title'][:70]} ({row['pass_code']})",
                checked_by[:80],
                ts,
            ),
        )
        conn.commit()
        return "checked_in", get_rsvp(pass_code, db_path)
    finally:
        conn.close()


# ---------- Tickets & Grievance Updates ----------

def list_tickets(db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect_db(db_path)
    try:
        ticket_rows = conn.execute("SELECT * FROM tickets ORDER BY updated_at DESC, id DESC").fetchall()
        update_rows = conn.execute("SELECT * FROM ticket_updates ORDER BY id ASC").fetchall()
        updates_map: dict[str, list[dict[str, Any]]] = {}
        for u in update_rows:
            updates_map.setdefault(u["ticket_id"], []).append(
                {
                    "id": str(u["id"]),
                    "author": u["author"],
                    "text": u["text"],
                    "timestamp": u["timestamp"],
                    "isOfficial": bool(u["is_official"]),
                }
            )
        return [_ticket_row_to_dict(t, updates_map.get(t["id"], [])) for t in ticket_rows]
    finally:
        conn.close()


def get_ticket(ticket_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = connect_db(db_path)
    try:
        t = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not t:
            return None
        update_rows = conn.execute(
            "SELECT * FROM ticket_updates WHERE ticket_id = ? ORDER BY id ASC", (ticket_id,)
        ).fetchall()
        updates = [
            {
                "id": str(u["id"]),
                "author": u["author"],
                "text": u["text"],
                "timestamp": u["timestamp"],
                "isOfficial": bool(u["is_official"]),
            }
            for u in update_rows
        ]
        return _ticket_row_to_dict(t, updates)
    finally:
        conn.close()


def create_ticket(ticket: dict[str, Any], db_path: Path | None = None) -> str:
    """Insert a ticket and its initial timeline entry; returns assigned ticket ID."""
    conn = connect_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        ticket_id = f"TKT-{1043 + count}"
        while conn.execute("SELECT 1 FROM tickets WHERE id = ?", (ticket_id,)).fetchone():
            count += 1
            ticket_id = f"TKT-{1043 + count}"

        ts = now_str()
        conn.execute(
            """
            INSERT INTO tickets (
                id, title, description, category, priority, status, user_id,
                student_name, student_id, student_email, department_assigned,
                resolution_notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'Open', ?, ?, ?, ?, ?, '', ?, ?)
            """,
            (
                ticket_id,
                ticket["title"],
                ticket["description"],
                ticket["category"],
                ticket["priority"],
                ticket.get("user_id"),
                ticket["studentName"],
                ticket["studentId"],
                ticket["studentEmail"],
                ticket["departmentAssigned"],
                ts,
                ts,
            ),
        )
        conn.execute(
            """
            INSERT INTO ticket_updates (ticket_id, author, text, timestamp, is_official)
            VALUES (?, ?, 'Ticket submitted via the Manav Rachna University Helpdesk Portal.', ?, 0)
            """,
            (ticket_id, ticket["studentName"], ts),
        )
        conn.commit()
        return ticket_id
    finally:
        conn.close()


def add_ticket_update(
    ticket_id: str,
    author: str,
    text: str = "",
    new_status: str | None = None,
    is_official: bool = False,
    resolution_notes: str | None = None,
    db_path: Path | None = None,
) -> bool:
    conn = connect_db(db_path)
    try:
        row = conn.execute("SELECT status FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not row:
            return False
        ts = now_str()
        if new_status and new_status != row["status"]:
            conn.execute(
                "UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, ts, ticket_id),
            )
        if resolution_notes is not None:
            conn.execute(
                "UPDATE tickets SET resolution_notes = ?, updated_at = ? WHERE id = ?",
                (resolution_notes.strip()[:600], ts, ticket_id),
            )
        if text.strip():
            conn.execute(
                """
                INSERT INTO ticket_updates (ticket_id, author, text, timestamp, is_official)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ticket_id, author.strip()[:100], text.strip()[:1000], ts, 1 if is_official else 0),
            )
            conn.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (ts, ticket_id))
        conn.commit()
        return True
    finally:
        conn.close()


# ---------- SOS Alerts ----------

def create_sos_alert(location: str, reported_by: str = "Anonymous", db_path: Path | None = None) -> str:
    alert_id = f"SOS-{datetime.now().strftime('%Y%m%d%H%M%S')}-{secrets.randbelow(900) + 100}"
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO sos_alerts (id, location, reported_by, status, timestamp)
            VALUES (?, ?, ?, 'Active', ?)
            """,
            (alert_id, location.strip()[:160] or "Campus Area", reported_by[:80], now_str("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        return alert_id
    finally:
        conn.close()


def list_sos_alerts(limit: int = 30, db_path: Path | None = None) -> list[dict[str, Any]]:
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM sos_alerts ORDER BY timestamp DESC, id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_sos_status(alert_id: str, status: str, db_path: Path | None = None) -> bool:
    if status not in {"Active", "Acknowledged", "Resolved"}:
        return False
    conn = connect_db(db_path)
    try:
        cur = conn.execute("UPDATE sos_alerts SET status = ? WHERE id = ?", (status, alert_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ---------- Persistent AI Chat History (avoids 4 KB cookie overflow) ----------

def get_chat_history(session_key: str, limit: int = 30, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return recent chat turns stored in SQLite for the given session key."""
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            """
            SELECT role, text, timestamp, sources_json, is_error
            FROM chat_messages
            WHERE session_key = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_key[:120], int(limit)),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in reversed(rows):
            try:
                sources = json.loads(r["sources_json"] or "[]")
            except json.JSONDecodeError:
                sources = []
            msg: dict[str, Any] = {
                "role": r["role"],
                "text": r["text"],
                "timestamp": r["timestamp"],
                "sources": sources,
            }
            if r["is_error"]:
                msg["is_error"] = True
            out.append(msg)
        return out
    finally:
        conn.close()


def append_chat_message(
    session_key: str,
    role: str,
    text: str,
    timestamp: str,
    sources: list[str] | None = None,
    is_error: bool = False,
    db_path: Path | None = None,
) -> None:
    """Persist one chat turn in SQLite and trim very old turns per session."""
    if role not in {"user", "model"}:
        return
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO chat_messages (session_key, role, text, timestamp, sources_json, is_error)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session_key[:120],
                role,
                text[:4000],
                timestamp[:40],
                json.dumps(sources or [], ensure_ascii=False),
                1 if is_error else 0,
            ),
        )
        conn.execute(
            """
            DELETE FROM chat_messages
            WHERE session_key = ? AND id NOT IN (
                SELECT id FROM chat_messages WHERE session_key = ? ORDER BY id DESC LIMIT 40
            )
            """,
            (session_key[:120], session_key[:120]),
        )
        conn.commit()
    finally:
        conn.close()


def clear_chat_history(session_key: str, db_path: Path | None = None) -> None:
    conn = connect_db(db_path)
    try:
        conn.execute("DELETE FROM chat_messages WHERE session_key = ?", (session_key[:120],))
        conn.commit()
    finally:
        conn.close()
