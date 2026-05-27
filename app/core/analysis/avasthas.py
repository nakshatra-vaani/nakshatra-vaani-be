"""
Planetary Avasthas (States) Calculator
======================================
Five classical avastha systems that describe a planet's state / alertness
and modify its capacity to deliver results.

Systems
-------
1. **Balaadi Avasthas** (5 states based on degree in sign):
   Bala (infant), Kumara (adolescent), Yuva (young adult),
   Vriddha (old), Mrita (dead).

2. **Jagradaadi Avasthas** (3 states based on sign placement):
   Jagrat (awake/own/exalted), Swapna (dreaming/friend),
   Sushupti (sleeping/enemy/debilitated).

3. **Deeptaadi Avasthas** (9 states combining dignity + aspect):
   Deepta (exalted), Swastha (own), Pramudita (friend),
   Shanta (benefic varga), Dina (neutral), Dukhita (enemy),
   Vikala (combust), Khala (debilitated), Bhita (in war).

4. **Sayanadi Avasthas** (12 activity-states from Parashara):
   Sayana (reclining), Upavesha (sitting), Netrapani (eye-in-hand),
   Prakasha (shining), Gamana (going), Agama (returning),
   Sabha (in assembly), Agama (approaching), Bhojana (eating),
   Nrityalipsa (desirous of dancing), Kautuka (curious), Nidraa (sleeping).

5. **Lajjitaadi Avasthas** (6 shame/honour states):
   Lajjita (ashamed), Garvita (proud), Kshudita (hungry),
   Trushita (thirsty), Mudita (happy), Kshobhita (agitated).

Reference: BPHS Ch. 45-47, Uttara Kalamrita, Jagannatha Hora.

Public API
----------
compute_avasthas(planets, houses) -> dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

from app.core.analysis.astrology_constants import (
    SIGN_NAMES as SIGNS, SIGN_LORDS, PLANET_OWN_SIGNS as OWN_SIGNS,
    PLANET_EXALTATION as EXALTATION, PLANET_DEBILITATION as DEBILITATION,
    NATURAL_BENEFICS, NATURAL_MALEFICS, PLANETS as PLANETS_9,
    PLANET_FRIENDS as FRIENDS, PLANET_ENEMIES as ENEMIES
)
from app.core.analysis.astrology_helpers import (
    get_planet_data as _get_planet,
    get_planet_rashi as _get_sign_helper,
    get_house_no as _get_house_no
)


def _norm(deg: float) -> float:
    return deg % 360.0


def _sign_index(deg: float) -> int:
    return int(_norm(deg) // 30) % 12


def _deg_in_sign(deg: float) -> float:
    return _norm(deg) % 30.0


def _get_sign(pdata: dict) -> str:
    return pdata.get("rashi") or "Aries"


def _get_deg(pdata: dict) -> float:
    return float(pdata.get("degree_in_sign", pdata.get("longitude", 0) % 30.0))


# ---------------------------------------------------------------------------
# 1. Balaadi Avasthas
# ---------------------------------------------------------------------------

def _balaadi_avastha(deg_in_sign: float, sign: str) -> Dict[str, Any]:
    """
    5 states based on degree in sign (6° each for odd signs, reversed for even):
    Odd signs:  0-6° Bala, 6-12° Kumara, 12-18° Yuva, 18-24° Vriddha, 24-30° Mrita
    Even signs: 0-6° Mrita, 6-12° Vriddha, 12-18° Yuva, 18-24° Kumara, 24-30° Bala
    """
    states = ["Bala", "Kumara", "Yuva", "Vriddha", "Mrita"]
    descriptions = {
        "Bala": "Infant state — planet is immature, gives only 25% results",
        "Kumara": "Adolescent state — developing, gives 50% results",
        "Yuva": "Young adult state — full vitality, gives 100% results",
        "Vriddha": "Old state — declining energy, gives 50% results",
        "Mrita": "Dead state — minimal capacity, gives only 12.5% results",
    }
    effectiveness = {"Bala": 25, "Kumara": 50, "Yuva": 100, "Vriddha": 50, "Mrita": 12.5}

    slot = min(int(deg_in_sign / 6.0), 4)

    # Even signs reverse the order
    sign_idx = SIGNS.index(sign) if sign in SIGNS else 0
    if sign_idx % 2 == 1:  # even sign (0-based odd index)
        slot = 4 - slot

    state = states[slot]
    return {
        "state": state,
        "description": descriptions[state],
        "effectiveness_pct": effectiveness[state],
    }


# ---------------------------------------------------------------------------
# 2. Jagradaadi Avasthas
# ---------------------------------------------------------------------------

def _jagradaadi_avastha(planet: str, sign: str) -> Dict[str, Any]:
    """
    3 states based on sign placement:
    - Jagrat (awake): planet in own/exaltation sign
    - Swapna (dreaming): planet in friend's sign
    - Sushupti (sleeping): planet in enemy/debilitation sign or neutral
    """
    if sign in OWN_SIGNS.get(planet, set()) or EXALTATION.get(planet) == sign:
        state = "Jagrat"
        desc = "Awake — planet is alert and fully functional in own/exalted sign"
        eff = 100
    elif SIGN_LORDS.get(sign) in FRIENDS.get(planet, set()):
        state = "Swapna"
        desc = "Dreaming — planet is comfortable but not at peak in friend's sign"
        eff = 66
    else:
        state = "Sushupti"
        desc = "Sleeping — planet is dull and restricted in neutral/enemy/debilitated sign"
        eff = 33
    return {"state": state, "description": desc, "effectiveness_pct": eff}


# ---------------------------------------------------------------------------
# 3. Deeptaadi Avasthas
# ---------------------------------------------------------------------------

def _deeptaadi_avastha(planet: str, pdata: dict, sign: str) -> Dict[str, Any]:
    """
    9 states combining dignity, combustion, retrogression:
    1. Deepta (radiant) — exalted
    2. Swastha (healthy) — own sign
    3. Pramudita (delighted) — great friend's sign
    4. Shanta (peaceful) — friend's sign
    5. Dina (poor) — neutral sign
    6. Dukhita (unhappy) — enemy's sign
    7. Vikala (deformed) — combust
    8. Khala (wicked) — debilitated
    9. Bhita (frightened) — in planetary war (defeated)
    """
    is_combust = pdata.get("is_combust", False)
    is_exalted = pdata.get("is_exalted", False)
    is_debilitated = pdata.get("is_debilitated", False)

    if is_combust and planet not in ("Sun", "Rahu", "Ketu"):
        return {"state": "Vikala", "description": "Deformed by combustion — severely weakened", "score": 2}
    if is_debilitated:
        return {"state": "Khala", "description": "Debilitated — gives twisted or minimal results", "score": 1}
    if is_exalted:
        return {"state": "Deepta", "description": "Radiant — exalted planet gives excellent results", "score": 10}
    if sign in OWN_SIGNS.get(planet, set()):
        return {"state": "Swastha", "description": "Healthy — planet in own sign functions well", "score": 8}

    lord = SIGN_LORDS.get(sign)
    if lord in FRIENDS.get(planet, set()):
        return {"state": "Shanta", "description": "Peaceful — planet in friend's sign gives good results", "score": 6}
    if lord in ENEMIES.get(planet, set()):
        return {"state": "Dukhita", "description": "Unhappy — planet in enemy's sign gives poor results", "score": 3}

    return {"state": "Dina", "description": "Ordinary — planet in neutral sign gives moderate results", "score": 5}


# ---------------------------------------------------------------------------
# 4. Lajjitaadi Avasthas (simplified)
# ---------------------------------------------------------------------------

def _lajjitaadi_avastha(planet: str, pdata: dict, sign: str, houses: dict) -> Dict[str, Any]:
    """
    6 shame/honour states:
    - Lajjita (ashamed): planet in 5th house conjunct Rahu/Ketu/Saturn/Mars
    - Garvita (proud): planet in exaltation or moolatrikona
    - Kshudita (hungry): planet in enemy sign conjunct enemy or aspected by enemy
    - Trushita (thirsty): planet in watery sign aspected by enemy with no benefic aspect
    - Mudita (happy): planet in friend's sign conjunct/aspected by Jupiter or benefic lord
    - Kshobhita (agitated): planet conjunct Sun (combust) and aspected by malefic
    """
    is_exalted = pdata.get("is_exalted", False)
    is_combust = pdata.get("is_combust", False)

    if is_exalted:
        return {"state": "Garvita", "description": "Proud — planet is exalted, gives strong positive results", "score": 9}

    lord = SIGN_LORDS.get(sign)
    if lord in FRIENDS.get(planet, set()):
        return {"state": "Mudita", "description": "Happy — planet in friend's sign, inclined to give good results", "score": 7}

    if is_combust and planet not in ("Sun", "Rahu", "Ketu"):
        return {"state": "Kshobhita", "description": "Agitated — combust and stressed, gives disturbing results", "score": 2}

    if lord in ENEMIES.get(planet, set()):
        return {"state": "Kshudita", "description": "Hungry — planet in enemy sign, starved for resources", "score": 3}

    # Watery signs: Cancer, Scorpio, Pisces
    watery = {"Cancer", "Scorpio", "Pisces"}
    if sign in watery and lord in ENEMIES.get(planet, set()):
        return {"state": "Trushita", "description": "Thirsty — in watery enemy sign, emotionally strained", "score": 3}

    return {"state": "Mudita", "description": "Neutral-leaning-happy — no strong negative avastha triggered", "score": 6}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_avasthas(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute all 4 avastha systems for every planet.

    Parameters
    ----------
    planets : dict
        Enriched planet data.
    houses : dict
        D1 house data.

    Returns
    -------
    dict keyed by planet name, each containing all avastha results,
    plus ``summary`` list.
    """
    result = {}
    summary_lines = []

    for planet in PLANETS_9:
        pdata = planets.get(planet)
        if not pdata or not isinstance(pdata, dict):
            continue

        sign = _get_sign(pdata)
        deg = _get_deg(pdata)

        balaadi = _balaadi_avastha(deg, sign)
        jagradaadi = _jagradaadi_avastha(planet, sign)
        deeptaadi = _deeptaadi_avastha(planet, pdata, sign)
        lajjitaadi = _lajjitaadi_avastha(planet, pdata, sign, houses)

        # Composite effectiveness = weighted average
        composite = (
            balaadi["effectiveness_pct"] * 0.3 +
            jagradaadi["effectiveness_pct"] * 0.25 +
            deeptaadi["score"] * 10 * 0.25 +
            lajjitaadi["score"] * (100.0 / 9.0) * 0.2
        )
        composite = min(round(composite, 1), 100.0)

        if composite >= 75:
            overall = "Highly Active"
        elif composite >= 50:
            overall = "Moderately Active"
        elif composite >= 30:
            overall = "Weakly Active"
        else:
            overall = "Nearly Dormant"

        result[planet] = {
            "balaadi": balaadi,
            "jagradaadi": jagradaadi,
            "deeptaadi": deeptaadi,
            "lajjitaadi": lajjitaadi,
            "composite_effectiveness": composite,
            "overall_state": overall,
        }

        summary_lines.append(
            f"{planet}: {balaadi['state']} / {jagradaadi['state']} / "
            f"{deeptaadi['state']} / {lajjitaadi['state']} → "
            f"{composite:.0f}% ({overall})"
        )

    result["summary"] = summary_lines

    logger.info(
        "[AVASTHAS] Computed for %d planets",
        len([p for p in PLANETS_9 if p in result]),
    )

    return result
