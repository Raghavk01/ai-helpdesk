"""Automatic official web event fetcher for Manav Rachna University (MRU).

Uses only the Python standard library (``urllib``, ``html.parser``,
``xml.etree.ElementTree``, ``json``, ``re``) and restricts all outbound HTTPS
requests strictly to official Manav Rachna University domains.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser
from typing import Any

# Strict domain & URL allowlist (prevents untrusted/SSRF requests)
ALLOWED_HOSTS = frozenset({"manavrachna.edu.in", "www.manavrachna.edu.in"})

OFFICIAL_MRU_FEEDS: tuple[str, ...] = (
    "https://manavrachna.edu.in/university/events/",
    "https://manavrachna.edu.in/university/news/",
    "https://manavrachna.edu.in/feed/",
    "https://manavrachna.edu.in/",
)

MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB cap per page
REQUEST_TIMEOUT_SECS = 10

EVENT_KEYWORDS = (
    "event", "hackathon", "hackmor", "innoskill", "resurrection", "symposium",
    "conference", "workshop", "seminar", "conclave", "webinar", "summit",
    "competition", "moot", "fest", "expo", "lecture", "tournament", "championship",
    "utkrisht", "convocation", "hustle", "fdp", "bootcamp", "challenge",
)

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def is_allowed_mru_url(url: str) -> bool:
    """Allow only HTTPS URLs pointing to official Manav Rachna University hosts."""
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.netloc.lower() in ALLOWED_HOSTS


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block HTTP redirects that escape the official MRU domain allowlist."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        if not is_allowed_mru_url(newurl):
            raise urllib.error.URLError(f"Blocked redirect outside allowlist: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_official_page(url: str) -> tuple[str | None, str | None]:
    """Fetch HTTPS text content strictly from an allowlisted MRU URL."""
    if not is_allowed_mru_url(url):
        return None, "URL is not on the official Manav Rachna domain allowlist."
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MRU-Student-Portal-EventSync/1.0 (+https://manavrachna.edu.in)",
            "Accept": "text/html,application/rss+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    opener = urllib.request.build_opener(_AllowlistedRedirectHandler)
    try:
        with opener.open(req, timeout=REQUEST_TIMEOUT_SECS) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES)
            charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace"), None
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code} from {url}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f"Network error fetching {url}: {exc}"


# ---------- Parsing Helpers ----------

def clean_text(text: str, max_len: int = 240) -> str:
    """Strip HTML tags and collapse whitespace safely."""
    no_tags = re.sub(r"<[^>]+>", " ", text or "")
    collapsed = re.sub(r"\s+", " ", no_tags).strip()
    return collapsed[:max_len]


def extract_date_iso(text: str) -> str | None:
    """Extract an ISO YYYY-MM-DD date from common announcement text patterns."""
    if not text:
        return None

    # Pattern 1: 2026-11-15
    m = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b", text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

    # Pattern 2: 15 November 2026 or 15th Nov 2026
    m = re.search(
        r"\b([0-3]?\d)(?:st|nd|rd|th)?\s+"
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
        r"[,]?\s+(20\d{2})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        day = int(m.group(1))
        month = MONTH_MAP.get(m.group(2).lower(), 0)
        year = int(m.group(3))
        if 1 <= day <= 31 and 1 <= month <= 12:
            return f"{year:04d}-{month:02d}-{day:02d}"

    # Pattern 3: November 15, 2026
    m = re.search(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
        r"\s+([0-3]?\d)(?:st|nd|rd|th)?[,]?\s+(20\d{2})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        month = MONTH_MAP.get(m.group(1).lower(), 0)
        day = int(m.group(2))
        year = int(m.group(3))
        if 1 <= day <= 31 and 1 <= month <= 12:
            return f"{year:04d}-{month:02d}-{day:02d}"

    # Pattern 4: 15/11/2026 or 15-11-2026
    m = re.search(r"\b([0-3]?\d)[/\-](0?[1-9]|1[0-2])[/\-](20\d{2})\b", text)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= day <= 31 and 1 <= month <= 12:
            return f"{year:04d}-{month:02d}-{day:02d}"

    return None


def infer_block(text: str) -> str:
    """Map an announcement text or venue string to MRU Blocks A through S."""
    m = re.search(r"\bBlock\s*[-–]?\s*([ABCEFGHIJKLMNQ])\b", text, re.IGNORECASE)
    if m:
        return f"Block {m.group(1).upper()}"
    lower = text.lower()
    if any(w in lower for w in ("auditorium", "convocation", "samvaad")):
        return "Block M"
    if any(w in lower for w in ("library", "o.p. bhalla", "o p bhalla")):
        return "Block H"
    if any(w in lower for w in ("moot", "law")):
        return "Block K"
    if any(w in lower for w in ("mriic", "fablab", "incubation", "startup")):
        return "Block I"
    if any(w in lower for w in ("shooting", "sports", "cricket", "utkrisht", "badminton")):
        return "Block Q"
    if any(w in lower for w in ("hackathon", "hackmor", "icass", "ai ", "cloud", "computing", "cse", "cst")):
        return "Block I"
    if any(w in lower for w in ("amphitheatre", "lawn", "hustle")):
        return "Block C"
    if any(w in lower for w in ("peace hall", "vivekananda", "conclave")):
        return "Block E"
    if any(w in lower for w in ("dsw", "clan", "cultural", "resurrection")):
        return "Block J"
    return "Block A"


def infer_category(text: str) -> str:
    """Classify a discovered event into one of the portal's standard categories."""
    lower = text.lower()
    if any(w in lower for w in ("hack", "coding", "ai", "iot", "robotics", "tech", "innoskill", "icass")):
        return "Technical & Hackathon"
    if any(w in lower for w in ("workshop", "bootcamp", "fdp", "masterclass", "training")):
        return "Workshop & Masterclass"
    if any(w in lower for w in ("sport", "shooting", "cricket", "football", "tournament", "utkrisht")):
        return "Sports & Athletics"
    if any(w in lower for w in ("clan", "rolling cup")):
        return "Clan Competition"
    if any(w in lower for w in ("fest", "resurrection", "dance", "music", "cultural", "hustle")):
        return "Cultural & Arts"
    return "Academic & Symposium"


