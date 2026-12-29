"""Automated tests for the pure-Python Manav Rachna University (MRU) Portal.

Runs database, security, attendance/CGPA math, SVG analytics, and QR matrix
tests using only the Python standard library. Full HTTP Flask route tests run
automatically whenever Flask is installed in the active environment.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import analytics  # noqa: E402
import database as db  # noqa: E402

try:
    import flask  # noqa: F401
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False


class TestDatabaseAndAnalytics(unittest.TestCase):
    """Pure-Python stdlib tests verifying SQLite schema, auth, check-in & charts."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "test_mru.db"
        self._old_env = os.environ.get("MRU_DB_PATH")
        self._old_admin_pw = os.environ.get("MRU_ADMIN_PASSWORD")
        os.environ.pop("MRU_ADMIN_PASSWORD", None)
        os.environ["MRU_DB_PATH"] = str(self.db_path)
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        if self._old_env is None:
            os.environ.pop("MRU_DB_PATH", None)
        else:
            os.environ["MRU_DB_PATH"] = self._old_env
        if self._old_admin_pw is None:
            os.environ.pop("MRU_ADMIN_PASSWORD", None)
        else:
            os.environ["MRU_ADMIN_PASSWORD"] = self._old_admin_pw
        self._tmpdir.cleanup()

    def test_seed_loads_blocks_events_clans_and_tickets(self) -> None:
        self.assertEqual(len(db.list_events()), 10)
        self.assertEqual(len(db.list_clans()), 4)
        self.assertEqual(len(db.list_tickets()), 4)

    def test_admin_claim_hashes_password_and_locks(self) -> None:
        self.assertFalse(db.has_admin_account(self.db_path))
        ok, _ = db.claim_initial_admin("admin", "DSW Admin", "StrongPass!2026", self.db_path)
        self.assertTrue(ok)
        self.assertTrue(db.has_admin_account(self.db_path))

        # Second claim must fail cleanly
        ok2, _ = db.claim_initial_admin("admin2", "Rogue", "AnotherPass!99", self.db_path)
        self.assertFalse(ok2)

        user = db.authenticate_user("admin", "StrongPass!2026", self.db_path)
        self.assertIsNotNone(user)
        self.assertEqual(user["role"], "admin")
        self.assertIsNone(db.authenticate_user("admin", "wrong-password", self.db_path))

    def test_student_registration_and_duplicate_block(self) -> None:
        ok, _ = db.create_user(
            username="aarav_mru",
            full_name="Aarav Sharma",
            password="mypassword123",
            role="student",
            student_id="2024MRUCS0101",
            email="aarav@mru.edu.in",
            clan="Air Falcons",
            db_path=self.db_path,
        )
        self.assertTrue(ok)
        dup_ok, _ = db.create_user("aarav_mru", "Dup", "mypassword123", db_path=self.db_path)
        self.assertFalse(dup_ok)

        student = db.authenticate_user("aarav_mru", "mypassword123", self.db_path)
        self.assertIsNotNone(student)
        self.assertEqual(student["clan"], "Air Falcons")

    def test_idempotent_rsvp_checkin_awards_clan_points_once(self) -> None:
        clans_before = {c["name"]: c["points"] for c in db.list_clans(self.db_path)}
        rsvp = db.create_rsvp(
            event_id="EVT-MRU-101",
            student_name="Riya Verma",
            student_id="2024MRUCS0555",
            clan="Water Sharks",
            db_path=self.db_path,
        )
        self.assertIsNotNone(rsvp)
        pass_code = rsvp["passCode"]
        pts = rsvp["clanPoints"]

        status1, checked1 = db.check_in_rsvp(pass_code, "DSW Admin", self.db_path)
        self.assertEqual(status1, "checked_in")
        self.assertTrue(checked1["checkedIn"])

        # Re-scanning the same pass must NOT double-count Clan points
        status2, _ = db.check_in_rsvp(pass_code, "DSW Admin", self.db_path)
        self.assertEqual(status2, "already_checked_in")

        clans_after = {c["name"]: c["points"] for c in db.list_clans(self.db_path)}
        self.assertEqual(clans_after["Water Sharks"], clans_before["Water Sharks"] + pts)

        logs = db.list_clan_point_log(limit=5, db_path=self.db_path)
        self.assertEqual(len(logs), 1)
        self.assertIn(pass_code, logs[0]["reason"])

    def test_event_approval_workflow(self) -> None:
        db.create_event(
            {
                "id": "EVT-TEST-001",
                "title": "Test Robotics Demo",
                "category": "Technical & Hackathon",
                "date": "2026-11-20",
                "time": "10:00 AM",
                "block": "Block B",
                "venueDetails": "Block B · Lab 101",
                "organizer": "Robotics Society",
                "description": "Student-proposed demo",
                "approvalStatus": "pending",
            },
            db_path=self.db_path,
        )
        self.assertEqual(len(db.list_events(include_unapproved=False, db_path=self.db_path)), 10)
        self.assertEqual(len(db.list_events(include_unapproved=True, db_path=self.db_path)), 11)
        self.assertTrue(db.set_event_approval("EVT-TEST-001", "approved", self.db_path))
        self.assertEqual(len(db.list_events(include_unapproved=False, db_path=self.db_path)), 11)

    def test_ticket_creation_and_sql_injection_safety(self) -> None:
        malicious_title = "Wifi issue'); DROP TABLE tickets; --"
        tkt_id = db.create_ticket(
            {
                "title": malicious_title,
                "description": "Cannot connect in Block I",
                "category": "IT Services",
                "priority": "High",
                "studentName": "Priya",
                "studentId": "2024MRUIT100",
                "studentEmail": "priya@mru.edu.in",
                "departmentAssigned": "Central IT Network Hub (Block H, Lower Level)",
            },
            db_path=self.db_path,
        )
        fetched = db.get_ticket(tkt_id, self.db_path)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["title"], malicious_title)
        self.assertEqual(len(db.list_tickets(self.db_path)), 5)

    def test_svg_charts_escape_html_and_qr_matrix_renders(self) -> None:
        svg = analytics.build_horizontal_bar_svg([("<script>alert(1)</script>", 5, "#c43a3a")])
        self.assertIn("<svg", svg)
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)

        qr_svg, _ = analytics.generate_pass_qr_svg("http://localhost:5000/verify/MRU-PASS-123456")
        self.assertIn("<svg", qr_svg)

        result = analytics.compute_admin_analytics(
            db.list_events(include_unapproved=True, db_path=self.db_path),
            db.list_tickets(self.db_path),
            db.list_clans(self.db_path),
            [],
            [],
        )
        self.assertEqual(result["kpis"]["approved_events"], 10)
        self.assertIn("clan_standings", result["charts"])

    def test_event_sync_allowlist_parsers_and_deduplication(self) -> None:
        import event_sync

        # Strict domain allowlist (SSRF guard)
        self.assertTrue(event_sync.is_allowed_mru_url("https://manavrachna.edu.in/university/events/"))
        self.assertFalse(event_sync.is_allowed_mru_url("http://manavrachna.edu.in/"))
        self.assertFalse(event_sync.is_allowed_mru_url("http://127.0.0.1:5000/admin"))
        self.assertFalse(event_sync.is_allowed_mru_url("https://evil.example.com/events"))

        # JSON-LD extraction
        html_ld = (
            '<script type="application/ld+json">'
            '{"@type":"Event","name":"HACKMoR 2026 National Hackathon",'
            '"startDate":"2026-12-10","location":{"name":"Block I AI Lab"},'
            '"description":"24-hour coding event","url":"https://manavrachna.edu.in/events/hackmor"}'
            "</script>"
        )
        parsed = event_sync.parse_events_from_content(html_ld, "https://manavrachna.edu.in/university/events/")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["date"], "2026-12-10")
        self.assertEqual(parsed[0]["block"], "Block I")
        self.assertEqual(parsed[0]["category"], "Technical & Hackathon")

        # RSS XML extraction
        rss = (
            '<rss version="2.0"><channel><item>'
            "<title>MRU Annual Convocation Conclave 2026</title>"
            "<description>Main Auditorium Block M ceremony on 18 December 2026</description>"
            "<link>https://manavrachna.edu.in/news/convocation-2026</link>"
            "</item></channel></rss>"
        )
        rss_events = event_sync.parse_events_from_content(rss, "https://manavrachna.edu.in/feed/")
        self.assertEqual(len(rss_events), 1)
        self.assertEqual(rss_events[0]["date"], "2026-12-18")
        self.assertEqual(rss_events[0]["block"], "Block M")

        # Idempotent SQLite upsert (never duplicates on re-sync)
        self.assertTrue(db.upsert_web_event(parsed[0], db_path=self.db_path))
        self.assertFalse(db.upsert_web_event(parsed[0], db_path=self.db_path))
        db.record_sync_log("manavrachna.edu.in", "ok", 1, 1, "Test sync", db_path=self.db_path)
        self.assertEqual(db.get_last_sync_log(self.db_path)["events_added"], 1)


