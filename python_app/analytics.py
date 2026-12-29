"""Pure-Python SVG chart and QR/verification-matrix generators for MRU Portal.

Generates crisp, zero-JavaScript inline SVGs using only the Python standard
library. If the optional ``qrcode`` package is installed locally, real
camera-scannable QR code SVGs are produced automatically for event E-Passes.
"""

from __future__ import annotations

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

    Uses the ``qrcode`` Python package (listed in ``requirements.txt``) to output
    a real camera-scannable SVG QR code. If ``qrcode`` is not installed in the
    current environment, returns an honest text-based verification badge instead
    of a misleading fake QR pattern.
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
            return svg_str, True
        except Exception:
            pass

    code_hint = payload.rsplit("/", 1)[-1][:24]
    badge_svg = (
        f'<svg viewBox="0 0 {size} 96" width="{size}" height="96" '
        'xmlns="http://www.w3.org/2000/svg" role="img" '
        f'aria-label="Manual pass verification code {escape(code_hint)}">'
        f'<rect x="1" y="1" width="{size - 2}" height="94" fill="#fdfcf9" '
        'stroke="#1a1a1a" stroke-dasharray="4 3" stroke-width="1.5"/>'
        f'<text x="{size // 2}" y="34" text-anchor="middle" '
        'font-family="Space Mono, monospace" font-size="9" fill="#991b1b" font-weight="700">'
        'QR UNAVAILABLE</text>'
        f'<text x="{size // 2}" y="54" text-anchor="middle" '
        'font-family="Space Mono, monospace" font-size="10.5" fill="#1a1a1a" font-weight="700">'
        f'{escape(code_hint)}</text>'
        f'<text x="{size // 2}" y="74" text-anchor="middle" '
        'font-family="Space Mono, monospace" font-size="8" fill="#555555">'
        'Install qrcode for scan</text>'
        '</svg>'
    )
    return badge_svg, False
