"""
ashtakavarga.py
---------------
Computes Bhinnashtakavarga (BAV) and Sarvashtakavarga (SAV) for a natal chart.

Classical rules (Parashara / Mantreswara):
  - Seven classical planets each have their own BAV chart (12 bindu values, one per sign).
  - Each BAV chart is built from 8 reference sources (Sun, Moon, Mars, Mercury,
    Jupiter, Venus, Saturn, Lagna). Each reference contributes 0 or 1 bindu to
    certain signs per fixed offset tables.
  - SAV = sign-wise sum of all 7 BAV charts.
    Max bindus per sign in each BAV = 8 → SAV max per sign = 56.

Public API
----------
    compute_ashtakavarga(planet_signs, lagna_sign) -> {
        "BAV": {planet_name: [12 ints]},          # bindu count per sign for each planet
        "SAV": [12 ints],                           # total bindus per sign (0–56)
        "BAV_total": {planet_name: int},            # sum across 12 signs per planet
        "SAV_total": int,                           # grand total (should be ~337 on average)
    }

    sign_name_to_idx(name) -> int   # "Aries" -> 0, "Pisces" -> 11
    idx_to_sign_name(idx) -> str    # 0 -> "Aries"
"""

from typing import Dict, List, Optional, Union
import json, os, logging

_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sign-index bidirectional mapping
# ---------------------------------------------------------------------------
from app.core.analysis.astrology_constants import SIGN_NAMES as ZODIAC, SIGN_LORDS
_SIGN_TO_IDX = {name: i for i, name in enumerate(ZODIAC)}

# Aliases / alternate spellings sometimes used
_ALIASES: Dict[str, str] = {
    "Mesh": "Aries", "Vrish": "Taurus", "Mithun": "Gemini",
    "Kark": "Cancer", "Karka": "Cancer", "Simha": "Leo",
    "Kanya": "Virgo", "Tula": "Libra", "Vrischik": "Scorpio",
    "Vrishchika": "Scorpio", "Dhanu": "Sagittarius",
    "Makar": "Capricorn", "Kumbh": "Aquarius", "Meen": "Pisces",
}


def sign_name_to_idx(name: str) -> Optional[int]:
    """Convert sign name (English or common Sanskrit) to 0-based index. Returns None on failure."""
    if not name:
        return None
    # Exact match
    idx = _SIGN_TO_IDX.get(name)
    if idx is not None:
        return idx
    # Title-case check
    idx = _SIGN_TO_IDX.get(name.title())
    if idx is not None:
        return idx
    # Alias check
    canonical = _ALIASES.get(name) or _ALIASES.get(name.title())
    if canonical:
        return _SIGN_TO_IDX[canonical]
    return None


def idx_to_sign_name(idx: int) -> str:
    """Convert 0-based sign index to English sign name."""
    return ZODIAC[int(idx) % 12]


# ---------------------------------------------------------------------------
# Classical Bhinnashtakavarga bindu-position tables
# (Parashara Hora Shastra / Mantreswara Phaladeepika)
#
# BINDU_RULES[target_planet][reference_source] = list of 1-based position
# offsets counted FROM the reference source's sign.
#
# Bindu is awarded to sign at: (ref_sign_idx + offset - 1) % 12
# ---------------------------------------------------------------------------
CLASSICAL_PLANETS: List[str] = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]

