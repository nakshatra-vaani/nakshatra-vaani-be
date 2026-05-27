"""
Bhrigu Bindu Calculator
=======================
Compute the Bhrigu Bindu (BB) — a sensitive mathematical point that is the
mid-point of the Moon-Rahu axis.  Any transit or dasha activation over the
Bhrigu Bindu triggers significant events in the native's life.

Formula
-------
  BB = (Moon_longitude + Rahu_longitude) / 2

If the result falls in the opposite half of the zodiac from the Moon-Rahu
midpoint, we add or subtract 180° to get the correct arc.

Standard rule: BB = shorter arc midpoint of Moon and Rahu.

Usage
-----
- Transit of slow planets (Jupiter, Saturn, Rahu/Ketu) over BB ± 2° triggers
  major life events.
- The house and sign placement of BB gives the primary theme of those events.
- Dasha lord transiting BB amplifies the dasha results.

Reference: Bhrigu Nandi Nadi, Seshadri Iyer, KP circles.

Public API
----------
compute_bhrigu_bindu(planets, houses) -> dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

from app.core.analysis.astrology_constants import SIGN_NAMES as SIGNS, SIGN_LORDS

# House themes for BB interpretation
HOUSE_THEMES = {
    1: "self, personality, health, new beginnings",
    2: "finances, family, speech, accumulated wealth",
    3: "courage, siblings, short travel, communication",
    4: "home, mother, education, inner peace, property",
    5: "children, creativity, romance, intelligence",
    6: "health challenges, enemies, service, debts",
    7: "marriage, partnerships, business, public dealings",
    8: "transformation, longevity, inheritance, sudden events",
    9: "luck, higher learning, father, long travel, dharma",
    10: "career, reputation, authority, public status",
    11: "gains, income, elder siblings, fulfilment of desires",
    12: "expenses, foreign travel, spiritual liberation, losses",
}


def _norm(deg: float) -> float:
    return deg % 360.0


def _sign_index(deg: float) -> int:
    return int(_norm(deg) // 30) % 12


def _sign_name(deg: float) -> str:
    return SIGNS[_sign_index(deg)]


def _deg_in_sign(deg: float) -> float:
    return _norm(deg) % 30.0


def _get_lon(planets: dict, name: str) -> float:
    p = planets.get(name, {})
    if isinstance(p, dict):
        return float(p.get("longitude", 0.0))
    return float(p) if p else 0.0


def _get_house_for_degree(deg: float, houses: dict) -> int:
    """Determine which house (1-12) a degree falls in using Whole Sign."""
    asc = houses.get("Ascendant") or houses.get("H1") or {}
    if isinstance(asc, dict):
        asc_deg = float(asc.get("degree", 0.0))
    else:
        asc_deg = 0.0
    asc_sign = _sign_index(asc_deg)
    point_sign = _sign_index(deg)
    house_num = ((point_sign - asc_sign) % 12) + 1
    return house_num


def _shorter_arc_midpoint(lon1: float, lon2: float) -> float:
    """Compute the midpoint along the shorter arc between two zodiacal points."""
    lon1 = _norm(lon1)
    lon2 = _norm(lon2)

    diff = (lon2 - lon1) % 360.0
    if diff <= 180.0:
        mid = _norm(lon1 + diff / 2.0)
    else:
        mid = _norm(lon2 + (360.0 - diff) / 2.0)
    return mid


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_bhrigu_bindu(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute the Bhrigu Bindu and its interpretation.

    Parameters
    ----------
    planets : dict
        Enriched planet data.
    houses : dict
        D1 house data.

    Returns
    -------
    dict with BB longitude, sign, house, nakshatra, interpretation, transits.
    """
    moon_lon = _get_lon(planets, "Moon")
    rahu_lon = _get_lon(planets, "Rahu")

    bb_lon = _shorter_arc_midpoint(moon_lon, rahu_lon)
    bb_sign = _sign_name(bb_lon)
    bb_sign_idx = _sign_index(bb_lon)
    bb_deg = _deg_in_sign(bb_lon)
    bb_house = _get_house_for_degree(bb_lon, houses)
    bb_lord = SIGN_LORDS.get(bb_sign, "Unknown")

    # Nakshatra
    nak_idx = int(bb_lon / (360.0 / 27.0))
    nak_name = "Unknown"
    nak_lord = "Unknown"
    try:
        import json, pathlib
        _nak_path = pathlib.Path(__file__).resolve().parent.parent / "data" / "nakshatras.json"
        with open(_nak_path, "r") as f:
            _nak_data = json.load(f)
        nak_entry = _nak_data.get(str(nak_idx + 1), {})
        nak_name = nak_entry.get("name", "Unknown")
        nak_lord = nak_entry.get("lord", "Unknown")
    except Exception:
        pass

    theme = HOUSE_THEMES.get(bb_house, "general life events")

    # Check which planets are close to BB (within 5°)
    activating_planets = []
    for pname, pdata in planets.items():
        if pname in ("Rahu", "Ketu"):
            continue
        if isinstance(pdata, dict):
            plon = float(pdata.get("longitude", 0.0))
            diff = abs(_norm(plon - bb_lon))
            if diff > 180:
                diff = 360 - diff
            if diff <= 5.0:
                activating_planets.append({
                    "planet": pname,
                    "orb": round(diff, 2),
                    "effect": f"{pname} near Bhrigu Bindu amplifies events related to {theme}",
                })

    result = {
        "longitude": round(bb_lon, 6),
        "sign": bb_sign,
        "sign_index": bb_sign_idx,
        "degree_in_sign": round(bb_deg, 4),
        "house": bb_house,
        "sign_lord": bb_lord,
        "nakshatra": nak_name,
        "nakshatra_lord": nak_lord,
        "house_theme": theme,
        "activating_planets": activating_planets,
        "interpretation": (
            f"Bhrigu Bindu at {bb_deg:.1f}° {bb_sign} (House {bb_house}) — "
            f"transits over this point trigger events related to {theme}. "
            f"Sign lord {bb_lord} and nakshatra lord {nak_lord} are key activators."
        ),
        "transit_sensitivity": (
            f"Watch for Jupiter, Saturn, or Rahu/Ketu transiting within 2° of "
            f"{bb_deg:.1f}° {bb_sign} for major life triggers."
        ),
        "summary": [
            f"Bhrigu Bindu in {bb_sign} (House {bb_house}) — life events center on {theme}",
            f"Sign lord {bb_lord} periods activate BB themes",
            f"{len(activating_planets)} natal planet(s) near BB amplify its effects",
        ],
    }

    logger.info(
        "[BHRIGU_BINDU] BB=%.2f° %s (H%d), lord=%s, nak=%s",
        bb_deg, bb_sign, bb_house, bb_lord, nak_name,
    )

    return result
