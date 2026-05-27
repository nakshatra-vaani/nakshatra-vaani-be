"""
soulmate/geographic_engine.py
------------------------------
Stage 6 — Geographic Probability Estimation.

Uses classical Vedic directional assignments (BPHS, Vastu Shastra) to
estimate the most probable geographic direction and distance of the ideal
partner relative to the user's birth location.

Signals used:
  1. 7th house lord sign → element → direction
  2. Upapada Lagna sign → direction
  3. Rahu/Ketu axis → foreign / domestic indicator
  4. D9 7th lord sign → confirmatory direction
  5. Darakaraka planet → directional weight

Distance estimate:
  - Rahu in H7 / H12 / H9 → foreign country probability ↑
  - 7th lord in movable sign → different city/state
  - 7th lord in fixed sign → same city/nearby
  - 7th lord in dual sign → moderate distance

Classical source: BPHS Ch. 3 (Dig Bala & directional assignments),
Phaladeepika, Jataka Parijata, Bṛihat Jātaka.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Dict, List, Optional

from .config import (
    ELEMENT_DIRECTION, PLANET_DIRECTION, SIGN_DIRECTION,
    SIGN_ELEMENT, SIGN_QUALITY, SIGN_LORDS,
    sign_to_element,
)

_log = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# Direction Signal Extractors
# ═════════════════════════════════════════════════════════════════════════════

def _safe(d: Any, *keys, default=None):
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k, default)
        if cur is None:
            return default
    return cur


def _planet_sign(chart: dict, planet: str) -> str:
    return _safe(chart, "planets", planet, "rashi", default="Aries")


def _planet_house(chart: dict, planet: str) -> int:
    h = _safe(chart, "strengths", planet, "house", default=1)
    try:
        return int(h)
    except (TypeError, ValueError):
        return 1


def _house_lord(chart: dict, house: int) -> str:
    hdata = _safe(chart, "houses", f"H{house}", default={})
    sign = hdata.get("sign", "Aries") if isinstance(hdata, dict) else "Aries"
    return SIGN_LORDS.get(sign, "Mars")


def _seventh_lord(chart: dict) -> str:
    return _house_lord(chart, 7)


def _dk_planet(chart: dict) -> str:
    karakas = chart.get("karakas") or {}
    dk = karakas.get("Darakaraka") or {}
    return dk.get("planet", "Venus")


# ═════════════════════════════════════════════════════════════════════════════
# Core engine
# ═════════════════════════════════════════════════════════════════════════════

def estimate_geographic_zones(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]] = None,
    dna: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Estimate the most probable geographic direction and distance of the ideal partner.

    Parameters
    ----------
    natal : User's D1 chart dict
    d9    : User's D9 chart dict (optional)
    dna   : Relationship DNA dict (optional, for UL info)

    Returns
    -------
    dict with:
        primary_direction    : most likely cardinal/intercardinal direction
        direction_votes      : all signals and their votes
        direction_confidence : 0-100 confidence score
        distance_estimate    : {category, probability_distribution, factors}
        summary              : human-readable description
    """
    d9 = d9 or {}

    votes: List[Dict[str, Any]] = []

    # ── Signal 1: 7th lord sign → direction ──────────────────────────
    h7_lord = _seventh_lord(natal)
    h7_lord_sign = _planet_sign(natal, h7_lord)
    h7_sign_dir = SIGN_DIRECTION.get(h7_lord_sign, "East")
    h7_elem = sign_to_element(h7_lord_sign)
    h7_elem_dir = ELEMENT_DIRECTION.get(h7_elem, "East")

    votes.append({
        "signal": f"7th lord ({h7_lord}) in {h7_lord_sign}",
        "direction": h7_sign_dir,
        "weight": 3.0,
        "source": "D1_7th_lord_sign",
    })
    votes.append({
        "signal": f"7th lord element ({h7_elem})",
        "direction": h7_elem_dir,
        "weight": 1.5,
        "source": "D1_7th_lord_element",
    })

    # ── Signal 2: Planet direction of 7th lord ───────────────────────
    h7_planet_dir = PLANET_DIRECTION.get(h7_lord, "East")
    votes.append({
        "signal": f"7th lord planet ({h7_lord}) inherent direction",
        "direction": h7_planet_dir,
        "weight": 1.0,
        "source": "D1_7th_lord_planet_dir",
    })

    # ── Signal 3: Upapada sign direction ─────────────────────────────
    ul_sign = None
    if dna:
        ul_sign = _safe(dna, "upapada", "ul_sign")
    if not ul_sign:
        # Derive from 12th lord
        lord_12 = _house_lord(natal, 12)
        ul_sign = _planet_sign(natal, lord_12)

    if ul_sign:
        ul_dir = SIGN_DIRECTION.get(ul_sign, "East")
        votes.append({
            "signal": f"Marriage image point ({ul_sign})",
            "direction": ul_dir,
            "weight": 2.0,
            "source": "D1_upapada",
        })

    # ── Signal 4: Rahu/Ketu axis ─────────────────────────────────────
    rahu_sign = _planet_sign(natal, "Rahu")
    ketu_sign = _planet_sign(natal, "Ketu")
    rahu_dir = SIGN_DIRECTION.get(rahu_sign, "Southwest")
    ketu_dir = SIGN_DIRECTION.get(ketu_sign, "Northeast")
    votes.append({
        "signal": f"Rahu in {rahu_sign}",
        "direction": rahu_dir,
        "weight": 1.0,
        "source": "D1_rahu",
    })
    votes.append({
        "signal": f"Ketu in {ketu_sign}",
        "direction": ketu_dir,
        "weight": 0.5,
        "source": "D1_ketu",
    })

    # ── Signal 5: Darakaraka direction ───────────────────────────────
    dk = _dk_planet(natal)
    dk_sign = _planet_sign(natal, dk)
    dk_dir = SIGN_DIRECTION.get(dk_sign, "East")
    votes.append({
        "signal": f"Spouse indicator planet ({dk}) in {dk_sign}",
        "direction": dk_dir,
        "weight": 2.5,
        "source": "D1_darakaraka",
    })

    # ── Signal 6: D9 7th lord (confirmatory) ─────────────────────────
    if d9 and d9.get("houses"):
        d9_7th_lord = _house_lord(d9, 7)
        d9_7th_sign = _planet_sign(d9, d9_7th_lord)
        d9_dir = SIGN_DIRECTION.get(d9_7th_sign, "East")
        votes.append({
            "signal": f"Marriage chart 7th lord ({d9_7th_lord}) in {d9_7th_sign}",
            "direction": d9_dir,
            "weight": 2.0,
            "source": "D9_7th_lord",
        })

    # ── Tally votes ──────────────────────────────────────────────────
    direction_scores: Counter = Counter()
    total_weight = 0.0
    for v in votes:
        direction_scores[v["direction"]] += v["weight"]
        total_weight += v["weight"]

    # Find primary direction
    if direction_scores:
        primary = direction_scores.most_common(1)[0]
        primary_direction = primary[0]
        primary_weight = primary[1]
    else:
        primary_direction = "East"
        primary_weight = 0

    # Confidence: how concentrated the votes are
    if total_weight > 0:
        concentration = primary_weight / total_weight
        direction_confidence = round(concentration * 100, 1)
    else:
        direction_confidence = 0.0

    # ── Distance estimation ──────────────────────────────────────────
    distance_estimate = _estimate_distance(natal, h7_lord, h7_lord_sign)

    # ── Build summary ────────────────────────────────────────────────
    sorted_dirs = direction_scores.most_common()
    dir_list = [f"{d} ({w:.1f})" for d, w in sorted_dirs[:3]]

    summary_parts = [
        f"Primary direction: {primary_direction} (confidence: {direction_confidence:.0f}%)",
        f"Top directions: {', '.join(dir_list)}",
        f"Distance: {distance_estimate['category']}",
    ]

    return {
        "primary_direction": primary_direction,
        "direction_votes": votes,
        "direction_scores": dict(direction_scores),
        "direction_confidence": direction_confidence,
        "distance_estimate": distance_estimate,
        "summary": " | ".join(summary_parts),
    }