BINDU_RULES: Dict[str, Dict[str, List[int]]] = {
    "Sun": {
        "Sun":     [1, 2, 4, 7, 8, 9, 10, 11],
        "Moon":    [3, 6, 10, 11],
        "Mars":    [1, 2, 4, 7, 8, 9, 10, 11],
        "Mercury": [3, 5, 6, 9, 10, 11, 12],
        "Jupiter": [5, 6, 9, 11],
        "Venus":   [6, 7, 12],
        "Saturn":  [1, 2, 4, 7, 8, 9, 10, 11],
        "Lagna":   [3, 4, 6, 10, 11, 12],
    },
    "Moon": {
        "Sun":     [3, 6, 7, 8, 10, 11],
        "Moon":    [1, 3, 6, 7, 10, 11],
        "Mars":    [2, 3, 5, 6, 9, 10, 11],
        "Mercury": [1, 3, 4, 5, 7, 8, 10, 11],
        "Jupiter": [1, 4, 7, 8, 10, 11, 12],
        "Venus":   [3, 4, 5, 7, 9, 10, 11],
        "Saturn":  [3, 5, 6, 11],
        "Lagna":   [3, 6, 10, 11],
    },
    "Mars": {
        "Sun":     [3, 5, 6, 10, 11],
        "Moon":    [3, 6, 11],
        "Mars":    [1, 2, 4, 7, 8, 10, 11],
        "Mercury": [3, 5, 6, 11],
        "Jupiter": [6, 10, 11, 12],
        "Venus":   [6, 8, 11, 12],
        "Saturn":  [1, 4, 7, 8, 9, 10, 11],
        "Lagna":   [1, 2, 4, 8, 10, 11],
    },
    "Mercury": {
        "Sun":     [5, 6, 9, 11, 12],
        "Moon":    [2, 4, 6, 8, 10, 11],
        "Mars":    [1, 2, 4, 7, 8, 9, 10, 11],
        "Mercury": [1, 3, 5, 6, 9, 10, 11, 12],
        "Jupiter": [6, 8, 11, 12],
        "Venus":   [1, 2, 3, 4, 5, 8, 9, 11],
        "Saturn":  [1, 2, 4, 7, 8, 9, 10, 11],
        "Lagna":   [1, 2, 4, 6, 8, 10, 11],
    },
    "Jupiter": {
        "Sun":     [1, 2, 3, 4, 7, 8, 9, 10, 11],
        "Moon":    [2, 5, 7, 9, 11],
        "Mars":    [1, 2, 4, 7, 8, 10, 11],
        "Mercury": [1, 2, 4, 5, 6, 9, 10, 11],
        "Jupiter": [1, 2, 3, 4, 7, 8, 10, 11],
        "Venus":   [2, 5, 6, 9, 10, 11],
        "Saturn":  [3, 5, 6, 12],
        "Lagna":   [1, 2, 4, 5, 6, 7, 9, 10, 11],
    },
    "Venus": {
        "Sun":     [8, 11, 12],
        "Moon":    [1, 2, 3, 4, 5, 8, 9, 11, 12],
        "Mars":    [3, 4, 6, 9, 11, 12],
        "Mercury": [3, 5, 6, 9, 11],
        "Jupiter": [5, 8, 9, 10, 11],
        "Venus":   [1, 2, 3, 4, 5, 8, 9, 10, 11],
        "Saturn":  [3, 4, 5, 8, 9, 10, 11],
        "Lagna":   [1, 2, 3, 4, 5, 8, 9, 11],
    },
    "Saturn": {
        "Sun":     [1, 2, 4, 7, 8, 10, 11],
        "Moon":    [3, 6, 11],
        "Mars":    [3, 5, 6, 10, 11, 12],
        "Mercury": [6, 8, 9, 10, 11, 12],
        "Jupiter": [5, 6, 11, 12],
        "Venus":   [6, 11, 12],
        "Saturn":  [3, 5, 6, 11],
        "Lagna":   [1, 3, 4, 6, 10, 11],
    },
}

# Expected canonical BAV totals (sum of all bindus across 12 signs per planet)
# These are fixed by the Mantreswara / Parashara rule-set encoded above.
# NOTE: Mars = 40 because the Lagna-row contribution is included; some other
# editions (B.V. Raman) omit one entry and give 39.  Grand total here = 338.
EXPECTED_BAV_TOTALS: Dict[str, int] = {
    "Sun":     48,
    "Moon":    49,
    "Mars":    40,
    "Mercury": 54,
    "Jupiter": 56,
    "Venus":   52,
    "Saturn":  39,
}  # Grand total across 7 planets = 338


# ---------------------------------------------------------------------------
# Core computation
# ---------------------------------------------------------------------------

def _planet_sign_idx(planet: str, planets_dict: dict) -> Optional[int]:
    """Extract sign index (0-11) for a planet from a planets dict."""
    if not isinstance(planets_dict, dict):
        return None
    pdata = planets_dict.get(planet)
    if not isinstance(pdata, dict):
        return None
    rashi = pdata.get("rashi") or pdata.get("sign")
    if rashi is None:
        return None
    if isinstance(rashi, int):
        return int(rashi) % 12
    return sign_name_to_idx(str(rashi))


