"""Ashtottari Dasha — 108-year conditional dasha system (BPHS Ch. 46).

Applicable when Rahu occupies a kendra (1,4,7,10) or trikona (1,5,9)
from the Lagna lord.  Uses 8 planets (excludes Ketu):

    Sun   →  6 years
    Moon  → 15 years
    Mars  →  8 years
    Mercury → 17 years
    Saturn → 10 years
    Jupiter → 19 years
    Rahu  → 12 years
    Venus → 21 years
    ──────────────────
    Total = 108 years

Starting dasha lord is determined by birth nakshatra mapped to
the Ashtottari scheme (nakshatras 1–28 cyclically assigned).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ASHTOTTARI_SEQUENCE: List[Dict[str, Any]] = [
    {"name": "Sun",     "years": 6},
    {"name": "Moon",    "years": 15},
    {"name": "Mars",    "years": 8},
    {"name": "Mercury", "years": 17},
    {"name": "Saturn",  "years": 10},
    {"name": "Jupiter", "years": 19},
    {"name": "Rahu",    "years": 12},
    {"name": "Venus",   "years": 21},
]

TOTAL_CYCLE_YEARS: int = 108  # sum of all years

DAYS_PER_YEAR: float = 365.2425

NAKSHATRA_SPAN: float = 13.0 + 1.0 / 3.0  # 13°20′

# Ashtottari uses a 28-nakshatra system (includes Abhijit = #21 after Uttara Ashadha).
# Each planet rules specific nakshatras (cyclically assigned).
# Classical mapping (BPHS): starting from Ardra (#6 in 27-system)
# with the Ashtottari lord order above.
# In 28-nak system: Ardra=6, Punarvasu=7, Pushya=8, Ashlesha=9,
# Magha=10, P.Phalguni=11, U.Phalguni=12, Hasta=13, Chitra=14,
# Swati=15, Vishakha=16, Anuradha=17, Jyeshtha=18, Mula=19,
# P.Ashadha=20, U.Ashadha=21, Abhijit=22(special), Shravana=23,
# Dhanishta=24, Shatabhisha=25, P.Bhadrapada=26, U.Bhadrapada=27,
# Revati=28, Ashwini=1, Bharani=2, Krittika=3, Rohini=4, Mrigashira=5

# Nakshatra-to-lord mapping (28-nak system: 1-based index → lord)
# Each lord rules a set of nakshatras in a fixed cyclic pattern.
# Nakshatras assigned starting from Ardra (6th in standard 27-nak):
_NAKSHATRA_LORD_GROUPS: Dict[str, List[int]] = {
    "Sun":     [6, 14, 22],       # Ardra, Chitra, Abhijit
    "Moon":    [7, 15, 23],       # Punarvasu, Swati, Shravana
    "Mars":    [8, 16, 24],       # Pushya, Vishakha, Dhanishta
    "Mercury": [9, 17, 25],       # Ashlesha, Anuradha, Shatabhisha
    "Saturn":  [10, 18, 26],      # Magha, Jyeshtha, P.Bhadrapada
    "Jupiter": [11, 19, 27],      # P.Phalguni, Mula, U.Bhadrapada
    "Rahu":    [12, 20, 28],      # U.Phalguni, P.Ashadha, Revati
    "Venus":   [13, 21, 1, 2, 3, 4, 5],  # Hasta, U.Ashadha, Ashwini..Mrigashira
}

# Build reverse map: 28-nak number → lord
_NAK28_TO_LORD: Dict[int, str] = {}
for _lord, _naks in _NAKSHATRA_LORD_GROUPS.items():
    for _n in _naks:
        _NAK28_TO_LORD[_n] = _lord

# Standard 27-nakshatra names (1-based)
from app.core.analysis.astrology_constants import (
    NAKSHATRA_NAMES as NAKSHATRA_NAMES_27,
    SIGN_LORDS as _SIGN_LORDS,
    SIGN_NAMES as _ZODIAC_ORDER
)
from app.core.analysis.astrology_helpers import get_house_no

# 28-nakshatra with Abhijit inserted after Uttara Ashadha (#21 in 27-sys → #22 in 28-sys)
NAKSHATRA_NAMES_28 = list(NAKSHATRA_NAMES_27)
NAKSHATRA_NAMES_28.insert(21, "Abhijit")

# Kendra and trikona house numbers (for applicability check)
_KENDRA = {1, 4, 7, 10}
_TRIKONA = {1, 5, 9}


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _days_from_years(years: float) -> float:
    """Convert years to days using mean tropical year."""
    return years * DAYS_PER_YEAR


def _format_date(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def _nakshatra_27(moon_deg: float) -> int:
    """Return 1-based nakshatra index (1..27) from Moon longitude."""
    return int(moon_deg / NAKSHATRA_SPAN) % 27 + 1


def _nakshatra_28(moon_deg: float) -> int:
    """Return 1-based nakshatra index in the 28-nakshatra system.

    Abhijit occupies 6°40′ to 10°53′20″ in Capricorn (~276°40′ to ~280°53.33′).
    Uttara Ashadha is shortened: its span in the 28-nak system goes from
    266°40′ to 276°40′ (instead of the usual 280°).
    """
    # Standard 27-nak spans each 13°20'
    nak27 = _nakshatra_27(moon_deg)
    # Abhijit region: 276°40' (= 20*13.333) to 280°53.33' (= 20*13.333 + 4.222)
    # In degrees: Uttara Ashadha starts at 266°40' (nak 21), Abhijit at 276°40'
    abhijit_start = 276.0 + 40.0 / 60.0  # 276.6667°
    abhijit_end = 280.0 + 53.333 / 60.0    # ~280.8889°

    if abhijit_start <= moon_deg < abhijit_end:
        return 22  # Abhijit

    if nak27 <= 21:
        return nak27
    else:
        # After Abhijit: shift by +1
        return nak27 + 1


def _get_ashtottari_lord(nak28: int) -> str:
    """Get the Ashtottari dasha lord from the 28-nakshatra index."""
    return _NAK28_TO_LORD.get(nak28, "Sun")


def _lord_index(lord_name: str) -> int:
    """Index of lord in ASHTOTTARI_SEQUENCE (0..7)."""
    for i, entry in enumerate(ASHTOTTARI_SEQUENCE):
        if entry["name"] == lord_name:
            return i
    return 0


def _balance_remaining(moon_deg: float, dasha_years: float) -> float:
    """Fraction of the first Maha Dasha remaining at birth.

    Computed from the position of Moon within the current nakshatra span.
    Proportion traversed = fraction consumed, so balance = 1 − traversed.
    """
    traversed = (moon_deg % NAKSHATRA_SPAN) / NAKSHATRA_SPAN
    return dasha_years * (1.0 - traversed)


def _build_antardasha(
    maha_lord: str,
    maha_years: float,
    maha_start: datetime,
    maha_end: datetime,
) -> List[Dict[str, Any]]:
    """Build Antar (Bhukti) periods within a Maha Dasha.

    Each antardasha lord gets time proportional to its own cycle years
    relative to TOTAL_CYCLE_YEARS, scaled by maha_years.  The starting
    antardasha is the Maha lord itself, then the sequence continues cyclically.
    """
    maha_days = (maha_end - maha_start).total_seconds() / 86400.0
    start_idx = _lord_index(maha_lord)
    seq_len = len(ASHTOTTARI_SEQUENCE)
    periods: List[Dict[str, Any]] = []
    cursor = maha_start

    for offset in range(seq_len):
        entry = ASHTOTTARI_SEQUENCE[(start_idx + offset) % seq_len]
        antar_frac = entry["years"] / TOTAL_CYCLE_YEARS
        antar_days = maha_days * antar_frac
        end = cursor + timedelta(days=antar_days)

        # Build Pratyantardasha (3rd level)
        pratyantars = _build_pratyantardasha(
            entry["name"], antar_days, cursor, start_idx
        )

        periods.append({
            "lord": entry["name"],
            "start": _format_date(cursor),
            "end": _format_date(end),
            "days": round(antar_days, 2),
            "pratyantardasha": pratyantars,
        })
        cursor = end

    return periods


def _build_pratyantardasha(
    antar_lord: str,
    antar_days: float,
    antar_start: datetime,
    _maha_start_idx: int,
) -> List[Dict[str, Any]]:
    """Build Pratyantardasha (3rd-level) within an Antardasha."""
    start_idx = _lord_index(antar_lord)
    seq_len = len(ASHTOTTARI_SEQUENCE)
    periods: List[Dict[str, Any]] = []
    cursor = antar_start

    for offset in range(seq_len):
        entry = ASHTOTTARI_SEQUENCE[(start_idx + offset) % seq_len]
        prat_frac = entry["years"] / TOTAL_CYCLE_YEARS
        prat_days = antar_days * prat_frac
        end = cursor + timedelta(days=prat_days)
        periods.append({
            "lord": entry["name"],
            "start": _format_date(cursor),
            "end": _format_date(end),
            "days": round(prat_days, 2),
        })
        cursor = end

    return periods


# ---------------------------------------------------------------------------
# Applicability check
# ---------------------------------------------------------------------------

def is_ashtottari_applicable(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Dict[str, Any]:
    """Check whether Ashtottari Dasha applies for this chart.

    Condition (BPHS Ch. 46): Rahu must be in a Kendra (1,4,7,10) or
    Trikona (1,5,9) from the lord of the Lagna (Ascendant sign lord).

    Returns dict with keys:
        applicable (bool), lagna_sign, lagna_lord, lagna_lord_house,
        rahu_house, rahu_house_from_lagna_lord, reason.
    """
    # Determine Lagna sign
    h1 = houses.get("H1", {})
    lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
    lagna_lord = _SIGN_LORDS.get(lagna_sign, "Mars")

    # Find Lagna lord's house number
    lagna_lord_house = _get_planet_house_num(lagna_lord, planets, houses)

    # Find Rahu's house number
    rahu_house = _get_planet_house_num("Rahu", planets, houses)

    # Compute Rahu's house from Lagna lord (treating Lagna lord house as #1)
    if lagna_lord_house and rahu_house:
        rahu_from_lord = ((rahu_house - lagna_lord_house) % 12) + 1
    else:
        rahu_from_lord = None

    applicable = rahu_from_lord is not None and rahu_from_lord in (_KENDRA | _TRIKONA)

    reason = ""
    if applicable:
        reason = (
            f"Rahu (H{rahu_house}) is in house {rahu_from_lord} from "
            f"Lagna lord {lagna_lord} (H{lagna_lord_house}) — "
            f"{'Kendra' if rahu_from_lord in _KENDRA else 'Trikona'}"
        )
    else:
        reason = (
            f"Rahu (H{rahu_house}) is in house {rahu_from_lord} from "
            f"Lagna lord {lagna_lord} (H{lagna_lord_house}) — "
            f"not Kendra/Trikona, Ashtottari not applicable"
        )

    return {
        "applicable": applicable,
        "lagna_sign": lagna_sign,
        "lagna_lord": lagna_lord,
        "lagna_lord_house": lagna_lord_house,
        "rahu_house": rahu_house,
        "rahu_house_from_lagna_lord": rahu_from_lord,
        "reason": reason,
    }


def _get_planet_house_num(
    planet_name: str,
    planets: Dict[str, Any],
    houses: Dict[str, Any],
) -> Optional[int]:
    """Return the 1-based house number a planet occupies."""
    p = planets.get(planet_name, {})
    # Try direct field
    h = p.get("house")
    if isinstance(h, int) and 1 <= h <= 12:
        return h
    if isinstance(h, str):
        try:
            return int(h.replace("H", ""))
        except (ValueError, TypeError):
            pass
    # Fallback: match longitude to house cusps
    lon = p.get("longitude")
    if lon is None:
        return None
    for i in range(1, 13):
        hdata = houses.get(f"H{i}", {})
        hsign = hdata.get("sign") or hdata.get("rashi")
        if hsign:
            idx = _ZODIAC_ORDER.index(hsign) if hsign in _ZODIAC_ORDER else -1
            cusp_start = idx * 30
            cusp_end = cusp_start + 30
            if cusp_start <= lon % 360 < cusp_end:
                return i
    return 1


# ---------------------------------------------------------------------------
# Night-birth variant consideration
# ---------------------------------------------------------------------------

def _is_night_birth(planets: Dict[str, Any]) -> bool:
    """Heuristic: if Sun longitude-based sign is in houses 7-12 territory (below horizon)."""
    sun = planets.get("Sun", {})
    sun_house = sun.get("house")
    if isinstance(sun_house, int):
        return sun_house >= 7
    if isinstance(sun_house, str):
        try:
            return int(sun_house.replace("H", "")) >= 7
        except (ValueError, TypeError):
            pass
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_ashtottari_dasha(
    moon_longitude_deg: float,
    birth_dt: datetime,
    planets: Optional[Dict[str, Any]] = None,
    houses: Optional[Dict[str, Any]] = None,
    total_years: float = 108.0,
) -> Dict[str, Any]:
    """Compute the Ashtottari Dasha timeline.

    Parameters
    ----------
    moon_longitude_deg : float
        Sidereal longitude of the Moon (0–360).
    birth_dt : datetime
        Date/time of birth.
    planets : dict, optional
        Full planet dict for applicability check.
    houses : dict, optional
        Full house dict for applicability check.
    total_years : float
        Total timeline span (default 108).

    Returns
    -------
    dict with keys:
        system, applicable, applicability, nakshatra_27, nakshatra_28,
        nakshatra_name, starting_lord, night_birth, ashtottari_dasha.
    """
    # Nakshatra determination
    nak27 = _nakshatra_27(moon_longitude_deg)
    nak28 = _nakshatra_28(moon_longitude_deg)
    nak_name = NAKSHATRA_NAMES_28[nak28 - 1] if 1 <= nak28 <= 28 else "Unknown"

    # Starting lord
    starting_lord = _get_ashtottari_lord(nak28)
    start_idx = _lord_index(starting_lord)

    # Balance remaining in first dasha
    first_entry = ASHTOTTARI_SEQUENCE[start_idx]
    balance_years = _balance_remaining(moon_longitude_deg, first_entry["years"])

    # Applicability
    applicability: Dict[str, Any] = {"applicable": True, "reason": "No chart data for check"}
    if planets and houses:
        applicability = is_ashtottari_applicable(planets, houses)

    night_birth = _is_night_birth(planets) if planets else None

    # Build Maha Dasha timeline
    maha_dashas: List[Dict[str, Any]] = []
    cursor = birth_dt
    total_days = _days_from_years(total_years)
    end_limit = birth_dt + timedelta(days=total_days)
    seq_len = len(ASHTOTTARI_SEQUENCE)

    # First (partial) period
    balance_days = _days_from_years(balance_years)
    first_end = cursor + timedelta(days=balance_days)
    if first_end > end_limit:
        first_end = end_limit

    maha_dashas.append({
        "lord": starting_lord,
        "start": _format_date(cursor),
        "end": _format_date(first_end),
        "years": round(balance_years, 4),
        "is_balance": True,
        "antardasha": _build_antardasha(starting_lord, balance_years, cursor, first_end),
    })
    cursor = first_end

    # Subsequent full periods
    period_idx = 1
    while cursor < end_limit:
        entry = ASHTOTTARI_SEQUENCE[(start_idx + period_idx) % seq_len]
        period_days = _days_from_years(entry["years"])
        period_end = cursor + timedelta(days=period_days)
        if period_end > end_limit:
            period_end = end_limit

        actual_years = (period_end - cursor).total_seconds() / (86400.0 * DAYS_PER_YEAR)
        maha_dashas.append({
            "lord": entry["name"],
            "start": _format_date(cursor),
            "end": _format_date(period_end),
            "years": round(actual_years, 4),
            "is_balance": False,
            "antardasha": _build_antardasha(entry["name"], actual_years, cursor, period_end),
        })
        cursor = period_end
        period_idx += 1

    return {
        "system": "Ashtottari",
        "total_cycle_years": TOTAL_CYCLE_YEARS,
        "applicable": applicability.get("applicable", True),
        "applicability": applicability,
        "nakshatra_27": nak27,
        "nakshatra_28": nak28,
        "nakshatra_name": nak_name,
        "starting_lord": starting_lord,
        "balance_years": round(balance_years, 4),
        "night_birth": night_birth,
        "ashtottari_dasha": maha_dashas,
    }


def generate_ashtottari_from_components(
    moon_longitude_deg: float,
    dob: str,
    tob: str,
    planets: Optional[Dict[str, Any]] = None,
    houses: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Convenience wrapper accepting string dob/tob instead of datetime."""
    birth_dt = datetime.strptime(f"{dob} {tob}", "%Y-%m-%d %H:%M")
    return generate_ashtottari_dasha(
        moon_longitude_deg, birth_dt, planets=planets, houses=houses
    )
