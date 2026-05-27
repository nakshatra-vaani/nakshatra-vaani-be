"""
report_pdf.py
-------------
Generate a multi-page Vedic astrology PDF report.

Depends on: fpdf2  (pip install fpdf2)

Sections included:
  1. Title page (name, DOB, time, place)
  2. Planetary positions table
  3. House table
  4. Strength table (Shadbala / labels)
  5. Yoga summary
  6. Dasha timeline (Vimshottari)
  7. Remedies (if provided)
  8. South Indian chart (embedded as SVG → rendered as table fallback)

Public API:
  generate_pdf_report(kundali_output: dict, extras: dict | None = None) -> bytes
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List, Optional

from fpdf import FPDF


def _sanitize(text: str) -> str:
    """Replace non-latin1 characters to avoid fpdf encoding errors."""
    replacements = {
        '\u2014': '-',   # em dash
        '\u2013': '-',   # en dash
        '\u2018': "'",   # left single quote
        '\u2019': "'",   # right single quote
        '\u201c': '"',   # left double quote
        '\u201d': '"',   # right double quote
        '\u2026': '...', # ellipsis
        '\u2192': '->',  # right arrow
        '\u2190': '<-',  # left arrow
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    # Strip any remaining non-latin1 chars
    return text.encode('latin-1', errors='replace').decode('latin-1')

# ---------------------------------------------------------------------------
# PDF builder
# ---------------------------------------------------------------------------

class _KundaliPDF(FPDF):
    """Custom FPDF subclass with header/footer and safe text handling."""

    _title_text: str = "Vedic Kundali Report"
    _generated: str = ""

    def _safe(self, text) -> str:
        return _sanitize(str(text)) if text else ""

    def header(self):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 6, self._safe(self._title_text), align="C")
        self.ln(8)
        self.set_draw_color(200, 200, 200)
        self.line(10, self.get_y(), self.w - 10, self.get_y())
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, self._safe(f"Page {self.page_no()}/{{nb}}  |  {self._generated}"), align="C")

    # Helpers

    def section_heading(self, text: str):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(40, 40, 120)
        self.ln(4)
        self.cell(0, 8, self._safe(text))
        self.ln(8)
        self.set_draw_color(40, 40, 120)
        self.line(10, self.get_y(), self.w - 10, self.get_y())
        self.ln(3)

    def key_value_line(self, key: str, value: str, bold_key: bool = True):
        self.set_font("Helvetica", "B" if bold_key else "", 10)
        self.set_text_color(60, 60, 60)
        self.cell(50, 6, self._safe(f"{key}:"))
        self.set_font("Helvetica", "", 10)
        self.set_text_color(30, 30, 30)
        self.cell(0, 6, self._safe(str(value)))
        self.ln(6)

    def table(self, headers: List[str], rows: List[List[str]], col_widths: Optional[List[int]] = None):
        if not col_widths:
            w = int((self.w - 20) / max(len(headers), 1))
            col_widths = [w] * len(headers)
        # Header
        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(240, 237, 220)
        self.set_text_color(40, 40, 40)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 7, self._safe(h), border=1, fill=True, align="C")
        self.ln()
        # Rows
        self.set_font("Helvetica", "", 9)
        self.set_text_color(30, 30, 30)
        alt = False
        for row in rows:
            if alt:
                self.set_fill_color(252, 252, 248)
            else:
                self.set_fill_color(255, 255, 255)
            for i, cell_val in enumerate(row):
                self.cell(col_widths[i], 6, self._safe(str(cell_val)[:30]), border=1, fill=True, align="C")
            self.ln()
            alt = not alt


def generate_pdf_report(
    kundali_output: dict,
    extras: Optional[Dict[str, Any]] = None,
) -> bytes:
    """
    Generate a comprehensive Vedic Kundali PDF report.

    Args:
        kundali_output: Full output from build_output() or kundali endpoint.
        extras: Optional dict with keys:
            - yogini_dasha: Yogini dasha data
            - chara_dasha: Chara dasha data
            - arudha_padas: Arudha Padas dict
            - remedies: Remedies output dict
            - varshaphal: Varshaphal output dict
            - general_yogas: Output from detect_general_yogas()

    Returns:
        PDF file as bytes
    """
    extras = extras or {}
    meta = kundali_output.get("meta", {})
    planets = kundali_output.get("planets", {})
    houses = kundali_output.get("houses", {})
    strengths = kundali_output.get("strengths", {})
    yogas = kundali_output.get("yogas", {})
    vimshottari = kundali_output.get("vimshottari", {})
    karakas = kundali_output.get("karakas", {})

    pdf = _KundaliPDF("P", "mm", "A4")
    pdf._title_text = f"Kundali - {meta.get('name', 'Chart')}"
    pdf._generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=20)

    # ── Page 1: Title ─────────────────────────────────────────────
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(40, 40, 120)
    pdf.ln(30)
    pdf.cell(0, 12, pdf._safe("Vedic Kundali Report"), align="C")
    pdf.ln(18)

    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(60, 60, 60)
    pdf.cell(0, 8, pdf._safe(meta.get("name", "")), align="C")
    pdf.ln(14)

    for k, v in [
        ("Date of Birth", meta.get("dob", "")),
        ("Time of Birth", meta.get("time", "")),
        ("Place", meta.get("place", "")),
        ("Coordinates", f"{meta.get('lat', '')}, {meta.get('lon', '')}"),
    ]:
        pdf.key_value_line(k, str(v))

    # ── Page 2: Planetary Positions ──────────────────────────────
    pdf.add_page()
    pdf.section_heading("Planetary Positions")

    p_headers = ["Planet", "Rashi", "Longitude", "Nakshatra", "Retro", "House"]
    p_rows = []
    for pname in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
        pd = planets.get(pname, {})
        if not isinstance(pd, dict):
            continue
        p_rows.append([
            pname,
            pd.get("rashi", ""),
            f"{pd.get('longitude', 0):.2f}°",
            pd.get("nakshatra", ""),
            "R" if pd.get("is_retrograde") else "",
            str(pd.get("house", "")),
        ])
    if p_rows:
        pdf.table(p_headers, p_rows, [25, 28, 22, 35, 12, 15])

    # ── Houses ────────────────────────────────────────────────────
    pdf.section_heading("House Cusps")
    h_headers = ["House", "Sign", "Degree", "Planets"]
    h_rows = []
    for i in range(1, 13):
        hkey = f"H{i}"
        hd = houses.get(hkey, {})
        if not isinstance(hd, dict):
            continue
        pts = ", ".join(hd.get("planets", []) or [])
        h_rows.append([
            hkey,
            hd.get("sign", ""),
            f"{hd.get('degree', 0):.1f}°" if "degree" in hd else "",
            pts,
        ])
    if h_rows:
        pdf.table(h_headers, h_rows, [20, 28, 22, 60])

    # ── Strengths ─────────────────────────────────────────────────
    pdf.add_page()
    pdf.section_heading("Planetary Strengths")

    s_headers = ["Planet", "Label", "Score", "Shadbala"]
    s_rows = []
    for pname in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
        sd = strengths.get(pname, {})
        if not isinstance(sd, dict):
            continue
        shadbala = sd.get("shadbala", {})
        sb_total = shadbala.get("total", "") if isinstance(shadbala, dict) else ""
        s_rows.append([
            pname,
            sd.get("label", ""),
            f"{sd.get('score', 0):.1f}" if sd.get("score") else "",
            f"{sb_total:.1f}" if isinstance(sb_total, (int, float)) else str(sb_total),
        ])
    if s_rows:
        pdf.table(s_headers, s_rows, [25, 30, 22, 30])

    # ── Karakas ───────────────────────────────────────────────────
    if karakas:
        pdf.section_heading("Chara Karakas (Jaimini)")
        for role, info in karakas.items():
            if isinstance(info, dict):
                pdf.key_value_line(role, f"{info.get('planet', '')} ({info.get('degree', 0):.2f}°)")
            else:
                pdf.key_value_line(role, str(info))

    # ── Yogas ─────────────────────────────────────────────────────
    pdf.add_page()
    pdf.section_heading("Yogas Detected")

    general_yogas = extras.get("general_yogas", {})
    if general_yogas and general_yogas.get("yogas"):
        gy = general_yogas
        summary = gy.get("summary", {})
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6,
                 f"Total: {summary.get('total', 0)} | "
                 f"Positive: {summary.get('positive_count', 0)} | "
                 f"Negative: {summary.get('negative_count', 0)} | "
                 f"Neutral: {summary.get('neutral_count', 0)}")
        pdf.ln(8)

        y_headers = ["Yoga", "Category", "Impact", "Strength"]
        y_rows = []
        for y in gy["yogas"][:40]:  # cap at 40 for space
            y_rows.append([
                y.get("name", "")[:25],
                y.get("category", "")[:15],
                y.get("impact", "")[:10],
                y.get("strength", "")[:10],
            ])
        if y_rows:
            pdf.table(y_headers, y_rows, [50, 35, 25, 25])
    else:
        # Fallback: basic yogas from kundali_output
        yoga_list = yogas if isinstance(yogas, list) else list(yogas.keys()) if isinstance(yogas, dict) else []
        for y in yoga_list[:20]:
            if isinstance(y, dict):
                pdf.key_value_line(y.get("name", "Yoga"), y.get("impact", ""))
            else:
                pdf.set_font("Helvetica", "", 10)
                pdf.cell(0, 6, pdf._safe(f"  - {y}"))
                pdf.ln(6)

    # ── Vimshottari Dasha ─────────────────────────────────────────
    if vimshottari:
        pdf.add_page()
        pdf.section_heading("Vimshottari Dasha Timeline")
        maha = vimshottari.get("mahadasha") or vimshottari.get("dashas") or []
        if isinstance(maha, list):
            d_headers = ["Dasha Lord", "Start", "End", "Years"]
            d_rows = []
            for d in maha[:12]:
                if isinstance(d, dict):
                    d_rows.append([
                        d.get("lord", d.get("planet", "")),
                        str(d.get("start", ""))[:10],
                        str(d.get("end", ""))[:10],
                        str(d.get("years", d.get("duration", ""))),
                    ])
            if d_rows:
                pdf.table(d_headers, d_rows, [30, 35, 35, 20])

    # ── Yogini Dasha ──────────────────────────────────────────────
    yogini = extras.get("yogini_dasha", {})
    if yogini and yogini.get("yogini_dasha"):
        pdf.add_page()
        pdf.section_heading("Yogini Dasha Timeline")
        yd_headers = ["Yogini", "Planet", "Start", "End", "Years"]
        yd_rows = []
        for d in yogini["yogini_dasha"][:12]:
            yd_rows.append([
                d.get("yogini", ""),
                d.get("planet", ""),
                str(d.get("start", ""))[:10],
                str(d.get("end", ""))[:10],
                str(d.get("years", "")),
            ])
        if yd_rows:
            pdf.table(yd_headers, yd_rows, [25, 22, 30, 30, 18])

    # ── Chara Dasha ───────────────────────────────────────────────
    chara = extras.get("chara_dasha", {})
    if chara and chara.get("chara_dasha"):
        pdf.section_heading("Chara Dasha (Jaimini)")
        cd_headers = ["Sign", "Start", "End", "Years"]
        cd_rows = []
        for d in chara["chara_dasha"][:24]:
            cd_rows.append([
                d.get("sign", ""),
                str(d.get("start", ""))[:10],
                str(d.get("end", ""))[:10],
                str(d.get("years", "")),
            ])
        if cd_rows:
            pdf.table(cd_headers, cd_rows, [30, 35, 35, 18])

    # ── Arudha Padas ──────────────────────────────────────────────
    arudhas = extras.get("arudha_padas", {})
    if arudhas:
        pdf.add_page()
        pdf.section_heading("Arudha Padas (Jaimini)")
        a_headers = ["Pada", "Sign", "Lord", "Rule"]
        a_rows = []
        for key in [f"A{i}" for i in range(1, 13)]:
            a = arudhas.get(key, {})
            if isinstance(a, dict):
                a_rows.append([
                    key,
                    a.get("arudha_sign", ""),
                    a.get("lord", ""),
                    a.get("rule", "standard")[:18],
                ])
        if a_rows:
            pdf.table(a_headers, a_rows, [18, 30, 25, 40])

    # ── Remedies ──────────────────────────────────────────────────
    remedies = extras.get("remedies", {})
    if remedies and remedies.get("priority_remedies"):
        pdf.add_page()
        pdf.section_heading("Recommended Remedies")
        for pr in remedies["priority_remedies"]:
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(150, 50, 50)
            planet = pr.get("planet", "")
            severity = pr.get("severity", "")
            pdf.cell(0, 7, pdf._safe(f"{planet} - {severity} affliction"))
            pdf.ln(7)
            pdf.set_text_color(30, 30, 30)

            rems = pr.get("remedies", {})
            for rtype in ["gemstone", "mantra", "charity", "fasting", "colour", "behavioural", "deity"]:
                val = rems.get(rtype)
                if val:
                    if isinstance(val, dict):
                        val = ", ".join(f"{k}: {v}" for k, v in val.items())
                    pdf.key_value_line(rtype.title(), str(val)[:80])
            pdf.ln(4)

        # General advice
        for advice in remedies.get("general_advice", []):
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(0, 5, pdf._safe(f"  - {advice[:90]}"))
            pdf.ln(5)

    # ── Varshaphal ────────────────────────────────────────────────
    varshaphal = extras.get("varshaphal", {})
    if varshaphal:
        pdf.add_page()
        pdf.section_heading(f"Varshaphal - Year {varshaphal.get('target_year', '')}")
        sr = varshaphal.get("solar_return", {})
        if sr:
            pdf.key_value_line("Solar Return Date", str(sr.get("datetime", ""))[:19])
        pdf.key_value_line("Muntha Sign", str(varshaphal.get("muntha", {}).get("sign", "")))
        yl = varshaphal.get("year_lord", "")
        if isinstance(yl, dict):
            yl_text = f"{yl.get('planet', '')} (cycle {yl.get('year_in_cycle', '')})"
        else:
            yl_text = str(yl)
        pdf.key_value_line("Year Lord", yl_text)

        # Tajika yogas
        tj = varshaphal.get("tajika_yogas", [])
        if tj:
            pdf.section_heading("Tajika Yogas")
            for ty in tj[:10]:
                pdf.set_font("Helvetica", "", 10)
                pA = ty.get("planet_a", "")
                pB = ty.get("planet_b", "")
                name = ty.get("yoga", "")
                asp = ty.get("aspect", "")
                pdf.cell(0, 6, pdf._safe(f"  {name}: {pA}-{pB} ({asp})"))
                pdf.ln(6)

    # ── South Indian Chart (text-based fallback) ──────────────────
    pdf.add_page()
    pdf.section_heading("South Indian Chart Layout")
    _draw_text_chart(pdf, houses)

    # Output
    return pdf.output()


def _draw_text_chart(pdf: _KundaliPDF, houses: dict):
    """Draw a simplified text-based South Indian chart grid in PDF."""
    # Map sign → planets
    sign_planets: Dict[str, List[str]] = {}
    for i in range(1, 13):
        hd = houses.get(f"H{i}", {})
        if isinstance(hd, dict):
            sign = hd.get("sign", "")
            pts = hd.get("planets", []) or []
            sign_planets[sign] = pts

    signs = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
    ]
    abbrev = {
        "Aries": "Ari", "Taurus": "Tau", "Gemini": "Gem", "Cancer": "Can",
        "Leo": "Leo", "Virgo": "Vir", "Libra": "Lib", "Scorpio": "Sco",
        "Sagittarius": "Sag", "Capricorn": "Cap", "Aquarius": "Aqu", "Pisces": "Pis",
    }
    p_abbrev = {
        "Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me",
        "Jupiter": "Ju", "Venus": "Ve", "Saturn": "Sa",
        "Rahu": "Ra", "Ketu": "Ke", "Ascendant": "As",
    }

    # South Indian grid layout: (col, row) for each sign
    si_grid = [
        ("Gemini", 0, 0), ("Taurus", 1, 0), ("Aries", 2, 0), ("Pisces", 3, 0),
        ("Cancer", 0, 1),                                      ("Aquarius", 3, 1),
        ("Leo", 0, 2),                                         ("Capricorn", 3, 2),
        ("Virgo", 0, 3), ("Libra", 1, 3), ("Scorpio", 2, 3), ("Sagittarius", 3, 3),
    ]

    cell_w = 42
    cell_h = 28
    start_x = 20
    start_y = pdf.get_y() + 2

    pdf.set_draw_color(60, 60, 60)
    pdf.set_line_width(0.4)

    for sign, col, row in si_grid:
        x = start_x + col * cell_w
        y = start_y + row * cell_h
        pdf.rect(x, y, cell_w, cell_h)

        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 100, 100)
        pdf.set_xy(x + 1, y + 1)
        pdf.cell(cell_w - 2, 4, abbrev.get(sign, sign[:3]))

        pts = sign_planets.get(sign, [])
        planet_str = " ".join(p_abbrev.get(p, p[:2]) for p in pts)
        if planet_str:
            pdf.set_font("Helvetica", "", 7)
            pdf.set_text_color(20, 20, 20)
            pdf.set_xy(x + 1, y + 8)
            pdf.multi_cell(cell_w - 2, 4, planet_str[:24])

    # Center area
    cx = start_x + cell_w
    cy = start_y + cell_h
    pdf.rect(cx, cy, cell_w * 2, cell_h * 2)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(150, 150, 150)
    pdf.set_xy(cx + 10, cy + cell_h - 3)
    pdf.cell(cell_w * 2 - 20, 6, "Rashi Chart", align="C")
