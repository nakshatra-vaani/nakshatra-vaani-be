"""
svg_chart.py
------------
Generate South Indian style Vedic chart as SVG string.

The South Indian chart is a 4×4 grid where the sign positions are fixed:
  ┌─────┬─────┬─────┬─────┐
  │ Gem │ Tau │ Ari │ Pis │
  ├─────┼─────┼─────┼─────┤
  │ Can │           │ Aqu │
  ├─────┤           ├─────┤
  │ Leo │           │ Cap │
  ├─────┼─────┼─────┼─────┤
  │ Vir │ Lib │ Sco │ Sag │
  └─────┴─────┴─────┴─────┘

Planets are rendered inside their sign's cell.  Lagna is indicated with
a diagonal line in the ascendant cell.

Public API:
  generate_south_indian_svg(planets, houses, lagna_sign, title="") -> str
  generate_north_indian_svg(planets, houses, lagna_sign, title="") -> str
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# South Indian chart: fixed sign positions in a 4×4 grid
# Cell coordinates: (col, row) where (0,0) is top-left
# ---------------------------------------------------------------------------

_SIGN_NAMES = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

_SIGN_ABBREV = {
    "Aries": "Ari", "Taurus": "Tau", "Gemini": "Gem", "Cancer": "Can",
    "Leo": "Leo", "Virgo": "Vir", "Libra": "Lib", "Scorpio": "Sco",
    "Sagittarius": "Sag", "Capricorn": "Cap", "Aquarius": "Aqu", "Pisces": "Pis",
}

# South Indian grid: sign_name → (col, row) in 4×4 grid
_SI_GRID: Dict[str, tuple] = {
    "Gemini":      (0, 0),
    "Taurus":      (1, 0),
    "Aries":       (2, 0),
    "Pisces":      (3, 0),
    "Cancer":      (0, 1),
    "Aquarius":    (3, 1),
    "Leo":         (0, 2),
    "Capricorn":   (3, 2),
    "Virgo":       (0, 3),
    "Libra":       (1, 3),
    "Scorpio":     (2, 3),
    "Sagittarius": (3, 3),
}

# Planet abbreviations
_PLANET_ABBREV = {
    "Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me",
    "Jupiter": "Ju", "Venus": "Ve", "Saturn": "Sa",
    "Rahu": "Ra", "Ketu": "Ke", "Ascendant": "As",
}

_CELL_W = 100
_CELL_H = 80
_MARGIN = 20
_TITLE_H = 30


def _sign_to_idx(sign: str) -> int:
    try:
        return _SIGN_NAMES.index(sign)
    except ValueError:
        return 0


def _planets_by_sign(planets: dict, houses: dict) -> Dict[str, List[str]]:
    """
    Group planets by sign name.
    Prefers house membership, falls back to planet rashi.
    """
    result: Dict[str, List[str]] = {s: [] for s in _SIGN_NAMES}

    # From houses dict
    for hk, hv in (houses or {}).items():
        if not isinstance(hv, dict):
            continue
        sign = hv.get("sign") or hv.get("rashi")
        if not sign or sign not in result:
            continue
        for p in (hv.get("planets") or []):
            if p not in result[sign]:
                result[sign].append(p)

    # From planets dict (fill in any missed)
    for p, data in (planets or {}).items():
        if not isinstance(data, dict):
            continue
        rashi = data.get("rashi")
        if rashi and rashi in result and p not in result[rashi]:
            result[rashi].append(p)

    return result


def generate_south_indian_svg(
    planets: dict,
    houses: dict,
    lagna_sign: Optional[str] = None,
    title: str = "",
    width: int = 440,
    height: int = 380,
) -> str:
    """
    Generate South Indian style D1 chart as SVG string.

    Args:
        planets: {name: {rashi, longitude, ...}}
        houses: {H1: {sign, planets, ...}, ...}
        lagna_sign: Name of ascendant sign (for diagonal marker)
        title: Optional chart title

    Returns:
        SVG string (can be saved as .svg or embedded in HTML)
    """
    # Auto-detect lagna sign if not provided
    if not lagna_sign:
        h1 = (houses or {}).get("H1", {})
        if isinstance(h1, dict):
            lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        else:
            lagna_sign = "Aries"

    by_sign = _planets_by_sign(planets, houses)

    title_offset = _TITLE_H if title else 0
    total_w = _MARGIN * 2 + _CELL_W * 4
    total_h = _MARGIN * 2 + _CELL_H * 4 + title_offset

    lines: List[str] = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                 f'viewBox="0 0 {total_w} {total_h}">')
    lines.append('<style>')
    lines.append('  .cell { fill: #fffbe6; stroke: #333; stroke-width: 1.5; }')
    lines.append('  .lagna { fill: #fff3cc; }')
    lines.append('  .sign-label { font: bold 10px sans-serif; fill: #666; }')
    lines.append('  .planet-label { font: 11px monospace; fill: #222; }')
    lines.append('  .title { font: bold 14px sans-serif; fill: #333; text-anchor: middle; }')
    lines.append('  .lagna-mark { stroke: #c00; stroke-width: 1.5; }')
    lines.append('  .center-text { font: bold 12px sans-serif; fill: #888; text-anchor: middle; }')
    lines.append('</style>')

    # Title
    if title:
        lines.append(f'<text x="{total_w / 2}" y="{_MARGIN + 12}" class="title">{_escape(title)}</text>')

    # Draw cells
    for sign, (col, row) in _SI_GRID.items():
        x = _MARGIN + col * _CELL_W
        y = _MARGIN + title_offset + row * _CELL_H

        is_lagna = (sign == lagna_sign)
        cls = "cell lagna" if is_lagna else "cell"
        lines.append(f'<rect x="{x}" y="{y}" width="{_CELL_W}" height="{_CELL_H}" class="{cls}"/>')

        # Lagna diagonal mark
        if is_lagna:
            lines.append(f'<line x1="{x}" y1="{y}" x2="{x + 18}" y2="{y + 18}" class="lagna-mark"/>')

        # Sign abbreviation (top-left)
        lines.append(f'<text x="{x + 4}" y="{y + 12}" class="sign-label">{_SIGN_ABBREV.get(sign, sign[:3])}</text>')

        # Planets in this sign
        planet_list = by_sign.get(sign, [])
        for pi, pname in enumerate(planet_list[:6]):  # max 6 planets visible
            abbr = _PLANET_ABBREV.get(pname, pname[:2])
            px = x + 5 + (pi % 3) * 32
            py = y + 30 + (pi // 3) * 18
            lines.append(f'<text x="{px}" y="{py}" class="planet-label">{abbr}</text>')

    # Center area (inner 2×2 is empty in south Indian)
    cx = _MARGIN + _CELL_W + _CELL_W
    cy = _MARGIN + title_offset + _CELL_H + _CELL_H
    lines.append(f'<rect x="{_MARGIN + _CELL_W}" y="{_MARGIN + title_offset + _CELL_H}" '
                 f'width="{_CELL_W * 2}" height="{_CELL_H * 2}" '
                 f'fill="#fefefe" stroke="#ccc" stroke-width="0.5" stroke-dasharray="4"/>')
    center_label = title if title else "D1"
    lines.append(f'<text x="{_MARGIN + _CELL_W * 2}" y="{_MARGIN + title_offset + _CELL_H * 2 + 6}" '
                 f'class="center-text">{_escape(center_label)}</text>')

    lines.append('</svg>')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# North Indian diamond chart (simplified)
# ---------------------------------------------------------------------------

# North Indian: houses are fixed, signs rotate based on Lagna
# House positions in diamond layout (12 triangular sections)
# Simplified: render as a grid with house numbers

def generate_north_indian_svg(
    planets: dict,
    houses: dict,
    lagna_sign: Optional[str] = None,
    title: str = "",
    width: int = 440,
    height: int = 380,
) -> str:
    """
    Generate North Indian style chart as SVG.

    In North Indian style, house positions are fixed (H1=top center),
    and signs rotate based on lagna.

    Simplified diamond layout using polygon sections.
    """
    if not lagna_sign:
        h1 = (houses or {}).get("H1", {})
        if isinstance(h1, dict):
            lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        else:
            lagna_sign = "Aries"

    title_offset = _TITLE_H if title else 0
    total_w = 440
    total_h = 380 + title_offset

    # Diamond chart: outer square with inner diamond
    cx, cy = total_w // 2, (total_h - title_offset) // 2 + title_offset
    size = 160  # half-size of outer square

    lines: List[str] = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                 f'viewBox="0 0 {total_w} {total_h}">')
    lines.append('<style>')
    lines.append('  .ni-border { fill: #fffbe6; stroke: #333; stroke-width: 1.5; }')
    lines.append('  .ni-diag { stroke: #333; stroke-width: 1; fill: none; }')
    lines.append('  .ni-house { font: bold 9px sans-serif; fill: #999; }')
    lines.append('  .ni-planet { font: 11px monospace; fill: #222; }')
    lines.append('  .ni-title { font: bold 14px sans-serif; fill: #333; text-anchor: middle; }')
    lines.append('</style>')

    if title:
        lines.append(f'<text x="{total_w / 2}" y="{_MARGIN + 12}" class="ni-title">{_escape(title)}</text>')

    # Outer square
    ox, oy = cx - size, cy - size
    lines.append(f'<rect x="{ox}" y="{oy}" width="{size * 2}" height="{size * 2}" class="ni-border"/>')

    # Inner diamond (diagonals of outer square)
    mx, my = cx, cy
    lines.append(f'<line x1="{ox}" y1="{oy}" x2="{ox + size * 2}" y2="{oy + size * 2}" class="ni-diag"/>')
    lines.append(f'<line x1="{ox + size * 2}" y1="{oy}" x2="{ox}" y2="{oy + size * 2}" class="ni-diag"/>')

    # Diamond midpoints
    top = (cx, oy)
    right = (ox + size * 2, cy)
    bottom = (cx, oy + size * 2)
    left = (ox, cy)

    # Connect midpoints to form inner diamond
    lines.append(f'<polygon points="{top[0]},{top[1]} {right[0]},{right[1]} '
                 f'{bottom[0]},{bottom[1]} {left[0]},{left[1]}" class="ni-diag"/>')

    # House position centers (approximate) — 12 triangular regions
    # H1=top center, then clockwise
    _house_centers = [
        (cx, oy + 30),                    # H1 - top
        (cx - size // 2, oy + 30),         # H2 - top-left upper
        (ox + 25, oy + size // 2),         # H3 - left upper
        (ox + 25, cy + 10),               # H4 - left center
        (ox + 25, cy + size // 2),         # H5 - left lower
        (cx - size // 2, oy + size * 2 - 30),  # H6 - bottom-left
        (cx, oy + size * 2 - 30),          # H7 - bottom
        (cx + size // 2, oy + size * 2 - 30),  # H8 - bottom-right
        (ox + size * 2 - 25, cy + size // 2),  # H9 - right lower
        (ox + size * 2 - 25, cy + 10),     # H10 - right center
        (ox + size * 2 - 25, oy + size // 2),  # H11 - right upper
        (cx + size // 2, oy + 30),          # H12 - top-right upper
    ]

    for h_num in range(1, 13):
        hx, hy = _house_centers[h_num - 1]
        hkey = f"H{h_num}"
        h_data = (houses or {}).get(hkey, {})

        # House number
        lines.append(f'<text x="{hx}" y="{hy - 8}" class="ni-house">{h_num}</text>')

        # Planets in house
        pts_in_house = []
        if isinstance(h_data, dict):
            pts_in_house = h_data.get("planets", []) or []

        for pi, pname in enumerate(pts_in_house[:4]):
            abbr = _PLANET_ABBREV.get(pname, pname[:2])
            px = hx - 10 + (pi % 2) * 25
            py_offset = hy + 5 + (pi // 2) * 14
            lines.append(f'<text x="{px}" y="{py_offset}" class="ni-planet">{abbr}</text>')

    lines.append('</svg>')
    return '\n'.join(lines)


def _escape(text: str) -> str:
    """XML-escape text for SVG embedding."""
    return (text.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;"))
