"""
chara_dasha.py
--------------
Jaimini Chara Dasha — a sign-based dasha system.

Unlike Vimshottari (planet-based, nakshatra-derived), Chara Dasha assigns
periods to each of the 12 signs.  Starting sign and duration are based on:
  - The Lagna sign (odd/even determines forward/reverse direction)
  - Duration: count from sign to its lord (with special Rahu/Ketu rules)
  - Maximum 12 years per sign period

Source: Jaimini Sutras (1.2.1-20) / K.N. Rao's interpretation

Public API:
  generate_chara_dasha(lagna_sign, planets, birth_dt) -> Dict
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, date as date_type
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from app.core.analysis.astrology_constants import SIGN_NAMES, SIGN_LORDS
SIGN_TO_IDX = {name: i for i, name in enumerate(SIGN_NAMES)}

# Odd signs (fire/air): Aries, Gemini, Leo, Libra, Sagittarius, Aquarius (idx 0,2,4,6,8,10)
# Even signs (earth/water): Taurus, Cancer, Virgo, Scorpio, Capricorn, Pisces (idx 1,3,5,7,9,11)
ODD_SIGNS = {0, 2, 4, 6, 8, 10}
EVEN_SIGNS = {1, 3, 5, 7, 9, 11}

DAYS_PER_YEAR = 365.2425


def _days_from_years(years: float) -> float:
    return years * DAYS_PER_YEAR


def _format_date(dt: datetime) -> str:
    return dt.date().isoformat()


def _sign_idx(name: str) -> int:
    return SIGN_TO_IDX.get(name, 0)


def _idx_to_sign(idx: int) -> str:
    return SIGN_NAMES[idx % 12]


def _planet_sign_idx(planet: str, planets: dict) -> Optional[int]:
    """Get 0-based sign index for planet."""
    p = planets.get(planet, {})
    if isinstance(p, dict):
        rashi = p.get("rashi")
        if rashi:
            return SIGN_TO_IDX.get(rashi)
    return None


# ---------------------------------------------------------------------------
# Duration calculation (Jaimini method)
# ---------------------------------------------------------------------------

def _sign_period_years(sign_idx: int, planets: dict) -> int:
    """
    Compute Chara Dasha period for a sign (in years).

    Method (K.N. Rao / Jaimini Sutras):
      - Count signs from sign to its lord's position
      - Odd signs: count forward; Even signs: count backward
      - If lord is in own sign: period = 12 years
      - Result capped at 12

    Special: For dual lordship (Scorpio: Mars/Ketu, Aquarius: Saturn/Rahu)
      the planet physically IN the sign that has MORE advancement in degrees
      is used. Simplified here: use the Parashari lord.
    """
    sign_name = _idx_to_sign(sign_idx)
    lord = SIGN_LORDS.get(sign_name)
    if not lord:
        return 1

    lord_sign_idx = _planet_sign_idx(lord, planets)
    if lord_sign_idx is None:
        return 1  # fallback

    # If lord is in its own sign
    if lord_sign_idx == sign_idx:
        return 12

    # Count distance based on odd/even sign
    if sign_idx in ODD_SIGNS:
        # Forward count from sign to lord
        distance = (lord_sign_idx - sign_idx) % 12
    else:
        # Backward count from sign to lord
        distance = (sign_idx - lord_sign_idx) % 12

    if distance == 0:
        distance = 12

    return min(distance, 12)


# ---------------------------------------------------------------------------
# Dasha sign sequence
# ---------------------------------------------------------------------------

def _dasha_sign_sequence(lagna_idx: int) -> List[int]:
    """
    Generate the sequence of 12 signs for Chara Dasha.

    - Odd Lagna (Aries, Gemini, Leo, Libra, Sagittarius, Aquarius):
        Start from Lagna, go forward (Aries → Taurus → Gemini...)
    - Even Lagna (Taurus, Cancer, Virgo, Scorpio, Capricorn, Pisces):
        Start from Lagna, go backward (Taurus → Aries → Pisces...)
    """
    sequence = []
    for i in range(12):
        if lagna_idx in ODD_SIGNS:
            sequence.append((lagna_idx + i) % 12)
        else:
            sequence.append((lagna_idx - i) % 12)
    return sequence


# ---------------------------------------------------------------------------
# Antardasha (sub-periods within each sign dasha)
# ---------------------------------------------------------------------------

def _build_sign_antardasha(
    sign_idx: int,
    dasha_years: int,
    dasha_start: datetime,
    lagna_idx: int,
) -> List[Dict[str, Any]]:
    """
    Build antardasha for a sign's Chara Dasha period.

    The antardasha sequence follows the same direction as the mahadasha
    (forward for odd, reverse for even), starting from the mahadasha sign itself.
    Each sub-period is proportional: (sub_period_years / total_cycle) * dasha_years
    """
    total_sub_years = sum(range(1, 13))  # 78 for proportional scaling
    # Simplified: equal division (each sign gets dasha_years / 12)
    # More accurate: proportional to sign's own period, but equal is standard Jaimini
    sub_duration = dasha_years / 12.0

    antardasha: List[Dict[str, Any]] = []
    current_dt = dasha_start

    for i in range(12):
        if sign_idx in ODD_SIGNS:
            sub_sign_idx = (sign_idx + i) % 12
        else:
            sub_sign_idx = (sign_idx - i) % 12

        ant_start = current_dt
        ant_end = ant_start + timedelta(days=_days_from_years(sub_duration))

        antardasha.append({
            "sign": _idx_to_sign(sub_sign_idx),
            "sign_idx": sub_sign_idx,
            "start": _format_date(ant_start),
            "end": _format_date(ant_end),
            "years": round(sub_duration, 6),
        })

        current_dt = ant_end

    return antardasha


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_chara_dasha(
    lagna_sign: str,
    planets: dict,
    birth_dt: datetime,
    cycles: int = 2,
) -> Dict[str, Any]:
    """
    Generate Jaimini Chara Dasha timeline with antardasha.

    Args:
        lagna_sign: Name of the Ascendant sign (e.g. "Aries")
        planets: Dict mapping planet names to {rashi, longitude, ...}
        birth_dt: Birth datetime
        cycles: Number of full 12-sign cycles to generate (default 2 ≈ ~120 years)

    Returns:
        {
            "system": "Chara",
            "lagna_sign": str,
            "direction": "forward" | "reverse",
            "chara_dasha": [
                {
                    "sign": str, "sign_idx": int,
                    "start": date, "end": date, "years": int,
                    "antardasha": [...]
                }
            ]
        }
    """
    lagna_idx = _sign_idx(lagna_sign)
    direction = "forward" if lagna_idx in ODD_SIGNS else "reverse"
    sign_sequence = _dasha_sign_sequence(lagna_idx)

    logger.info(
        "[CHARA] Lagna=%s (idx=%d) | Direction=%s",
        lagna_sign, lagna_idx, direction,
    )

    try:
        birth_start = birth_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    except Exception:
        birth_start = birth_dt

    dashas: List[Dict[str, Any]] = []
    current_dt = birth_start

    for cycle in range(cycles):
        for sign_idx in sign_sequence:
            period_years = _sign_period_years(sign_idx, planets)

            start_dt = current_dt
            end_dt = start_dt + timedelta(days=_days_from_years(period_years))

            antar = _build_sign_antardasha(sign_idx, period_years, start_dt, lagna_idx)

            dashas.append({
                "sign": _idx_to_sign(sign_idx),
                "sign_idx": sign_idx,
                "start": _format_date(start_dt),
                "end": _format_date(end_dt),
                "years": period_years,
                "antardasha": antar,
            })

            current_dt = end_dt

    return {
        "system": "Chara",
        "lagna_sign": lagna_sign,
        "direction": direction,
        "chara_dasha": dashas,
    }


def generate_chara_dasha_from_kundali(
    natal: dict,
    planets: dict,
    birth_dt: datetime,
) -> Dict[str, Any]:
    """
    Convenience wrapper that extracts lagna_sign from natal houses.
    """
    houses = natal.get("houses", {})
    h1 = houses.get("H1", {})
    lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
    return generate_chara_dasha(lagna_sign, planets, birth_dt)
