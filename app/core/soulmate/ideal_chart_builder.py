"""
soulmate/ideal_chart_builder.py
--------------------------------
Builds a precise "ideal partner chart specification" from the blueprint and
user's natal chart.  This is the analytical backbone of the reverse-
engineering approach: instead of brute-force scanning 30K date/time/geo
combinations, we compute *exactly* what planet positions would maximise
each matching layer, then hand that spec to the ephemeris inverter.

Public API:
    build_ideal_chart_spec(natal, d9, blueprint) -> dict

Classical sources: BPHS, Jaimini Sutras, Phaladeepika.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from .config import (
    ZODIAC_SIGNS, SIGN_INDEX, SIGN_LORDS, SIGN_ELEMENT,
    PLANET_EXALTATION, PLANET_DEBILITATION, PLANET_OWN_SIGNS,
    ELEMENT_COMPAT,
    sign_from_longitude, sign_to_element,
)

_log = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# D9 (Navamsha) constants and helpers
# ═══════════════════════════════════════════════════════════════════════════════

# Starting D9 sign for each D1 sign (Fire→Aries, Earth→Cap, Air→Libra, Water→Cancer)
_NAV_STARTS = [0, 9, 6, 3, 0, 9, 6, 3, 0, 9, 6, 3]
_NAV_SLOT = 30.0 / 9.0  # 3.3333...° per pada

# Friendships used for F3 scoring (from matching/config.py)
_PLANET_FRIENDS: Dict[str, List[str]] = {
    "Sun":     ["Moon", "Mars", "Jupiter"],
    "Moon":    ["Sun", "Mercury"],
    "Mars":    ["Sun", "Moon", "Jupiter"],
    "Mercury": ["Sun", "Venus"],
    "Jupiter": ["Sun", "Moon", "Mars"],
    "Venus":   ["Mercury", "Saturn"],
    "Saturn":  ["Mercury", "Venus"],
}


def _d9_sign_from_longitude(lon: float) -> int:
    """Compute the D9 (navamsha) sign index for a sidereal longitude."""
    lon = float(lon) % 360.0
    d1_sign = int(lon // 30)
    deg_in_sign = lon % 30.0
    pada = min(int(deg_in_sign / _NAV_SLOT), 8)
    return (_NAV_STARTS[d1_sign] + pada) % 12


def _asc_degree_ranges_for_d9_sign(target_d9_idx: int) -> List[Tuple[int, float, float]]:
    """Return all (d1_sign_idx, deg_start_in_sign, deg_end_in_sign) ranges whose
    navamsha maps to *target_d9_idx*.

    Each result is a pada within a D1 sign.  Absolute longitude =
    d1_sign_idx * 30 + deg_start_in_sign.
    """
    ranges: List[Tuple[int, float, float]] = []
    for d1_sign in range(12):
        start = _NAV_STARTS[d1_sign]
        for pada in range(9):
            if (start + pada) % 12 == target_d9_idx:
                deg_lo = pada * _NAV_SLOT
                deg_hi = min((pada + 1) * _NAV_SLOT, 30.0)
                ranges.append((d1_sign, round(deg_lo, 4), round(deg_hi, 4)))
    return ranges


def _best_d9_asc_targets(
    user_d9_lagna_lord: str,
    user_d9_h7_lord: str,
    user_d9_h7_lord_d9_sign_idx: int,
) -> List[Dict[str, Any]]:
    """Rank all 12 possible partner D9 ASC signs by combined F3+F4 potential.

    Factor 3 (14 pts): Same D9 lagna lord = 14, friends = 10, neutral = 5, enemy = 1
    Factor 4 first-half (~7 pts): User D9 H7 lord in partner D9 H1 or H7

    Returns ranked list with {d9_sign_idx, sign_name, f3_score, f4_half_score, total}.
    """
    results = []
    for d9_idx in range(12):
        d9_sign = ZODIAC_SIGNS[d9_idx]
        d9_lord = SIGN_LORDS.get(d9_sign, "")

        # F3: D9 lagna lord compatibility
        if d9_lord == user_d9_lagna_lord:
            f3 = 14.0
        elif d9_lord in _PLANET_FRIENDS.get(user_d9_lagna_lord, []):
            f3 = 10.0
        elif user_d9_lagna_lord in _PLANET_FRIENDS.get(d9_lord, []):
            f3 = 10.0  # mutual friendship
        else:
            f3 = 5.0   # neutral or enemy (simplified)

        # F4 first-half: user D9 H7 lord sign → partner D9 house
        # partner D9 H1 = d9_idx, H7 = (d9_idx + 6) % 12
        partner_h1 = d9_idx
        partner_h7 = (d9_idx + 6) % 12
        if user_d9_h7_lord_d9_sign_idx == partner_h1 or user_d9_h7_lord_d9_sign_idx == partner_h7:
            f4_half = 7.0
        elif user_d9_h7_lord_d9_sign_idx in {(d9_idx + i) % 12 for i in (0, 3, 6, 9)}:
            f4_half = 5.0  # kendra
        elif user_d9_h7_lord_d9_sign_idx in {(d9_idx + i) % 12 for i in (0, 4, 8)}:
            f4_half = 5.0  # trine
        else:
            f4_half = 2.0

        results.append({
            "d9_sign_idx": d9_idx,
            "sign_name": d9_sign,
            "d9_lord": d9_lord,
            "f3_score": f3,
            "f4_half_score": f4_half,
            "total": f3 + f4_half,
        })

    results.sort(key=lambda x: -x["total"])
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Internal helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _planet_sign(natal: Dict[str, Any], planet: str) -> str:
    """Get planet's rashi/sign from natal chart."""
    p = (natal.get("planets") or {}).get(planet, {})
    return p.get("rashi", "") if isinstance(p, dict) else ""