def compute_ashtakavarga(
    planets: Dict[str, dict],
    lagna_sign: Union[int, str],
) -> Dict:
    """
    Compute Bhinnashtakavarga (BAV) and Sarvashtakavarga (SAV).

    Parameters
    ----------
    planets : dict
        Each classical planet mapped to its data dict containing ``rashi``
        (sign name or 0-based index).  Missing planets are silently skipped.
    lagna_sign : int | str
        Sign of the Ascendant — either a 0-based index (0=Aries…11=Pisces)
        or an English sign name.

    Returns
    -------
    dict with keys:
        ``BAV``       : {planet: [12 ints]}   — per-sign bindu count (0–8) per planet
        ``SAV``       : [12 ints]             — summed bindus per sign (0–56)
        ``BAV_total`` : {planet: int}         — sum across all signs per planet
        ``SAV_total`` : int                   — grand total SAV bindus
    """
    # Resolve lagna sign index
    if isinstance(lagna_sign, str):
        lagna_idx = sign_name_to_idx(lagna_sign)
        if lagna_idx is None:
            raise ValueError(f"Unknown lagna sign: {lagna_sign!r}")
    else:
        lagna_idx = int(lagna_sign) % 12

    # Collect sign indices for all 8 reference sources
    sources: Dict[str, Optional[int]] = {p: _planet_sign_idx(p, planets) for p in CLASSICAL_PLANETS}
    sources["Lagna"] = lagna_idx  # always present

    # Compute BAV for each target planet
    bav: Dict[str, List[int]] = {}
    for planet in CLASSICAL_PLANETS:
        chart = [0] * 12
        rules = BINDU_RULES.get(planet, {})
        for source, offsets in rules.items():
            ref_idx = sources.get(source)
            if ref_idx is None:
                continue  # planet absent from chart — skip contributing bindus
            for offset in offsets:
                target_sign = (ref_idx + offset - 1) % 12
                chart[target_sign] += 1
        bav[planet] = chart

    # SAV = element-wise sum of all 7 BAV charts
    sav: List[int] = [sum(bav[p][i] for p in CLASSICAL_PLANETS) for i in range(12)]

    return {
        "BAV": bav,
        "SAV": sav,
        "BAV_total": {p: sum(bav[p]) for p in CLASSICAL_PLANETS},
        "SAV_total": sum(sav),
    }


# ---------------------------------------------------------------------------
# Convenience helpers
# ---------------------------------------------------------------------------

def sav_label(bindu_count: int) -> str:
    """Qualitative label for a Sarvashtakavarga bindu count (0–56 scale)."""
    if bindu_count >= 30:
        return "Excellent"
    if bindu_count >= 25:
        return "Good"
    if bindu_count >= 20:
        return "Average"
    if bindu_count >= 14:
        return "Below Average"
    return "Weak"


def bav_label(planet: str, bindu_count: int) -> str:
    """
    Qualitative label for a single-planet BAV bindu count (0–8 scale).
    Threshold differs per planet because their maximum BAV totals differ.
    Common rule: ≥5 = strong, 4 = average, ≤3 = weak.
    """
    if bindu_count >= 6:
        return "Strong"
    if bindu_count >= 4:
        return "Average"
    return "Weak"


# ---------------------------------------------------------------------------
# Sign lordship data (loaded once)
# ---------------------------------------------------------------------------
_SIGN_LORD: Dict[int, str] = {i: SIGN_LORDS[name] for i, name in enumerate(ZODIAC)}


# ---------------------------------------------------------------------------
# Trikona Shodhana  (BPHS ch.66 – "reduction by trines")
# ---------------------------------------------------------------------------
# For each BAV chart, within each trikona group (0-4-8, 1-5-9, 2-6-10, 3-7-11)
# the MINIMUM bindu count among the three signs is subtracted from all three.
# This zeros out the weakest sign and reveals differential strength.
# ---------------------------------------------------------------------------

_TRIKONA_GROUPS: List[List[int]] = [
    [0, 4, 8],    # Aries / Leo / Sagittarius         (Fire)
    [1, 5, 9],    # Taurus / Virgo / Capricorn         (Earth)
    [2, 6, 10],   # Gemini / Libra / Aquarius           (Air)
    [3, 7, 11],   # Cancer / Scorpio / Pisces           (Water)
]


def trikona_shodhana(bav: Dict[str, List[int]]) -> Dict[str, List[int]]:
    """
    Apply Trikona Shodhana to each planet's BAV chart.

    For every trine group (fire/earth/air/water – signs 1-5-9, 2-6-10 etc.)
    the minimum bindu value among the three signs in the group is subtracted
    from each member.

    Parameters
    ----------
    bav : dict  {planet: [12 ints]}  — raw BAV from compute_ashtakavarga.

    Returns
    -------
    dict  {planet: [12 ints]}  — reduced BAV (values ≥ 0).
    """
    reduced: Dict[str, List[int]] = {}
    for planet, chart in bav.items():
        new_chart = list(chart)  # copy
        for group in _TRIKONA_GROUPS:
            vals = [new_chart[g] for g in group]
            min_val = min(vals)
            for g in group:
                new_chart[g] -= min_val
        reduced[planet] = new_chart
    return reduced


