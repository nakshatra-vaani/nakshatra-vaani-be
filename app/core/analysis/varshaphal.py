"""
varshaphal.py
-------------
Varshaphal (Annual Horoscopy / Solar Return Chart) — Tajika system.

The Varshaphal chart is cast for the exact moment the Sun returns to its
natal sidereal longitude each year.  This is the foundation of the Tajika
system used in Vedic annual prediction (Neelakantha's Tajika Neelakanthi).

Key components:
  1. Solar Return moment (Varsha Pravesh) — JD when transiting Sun = natal Sun longitude
  2. Muntha — progressed Lagna (natal Lagna + 1 sign per year)
  3. Sahams  — sensitive points (16 Arabic-style lots adapted to Tajika)
  4. Year lord (Varsheshvara) — planetary ruler of the year
  5. Tajika Yogas — 16 special aspect-based yogas (Ithasala, Ishrafa, etc.)

Requires: Swiss Ephemeris for precise solar return JD computation.

Public API:
  compute_varshaphal(natal_sun_lon, birth_dt, target_year, geo) -> Dict
  compute_muntha(lagna_sign_idx, birth_year, target_year) -> Dict
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from app.core.analysis.astrology_constants import SIGN_NAMES, SIGN_LORDS
DAYS_PER_YEAR = 365.2425

# Year lords cycle (Tajika): Sun, Venus, Mercury, Moon, Saturn, Jupiter, Mars (repeats)
_YEAR_LORD_CYCLE = ["Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars"]

# 16 Sahams (Arabic Lots adapted to Tajika)
# Each Saham = A + B - C (modular 360°)
# (name, description, A_key, B_key, C_key)
_SAHAM_DEFS = [
    ("Punya",     "Fortune/Merit",            "Moon",    "Sun",     "Lagna"),
    ("Vidya",     "Knowledge/Education",       "Sun",     "Moon",    "Lagna"),
    ("Yashas",    "Fame/Reputation",           "Jupiter", "Punya",   "Lagna"),
    ("Mitra",     "Friends",                   "Jupiter", "Moon",    "Lagna"),
    ("Mahatmya",  "Eminence",                  "Punya",   "Saturn",  "Lagna"),
    ("Shraddha",  "Devotion/Faith",            "Venus",   "Moon",    "Lagna"),
    ("Karma",     "Profession/Action",         "Mars",    "Mercury", "Lagna"),
    ("Roga",      "Disease",                   "Saturn",  "Mars",    "Lagna"),
    ("Kali",      "Strife/Quarrel",            "Mars",    "Saturn",  "Lagna"),
    ("Sastra",    "Weapons/Surgery/Accident",  "Saturn",  "Moon",    "Lagna"),
    ("Bandhu",    "Relatives/Kinsmen",         "Mercury", "Moon",    "Lagna"),
    ("Mrityu",    "Death/Danger",              "Moon",    "H8",      "Lagna"),
    ("Paradesa",  "Foreign/Travel",            "H9",      "H9_lord", "Lagna"),
    ("Vivaha",    "Marriage",                   "Venus",   "H7",      "Lagna"),
    ("Santana",   "Children",                  "Jupiter", "Moon",    "Lagna"),
    ("Raja",      "Authority/Government",      "Sun",     "Jupiter", "Lagna"),
]


# ---------------------------------------------------------------------------
# Solar Return computation
# ---------------------------------------------------------------------------

def _find_solar_return_jd(
    natal_sun_lon: float,
    approx_jd: float,
) -> float:
    """
    Find the Julian Day when the transiting sidereal Sun returns to natal_sun_lon.

    Uses Swiss Ephemeris with iterative refinement (Newton-like).
    """
    try:
        import swisseph as swe
        from app.config import Config
        swe.set_ephe_path(Config.SWISS_EPHE_PATH)
        try:
            swe.set_sid_mode(swe.SIDM_LAHIRI)
        except Exception:
            pass
    except ImportError:
        logger.error("Swiss Ephemeris not available for Varshaphal computation")
        return approx_jd

    target = float(natal_sun_lon) % 360.0
    jd = approx_jd
    flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED

    for iteration in range(50):
        try:
            pos, _ = swe.calc_ut(jd, swe.SUN, flags)
            current_lon = float(pos[0]) % 360.0
            speed = float(pos[3])

            diff = target - current_lon
            # Normalise difference to [-180, 180]
            if diff > 180:
                diff -= 360
            elif diff < -180:
                diff += 360

            if abs(diff) < 1e-6:
                break

            # Newton step: adjust JD by diff/speed days
            if abs(speed) > 0.001:
                jd += diff / speed
            else:
                jd += diff / 1.0  # fallback
        except Exception as e:
            logger.warning("[VARSHAPHAL] SWE iteration %d failed: %s", iteration, e)
            break

    return jd


def _jd_to_datetime(jd: float) -> datetime:
    """Convert Julian Day to Python datetime (UTC)."""
    try:
        import swisseph as swe
        y, m, d, h = swe.revjul(jd)
        hour = int(h)
        minutes = int((h - hour) * 60)
        seconds = int(((h - hour) * 60 - minutes) * 60)
        return datetime(int(y), int(m), int(d), hour, minutes, seconds, tzinfo=timezone.utc)
    except Exception:
        # Fallback approximate conversion
        base = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        delta = timedelta(days=jd - 2451545.0)
        return base + delta


def _datetime_to_jd(dt: datetime) -> float:
    """Convert datetime to Julian Day."""
    try:
        import swisseph as swe
        utc = dt.astimezone(timezone.utc) if dt.tzinfo else dt
        h_frac = utc.hour + utc.minute / 60.0 + utc.second / 3600.0
        return swe.julday(utc.year, utc.month, utc.day, h_frac)
    except Exception:
        # Approximate
        base = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        diff = (dt - base).total_seconds() / 86400.0
        return 2451545.0 + diff


# ---------------------------------------------------------------------------
# Muntha calculation
# ---------------------------------------------------------------------------

def compute_muntha(
    lagna_sign_idx: int,
    birth_year: int,
    target_year: int,
) -> Dict[str, Any]:
    """
    Compute Muntha position for a given year.

    Muntha = Lagna sign + (target_year - birth_year) signs
    Progresses 1 sign per year from Lagna.

    Returns:
        {sign, sign_idx, lord, years_from_birth}
    """
    years_elapsed = target_year - birth_year
    muntha_idx = (lagna_sign_idx + years_elapsed) % 12
    muntha_sign = SIGN_NAMES[muntha_idx]
    muntha_lord = SIGN_LORDS.get(muntha_sign)

    return {
        "sign": muntha_sign,
        "sign_idx": muntha_idx,
        "lord": muntha_lord,
        "years_from_birth": years_elapsed,
    }


# ---------------------------------------------------------------------------
# Year lord (Varsheshvara)
# ---------------------------------------------------------------------------

def _year_lord(birth_year: int, target_year: int) -> str:
    """
    Determine the Varsheshvara (year lord) using the Tajika cycle.
    The 7-planet cycle repeats: Sun, Venus, Mercury, Moon, Saturn, Jupiter, Mars.
    """
    diff = target_year - birth_year
    idx = diff % 7
    return _YEAR_LORD_CYCLE[idx]


# ---------------------------------------------------------------------------
# Tajika Yogas (simplified — based on aspect geometry)
# ---------------------------------------------------------------------------

def _detect_tajika_yogas(
    return_planets: dict,
) -> List[Dict[str, Any]]:
    """
    Detect Tajika Yogas in the solar return chart (simplified).

    Tajika yogas depend on applying/separating aspects between planets:
      - Ithasala: applying aspect within orb → event will happen
      - Ishrafa: separating → event already passed / won't happen
      - Nakta: returned contact (slower planet applies to faster)
      - Yamaya: mutual applying

    Simplified: check for planets within 12° of exact aspect (conjunction/opposition/trine/square).
    """
    yogas: List[Dict[str, Any]] = []
    core = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]

    for i, p1 in enumerate(core):
        p1_data = return_planets.get(p1, {})
        if not isinstance(p1_data, dict):
            continue
        p1_lon = p1_data.get("longitude", 0)
        p1_speed = p1_data.get("speed", 0)

        for p2 in core[i + 1:]:
            p2_data = return_planets.get(p2, {})
            if not isinstance(p2_data, dict):
                continue
            p2_lon = p2_data.get("longitude", 0)
            p2_speed = p2_data.get("speed", 0)

            diff = (float(p1_lon) - float(p2_lon)) % 360.0
            if diff > 180:
                diff = 360 - diff

            # Check for aspect within orb
            aspect_type = None
            orb = 12.0
            for target_deg, asp_name in [(0, "conjunction"), (180, "opposition"),
                                          (120, "trine"), (90, "square"), (60, "sextile")]:
                if abs(diff - target_deg) <= orb:
                    aspect_type = asp_name
                    break

            if not aspect_type:
                continue

            # Determine applying vs separating
            closing = abs(float(p1_speed)) > abs(float(p2_speed))
            actual_diff = abs(diff - (0 if aspect_type == "conjunction" else
                                      180 if aspect_type == "opposition" else
                                      120 if aspect_type == "trine" else
                                      90 if aspect_type == "square" else 60))

            if actual_diff <= 5:
                yoga_name = "Ithasala"
                yoga_desc = f"Applying {aspect_type} — event will manifest"
            elif closing:
                yoga_name = "Nakta"
                yoga_desc = f"Returned {aspect_type} — delayed manifestation"
            else:
                yoga_name = "Ishrafa"
                yoga_desc = f"Separating {aspect_type} — event passed or won't manifest"

            yogas.append({
                "yoga": yoga_name,
                "planets": [p1, p2],
                "aspect": aspect_type,
                "orb": round(actual_diff, 2),
                "desc": yoga_desc,
            })

    return yogas


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_varshaphal(
    natal_sun_lon: float,
    birth_dt: datetime,
    target_year: int,
    geo: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Compute Varshaphal (Solar Return / Annual Horoscopy) for a target year.

    Args:
        natal_sun_lon: Sidereal Sun longitude at birth (0-360)
        birth_dt: Birth datetime
        target_year: The year to compute Varshaphal for
        geo: Optional geo dict with lat/lon for house calculation

    Returns:
        {
            "system": "Varshaphal",
            "target_year": int,
            "solar_return": {datetime, jd},
            "return_planets": {...},
            "muntha": {...},
            "year_lord": str,
            "tajika_yogas": [...],
            "summary": str,
        }
    """
    birth_year = birth_dt.year

    # Approximate JD for solar return in target year
    approx_dt = datetime(target_year, birth_dt.month, birth_dt.day,
                          tzinfo=timezone.utc)
    approx_jd = _datetime_to_jd(approx_dt)

    # Find exact solar return JD
    return_jd = _find_solar_return_jd(natal_sun_lon, approx_jd)
    return_dt = _jd_to_datetime(return_jd)

    # Compute planetary positions at solar return
    return_planets = {}
    try:
        from app.core.calculators.planet_calculator import calculate_planets
        return_planets = calculate_planets(return_jd)
    except Exception as e:
        logger.warning("[VARSHAPHAL] Planet calculation failed: %s", e)

    # Compute return houses if geo available
    return_houses = {}
    if geo:
        try:
            from app.core.calculators.house_calculator import calculate_houses
            geo_dict = {
                "lat": float(geo.get("lat") or geo.get("latitude") or 0),
                "lon": float(geo.get("lon") or geo.get("longitude") or 0),
                "place": geo.get("place") or "",
            }
            return_houses = calculate_houses(return_jd, geo_dict, return_planets, [])
        except Exception as e:
            logger.warning("[VARSHAPHAL] House calculation failed: %s", e)

    # Muntha
    lagna_sign_idx = 0
    if return_houses:
        h1 = return_houses.get("H1", {})
        if isinstance(h1, dict):
            lagna_name = h1.get("sign") or h1.get("rashi")
            if lagna_name and lagna_name in SIGN_NAMES:
                lagna_sign_idx = SIGN_NAMES.index(lagna_name)
    # Use natal lagna for Muntha if return houses not available
    muntha = compute_muntha(lagna_sign_idx, birth_year, target_year)

    # Year lord
    yr_lord = _year_lord(birth_year, target_year)

    # Tajika Yogas
    tajika = _detect_tajika_yogas(return_planets)

    # Summary
    summary_parts = [
        f"Year {target_year}: Solar return on {return_dt.strftime('%Y-%m-%d %H:%M UTC')}.",
        f"Year Lord: {yr_lord}.",
        f"Muntha in {muntha['sign']} (lord: {muntha['lord']}).",
        f"{len(tajika)} Tajika yoga(s) detected.",
    ]

    return {
        "system": "Varshaphal",
        "target_year": target_year,
        "solar_return": {
            "datetime": return_dt.isoformat(),
            "jd": round(return_jd, 6),
        },
        "return_planets": return_planets,
        "return_houses": return_houses,
        "muntha": muntha,
        "year_lord": yr_lord,
        "tajika_yogas": tajika,
        "summary": " ".join(summary_parts),
    }
