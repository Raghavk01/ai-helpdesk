"""Pure-Python SVG chart and QR/verification-matrix generators for MRU Portal.

Generates crisp, zero-JavaScript inline SVGs using only the Python standard
library. If the optional ``qrcode`` package is installed locally, real
camera-scannable QR code SVGs are produced automatically for event E-Passes.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any
from xml.sax.saxutils import escape

try:
    import qrcode
    import qrcode.image.svg
except ImportError:  # pragma: no cover - optional dependency
    qrcode = None


def build_horizontal_bar_svg(
    items: list[tuple[str, int, str]],
    width: int = 520,
    empty_label: str = "No records yet",
) -> str:
    """Render an accessible horizontal bar chart as inline SVG."""
    if not items:
        return (
            f'<svg viewBox="0 0 {width} 80" width="100%" role="img" '
            'aria-label="Empty chart" xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{width // 2}" y="44" text-anchor="middle" '
            'font-family="Space Mono, monospace" font-size="11" fill="#666">'
            f"{escape(empty_label)}</text></svg>"
        )

    max_val = max(max(v for _, v, _ in items), 1)
    row_h = 34
    top_pad = 12
    bottom_pad = 12
    height = top_pad + len(items) * row_h + bottom_pad
    label_w = 152
    value_w = 60
    bar_max_w = max(80, width - label_w - value_w - 20)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        'xmlns="http://www.w3.org/2000/svg">'
    ]

    for idx, (label, val, color) in enumerate(items):
        y = top_pad + idx * row_h
        safe_label = escape(label[:22])
        bar_w = max(4, int((val / max_val) * bar_max_w)) if val > 0 else 0
        parts.append(
            f'<text x="0" y="{y + 17}" font-family="Space Mono, monospace" '
            f'font-size="10.5" fill="#1a1a1a">{safe_label}</text>'
        )
        parts.append(
            f'<rect x="{label_w}" y="{y + 5}" width="{bar_max_w}" height="16" '
            'fill="#f2efe8" />'
        )
        if bar_w > 0:
            parts.append(
                f'<rect x="{label_w}" y="{y + 5}" width="{bar_w}" height="16" '
                f'fill="{escape(color)}" />'
            )
        parts.append(
            f'<text x="{label_w + bar_max_w + 10}" y="{y + 17}" '
            'font-family="Space Mono, monospace" font-size="10.5" font-weight="700" '
            f'fill="#1a1a1a">{val:,}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def compute_admin_analytics(
    events: list[dict[str, Any]],
    tickets: list[dict[str, Any]],
    clans: list[dict[str, Any]],
    rsvps: list[dict[str, Any]],
    sos_alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute KPI summaries and pure-Python SVG charts for the Admin Portal."""
    approved_events = [e for e in events if e.get("approvalStatus") == "approved"]
    pending_events = [e for e in events if e.get("approvalStatus") == "pending"]

    total_capacity = sum(int(e.get("capacity", 0)) for e in approved_events)
    total_registered = sum(int(e.get("registeredCount", 0)) for e in approved_events)
    fill_rate = (total_registered / total_capacity * 100.0) if total_capacity > 0 else 0.0

    checked_in_count = sum(1 for r in rsvps if r.get("checkedIn"))
    active_sos_count = sum(1 for s in sos_alerts if s.get("status") == "Active")

    # Events by Block chart
    block_counts = Counter(e.get("block", "Unknown") for e in approved_events)
    block_items = [
        (blk, cnt, "#c43a3a" if idx == 0 else "#1a1a1a")
        for idx, (blk, cnt) in enumerate(block_counts.most_common(8))
    ]

    # Tickets by Status chart
    status_palette = {
        "Open": "#c43a3a",
        "In Progress": "#a37d58",
        "Escalated": "#991b1b",
        "Resolved": "#15803d",
        "Closed": "#475569",
    }
    status_counts = Counter(t.get("status", "Open") for t in tickets)
    status_items = [
        (st, status_counts.get(st, 0), status_palette[st])
        for st in ("Open", "In Progress", "Escalated", "Resolved", "Closed")
    ]

    # Tickets by Category chart
    cat_counts = Counter(t.get("category", "Academic") for t in tickets)
    cat_items = [(cat, cnt, "#1a1a1a") for cat, cnt in cat_counts.most_common()]

    # Live Clan Leaderboard chart
    clan_items = [
        (c["name"], int(c["points"]), c.get("textColor", "#1a1a1a"))
        for c in clans
    ]

    return {
        "kpis": {
            "approved_events": len(approved_events),
            "pending_events": len(pending_events),
            "total_tickets": len(tickets),
            "open_tickets": status_counts.get("Open", 0) + status_counts.get("Escalated", 0),
            "total_rsvps": len(rsvps),
            "checked_in": checked_in_count,
            "fill_rate": round(fill_rate, 1),
            "active_sos": active_sos_count,
        },
        "charts": {
            "events_by_block": build_horizontal_bar_svg(block_items, empty_label="No approved events"),
            "tickets_by_status": build_horizontal_bar_svg(status_items, empty_label="No tickets filed"),
            "tickets_by_category": build_horizontal_bar_svg(cat_items, empty_label="No categories yet"),
            "clan_standings": build_horizontal_bar_svg(clan_items, empty_label="No clans configured"),
        },
    }