# ---------------------------------------------------------------------------
# Ekadhipathya Shodhana  (BPHS ch.66 – "reduction by same-lordship")
# ---------------------------------------------------------------------------
# When two signs share the same lord (e.g. Mars owns Aries=0 & Scorpio=7),
# one sign's BAV bindus are reduced.
#
# Rule per BPHS:
#   1. If lord is in one of the two owned signs → the OTHER sign keeps its
#      value; the lord's occupied sign is reduced to 0.
#   2. If lord is in neither, keep the sign with the HIGHER bindus, reduce
#      the other to 0.
#   3. Exception: if one of the pair is a rashi with a planet (occupied by
#      any planet), prefer to keep that rashi's bindus.
#
# The Sun (Leo only) and Moon (Cancer only) own one sign each and are exempt.
# ---------------------------------------------------------------------------

def _lord_sign_idx(planet_signs: Dict[str, Optional[int]], lord: str) -> Optional[int]:
    """Sign index where the lord is placed (from planet_signs lookup)."""
    return planet_signs.get(lord)


def ekadhipathya_shodhana(
    bav: Dict[str, List[int]],
    planet_signs: Dict[str, Optional[int]],
) -> Dict[str, List[int]]:
    """
    Apply Ekadhipathya Shodhana to each planet's BAV chart.

    Parameters
    ----------
    bav           : {planet: [12 ints]} — BAV (preferably after trikona shodhana).
    planet_signs  : {planet_name: sign_idx(0-11) or None}  — sign placements.

    Returns
    -------
    dict  {planet: [12 ints]}  — reduced BAV.
    """
    # Build lord → [sign_indices] mapping
    lord_to_signs: Dict[str, List[int]] = {}
    for idx, lord in _SIGN_LORD.items():
        lord_to_signs.setdefault(lord, []).append(idx)

    # Build set of occupied sign indices (any planet present)
    occupied_signs: set = set()
    for p, sidx in planet_signs.items():
        if sidx is not None:
            occupied_signs.add(sidx)

    reduced: Dict[str, List[int]] = {}
    for planet, chart in bav.items():
        new_chart = list(chart)
        for lord, signs in lord_to_signs.items():
            if len(signs) != 2:
                continue  # Sun, Moon own only one sign — skip
            s1, s2 = sorted(signs)
            lord_pos = _lord_sign_idx(planet_signs, lord)

            # Decide which sign to zero out
            if lord_pos == s1:
                # Lord is in s1 → zero s1 (keep s2)
                new_chart[s1] = 0
            elif lord_pos == s2:
                # Lord is in s2 → zero s2 (keep s1)
                new_chart[s2] = 0
            else:
                # Lord in neither → keep higher; if tied keep occupied one
                v1, v2 = new_chart[s1], new_chart[s2]
                if v1 > v2:
                    new_chart[s2] = 0
                elif v2 > v1:
                    new_chart[s1] = 0
                else:
                    # Tied: prefer the occupied sign
                    if s1 in occupied_signs and s2 not in occupied_signs:
                        new_chart[s2] = 0
                    elif s2 in occupied_signs and s1 not in occupied_signs:
                        new_chart[s1] = 0
                    else:
                        # Both or neither occupied — reduce later sign by convention
                        new_chart[s2] = 0
        reduced[planet] = new_chart
    return reduced


# ---------------------------------------------------------------------------
# Combined reduction + Prastharashtakavarga (reduced SAV)
# ---------------------------------------------------------------------------

def compute_reduced_ashtakavarga(
    planets: Dict[str, dict],
    lagna_sign: Union[int, str],
) -> Dict:
    """
    Compute full Ashtakavarga with both Trikona and Ekadhipathya reductions.

    Returns
    -------
    dict with keys:
        ``BAV``            : raw BAV  {planet: [12 ints]}
        ``SAV``            : raw SAV  [12 ints]
        ``BAV_total``      : raw totals per planet
        ``SAV_total``      : raw grand total
        ``BAV_reduced``    : reduced BAV  {planet: [12 ints]}
        ``SAV_reduced``    : reduced SAV  [12 ints]
        ``BAV_reduced_total`` : reduced totals per planet
        ``SAV_reduced_total`` : reduced grand total
    """
    raw = compute_ashtakavarga(planets, lagna_sign)

    # Build planet_signs for ekadhipathya
    planet_signs: Dict[str, Optional[int]] = {}
    for p in CLASSICAL_PLANETS:
        planet_signs[p] = _planet_sign_idx(p, planets)

    # Step 1 – trikona
    after_trikona = trikona_shodhana(raw["BAV"])
    # Step 2 – ekadhipathya
    after_ekad = ekadhipathya_shodhana(after_trikona, planet_signs)

    sav_reduced = [sum(after_ekad[p][i] for p in CLASSICAL_PLANETS) for i in range(12)]

    return {
        **raw,
        "BAV_reduced": after_ekad,
        "SAV_reduced": sav_reduced,
        "BAV_reduced_total": {p: sum(after_ekad[p]) for p in CLASSICAL_PLANETS},
        "SAV_reduced_total": sum(sav_reduced),
    }