def make_event_record(
    title: str,
    source_url: str,
    date_str: str | None = None,
    venue: str = "",
    description: str = "",
) -> dict[str, Any]:
    """Normalize a scraped/feed announcement into the SQLite event schema."""
    clean_title = clean_text(title, 140)
    combined = f"{clean_title} {venue} {description}"
    block = infer_block(combined)
    parsed_date = date_str or extract_date_iso(combined) or datetime.now().strftime("%Y-%m-%d")
    safe_source = source_url if is_allowed_mru_url(source_url) else "https://manavrachna.edu.in/"
    digest = hashlib.sha256(f"{clean_title.lower()}::{safe_source}".encode("utf-8")).hexdigest()[:10].upper()

    return {
        "id": f"EVT-WEB-{digest}",
        "title": clean_title,
        "subtitle": "Auto-synced from official Manav Rachna University announcement",
        "category": infer_category(combined),
        "date": parsed_date,
        "time": "See Official Notice",
        "block": block,
        "venueDetails": clean_text(venue, 140) or f"{block} · Manav Rachna University Campus (See Notice)",
        "organizer": "Manav Rachna University (Official Web Announcement)",
        "facultyCoordinator": {
            "name": "Department Coordinator",
            "designation": "Listed on official notice",
            "contact": "info@mru.edu.in",
        },
        "studentCoordinator": {
            "name": "DSW Helpdesk",
            "clanOrBranch": "Block J Student Activity Centre",
            "contact": "(0129) 4259-251",
        },
        "description": clean_text(description, 560)
        or "Official campus event announcement fetched from manavrachna.edu.in.",
        "highlights": [
            "Automatically synced from official MRU web source",
            "Verify final schedule & entry rules on the official link",
        ],
        "registrationStatus": "Open",
        "approvalStatus": "approved",
        "capacity": 200,
        "registeredCount": 0,
        "clanPointsAwarded": 250,
        "entryFee": "See Official Notice",
        "sourceType": "web_feed",
        "sourceUrl": safe_source,
    }


def _extract_json_ld_events(html: str, page_url: str) -> list[dict[str, Any]]:
    """Extract Schema.org Event objects embedded in JSON-LD script tags."""
    found: list[dict[str, Any]] = []
    pattern = re.compile(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.IGNORECASE | re.DOTALL,
    )
    for raw_block in pattern.findall(html):
        try:
            payload = json.loads(raw_block.strip())
        except json.JSONDecodeError:
            continue
        nodes = payload if isinstance(payload, list) else [payload]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            candidates = graph if isinstance(graph, list) else [node]
            for item in candidates:
                if not isinstance(item, dict):
                    continue
                item_type = item.get("@type", "")
                if item_type == "Event" or (isinstance(item_type, list) and "Event" in item_type):
                    title = str(item.get("name", "")).strip()
                    if len(title) < 8:
                        continue
                    loc = item.get("location")
                    venue = ""
                    if isinstance(loc, dict):
                        venue = str(loc.get("name") or "")
                    elif isinstance(loc, str):
                        venue = loc
                    start_date = extract_date_iso(str(item.get("startDate", "")))
                    url = str(item.get("url") or page_url)
                    found.append(
                        make_event_record(
                            title=title,
                            source_url=url,
                            date_str=start_date,
                            venue=venue,
                            description=str(item.get("description") or ""),
                        )
                    )
    return found