def _planet_longitude(natal: Dict[str, Any], planet: str) -> Optional[float]:
    """Get planet's sidereal longitude from natal chart."""
    p = (natal.get("planets") or {}).get(planet, {})
    if isinstance(p, dict):
        lon = p.get("longitude")
        if lon is not None:
            return float(lon) % 360.0
    return None


def _sign_index(sign: str) -> int:
    """Return 0-based index of a zodiac sign."""
    return SIGN_INDEX.get(sign, 0)


def _sign_range(sign: str) -> Tuple[float, float]:
    """Return (start_deg, end_deg) sidereal longitude range for a sign."""
    idx = _sign_index(sign)
    return (idx * 30.0, (idx + 1) * 30.0)


def _karaka_planet(natal: Dict[str, Any], karaka_name: str) -> str:
    """Return planet name for a given Jaimini karaka (AK, DK, etc.)."""
    karakas = natal.get("karakas") or {}
    for planet_name, kdata in karakas.items():
        if isinstance(kdata, dict):
            if kdata.get("karaka", "") == karaka_name:
                return planet_name
    return ""


def _user_house_lord(natal: Dict[str, Any], house_num: int) -> str:
    """Return the lord of a specific house in the user's chart."""
    lagna_sign = ((natal.get("lagna") or {}).get("sign", "") or
                  ((natal.get("houses") or {}).get("H1", {}) or {}).get("sign", ""))
    lagna_idx = SIGN_INDEX.get(lagna_sign, 0)
    house_sign = ZODIAC_SIGNS[(lagna_idx + house_num - 1) % 12]
    return SIGN_LORDS.get(house_sign, "")


def _mahadasha_lord(natal: Dict[str, Any]) -> str:
    """Return the current mahadasha lord from the natal chart."""
    vim = natal.get("vimshottari") or {}
    cm = vim.get("current_mahadasha")
    if isinstance(cm, dict):
        return cm.get("lord", "")
    if isinstance(cm, str):
        return cm
    return ""


# ═══════════════════════════════════════════════════════════════════════════════
# Conjunction targeting
# ═══════════════════════════════════════════════════════════════════════════════