@unittest.skipUnless(HAS_FLASK, "Flask not installed in this environment")
class TestFlaskRoutes(unittest.TestCase):
    """End-to-end HTTP route tests run locally via Flask test_client()."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        os.environ["MRU_DB_PATH"] = str(Path(self._tmpdir.name) / "http_mru.db")
        os.environ.pop("MRU_ADMIN_PASSWORD", None)
        import importlib
        import app as mru_app

        importlib.reload(mru_app)
        self.app_module = mru_app
        self.app = mru_app.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_public_pages_return_200(self) -> None:
        for route in ("/", "/events", "/tickets", "/ai-desk", "/map", "/kb", "/gpa", "/directory", "/login", "/admin/login"):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f"Failed route {route}")

    def test_admin_route_and_tickets_api_require_auth(self) -> None:
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.get("/api/tickets").status_code, 401)

    def test_attendance_and_gpa_apis(self) -> None:
        att = self.client.get("/api/attendance?total=40&attended=28").get_json()
        self.assertFalse(att["eligible"])
        self.assertEqual(att["needed_for_75"], 8)

        gpa = self.client.post(
            "/api/gpa",
            json={
                "prior_credits": 0,
                "prior_cgpa": 0,
                "target_cgpa": 9.0,
                "courses": [{"code": "CS101", "credits": 4, "grade": "O"}],
            },
        ).get_json()
        self.assertAlmostEqual(gpa["term_gpa"], 10.0)

    def test_admin_setup_login_and_csv_export_protection(self) -> None:
        resp = self.client.post(
            "/admin/setup",
            data={
                "username": "admin",
                "full_name": "DSW Lead",
                "password": "StrongAdminPassword1!",
                "confirm_password": "StrongAdminPassword1!",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Admin Portal", resp.data)
        self.assertEqual(self.client.get("/api/tickets").status_code, 200)
        csv_resp = self.client.get("/admin/export/events.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.content_type)

        logout_resp = self.client.post("/logout", follow_redirects=False)
        self.assertEqual(logout_resp.status_code, 302)
        self.assertIn("/admin/login", logout_resp.headers.get("Location", ""))
        self.assertEqual(self.client.get("/api/tickets").status_code, 401)


if __name__ == "__main__":
    unittest.main()