# ═════════════════════════════════════════════════════════════════════════════
# Distance helper
# ═════════════════════════════════════════════════════════════════════════════

def _estimate_distance(
    natal: Dict[str, Any],
    h7_lord: str,
    h7_lord_sign: str,
) -> Dict[str, Any]:
    """Estimate the geographic distance of the partner.

    Rules:
      - 7th lord in Fixed sign   → same city / nearby (0-50 km)
      - 7th lord in Cardinal sign → different city / state (50-500 km)
      - 7th lord in Dual sign     → moderate distance (100-1000 km)
      - Rahu in H7/H9/H12        → foreign country likely
      - 7th lord in H12 or H9    → foreign travel connection
    """
    quality = SIGN_QUALITY.get(h7_lord_sign, "Dual")
    rahu_house = _planet_house(natal, "Rahu")
    h7_lord_house = _planet_house(natal, h7_lord)

    # Base category from sign quality
    if quality == "Fixed":
        base_cat = "same_city"
        base_prob = {"same_city": 0.55, "same_state": 0.25, "same_country": 0.15, "foreign": 0.05}
    elif quality == "Cardinal":
        base_cat = "different_city"
        base_prob = {"same_city": 0.15, "same_state": 0.40, "same_country": 0.30, "foreign": 0.15}
    else:  # Dual
        base_cat = "moderate_distance"
        base_prob = {"same_city": 0.20, "same_state": 0.30, "same_country": 0.30, "foreign": 0.20}

    factors = [f"7th lord ({h7_lord}) in {h7_lord_sign} ({quality} sign) → {base_cat}"]

    # Rahu influence
    foreign_boost = 0.0
    if rahu_house in (7, 9, 12):
        foreign_boost = 0.20
        factors.append(f"Rahu in H{rahu_house} → foreign connection probability ↑")
    elif rahu_house in (3, 6):
        foreign_boost = 0.10
        factors.append(f"Rahu in H{rahu_house} → some distance indicated")

    # 7th lord in 9th or 12th
    if h7_lord_house in (9, 12):
        foreign_boost += 0.15
        factors.append(f"7th lord in H{h7_lord_house} → foreign/distant partner")

    # Apply foreign boost
    if foreign_boost > 0:
        base_prob["foreign"] = min(0.70, base_prob.get("foreign", 0.05) + foreign_boost)
        # Redistribute
        remaining = 1.0 - base_prob["foreign"]
        other_total = sum(v for k, v in base_prob.items() if k != "foreign")
        if other_total > 0:
            for k in base_prob:
                if k != "foreign":
                    base_prob[k] = base_prob[k] / other_total * remaining

    # Round probabilities
    base_prob = {k: round(v, 2) for k, v in base_prob.items()}

    # Determine final category
    final_cat = max(base_prob, key=base_prob.get)

    cat_labels = {
        "same_city": "Partner likely from the same city or nearby area",
        "same_state": "Partner likely from the same state or region",
        "same_country": "Partner likely from the same country but different region",
        "different_city": "Partner likely from a different city",
        "moderate_distance": "Partner likely from a moderate distance",
        "foreign": "Partner likely from a foreign country or distant land",
    }

    return {
        "category": final_cat,
        "label": cat_labels.get(final_cat, "Distance unclear"),
        "probability_distribution": base_prob,
        "factors": factors,
    }