def _extract_rss_events(xml_text: str, feed_url: str) -> list[dict[str, Any]]:
    """Extract event-related items from an RSS/Atom XML feed."""
    if "<rss" not in xml_text[:500].lower() and "<feed" not in xml_text[:500].lower():
        return []
    found: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for item in items[:30]:
        title = item.findtext("title") or item.findtext("{http://www.w3.org/2005/Atom}title") or ""
        desc = (
            item.findtext("description")
            or item.findtext("{http://www.w3.org/2005/Atom}summary")
            or ""
        )
        pub = (
            item.findtext("pubDate")
            or item.findtext("{http://www.w3.org/2005/Atom}updated")
            or ""
        )
        link = item.findtext("link") or feed_url
        combined = f"{title} {desc}".lower()
        if len(clean_text(title)) >= 10 and any(k in combined for k in EVENT_KEYWORDS):
            found.append(
                make_event_record(
                    title=title,
                    source_url=link.strip(),
                    date_str=extract_date_iso(f"{title} {desc} {pub}"),
                    description=desc,
                )
            )
    return found


class _MRUHtmlEventParser(HTMLParser):
    """Lightweight stdlib HTML parser extracting event-like links and headings."""

    def __init__(self) -> None:
        super().__init__()
        self._current_href: str | None = None
        self._buffer: list[str] = []
        self._in_tag: bool = False
        self.candidates: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            attr_dict = dict(attrs)
            href = attr_dict.get("href")
            if href:
                self._current_href = href
                self._buffer = []
                self._in_tag = True

    def handle_data(self, data: str) -> None:
        if self._in_tag:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_tag:
            text = clean_text(" ".join(self._buffer), 160)
            if self._current_href and len(text) >= 16:
                self.candidates.append((text, self._current_href))
            self._current_href = None
            self._buffer = []
            self._in_tag = False


def parse_events_from_content(content: str, source_url: str) -> list[dict[str, Any]]:
    """Parse MRU event announcements using JSON-LD, RSS/Atom, and HTML fallbacks."""
    events: list[dict[str, Any]] = []
    events.extend(_extract_rss_events(content, source_url))
    events.extend(_extract_json_ld_events(content, source_url))

    if not events:
        parser = _MRUHtmlEventParser()
        try:
            parser.feed(content)
        except Exception:
            pass
        seen_titles: set[str] = set()
        for text, href in parser.candidates:
            lower = text.lower()
            if not any(k in lower for k in EVENT_KEYWORDS):
                continue
            if lower in seen_titles:
                continue
            seen_titles.add(lower)
            resolved = urllib.parse.urljoin(source_url, href)
            if not is_allowed_mru_url(resolved):
                resolved = source_url
            events.append(make_event_record(title=text, source_url=resolved))
            if len(events) >= 12:
                break

    # Deduplicate by event ID while preserving order
    unique: dict[str, dict[str, Any]] = {}
    for evt in events:
        unique.setdefault(evt["id"], evt)
    return list(unique.values())


def sync_official_mru_events(db_module: Any, db_path: Any = None) -> dict[str, Any]:
    """Fetch official MRU pages, upsert discovered events into SQLite, and log results."""
    discovered: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    sources_ok = 0

    for url in OFFICIAL_MRU_FEEDS:
        body, err = fetch_official_page(url)
        if err or not body:
            if err:
                errors.append(err)
            continue
        sources_ok += 1
        for evt in parse_events_from_content(body, url):
            discovered.setdefault(evt["id"], evt)

    added = 0
    for evt in discovered.values():
        if db_module.upsert_web_event(evt, db_path=db_path):
            added += 1

    if sources_ok == 0:
        status = "error"
        message = (
            "Could not reach manavrachna.edu.in from this machine/network. "
            + (errors[0] if errors else "Check internet connectivity and retry.")
        )
    elif errors:
        status = "partial"
        message = (
            f"Checked {sources_ok}/{len(OFFICIAL_MRU_FEEDS)} official MRU feeds: "
            f"{len(discovered)} event notice(s) found, {added} newly added."
        )
    else:
        status = "ok"
        message = (
            f"Synced {sources_ok} official MRU feeds: "
            f"{len(discovered)} event notice(s) found, {added} newly added."
        )

    db_module.record_sync_log(
        source="manavrachna.edu.in",
        status=status,
        events_seen=len(discovered),
        events_added=added,
        message=message,
        db_path=db_path,
    )
    return {
        "status": status,
        "events_seen": len(discovered),
        "events_added": added,
        "message": message,
        "errors": errors,
    }
