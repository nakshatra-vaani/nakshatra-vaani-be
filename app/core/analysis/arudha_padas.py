"""
arudha_padas.py
---------------
Compute all 12 Arudha Padas (A1 through A12) per Jaimini Sutras.

Arudha Pada of house N = count signs from house N to its lord,
then count the same number from the lord. The resulting sign is the Arudha.

Special rules (Jaimini Sutra 1.1.30-32):
  - If the lord is IN the same house N → Arudha = 10th from house N
  - If the lord is in the 7th from house N → Arudha = 4th from house N

A1  = Arudha Lagna (most important; social image)
A7  = Darapada (spouse image; also called Upapada in some texts)
A12 = Upapada (used in marriage analysis — A12 of D1, or = A7 in some lineages)

Public API:
  compute_arudha_padas(houses, planets) -> Dict[str, Dict]
  compute_upapada(houses, planets) -> Dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from app.core.analysis.astrology_constants import SIGN_NAMES, SIGN_LORDS
SIGN_TO_IDX = {name: i for i, name in enumerate(SIGN_NAMES)}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sign_idx(sign_name: Optional[str]) -> Optional[int]:
    """Convert sign name to 0-based index."""
    if not sign_name:
        return None
    return SIGN_TO_IDX.get(sign_name)


def _idx_to_sign(idx: int) -> str:
    """Convert 0-based index to sign name."""
    return SIGN_NAMES[idx % 12]


def _house_sign(house_no: int, houses: dict) -> Optional[str]:
    """Get the sign on a house cusp."""
    h = houses.get(f"H{house_no}", {})
    if isinstance(h, dict):
        return h.get("sign") or h.get("rashi")
    return None


def _planet_sign_idx(planet: str, planets: dict) -> Optional[int]:
    """Get 0-based sign index the planet occupies."""
    p = planets.get(planet, {})
    if isinstance(p, dict):
        rashi = p.get("rashi")
        if rashi:
            return _sign_idx(rashi)
    return None


def _sign_distance(from_idx: int, to_idx: int) -> int:
    """
    Count signs from from_idx to to_idx (inclusive of to_idx).
    Range: 1..12 (1 = same sign, 7 = opposition, etc.)
    """
    return (to_idx - from_idx) % 12 + 1


# ---------------------------------------------------------------------------
# Core Arudha computation
# ---------------------------------------------------------------------------

def _compute_single_arudha(
    house_no: int,
    houses: dict,
    planets: dict,
) -> Dict[str, Any]:
    """
    Compute the Arudha Pada for a single house.

    Algorithm:
      1. Get the sign on house N → house_sign
      2. Get the lord of house_sign → lord
      3. Find lord's actual sign position → lord_sign
      4. Count signs from house_sign to lord_sign = D
      5. Count D signs from lord_sign = Arudha sign

    Special rules:
      - If D == 1 (lord in same house): Arudha = 10th from house_sign
      - If D == 7 (lord in 7th): Arudha = 4th from house_sign
    """
    house_sign_name = _house_sign(house_no, houses)
    if not house_sign_name:
        return {"arudha_sign": None, "house": house_no, "reason": "house_sign_unknown"}

    house_sign_idx = _sign_idx(house_sign_name)
    if house_sign_idx is None:
        return {"arudha_sign": None, "house": house_no, "reason": "sign_idx_unknown"}

    lord = SIGN_LORDS.get(house_sign_name)
    if not lord:
        return {"arudha_sign": None, "house": house_no, "reason": "lord_unknown"}

    lord_sign_idx = _planet_sign_idx(lord, planets)
    if lord_sign_idx is None:
        return {"arudha_sign": None, "house": house_no, "reason": "lord_position_unknown"}

    distance = _sign_distance(house_sign_idx, lord_sign_idx)

    # Special rules
    if distance == 1:
        # Lord IN the house itself → Arudha = 10th from house
        arudha_idx = (house_sign_idx + 9) % 12  # +9 = 10th house (0-indexed)
        rule = "lord_in_own_house_rule"
    elif distance == 7:
        # Lord in 7th from house → Arudha = 4th from house
        arudha_idx = (house_sign_idx + 3) % 12  # +3 = 4th house
        rule = "lord_in_7th_rule"
    else:
        # Normal: count same distance from lord
        arudha_idx = (lord_sign_idx + distance - 1) % 12
        rule = "standard"

    return {
        "arudha_sign": _idx_to_sign(arudha_idx),
        "arudha_sign_idx": arudha_idx,
        "house": house_no,
        "house_sign": house_sign_name,
        "lord": lord,
        "lord_sign": _idx_to_sign(lord_sign_idx),
        "distance": distance,
        "rule": rule,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_arudha_padas(
    houses: dict,
    planets: dict,
) -> Dict[str, Dict[str, Any]]:
    """
    Compute all 12 Arudha Padas (A1-A12).

    Args:
        houses: Dict with keys H1..H12, each containing {sign, planets, ...}
        planets: Dict mapping planet names to {rashi, longitude, ...}

    Returns:
        Dict mapping "A1".."A12" to arudha info dicts:
          {arudha_sign, arudha_sign_idx, house, house_sign, lord, lord_sign, distance, rule}
    """
    result: Dict[str, Dict[str, Any]] = {}
    for h in range(1, 13):
        key = f"A{h}"
        result[key] = _compute_single_arudha(h, houses, planets)
    return result


def compute_upapada(
    houses: dict,
    planets: dict,
) -> Dict[str, Any]:
    """
    Compute the Upapada Lagna (A12 — Arudha of 12th house).

    Used extensively in marriage analysis (Jaimini Sutras):
      - Sign of Upapada reveals spouse characteristics
      - Lord of Upapada and its dignity → quality of marriage
      - Planets aspecting Upapada → influences on marriage
      - 2nd from Upapada → sustenance of marriage

    Returns:
        Dict with upapada info plus additional marriage-relevant data:
          {arudha_sign, lord, lord_dignity, second_from_upapada, ...}
    """
    a12 = _compute_single_arudha(12, houses, planets)

    # Enrich with marriage-relevant data
    if a12.get("arudha_sign"):
        upa_sign = a12["arudha_sign"]
        upa_idx = a12["arudha_sign_idx"]
        upa_lord = SIGN_LORDS.get(upa_sign)

        # 2nd from Upapada
        second_idx = (upa_idx + 1) % 12
        second_sign = _idx_to_sign(second_idx)
        second_lord = SIGN_LORDS.get(second_sign)

        # Check lord's dignity
        lord_dignity = "neutral"
        if upa_lord:
            lord_data = planets.get(upa_lord, {})
            if isinstance(lord_data, dict):
                if lord_data.get("is_exalted"):
                    lord_dignity = "exalted"
                elif lord_data.get("is_debilitated"):
                    lord_dignity = "debilitated"
                elif lord_data.get("rashi") in (
                    [s for s, l in SIGN_LORDS.items() if l == upa_lord]
                ):
                    lord_dignity = "own_sign"

        a12["upapada_lord"] = upa_lord
        a12["upapada_lord_dignity"] = lord_dignity
        a12["second_from_upapada"] = second_sign
        a12["second_from_upapada_lord"] = second_lord

    return a12
