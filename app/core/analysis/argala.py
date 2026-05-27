"""
Argala (Intervention) Analysis — Jaimini System
================================================
Compute Argala (planetary intervention/influence) on each house and planet
per Jaimini Sutras and BPHS chapter 31.

Argala is the concept that planets in certain houses from a reference point
"intervene" in (support or obstruct) that point's significations.

Rules
-----
1. **Primary Argala** — planets in houses 2, 4, 11 from a house/planet give
   positive Argala (support).
2. **Secondary Argala** — planet in house 5 from reference gives secondary support.
3. **Obstruction (Virodha Argala)** — planets in houses 3, 10, 12 respectively
   can obstruct the Argala from 2, 4, 11.  House 9 obstructs 5th Argala.
4. **Obstruction is cancelled** if the Argala-giving house has MORE planets
   (or stronger planets) than the obstructing house.
5. **Malefic Argala from 3rd** — malefics in 3rd give a special negative Argala
   that is hard to obstruct.

Strength
--------
- More planets = stronger Argala.
- Benefics give positive Argala; malefics give negative (challenging) Argala.
- Exalted / own-sign planets give especially strong Argala.

Reference: Jaimini Sutras 1.1.8-1.1.15, BPHS Ch. 31, Sanjay Rath.

Public API
----------
compute_argala(planets, houses) -> dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

from app.core.analysis.astrology_constants import SIGN_NAMES as SIGNS, NATURAL_BENEFICS, NATURAL_MALEFICS

# Argala houses and their obstructors
# (argala_offset, obstruction_offset, argala_type)
ARGALA_PAIRS = [
    (2,  12, "primary"),    # 2nd house Argala, obstructed by 12th
    (4,  10, "primary"),    # 4th house Argala, obstructed by 10th
    (11, 3,  "primary"),    # 11th house Argala, obstructed by 3rd
    (5,  9,  "secondary"),  # 5th house Argala, obstructed by 9th
]


def _get_planets_in_house(house_num: int, houses: dict) -> List[str]:
    """Get list of planet names in a specific house."""
    h_key = f"H{house_num}"
    h_data = houses.get(h_key, {})
    if isinstance(h_data, dict):
        planets_list = h_data.get("planets", [])
        if isinstance(planets_list, list):
            return [p for p in planets_list if isinstance(p, str)]
    return []


def _is_benefic(planet: str) -> bool:
    return planet in NATURAL_BENEFICS


def _is_malefic(planet: str) -> bool:
    return planet in NATURAL_MALEFICS


def _planet_strength_score(planet: str, planets: dict) -> float:
    """Simple strength score for a planet (for Argala comparison)."""
    pdata = planets.get(planet, {})
    if not isinstance(pdata, dict):
        return 1.0
    score = 1.0
    if pdata.get("is_exalted"):
        score += 1.0
    if pdata.get("is_debilitated"):
        score -= 0.5
    return score


def _compute_argala_for_house(
    ref_house: int,
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute all Argala on a single reference house.

    Returns dict with argala details, net support score, and obstructions.
    """
    argalas = []
    total_support = 0.0
    total_obstruction = 0.0

    for argala_offset, obstruct_offset, argala_type in ARGALA_PAIRS:
        # Argala-giving house
        giving_house = ((ref_house - 1 + argala_offset) % 12) + 1
        # Obstructing house
        obstruct_house = ((ref_house - 1 + obstruct_offset) % 12) + 1

        giving_planets = _get_planets_in_house(giving_house, houses)
        obstruct_planets = _get_planets_in_house(obstruct_house, houses)

        if not giving_planets:
            continue  # No Argala from this direction

        # Argala strength = sum of planet strengths in giving house
        giving_strength = sum(_planet_strength_score(p, planets) for p in giving_planets)
        obstruct_strength = sum(_planet_strength_score(p, planets) for p in obstruct_planets)

        # Determine if obstruction cancels the Argala
        is_obstructed = obstruct_strength >= giving_strength and len(obstruct_planets) > 0

        # Nature: benefic vs malefic Argala
        benefic_count = sum(1 for p in giving_planets if _is_benefic(p))
        malefic_count = sum(1 for p in giving_planets if _is_malefic(p))
        nature = "supportive" if benefic_count >= malefic_count else "challenging"

        net_strength = giving_strength - (obstruct_strength if not is_obstructed else 0)

        entry = {
            "from_house": giving_house,
            "offset": argala_offset,
            "type": argala_type,
            "giving_planets": giving_planets,
            "giving_strength": round(giving_strength, 2),
            "obstruct_house": obstruct_house,
            "obstruct_planets": obstruct_planets,
            "obstruct_strength": round(obstruct_strength, 2),
            "is_obstructed": is_obstructed,
            "nature": nature,
            "net_strength": round(net_strength, 2),
        }
        argalas.append(entry)

        if not is_obstructed:
            if nature == "supportive":
                total_support += net_strength
            else:
                total_obstruction += net_strength

    # Special: malefics in 3rd from house give unobstructable negative Argala
    third_house = ((ref_house - 1 + 3) % 12) + 1
    third_planets = _get_planets_in_house(third_house, houses)
    malefics_in_3rd = [p for p in third_planets if _is_malefic(p)]
    if malefics_in_3rd:
        argalas.append({
            "from_house": third_house,
            "offset": 3,
            "type": "special_malefic",
            "giving_planets": malefics_in_3rd,
            "giving_strength": round(sum(_planet_strength_score(p, planets) for p in malefics_in_3rd), 2),
            "obstruct_house": None,
            "obstruct_planets": [],
            "obstruct_strength": 0,
            "is_obstructed": False,
            "nature": "challenging",
            "net_strength": round(sum(_planet_strength_score(p, planets) for p in malefics_in_3rd), 2),
        })
        total_obstruction += sum(_planet_strength_score(p, planets) for p in malefics_in_3rd)

    net_score = total_support - total_obstruction
    if net_score > 2:
        label = "Strongly Supported"
    elif net_score > 0:
        label = "Moderately Supported"
    elif net_score > -2:
        label = "Neutral / Mildly Challenged"
    else:
        label = "Significantly Challenged"

    return {
        "house": ref_house,
        "argalas": argalas,
        "total_support": round(total_support, 2),
        "total_obstruction": round(total_obstruction, 2),
        "net_score": round(net_score, 2),
        "label": label,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_argala(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute Argala analysis for all 12 houses.

    Parameters
    ----------
    planets : dict
        Enriched planet data.
    houses : dict
        D1 house data with planet placements.

    Returns
    -------
    dict
        Per-house Argala analysis keyed by ``H1``..``H12``, plus ``summary``.
    """
    result = {}
    summary_lines = []
    strong_houses = []
    challenged_houses = []

    for h in range(1, 13):
        argala = _compute_argala_for_house(h, planets, houses)
        result[f"H{h}"] = argala

        if argala["net_score"] > 1:
            strong_houses.append(h)
        elif argala["net_score"] < -1:
            challenged_houses.append(h)

        if argala["argalas"]:
            active = [a for a in argala["argalas"] if not a["is_obstructed"]]
            if active:
                summary_lines.append(
                    f"House {h}: {len(active)} active Argala(s), "
                    f"net={argala['net_score']:.1f} ({argala['label']})"
                )

    result["summary"] = {
        "strong_houses": strong_houses,
        "challenged_houses": challenged_houses,
        "details": summary_lines,
        "interpretation": (
            f"Houses {', '.join(str(h) for h in strong_houses) or 'none'} receive "
            f"strong support from planetary interventions. "
            f"Houses {', '.join(str(h) for h in challenged_houses) or 'none'} face "
            f"significant challenges from malefic interventions."
        ),
    }

    logger.info(
        "[ARGALA] Strong houses: %s, Challenged: %s",
        strong_houses, challenged_houses,
    )

    return result
