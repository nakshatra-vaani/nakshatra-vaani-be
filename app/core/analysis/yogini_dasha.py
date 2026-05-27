"""
yogini_dasha.py
---------------
Yogini Dasha — an 8-planet, 36-year repeating cycle.
Based on the Moon's nakshatra position at birth.

Cycle (Brihat Parashara Hora Shastra / Uttara Kalamrita):
  1. Mangala   (Moon)    — 1 year
  2. Pingala   (Sun)     — 2 years
  3. Dhanya    (Jupiter) — 3 years
  4. Bhramari  (Mars)    — 4 years
  5. Bhadrika  (Mercury) — 5 years
  6. Ulka      (Saturn)  — 6 years
  7. Siddha    (Venus)   — 7 years
  8. Sankata   (Rahu)    — 8 years
  Total: 36 years (repeats)

The starting Yogini is determined by:
  (nakshatra_number + 3) mod 8 → index into YOGINI_SEQUENCE

Antardasha within each Yogini mahadasha follows the same 8-planet cycle
starting from the mahadasha lord.

Public API:
  generate_yogini_dasha(moon_longitude_deg, birth_dt) -> dict
  generate_yogini_dasha_from_components(moon_longitude_deg, dob, time, tz) -> dict
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, date as date_type, time as time_type, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

YOGINI_SEQUENCE: List[Dict[str, Any]] = [
    {"name": "Mangala",  "planet": "Moon",    "years": 1},
    {"name": "Pingala",  "planet": "Sun",     "years": 2},
    {"name": "Dhanya",   "planet": "Jupiter", "years": 3},
    {"name": "Bhramari", "planet": "Mars",    "years": 4},
    {"name": "Bhadrika", "planet": "Mercury", "years": 5},
    {"name": "Ulka",     "planet": "Saturn",  "years": 6},
    {"name": "Siddha",   "planet": "Venus",   "years": 7},
    {"name": "Sankata",  "planet": "Rahu",    "years": 8},
]

TOTAL_CYCLE_YEARS = 36  # sum of all 8 yogini periods
DAYS_PER_YEAR = 365.2425
NAKSHATRA_SPAN = 13 + 1 / 3  # 13°20'


def _days_from_years(years: float) -> float:
    return years * DAYS_PER_YEAR


def _format_date(dt: datetime) -> str:
    return dt.date().isoformat()


def _nakshatra_number(moon_deg: float) -> int:
    """Return 1-based nakshatra number (1..27) from sidereal Moon longitude."""
    m = float(moon_deg) % 360.0
    return int(m / NAKSHATRA_SPAN) + 1


def _starting_yogini_index(nakshatra_num: int) -> int:
    """
    Determine starting Yogini index (0-based into YOGINI_SEQUENCE).
    Formula: (nakshatra_number + 3) mod 8
    """
    return (nakshatra_num + 3) % 8


def _balance_remaining(moon_deg: float, yogini_years: float) -> float:
    """
    Calculate balance of the starting Yogini period at birth.
    Based on how far the Moon has traversed the current nakshatra.
    """
    m = float(moon_deg) % 360.0
    nak_start = int(m / NAKSHATRA_SPAN) * NAKSHATRA_SPAN
    elapsed_in_nak = m - nak_start
    fraction_remaining = max(0.0, min(1.0, (NAKSHATRA_SPAN - elapsed_in_nak) / NAKSHATRA_SPAN))
    return fraction_remaining * yogini_years


def _build_antardasha(
    maha_name: str,
    maha_years: float,
    maha_start: datetime,
) -> List[Dict[str, Any]]:
    """
    Build antardasha (sub-periods) for a Yogini mahadasha.
    The sequence starts from the mahadasha Yogini and cycles through all 8.
    Duration of each antardasha = (antar_years / 36) * maha_years
    """
    # Find starting index
    start_idx = 0
    for i, yog in enumerate(YOGINI_SEQUENCE):
        if yog["name"] == maha_name:
            start_idx = i
            break

    antardasha: List[Dict[str, Any]] = []
    acc = 0.0
    current_dt = maha_start

    for j in range(len(YOGINI_SEQUENCE)):
        idx = (start_idx + j) % len(YOGINI_SEQUENCE)
        yog = YOGINI_SEQUENCE[idx]
        ant_years = (yog["years"] / TOTAL_CYCLE_YEARS) * maha_years

        if acc + ant_years > maha_years:
            ant_years = max(0.0, maha_years - acc)

        ant_start = current_dt
        ant_end = ant_start + timedelta(days=_days_from_years(ant_years))

        antardasha.append({
            "yogini": yog["name"],
            "planet": yog["planet"],
            "start": _format_date(ant_start),
            "end": _format_date(ant_end),
            "years": round(ant_years, 6),
        })

        acc += ant_years
        current_dt = ant_end
        if acc >= maha_years - 1e-9:
            break

    return antardasha


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_yogini_dasha(
    moon_longitude_deg: float,
    birth_dt: datetime,
    total_years: float = 108.0,
) -> Dict[str, Any]:
    """
    Generate Yogini Dasha timeline with antardasha.

    Args:
        moon_longitude_deg: Sidereal Moon longitude (0-360)
        birth_dt: Birth datetime
        total_years: Total years to generate (default 108 = 3 full cycles)

    Returns:
        {
            "system": "Yogini",
            "nakshatra_number": int,
            "starting_yogini": str,
            "yogini_dasha": [
                {
                    "yogini": name, "planet": planet,
                    "start": date, "end": date, "years": float,
                    "antardasha": [...]
                }
            ]
        }
    """
    moon = float(moon_longitude_deg) % 360.0
    nak_num = _nakshatra_number(moon)
    start_idx = _starting_yogini_index(nak_num)
    starting_yogini = YOGINI_SEQUENCE[start_idx]

    # Balance of first Yogini period
    first_balance = _balance_remaining(moon, starting_yogini["years"])

    logger.info(
        "[YOGINI] Moon=%.4f° | Nak=%d | Start=%s | Balance=%.4f yrs",
        moon, nak_num, starting_yogini["name"], first_balance,
    )

    try:
        birth_start = birth_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    except Exception:
        birth_start = birth_dt

    dashas: List[Dict[str, Any]] = []
    total_acc = 0.0
    current_dt = birth_start
    idx = start_idx
    first = True

    while total_acc < total_years - 1e-9:
        yog = YOGINI_SEQUENCE[idx % len(YOGINI_SEQUENCE)]
        dur = first_balance if first else yog["years"]
        first = False

        remaining = total_years - total_acc
        if dur > remaining:
            dur = remaining

        start_dt = current_dt
        end_dt = start_dt + timedelta(days=_days_from_years(dur))

        # Build antardasha
        antar = _build_antardasha(yog["name"], dur, start_dt)

        dashas.append({
            "yogini": yog["name"],
            "planet": yog["planet"],
            "start": _format_date(start_dt),
            "end": _format_date(end_dt),
            "years": round(dur, 6),
            "antardasha": antar,
        })

        total_acc += dur
        current_dt = end_dt
        idx += 1

        if len(dashas) > 100:
            break

    return {
        "system": "Yogini",
        "nakshatra_number": nak_num,
        "starting_yogini": starting_yogini["name"],
        "yogini_dasha": dashas,
    }


def generate_yogini_dasha_from_components(
    moon_longitude_deg: float,
    dob,
    t,
    tzval,
) -> Dict[str, Any]:
    """
    Convenience wrapper: build birth datetime from raw components.
    Reuses vimshottari's build_birth_dt for consistency.
    """
    from app.core.analysis.vimshottari import build_birth_dt
    birth_dt = build_birth_dt(dob, t, tzval)
    return generate_yogini_dasha(moon_longitude_deg, birth_dt)