def _compute_conjunction_targets(natal: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Compute ideal partner planet degree targets for conjunction chemistry.

    Venus-Mars cross-conjunction is the single highest-scoring factor in the
    Romantic and Intimacy layers (combined up to ~23 pts weighted).
    Moon-Moon conjunction contributes ~10 pts on the Emotional layer.

    Returns dict keyed by partner planet name with target degree/sign info.
    """
    targets: Dict[str, Dict[str, Any]] = {}

    user_venus_lon = _planet_longitude(natal, "Venus")
    user_mars_lon = _planet_longitude(natal, "Mars")
    user_moon_lon = _planet_longitude(natal, "Moon")
    user_jupiter_lon = _planet_longitude(natal, "Jupiter")
    user_rahu_lon = _planet_longitude(natal, "Rahu")
    user_saturn_lon = _planet_longitude(natal, "Saturn")

    # Partner Mars → near user Venus (Romantic F1 + Intimacy F2: up to 23 pts)
    if user_venus_lon is not None:
        targets["Mars"] = {
            "target_degree": user_venus_lon,
            "target_sign": sign_from_longitude(user_venus_lon),
            "weight": 0.30,
            "reason": "Venus-Mars conjunction (Romantic F1 + Intimacy F2)",
            "tolerance": 10.0,  # degrees for "tight" conjunction
        }

    # Partner Venus → near user Mars (Romantic F1: up to 14 pts)
    if user_mars_lon is not None:
        targets["Venus"] = {
            "target_degree": user_mars_lon,
            "target_sign": sign_from_longitude(user_mars_lon),
            "weight": 0.25,
            "reason": "Mars-Venus conjunction (Romantic F1)",
            "tolerance": 10.0,
        }

    # Partner Jupiter → near user Jupiter (Practical F2: up to 4 pts bonus)
    if user_jupiter_lon is not None:
        targets["Jupiter"] = {
            "target_degree": user_jupiter_lon,
            "target_sign": sign_from_longitude(user_jupiter_lon),
            "weight": 0.15,
            "reason": "Jupiter-Jupiter conjunction (Practical F2, Family F2)",
            "tolerance": 15.0,
        }

    # Partner Rahu → near user Rahu (Karma F7: 6 pts)
    if user_rahu_lon is not None:
        targets["Rahu"] = {
            "target_degree": user_rahu_lon,
            "target_sign": sign_from_longitude(user_rahu_lon),
            "weight": 0.10,
            "reason": "Rahu-Rahu conjunction (Karma F7)",
            "tolerance": 15.0,
        }

    # Partner Saturn → same sign as user Saturn (Stability F8: 8 pts)
    if user_saturn_lon is not None:
        targets["Saturn"] = {
            "target_degree": user_saturn_lon,
            "target_sign": sign_from_longitude(user_saturn_lon),
            "weight": 0.10,
            "reason": "Saturn-Saturn same sign (Stability F8, Practical F5)",
            "tolerance": 30.0,  # same sign is enough
        }

    # Partner Moon → mutual aspect with user Moon (Emotional F2: 10 pts)
    # Ideal: 180° away (7th sign) for mutual rashi drishti
    if user_moon_lon is not None:
        opposite_lon = (user_moon_lon + 180.0) % 360.0
        targets["Moon"] = {
            "target_degree": opposite_lon,
            "target_sign": sign_from_longitude(opposite_lon),
            "alternate_degree": user_moon_lon,  # conjunction also good
            "weight": 0.20,
            "reason": "Moon mutual aspect (Emotional F2) or conjunction",
            "tolerance": 15.0,
        }

    return targets


# ═══════════════════════════════════════════════════════════════════════════════
# Karaka specification
# ═══════════════════════════════════════════════════════════════════════════════

def _compute_ideal_karakas(natal: Dict[str, Any]) -> Dict[str, str]:
    """Compute ideal AK and DK for the partner.

    For maximum Karma Layer F3 (DK-AK cross-link, 18 pts):
    - Partner's AK should be the same planet as user's DK  → 9/18
    - Partner's DK should be the same planet as user's AK  → 9/18

    For maximum Karma Layer F2 (AK compat, 18 pts):
    - Same AK between partners → 18/18 (shared soul purpose)

    AK = planet with highest degree_in_sign (soul significator)
    DK = planet with lowest degree_in_sign (spouse significator)
    """
    user_ak = _karaka_planet(natal, "AK")
    user_dk = _karaka_planet(natal, "DK")

    return {
        "ideal_partner_AK": user_dk or "",   # Cross: user DK → partner AK
        "ideal_partner_DK": user_ak or "",   # Cross: user AK → partner DK
        "user_AK": user_ak,
        "user_DK": user_dk,
        "reason": (
            f"Cross-link: partner AK={user_dk} ↔ user DK={user_dk} (9pts), "
            f"partner DK={user_ak} ↔ user AK={user_ak} (9pts)"
        ),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D9 targeting computation
# ═══════════════════════════════════════════════════════════════════════════════

def _compute_d9_targets(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute precise D9 (navamsha) ASC degree targets for Stability layer.

    Analyses user's D9 chart to determine:
    1. Which partner D9 ASC signs maximise F3 (14 pts) + F4 (14 pts)
    2. Which D1 ASC degree ranges produce those D9 ASC signs
    3. Nadi-safe nakshatra indices (for pre-filtering)

    Returns dict with:
        ideal_d9_asc_signs   : ranked list of best partner D9 ASC signs
        d9_asc_degree_ranges : {d1_sign_name: [(deg_lo, deg_hi, d9_sign, priority), ...]}
        user_d9_lagna_lord   : str
        user_d9_h7_lord      : str
        nadi_unsafe_naks     : set of 1-based nakshatra indices to avoid
    """
    if not d9:
        return {"ideal_d9_asc_signs": [], "d9_asc_degree_ranges": {}}

    d9_houses = d9.get("houses", {})

    # --- User D9 lagna lord ---
    d9_h1 = d9_houses.get("H1", {})
    d9_lagna_sign = d9_h1.get("sign", "") if isinstance(d9_h1, dict) else ""
    d9_lagna_lord = SIGN_LORDS.get(d9_lagna_sign, "")

    # --- User D9 H7 lord and its D9 position ---
    d9_h7 = d9_houses.get("H7", {})
    d9_h7_sign = d9_h7.get("sign", "") if isinstance(d9_h7, dict) else ""
    d9_h7_lord = SIGN_LORDS.get(d9_h7_sign, "")

    # Find where D9 H7 lord sits in the D9 chart (its D9 sign)
    d9_planets = d9.get("planets", {})
    d9_h7_lord_d9_sign_idx = -1
    if d9_h7_lord and d9_planets:
        lord_data = d9_planets.get(d9_h7_lord, {})
        if isinstance(lord_data, dict):
            lon = lord_data.get("longitude")
            if lon is not None:
                d9_h7_lord_d9_sign_idx = int(float(lon) % 360.0 // 30)
            else:
                rashi = lord_data.get("rashi", "")
                d9_h7_lord_d9_sign_idx = SIGN_INDEX.get(rashi, -1)

    if not d9_lagna_lord:
        return {"ideal_d9_asc_signs": [], "d9_asc_degree_ranges": {}}

    # --- Rank partner D9 ASC signs by F3+F4 potential ---
    ranked = _best_d9_asc_targets(
        d9_lagna_lord, d9_h7_lord, d9_h7_lord_d9_sign_idx,
    )

    # Keep top signs (total >= 15 means at least "friends" F3 + kendra/axis F4)
    top_signs = [r for r in ranked if r["total"] >= 15.0]
    if not top_signs:
        top_signs = ranked[:4]

    # --- Build degree ranges for each target D9 ASC ---
    # Keyed by D1 sign name → list of (deg_lo, deg_hi, target_d9_sign, priority)
    degree_map: Dict[str, List[Tuple[float, float, str, int]]] = {}

    for priority, entry in enumerate(top_signs):
        d9_idx = entry["d9_sign_idx"]
        for d1_sign_idx, deg_lo, deg_hi in _asc_degree_ranges_for_d9_sign(d9_idx):
            d1_sign = ZODIAC_SIGNS[d1_sign_idx]
            if d1_sign not in degree_map:
                degree_map[d1_sign] = []
            degree_map[d1_sign].append((deg_lo, deg_hi, entry["sign_name"], priority))

    # --- Nadi: compute unsafe nakshatras ---
    # User's Moon nakshatra → Nadi type → all same-Nadi nakshatras are unsafe
    user_moon_lon = _planet_longitude(natal, "Moon")
    nadi_unsafe_naks: List[int] = []
    user_nak_idx = 0
    user_nak_lord = ""

    if user_moon_lon is not None:
        user_nak_idx = int(user_moon_lon / 13.333333333) % 27 + 1  # 1-based
        # Nadi cycle: 1→Aadi, 2→Madhya, 3→Antya, 4→Aadi, ...
        user_nadi_type = (user_nak_idx - 1) % 3  # 0=Aadi, 1=Madhya, 2=Antya
        # All same-Nadi nakshatras (1-based)
        for n in range(1, 28):
            if (n - 1) % 3 == user_nadi_type:
                nadi_unsafe_naks.append(n)
        # Nakshatra lord cycle for exceptions
        _NAKS_LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars",
                       "Rahu", "Jupiter", "Saturn", "Mercury"]
        user_nak_lord = _NAKS_LORDS[(user_nak_idx - 1) % 9]

    # --- Bhakut: compute unsafe Moon signs ---
    # Bhakut Dosh offsets: 2-12, 6-8, 5-9 (severe → moderate)
    user_moon_sign_idx = int(user_moon_lon // 30) % 12 if user_moon_lon else 0
    user_moon_sign = ZODIAC_SIGNS[user_moon_sign_idx] if user_moon_lon else ""
    user_moon_lord = SIGN_LORDS.get(user_moon_sign, "")

    bhakut_unsafe_signs: List[int] = []
    bhakut_severe_offsets = {1, 5, 7, 11}  # 2-12 and 6-8 (0-indexed offsets)
    for offset in bhakut_severe_offsets:
        partner_sign_idx = (user_moon_sign_idx + offset) % 12
        partner_sign = ZODIAC_SIGNS[partner_sign_idx]
        partner_lord = SIGN_LORDS.get(partner_sign, "")
        # Check if lords are friends (cancellation)
        if (partner_lord in _PLANET_FRIENDS.get(user_moon_lord, []) and
                user_moon_lord in _PLANET_FRIENDS.get(partner_lord, [])):
            continue  # mutual friends → Bhakut cancelled
        bhakut_unsafe_signs.append(partner_sign_idx)

    # --- Saturn overlay targeting (Stability F2: 14 pts, F8: 8 pts) ---
    user_saturn_lon = _planet_longitude(natal, "Saturn")
    user_asc_sign_idx = SIGN_INDEX.get(
        ((natal.get("lagna") or {}).get("sign", "") or
         ((natal.get("houses") or {}).get("H1", {}) or {}).get("sign", "")), 0)
    user_saturn_sign_idx = int(user_saturn_lon // 30) % 12 if user_saturn_lon else -1

    # For F2: partner Saturn → Anant's H7/H1/H10 overlay is best
    # overlay_house = (partner_saturn_sign_idx - user_asc_idx) % 12 + 1
    # Best: H7(+2.5), H1/H10(+2.0), H9/H11(+1.5)
    # AND Anant's Saturn → partner overlay depends on partner_asc
    # overlay = (user_saturn_sign_idx - partner_asc_idx) % 12 + 1
    # Best: H7(+2.5), H1/H10(+2.0), H9/H11(+1.5)
    # We'll pre-compute ideal partner Saturn signs for each ASC sign
    _SAT_HOUSE_BONUS = {7: 2.5, 1: 2.0, 10: 2.0, 9: 1.5, 11: 1.5,
                        4: -2.5, 5: -2.5, 6: -2.5, 8: -2.5, 12: -2.5}

    # For F8: partner Saturn element compat with user Saturn element
    _ELEMENT_MAP = {0: "Fire", 1: "Earth", 2: "Air", 3: "Water",
                    4: "Fire", 5: "Earth", 6: "Air", 7: "Water",
                    8: "Fire", 9: "Earth", 10: "Air", 11: "Water"}
    _ELEM_COMPAT = {
        ("Fire", "Fire"): 1.0, ("Fire", "Air"): 0.8,
        ("Fire", "Earth"): 0.4, ("Fire", "Water"): 0.3,
        ("Earth", "Earth"): 1.0, ("Earth", "Water"): 0.8,
        ("Earth", "Air"): 0.4, ("Earth", "Fire"): 0.4,
        ("Air", "Air"): 1.0, ("Air", "Fire"): 0.8,
        ("Air", "Water"): 0.4, ("Air", "Earth"): 0.4,
        ("Water", "Water"): 1.0, ("Water", "Earth"): 0.8,
        ("Water", "Fire"): 0.3, ("Water", "Air"): 0.4,
    }

    # Build per-ASC-sign Saturn score map
    # Key: (partner_asc_idx, partner_saturn_sign_idx) → combined F2+F8 score
    saturn_ideal_signs_per_asc: Dict[int, List[Tuple[int, float]]] = {}
    user_sat_elem = _ELEMENT_MAP.get(user_saturn_sign_idx, "") if user_saturn_sign_idx >= 0 else ""

    for asc_idx in range(12):
        sign_scores: List[Tuple[int, float]] = []
        for sat_idx in range(12):
            # F2 half: partner Saturn → user houses
            user_h = (sat_idx - user_asc_sign_idx) % 12 + 1
            f2_part_b = _SAT_HOUSE_BONUS.get(user_h, 0.0)

            # F2 half: user Saturn → partner houses
            if user_saturn_sign_idx >= 0:
                part_h = (user_saturn_sign_idx - asc_idx) % 12 + 1
                f2_part_a = _SAT_HOUSE_BONUS.get(part_h, 0.0)
            else:
                f2_part_a = 0.0

            # F8: Saturn element compat (max ~6.0) + same sign bonus
            if sat_idx == user_saturn_sign_idx:
                f8 = 8.0
            else:
                p_elem = _ELEMENT_MAP.get(sat_idx, "")
                ec = _ELEM_COMPAT.get((user_sat_elem, p_elem), 0.5) if user_sat_elem and p_elem else 0.5
                f8 = ec * 6.0

            combined = f2_part_a + f2_part_b + f8
            sign_scores.append((sat_idx, round(combined, 2)))

        sign_scores.sort(key=lambda x: -x[1])
        saturn_ideal_signs_per_asc[asc_idx] = sign_scores[:4]

    # --- Tara Koota targeting (Emotional F1: 18 pts) ---
    # Tara = (partner_nak - user_nak) % 9 + 1
    # Good Tara numbers: 1(Janma→mixed, sometimes 0), 2(Sampat, good),
    #   4(Kshema, good), 6(Sadhana, good), 8(Mitra, good), 9(Ati-Mitra, good)
    # Bad: 3(Vipat), 5(Pratyak), 7(Naidhana)
    tara_good_offsets: List[int] = []  # offsets from user_nak that produce good Tara
    if user_nak_idx > 0:
        for offset in range(27):
            partner_nak = ((user_nak_idx - 1 + offset) % 27) + 1
            tara = offset % 9 + 1
            if tara in {2, 4, 6, 8, 9}:  # clearly good Tara numbers
                tara_good_offsets.append(partner_nak)

    # --- 7th House Lord overlay targeting (Stability F1: 18 pts) ---
    # Anant's H7 lord position — overlay into partner houses depends on partner ASC
    user_h7_sign = ((natal.get("houses") or {}).get("H7", {}) or {}).get("sign", "")
    user_h7_lord = SIGN_LORDS.get(user_h7_sign, "")
    user_h7_lord_sign_idx = -1
    if user_h7_lord:
        h7l_data = natal.get("planets", {}).get(user_h7_lord, {})
        if isinstance(h7l_data, dict):
            h7l_lon = h7l_data.get("longitude")
            if h7l_lon is not None:
                user_h7_lord_sign_idx = int(float(h7l_lon) // 30) % 12
            else:
                user_h7_lord_sign_idx = SIGN_INDEX.get(h7l_data.get("rashi", ""), -1)

    # Pre-compute F1-A→B score by partner ASC
    # (where Anant's H7 lord falls in partner's houses)
    _F1_H_SCORE = {1: 9.0, 7: 9.0, 4: 5.0, 5: 6.5, 9: 6.5, 10: 6.5}  # kendra/trine
    DUSTHANA = {6, 8, 12}
    f1_a2b_by_asc: Dict[int, float] = {}
    if user_h7_lord_sign_idx >= 0:
        for asc_idx in range(12):
            h = (user_h7_lord_sign_idx - asc_idx) % 12 + 1
            if h in DUSTHANA:
                f1_a2b_by_asc[asc_idx] = 0.0
            else:
                f1_a2b_by_asc[asc_idx] = _F1_H_SCORE.get(h, 3.0)

    # Partner's H7 lord is determined by partner ASC
    # Pre-compute which planet is partner's H7 lord for each ASC
    _H7_FROM_ASC = {}  # asc_idx → h7_lord_planet
    for aidx in range(12):
        h7_sidx = (aidx + 6) % 12  # 7th sign from ASC
        _H7_FROM_ASC[aidx] = SIGN_LORDS.get(ZODIAC_SIGNS[h7_sidx], "")

    _log.info(
        "D9 targets: lagna_lord=%s, h7_lord=%s, top D9 ASC signs=%s, "
        "nadi_unsafe=%d naks, bhakut_unsafe=%d signs, tara_good=%d naks, "
        "user_h7_lord=%s(sign_idx=%d)",
        d9_lagna_lord, d9_h7_lord,
        [t["sign_name"] for t in top_signs[:3]],
        len(nadi_unsafe_naks), len(bhakut_unsafe_signs), len(tara_good_offsets),
        user_h7_lord, user_h7_lord_sign_idx,
    )

    return {
        "ideal_d9_asc_signs": [t["sign_name"] for t in top_signs],
        "ideal_d9_asc_ranked": top_signs,
        "d9_asc_degree_ranges": degree_map,
        "user_d9_lagna_lord": d9_lagna_lord,
        "user_d9_h7_lord": d9_h7_lord,
        "user_d9_h7_lord_d9_sign_idx": d9_h7_lord_d9_sign_idx,
        "nadi_unsafe_naks": nadi_unsafe_naks,
        "nadi_user_nak_idx": user_nak_idx,
        "nadi_user_nak_lord": user_nak_lord,
        "bhakut_unsafe_sign_indices": bhakut_unsafe_signs,
        "user_moon_sign_idx": user_moon_sign_idx,
        # V3 additions
        "user_asc_sign_idx": user_asc_sign_idx,
        "user_saturn_sign_idx": user_saturn_sign_idx,
        "saturn_ideal_signs_per_asc": saturn_ideal_signs_per_asc,
        "tara_good_naks": tara_good_offsets,
        # V3: 7th lord overlay
        "f1_a2b_by_asc": f1_a2b_by_asc,
        "h7_lord_from_asc": _H7_FROM_ASC,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Main builder
# ═══════════════════════════════════════════════════════════════════════════════

def build_ideal_chart_spec(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]],
    blueprint: Dict[str, Any],
) -> Dict[str, Any]:
    """Build the ideal partner chart specification.

    Synthesises information from the 7-layer matching engine scoring rules,
    the user's natal chart, and the blueprint to produce a detailed spec of
    what the perfect partner chart looks like — at sign level for house-
    dependent factors, and at degree level for conjunction-dependent factors.

    Parameters
    ----------
    natal     : User's D1 chart
    d9        : User's D9 chart
    blueprint : Output of generate_partner_blueprint()

    Returns
    -------
    dict with:
        ideal_asc          : best partner ascendant sign
        ideal_asc_list     : ranked list of top 4 ascendant signs
        ideal_moon          : dict with sign, nakshatra, degree range
        slow_planets        : dict of slow planet ideal signs + degree ranges
        medium_planets      : dict of medium planet ideal signs + degree targets
        conjunction_targets : degree-level targeting for close aspects
        ideal_karakas       : desired AK/DK planets
        ideal_dasha_lord    : desired mahadasha lord
        d9_preferences      : D9 lagna/7th preferences
        relaxation_order    : priority order for relaxing constraints
    """
    _log.info("Building ideal chart specification for reverse engineering")

    # ── 1. Ascendant (from blueprint's lagna analysis) ──────────────
    ideal_lagna_signs = blueprint.get("ideal_lagna_signs", [])
    ideal_lagna_analysis = blueprint.get("ideal_lagna_analysis", [])

    ideal_asc = ideal_lagna_signs[0] if ideal_lagna_signs else "Capricorn"
    ideal_asc_list = ideal_lagna_signs[:4] if ideal_lagna_signs else ["Capricorn"]

    # ── 2. Moon specification (from blueprint nakshatra analysis) ───
    ideal_moon_signs = blueprint.get("ideal_moon_signs", [])
    ideal_moon_nakshatras = blueprint.get("ideal_moon_nakshatras", [])
    ideal_nakshatras_detail = blueprint.get("ideal_nakshatras_detail", [])

    # Best nakshatra with its degree range
    best_nak = ideal_nakshatras_detail[0] if ideal_nakshatras_detail else {}
    best_nak_idx = best_nak.get("nak_idx", 0)
    best_nak_sign = best_nak.get("sign", ideal_moon_signs[0] if ideal_moon_signs else "Libra")

    # Nakshatra degree range (each nak spans 13°20' = 13.333°)
    if best_nak_idx > 0:
        nak_start_deg = (best_nak_idx - 1) * 13.333333
        nak_end_deg = best_nak_idx * 13.333333
    else:
        nak_start_deg = 0.0
        nak_end_deg = 360.0

    ideal_moon = {
        "signs": ideal_moon_signs[:4],
        "best_sign": best_nak_sign,
        "best_nakshatra_idx": best_nak_idx,
        "best_nakshatra_detail": best_nak,
        "nakshatra_indices": ideal_moon_nakshatras[:8],
        "degree_range": (nak_start_deg, nak_end_deg),
        "weight": 0.25,  # Moon is critical for Emotional layer (18%)
    }

    # ── 3. Slow planets (date-fixed: determine DOB year/month) ──────
    slow_planets: Dict[str, Dict[str, Any]] = {}

    # Extract preferred signs from blueprint constraints
    for constraint in blueprint.get("planet_constraints", []):
        planet = constraint.get("planet", "")
        if planet not in ("Jupiter", "Saturn", "Rahu"):
            continue
        pref_signs = constraint.get("preferred_signs", [])
        best_sign = pref_signs[0] if pref_signs else ""
        sign_range = _sign_range(best_sign) if best_sign else (0.0, 360.0)

        slow_planets[planet] = {
            "preferred_signs": pref_signs[:4],
            "best_sign": best_sign,
            "degree_range": sign_range,
            "weight": constraint.get("weight", 0.1),
        }

    # Ketu = 180° from Rahu (always opposite)
    if "Rahu" in slow_planets:
        rahu_best = slow_planets["Rahu"]["best_sign"]
        if rahu_best:
            rahu_idx = _sign_index(rahu_best)
            ketu_sign = ZODIAC_SIGNS[(rahu_idx + 6) % 12]
            slow_planets["Ketu"] = {
                "preferred_signs": [ketu_sign],
                "best_sign": ketu_sign,
                "degree_range": _sign_range(ketu_sign),
                "weight": 0.01,
            }

    # ── 4. Medium planets (month-fixed: vary within year) ───────────
    medium_planets: Dict[str, Dict[str, Any]] = {}

    for constraint in blueprint.get("planet_constraints", []):
        planet = constraint.get("planet", "")
        if planet not in ("Venus", "Mars", "Mercury"):
            continue
        pref_signs = constraint.get("preferred_signs", [])
        best_sign = pref_signs[0] if pref_signs else ""

        medium_planets[planet] = {
            "preferred_signs": pref_signs[:6],
            "best_sign": best_sign,
            "degree_range": _sign_range(best_sign) if best_sign else (0.0, 360.0),
            "weight": constraint.get("weight", 0.1),
        }

    # Sun is date-fixed (its sign is determined by the birth month)
    # Ideal: Sun in signs that overlay into user's H10 or H7
    user_lagna_sign = ((natal.get("lagna") or {}).get("sign", "") or
                       ((natal.get("houses") or {}).get("H1", {}) or {}).get("sign", ""))
    user_lagna_idx = SIGN_INDEX.get(user_lagna_sign, 0)
    # H10 sign and H7 sign relative to user
    h10_sign = ZODIAC_SIGNS[(user_lagna_idx + 9) % 12]
    h7_sign = ZODIAC_SIGNS[(user_lagna_idx + 6) % 12]
    medium_planets["Sun"] = {
        "preferred_signs": [h10_sign, h7_sign, user_lagna_sign],
        "best_sign": h10_sign,
        "degree_range": _sign_range(h10_sign),
        "weight": 0.05,
    }

    # ── 5. Conjunction targets (degree-level precision) ─────────────
    conjunction_targets = _compute_conjunction_targets(natal)

    # ── 6. Ideal karakas ────────────────────────────────────────────
    ideal_karakas = _compute_ideal_karakas(natal)

    # ── 7. Dasha alignment ──────────────────────────────────────────
    user_md_lord = _mahadasha_lord(natal) or blueprint.get("user_mahadasha_lord", "")
    ideal_dasha_lord = user_md_lord  # Same lord → 12/12 on Karma F5

    # ── 8. D9 preferences + degree-level targeting ────────────────
    d9_prefs: Dict[str, Any] = {}
    d9_targets: Dict[str, Any] = _compute_d9_targets(natal, d9)

    if d9:
        d9_lagna = (d9.get("lagna") or d9.get("houses", {}).get("H1", {}))
        d9_lagna_sign = d9_lagna.get("sign", "") if isinstance(d9_lagna, dict) else ""
        if d9_lagna_sign:
            d9_lagna_lord = SIGN_LORDS.get(d9_lagna_sign, "")
            d9_prefs["ideal_d9_lagna_lord"] = d9_lagna_lord

        d9_h7 = d9.get("houses", {}).get("H7", {})
        d9_h7_sign = d9_h7.get("sign", "") if isinstance(d9_h7, dict) else ""
        if d9_h7_sign:
            d9_prefs["d9_h7_sign"] = d9_h7_sign
            d9_prefs["d9_h7_lord"] = SIGN_LORDS.get(d9_h7_sign, "")

    # Merge d9_targets into d9_prefs for backward compat
    d9_prefs.update(d9_targets)

    # ── 9. Constraint relaxation order ──────────────────────────────
    # When perfect alignment doesn't exist, relax in this priority order
    # (least impactful first):
    relaxation_order = [
        "Mercury",    # 0.08 weight — communication, minor impact
        "Sun",        # 0.05 weight — practical F6 only
        "Mars",       # 0.15 weight — chemistry, but multiple good positions
        "Venus",      # 0.15 weight — romantic, but exaltation has multiple periods
        "Moon",       # 0.25 weight — critical but changes sign every 2 days
        "Rahu",       # 0.02 weight in blueprint, but 18-year cycle limits options
        "Saturn",     # 0.15 weight, ~29 year cycle, very constraining
        "Jupiter",    # 0.10 weight, ~12 year cycle, constraining
        "Ascendant",  # determines all 12 houses, never fully relax
    ]

    spec = {
        "ideal_asc": ideal_asc,
        "ideal_asc_list": ideal_asc_list,
        "ideal_asc_analysis": ideal_lagna_analysis[:4],
        "ideal_moon": ideal_moon,
        "slow_planets": slow_planets,
        "medium_planets": medium_planets,
        "conjunction_targets": conjunction_targets,
        "ideal_karakas": ideal_karakas,
        "ideal_dasha_lord": ideal_dasha_lord,
        "d9_preferences": d9_prefs,
        "d9_targets": d9_targets,
        "relaxation_order": relaxation_order,
    }

    _log.info(
        "Ideal chart spec built: ASC=%s, Moon=%s (nak=%d), "
        "slow=[%s], medium=[%s], conj_targets=%d",
        ideal_asc, best_nak_sign, best_nak_idx,
        ",".join(f"{p}={v['best_sign']}" for p, v in slow_planets.items()),
        ",".join(f"{p}={v['best_sign']}" for p, v in medium_planets.items()),
        len(conjunction_targets),
    )

    return spec
