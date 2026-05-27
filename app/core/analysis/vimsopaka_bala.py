"""
Vimsopaka Bala Calculator
=========================
Compute Vimsopaka Bala — a Parashara dignity-based composite strength that
evaluates each planet's dignity (own sign, exaltation, moolatrikona, friend,
neutral, enemy, debilitation) across multiple divisional charts (vargas) and
produces a weighted score out of 20.

Four standard Vimsopaka schemes:
1. **Shad Varga**    (6 charts)  — D1, D2, D3, D9, D12, D30  → max 20
2. **Sapta Varga**   (7 charts)  — D1, D2, D3, D7, D9, D12, D30  → max 20
3. **Dasa Varga**    (10 charts) — D1, D2, D3, D7, D9, D10, D12, D16*, D30, D60  → max 20
4. **Shodasa Varga** (16 charts) — D1-D60 (all 16)  → max 20

*D16 weight is often given to D24 when D16 isn't available.

Each chart has a weight in the scheme. The planet's dignity in that chart
gets a score (exalted=20, own=15, moola=12, friend=10, neutral=8, enemy=5,
debilitated=2), multiplied by the chart's weight, summed, and normalized to 20.

Reference: BPHS Chapter 16, Parashara's Light, Jagannatha Hora.

Public API
----------
compute_vimsopaka_bala(planets, d1_houses, divisional_charts) -> dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.core.analysis.astrology_constants import (
    SIGN_NAMES, SIGN_LORDS, MOOLATRIKONA_RANGES,
    PLANET_EXALTATION, PLANET_DEBILITATION,
    PLANET_FRIENDS, PLANET_ENEMIES
)
from app.core.analysis.astrology_helpers import get_planet_rashi as _get_rashi

logger = logging.getLogger(__name__)

# Dignity scores (standard Parashara)
DIGNITY_SCORES = {
    "exalted": 20,
    "moolatrikona": 15,
    "own": 12,
    "friend": 10,
    "neutral": 8,
    "enemy": 5,
    "debilitated": 2,
}

# Vimsopaka chart weights for each scheme
# Format: list of (chart_key, weight)
SHAD_VARGA_WEIGHTS = {
    "D1": 6, "D2": 2, "D3": 4, "D9": 5, "D12": 2, "D30": 1,
}  # total = 20

SAPTA_VARGA_WEIGHTS = {
    "D1": 5, "D2": 2, "D3": 3, "D7": 2.5, "D9": 4.5, "D12": 2, "D30": 1,
}  # total = 20

DASA_VARGA_WEIGHTS = {
    "D1": 3, "D2": 1.5, "D3": 1.5, "D7": 1.5, "D9": 3,
    "D10": 1.5, "D12": 1.5, "D24": 1.5, "D30": 1.5, "D60": 3.5,
}  # total = 20  (D16→D24 substitution)

SHODASA_VARGA_WEIGHTS = {
    "D1": 3.5, "D2": 1, "D3": 1, "D4": 0.5, "D7": 0.5, "D9": 3,
    "D10": 0.5, "D12": 0.5, "D16": 2, "D20": 0.5, "D24": 0.5,
    "D27": 0.5, "D30": 1, "D40": 0.5, "D45": 0.5, "D60": 4,
}  # total = 20

PLANETS_7 = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]


def _sign_index(deg: float) -> int:
    return int(float(deg) % 360.0 // 30) % 12


def _deg_in_sign(deg: float) -> float:
    return float(deg) % 360.0 % 30.0


def _get_sign_from_planet_dict(pdata: dict) -> Optional[str]:
    """Get sign name from planet data in a chart."""
    if isinstance(pdata, dict):
        for key in ("rashi", "sign"):
            v = pdata.get(key)
            if v and v in SIGN_NAMES:
                return v
        lon = pdata.get("longitude")
        if lon is not None:
            try:
                return SIGN_NAMES[_sign_index(float(lon))]
            except (ValueError, TypeError):
                pass
    return None


def _get_deg_in_sign_from_planet(pdata: dict) -> float:
    """Get degree in sign from planet data."""
    if isinstance(pdata, dict):
        d = pdata.get("degree_in_sign")
        if d is not None:
            return float(d)
        lon = pdata.get("longitude")
        if lon is not None:
            return _deg_in_sign(float(lon))
    return 0.0


def _evaluate_dignity(planet: str, sign: str, deg_in_sign: float = 15.0) -> str:
    """Evaluate a planet's dignity in a given sign.

    Returns one of: exalted, moolatrikona, own, friend, neutral, enemy, debilitated.
    """
    if planet in ("Rahu", "Ketu"):
        return "neutral"

    # Exaltation
    if PLANET_EXALTATION.get(planet) == sign:
        return "exalted"

    # Debilitation
    if PLANET_DEBILITATION.get(planet) == sign:
        return "debilitated"

    # Moolatrikona
    mt = MOOLATRIKONA_RANGES.get(planet)
    if mt and mt[0] == sign and mt[1] <= deg_in_sign <= mt[2]:
        return "moolatrikona"

    # Own sign
    sign_lord = SIGN_LORDS.get(sign)
    if sign_lord == planet:
        return "own"

    # Friendship
    if sign_lord in PLANET_FRIENDS.get(planet, set()):
        return "friend"

    if sign_lord in PLANET_ENEMIES.get(planet, set()):
        return "enemy"

    return "neutral"


def _compute_scheme(
    planet: str,
    chart_data: Dict[str, Dict],
    weights: Dict[str, float],
) -> Dict[str, Any]:
    """Compute Vimsopaka score for one planet under one scheme.

    Parameters
    ----------
    planet : str
        Planet name.
    chart_data : dict
        Mapping of chart key (e.g. "D1", "D9") to that chart's planet data dict.
    weights : dict
        Chart weights for the scheme.

    Returns
    -------
    dict with ``score``, ``max_possible``, ``breakdown``.
    """
    total_weight = sum(weights.values())
    weighted_sum = 0.0
    breakdown = []

    for chart_key, weight in weights.items():
        pdata = chart_data.get(chart_key, {}).get(planet)
        if not pdata:
            # Chart not available — skip
            continue

        sign = _get_sign_from_planet_dict(pdata)
        if not sign:
            continue

        deg = _get_deg_in_sign_from_planet(pdata)
        dignity = _evaluate_dignity(planet, sign, deg)
        score = DIGNITY_SCORES.get(dignity, 8)
        contribution = (score / 20.0) * weight

        weighted_sum += contribution
        breakdown.append({
            "chart": chart_key,
            "sign": sign,
            "dignity": dignity,
            "raw_score": score,
            "weight": weight,
            "contribution": round(contribution, 3),
        })

    # Normalize to 20 (or actual total weight used)
    used_weight = sum(b["weight"] for b in breakdown)
    if used_weight > 0 and used_weight < total_weight:
        # Proportional scaling when some charts missing
        vimsopaka = (weighted_sum / used_weight) * total_weight
    else:
        vimsopaka = weighted_sum

    return {
        "score": round(min(vimsopaka, 20.0), 2),
        "max": 20.0,
        "breakdown": breakdown,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_vimsopaka_bala(
    planets: Dict[str, Any],
    d1_houses: Dict[str, Any],
    divisional_charts: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute Vimsopaka Bala for all planets across 4 schemes.

    Parameters
    ----------
    planets : dict
        D1 enriched planet data.
    d1_houses : dict
        D1 house data (currently unused, reserved for future).
    divisional_charts : dict
        Mapping of chart keys ("D2", "D3", "D7", "D9", etc.) to their
        chart dicts, each containing at least a ``"planets"`` sub-dict.

    Returns
    -------
    dict
        Per-planet results with scores for each of the 4 schemes,
        plus ``best_scheme``, ``overall_label``, and ``summary``.
    """
    # Build chart_data: for each Dx, extract the planets sub-dict
    chart_data: Dict[str, Dict] = {"D1": planets}  # D1 is the natal chart
    for key, chart in (divisional_charts or {}).items():
        if isinstance(chart, dict):
            cp = chart.get("planets", chart)
            chart_data[key] = cp

    result = {}
    for planet in PLANETS_7:
        if planet not in planets:
            continue

        shad = _compute_scheme(planet, chart_data, SHAD_VARGA_WEIGHTS)
        sapta = _compute_scheme(planet, chart_data, SAPTA_VARGA_WEIGHTS)
        dasa = _compute_scheme(planet, chart_data, DASA_VARGA_WEIGHTS)
        shodasa = _compute_scheme(planet, chart_data, SHODASA_VARGA_WEIGHTS)

        # Use Shodasa as primary when enough charts available,
        # fall back to Shad Varga
        primary = shodasa if len(shodasa["breakdown"]) >= 10 else (
            dasa if len(dasa["breakdown"]) >= 7 else shad
        )
        score = primary["score"]

        if score >= 16:
            label = "Excellent"
        elif score >= 12:
            label = "Good"
        elif score >= 8:
            label = "Average"
        elif score >= 5:
            label = "Weak"
        else:
            label = "Very Weak"

        result[planet] = {
            "shad_varga": shad,
            "sapta_varga": sapta,
            "dasa_varga": dasa,
            "shodasa_varga": shodasa,
            "primary_score": score,
            "primary_label": label,
        }

    # Summary
    summary_lines = []
    for planet in PLANETS_7:
        if planet in result:
            r = result[planet]
            summary_lines.append(
                f"{planet}: Vimsopaka {r['primary_score']}/20 ({r['primary_label']})"
            )

    result["summary"] = summary_lines

    logger.info(
        "[VIMSOPAKA] Computed for %d planets. Scores: %s",
        len([p for p in PLANETS_7 if p in result]),
        {p: result[p]["primary_score"] for p in PLANETS_7 if p in result},
    )

    return result
