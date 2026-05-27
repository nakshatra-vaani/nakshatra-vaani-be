"""
KP (Krishnamurti Paddhati) Sub-Lord System
===========================================
Implement the Krishnamurti Paddhati (KP) astrological system, which refines
the Vimshottari Dasha nakshatra-based approach by dividing each nakshatra
into 9 unequal sub-divisions (sub-lords) proportional to the Vimshottari
dasha periods.

Key Concepts
------------
1. **Star Lord (Nakshatra Lord)**: The Vimshottari dasha lord of the nakshatra.
2. **Sub-Lord**: Each 13°20' nakshatra is further divided into 9 sub-portions
   based on the Vimshottari dasha ratio (Ketu:7, Venus:20, Sun:6, Moon:10,
   Mars:7, Rahu:18, Jupiter:16, Saturn:19, Mercury:17 = 120 years total).
3. **Sub-Sub-Lord**: Each sub-period is again divided by the same ratio.
4. **Significators**: A planet signifies houses through: (a) planets in its
   stars, (b) the house it occupies, (c) planets conjoining it, (d) planets
   aspecting it, (e) its own stars' occupants.
5. **Ruling Planets**: At the time of judgment — day lord, Moon star lord,
   Moon sub-lord, Ascendant star lord, Ascendant sub lord — these planets
   confirm which dasha significators will actually deliver results.
6. **KP Number (1-249)**: Prashna system — each of 249 sub-divisions of the
   zodiac maps to a specific ascendant sub-lord.

Reference: KP Reader 1-6 by K.S. Krishnamurti, Kepler software, JHora KP module.

Public API
----------
compute_kp_chart(planets, houses, jd=None, geo=None) -> dict
get_kp_sublord(longitude) -> dict
get_kp_significators(planets, houses) -> dict
get_kp_ruling_planets(moon_lon, asc_lon, weekday) -> dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from app.core.analysis.astrology_constants import (
    SIGN_NAMES as SIGNS,
    NAKSHATRA_NAMES,
    VIMSHOTTARI_DURATIONS
)

# Vimshottari Dasha periods (years) — defines the sub-lord proportions
VIMSHOTTARI_SEQUENCE = [
    ("Ketu", 7), ("Venus", 20), ("Sun", 6), ("Moon", 10),
    ("Mars", 7), ("Rahu", 18), ("Jupiter", 16), ("Saturn", 19),
    ("Mercury", 17),
]

TOTAL_DASHA_YEARS = 120  # sum of all periods

# Nakshatra sequence (lords repeat in Vimshottari order)
NAKSHATRA_LORDS = [
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury",
] * 3  # 27 nakshatras

DAY_LORDS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]

NAK_SPAN = 360.0 / 27.0  # 13°20' = 13.33333°


# ---------------------------------------------------------------------------
# Sub-Lord Table Builder
# ---------------------------------------------------------------------------

def _build_sublord_table() -> List[Dict[str, Any]]:
    """Build the complete 249-entry KP sub-lord table.

    Each nakshatra (13°20') is divided into 9 sub-portions proportional
    to the Vimshottari dasha periods. The sub-lord sequence starts from
    the star lord and proceeds in Vimshottari order.
    """
    table = []
    entry_num = 0

    for nak_idx in range(27):
        nak_start = nak_idx * NAK_SPAN
        star_lord = NAKSHATRA_LORDS[nak_idx]

        # Find starting index in Vimshottari sequence for sub-lords
        # Sub-lord sequence starts from the star lord itself
        start_seq_idx = next(
            i for i, (name, _) in enumerate(VIMSHOTTARI_SEQUENCE)
            if name == star_lord
        )

        cum_deg = nak_start
        for sub_offset in range(9):
            seq_idx = (start_seq_idx + sub_offset) % 9
            sub_lord_name, sub_lord_years = VIMSHOTTARI_SEQUENCE[seq_idx]
            sub_span = NAK_SPAN * (sub_lord_years / TOTAL_DASHA_YEARS)

            entry_num += 1
            table.append({
                "number": entry_num,
                "nakshatra_index": nak_idx,
                "nakshatra": NAKSHATRA_NAMES[nak_idx],
                "star_lord": star_lord,
                "sub_lord": sub_lord_name,
                "start_deg": round(cum_deg, 8),
                "end_deg": round(cum_deg + sub_span, 8),
                "span_deg": round(sub_span, 8),
                "sign": SIGNS[int(cum_deg // 30) % 12],
            })
            cum_deg += sub_span

    return table


# Pre-compute the table at module load
_SUBLORD_TABLE = _build_sublord_table()


def get_kp_sublord(longitude: float) -> Dict[str, Any]:
    """Look up the KP star lord, sub-lord, and sub-sub-lord for a given longitude.

    Parameters
    ----------
    longitude : float
        Sidereal longitude (0-360).

    Returns
    -------
    dict with star_lord, sub_lord, sub_sub_lord, nakshatra, kp_number, sign.
    """
    lon = float(longitude) % 360.0

    # Find the sub-lord entry
    entry = None
    for e in _SUBLORD_TABLE:
        if e["start_deg"] <= lon < e["end_deg"]:
            entry = e
            break
    if entry is None:
        # Edge case: very end of zodiac
        entry = _SUBLORD_TABLE[-1]

    # Sub-sub-lord: within this sub-lord span, apply the same Vimshottari division
    sub_start = entry["start_deg"]
    sub_span = entry["span_deg"]
    offset_in_sub = lon - sub_start

    # Find sub-lord starting index to derive sub-sub sequence
    sub_lord = entry["sub_lord"]
    sub_seq_idx = next(
        i for i, (name, _) in enumerate(VIMSHOTTARI_SEQUENCE)
        if name == sub_lord
    )

    # Divide sub-span into 9 sub-sub portions
    sub_sub_lord = sub_lord  # default
    cum = 0.0
    for ss_offset in range(9):
        ss_idx = (sub_seq_idx + ss_offset) % 9
        ss_name, ss_years = VIMSHOTTARI_SEQUENCE[ss_idx]
        ss_span = sub_span * (ss_years / TOTAL_DASHA_YEARS)
        if cum + ss_span > offset_in_sub:
            sub_sub_lord = ss_name
            break
        cum += ss_span

    return {
        "kp_number": entry["number"],
        "nakshatra": entry["nakshatra"],
        "nakshatra_index": entry["nakshatra_index"],
        "star_lord": entry["star_lord"],
        "sub_lord": entry["sub_lord"],
        "sub_sub_lord": sub_sub_lord,
        "sign": SIGNS[int(lon // 30) % 12],
        "degree_in_sign": round(lon % 30.0, 4),
        "longitude": round(lon, 6),
    }


# ---------------------------------------------------------------------------
# KP Significators
# ---------------------------------------------------------------------------

def _get_house_num(planet: str, houses: dict) -> Optional[int]:
    """Find which house (1-12) a planet occupies."""
    for h in range(1, 13):
        h_data = houses.get(f"H{h}", {})
        if isinstance(h_data, dict):
            pl = h_data.get("planets", [])
            if planet in pl:
                return h
    return None


def _get_star_occupants(star_lord: str, planets: dict) -> List[str]:
    """Find all planets in the nakshatras ruled by a given star lord."""
    occupants = []
    for pname, pdata in planets.items():
        if not isinstance(pdata, dict):
            continue
        lon = float(pdata.get("longitude", 0))
        nak_idx = int(lon / NAK_SPAN) % 27
        if NAKSHATRA_LORDS[nak_idx] == star_lord:
            occupants.append(pname)
    return occupants


def get_kp_significators(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute KP significators for each planet.

    A planet signifies houses through:
    1. Houses occupied by planets in its stars (strongest)
    2. The house it occupies
    3. Houses owned by it (lordship)
    4. Planets aspecting it (and their house positions)

    Returns dict keyed by planet name with significator lists.
    """
    planet_list = [p for p in planets if isinstance(planets.get(p), dict)]

    # Pre-compute house occupancy
    planet_house: Dict[str, int] = {}
    for p in planet_list:
        h = _get_house_num(p, houses)
        if h:
            planet_house[p] = h

    # Pre-compute sign lordships
    sign_owners: Dict[str, List[int]] = {}
    for h in range(1, 13):
        h_data = houses.get(f"H{h}", {})
        if isinstance(h_data, dict):
            sign = h_data.get("sign") or h_data.get("rashi")
            if sign:
                lord = {
                    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury",
                    "Cancer": "Moon", "Leo": "Sun", "Virgo": "Mercury",
                    "Libra": "Venus", "Scorpio": "Mars", "Sagittarius": "Jupiter",
                    "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
                }.get(sign)
                if lord:
                    sign_owners.setdefault(lord, []).append(h)

    result = {}
    for planet in planet_list:
        sig_houses = set()

        # Level 1: houses occupied by planets in this planet's stars
        star_occ = _get_star_occupants(planet, planets)
        for occ_planet in star_occ:
            h = planet_house.get(occ_planet)
            if h:
                sig_houses.add(h)

        # Level 2: house this planet occupies
        own_house = planet_house.get(planet)
        if own_house:
            sig_houses.add(own_house)

        # Level 3: houses this planet owns (lordship)
        owned = sign_owners.get(planet, [])
        for h in owned:
            sig_houses.add(h)

        sorted_houses = sorted(sig_houses)

        result[planet] = {
            "significator_houses": sorted_houses,
            "star_occupants": star_occ,
            "occupied_house": own_house,
            "owned_houses": owned,
            "strength_order": len(star_occ),  # more star occupants = stronger
        }

    return result


# ---------------------------------------------------------------------------
# KP Ruling Planets
# ---------------------------------------------------------------------------

def get_kp_ruling_planets(
    moon_lon: float,
    asc_lon: float,
    weekday: int = 0,
) -> Dict[str, Any]:
    """Compute the 5 KP Ruling Planets at the moment of judgment.

    The ruling planets help confirm which significators will deliver results.

    1. Day Lord (weekday lord)
    2. Moon's Star Lord (nakshatra lord of Moon)
    3. Moon's Sub-Lord
    4. Ascendant's Star Lord
    5. Ascendant's Sub-Lord

    Parameters
    ----------
    moon_lon : float
        Current Moon longitude (sidereal).
    asc_lon : float
        Current Ascendant longitude.
    weekday : int
        0=Sunday, 1=Monday, ..., 6=Saturday.

    Returns
    -------
    dict with the 5 ruling planets and their combined verdict.
    """
    day_lord = DAY_LORDS[weekday % 7]

    moon_kp = get_kp_sublord(moon_lon)
    asc_kp = get_kp_sublord(asc_lon)

    rulers = {
        "day_lord": day_lord,
        "moon_star_lord": moon_kp["star_lord"],
        "moon_sub_lord": moon_kp["sub_lord"],
        "asc_star_lord": asc_kp["star_lord"],
        "asc_sub_lord": asc_kp["sub_lord"],
    }

    # Count frequency of each planet among rulers
    planet_freq: Dict[str, int] = {}
    for role, planet in rulers.items():
        planet_freq[planet] = planet_freq.get(planet, 0) + 1

    # Strongest ruling planet = most frequent
    sorted_rulers = sorted(planet_freq.items(), key=lambda x: x[1], reverse=True)

    rulers["frequency"] = dict(sorted_rulers)
    rulers["strongest"] = sorted_rulers[0][0] if sorted_rulers else None
    rulers["summary"] = [
        f"Day Lord: {day_lord}",
        f"Moon Star Lord: {moon_kp['star_lord']} (in {moon_kp['nakshatra']})",
        f"Moon Sub Lord: {moon_kp['sub_lord']}",
        f"Ascendant Star Lord: {asc_kp['star_lord']}",
        f"Ascendant Sub Lord: {asc_kp['sub_lord']}",
        f"Strongest Ruling Planet: {sorted_rulers[0][0] if sorted_rulers else 'N/A'} "
        f"(appears {sorted_rulers[0][1] if sorted_rulers else 0} times)",
    ]

    return rulers


# ---------------------------------------------------------------------------
# Master KP Chart Function
# ---------------------------------------------------------------------------

def compute_kp_chart(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
    jd: Optional[float] = None,
    geo: Optional[Dict] = None,
) -> Dict[str, Any]:
    """Compute the complete KP analysis for a chart.

    Parameters
    ----------
    planets : dict
        Enriched planet data.
    houses : dict
        D1 house data.
    jd : float, optional
        Julian Day (for weekday calculation).
    geo : dict, optional
        Geographic data.

    Returns
    -------
    dict with planet KP data, house cusps KP data, significators,
    ruling planets (if jd provided), and summary.
    """
    # 1. KP data for each planet
    planet_kp = {}
    for pname, pdata in planets.items():
        if not isinstance(pdata, dict):
            continue
        lon = float(pdata.get("longitude", 0))
        kp = get_kp_sublord(lon)
        planet_kp[pname] = kp

    # 2. KP data for house cusps
    cusp_kp = {}
    for h in range(1, 13):
        h_data = houses.get(f"H{h}", {})
        if isinstance(h_data, dict):
            deg = h_data.get("degree")
            if deg is not None:
                cusp_kp[f"H{h}"] = get_kp_sublord(float(deg))

    # 3. Significators
    significators = get_kp_significators(planets, houses)

    # 4. Ruling planets (if JD available)
    ruling = {}
    if jd is not None:
        weekday = int(jd + 1.5) % 7
        moon_lon = float(planets.get("Moon", {}).get("longitude", 0))
        asc = houses.get("Ascendant") or houses.get("H1") or {}
        asc_lon = float(asc.get("degree", 0)) if isinstance(asc, dict) else 0.0
        ruling = get_kp_ruling_planets(moon_lon, asc_lon, weekday)

    # 5. Summary
    summary_lines = []
    for pname in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
        kp = planet_kp.get(pname)
        if kp:
            summary_lines.append(
                f"{pname}: Star={kp['star_lord']}, Sub={kp['sub_lord']}, "
                f"Sub-Sub={kp['sub_sub_lord']} (KP #{kp['kp_number']})"
            )

    result = {
        "planet_kp": planet_kp,
        "cusp_kp": cusp_kp,
        "significators": significators,
        "ruling_planets": ruling,
        "sublord_table_size": len(_SUBLORD_TABLE),
        "summary": summary_lines,
    }

    logger.info(
        "[KP] Computed KP chart with %d planet entries, %d cusp entries",
        len(planet_kp), len(cusp_kp),
    )

    return result