def generate_pass_qr_svg(payload: str, size: int = 164) -> tuple[str, bool]:
    """Return ``(svg_markup, is_real_qr)`` for an event E-Pass.

    Uses the ``qrcode`` Python package when installed locally to output a
    camera-scannable SVG QR code. Otherwise emits a deterministic pure-Python
    21×21 verification matrix seal keyed from the pass URL/code.
    """
    if qrcode is not None:
        try:
            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=8,
                border=2,
            )
            qr.add_data(payload)
            qr.make(fit=True)
            img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
            svg_bytes = img.to_string()
            svg_str = svg_bytes.decode("utf-8") if isinstance(svg_bytes, bytes) else str(svg_bytes)
            # Ensure responsive sizing inside E-Pass card
            return svg_str, True
        except Exception:
            pass

    # Pure-Python deterministic verification matrix (zero extra dependencies)
    grid_n = 21
    cell = size / grid_n
    digest = hashlib.sha256(payload.encode("utf-8")).digest()
    digest2 = hashlib.sha256((payload + "::mru-seal").encode("utf-8")).digest()
    bits = digest + digest2  # 64 bytes = 512 bits

    def in_finder(r: int, c: int) -> bool:
        return (
            (r < 7 and c < 7)
            or (r < 7 and c >= grid_n - 7)
            or (r >= grid_n - 7 and c < 7)
        )

    def finder_dark(r: int, c: int) -> bool:
        lr = r if r < 7 else r - (grid_n - 7)
        lc = c if c < 7 else c - (grid_n - 7)
        if lr in (0, 6) or lc in (0, 6):
            return True
        if 2 <= lr <= 4 and 2 <= lc <= 4:
            return True
        return False

    rects = [
        f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
        'xmlns="http://www.w3.org/2000/svg" role="img" '
        f'aria-label="Digital pass verification seal for {escape(payload)}">'
        f'<rect width="{size}" height="{size}" fill="#ffffff"/>'
    ]
    bit_idx = 0
    for r in range(grid_n):
        for c in range(grid_n):
            if in_finder(r, c):
                dark = finder_dark(r, c)
            else:
                byte_val = bits[(bit_idx // 8) % len(bits)]
                dark = bool((byte_val >> (bit_idx % 8)) & 1)
                bit_idx += 1
            if dark:
                x = c * cell
                y = r * cell
                rects.append(
                    f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell + 0.1:.2f}" '
                    f'height="{cell + 0.1:.2f}" fill="#1a1a1a"/>'
                )
    rects.append("</svg>")
    return "".join(rects), False
