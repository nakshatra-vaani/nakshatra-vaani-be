"""Sade Sati — Dedicated Saturn transit analysis module.

Computes:
1. Full Sade Sati timeline (all 7.5-year periods for ages 0-100)
2. Phase classification: Rising (12th from Moon), Peak (1st/over Moon), Setting (2nd from Moon)
3. Severity scoring per phase using natal chart strength
4. Small Panoti / Dhaiya (2.5-year Saturn transits through 4th/8th from Moon)
5. Ashtama Shani detection
6. Phase-specific remedies
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

from app.core.analysis.astrology_constants import (
    SIGN_NAMES as ZODIAC_SIGNS,
    SIGN_LORDS as _SIGN_LORDS,
    PLANET_EXALTATION,
    PLANET_DEBILITATION,
    PLANET_OWN_SIGNS
)

# Saturn's approximate sidereal period: ~29.46 years
SATURN_SIDEREAL_PERIOD_YEARS: float = 29.46
SATURN_SIGN_TRANSIT_YEARS: float = SATURN_SIDEREAL_PERIOD_YEARS / 12.0  # ~2.455 years per sign

DAYS_PER_YEAR: float = 365.2425

# Sade Sati = Saturn in signs 12th, 1st, 2nd from natal Moon sign
# Each leg ~ 2.5 years → total ~ 7.5 years

# Saturn is exalted in Libra, debilitated in Aries, own signs Capricorn/Aquarius
SATURN_EXALTED_SIGN = PLANET_EXALTATION["Saturn"]
SATURN_DEBILITATED_SIGN = PLANET_DEBILITATION["Saturn"]
SATURN_OWN_SIGNS = set(PLANET_OWN_SIGNS["Saturn"])

# Sade Sati phase labels
PHASE_RISING = "rising"    # Saturn in 12th from Moon
PHASE_PEAK = "peak"        # Saturn over Moon sign
PHASE_SETTING = "setting"  # Saturn in 2nd from Moon

# Dhaiya / Small Panoti
DHAIYA_4TH = "dhaiya_4th"  # Saturn in 4th from Moon
DHAIYA_8TH = "dhaiya_8th"  # Saturn in 8th from Moon

# Ashtama Shani = Saturn in 8th from Moon
ASHTAMA_SHANI = "ashtama_shani"

# Remedies database for Sade Sati
SADE_SATI_REMEDIES: Dict[str, List[Dict[str, str]]] = {
    PHASE_RISING: [
        {"type": "mantra", "remedy": "Recite Shani Beej Mantra: 'Om Praam Preem Praum Sah Shanaischaraya Namah' — 108 times daily"},
        {"type": "charity", "remedy": "Donate black sesame seeds (til) on Saturdays"},
        {"type": "gemstone", "remedy": "Wear Blue Sapphire (Neelam) ONLY after expert consultation"},
        {"type": "fasting", "remedy": "Fast on Saturdays, consume only once after sunset"},
        {"type": "behavioural", "remedy": "Serve elderly people and the disadvantaged"},
    ],
    PHASE_PEAK: [
        {"type": "mantra", "remedy": "Recite Shani Chalisa and Hanuman Chalisa daily"},
        {"type": "charity", "remedy": "Donate black cloth, mustard oil, and iron items on Saturdays"},
        {"type": "worship", "remedy": "Visit Shani temple every Saturday; light sesame oil lamp"},
        {"type": "gemstone", "remedy": "Wear Amethyst or Blue Sapphire (with caution)"},
        {"type": "behavioural", "remedy": "Practice patience, avoid ego, embrace discipline and hard work"},
        {"type": "fasting", "remedy": "Strict Saturday fast — recommended during peak phase"},
    ],
    PHASE_SETTING: [
        {"type": "mantra", "remedy": "Continue Shani Beej Mantra — 23 malas (2484 times) on Saturdays"},
        {"type": "charity", "remedy": "Donate to the poor and handicapped on Saturdays"},
        {"type": "behavioural", "remedy": "Maintain discipline; Sade Sati teachings are consolidating"},
    ],
    DHAIYA_4TH: [
        {"type": "mantra", "remedy": "Recite Hanuman Chalisa on Saturdays and Tuesdays"},
        {"type": "charity", "remedy": "Feed crows and offer mustard oil at Shani temple"},
    ],
    DHAIYA_8TH: [
        {"type": "mantra", "remedy": "Recite Shani Stotra and Maha Mrityunjaya Mantra"},
        {"type": "charity", "remedy": "Donate black urad dal and iron vessels on Saturdays"},
        {"type": "worship", "remedy": "Light a diya under a Peepal tree on Saturday evenings"},
    ],
}


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _sign_index(sign_name: str) -> int:
    """Return 0-based index of a zodiac sign."""
    try:
        return ZODIAC_SIGNS.index(sign_name)
    except ValueError:
        return 0


def _sign_from_longitude(lon: float) -> str:
    """Return sign name from sidereal longitude."""
    idx = int(lon / 30.0) % 12
    return ZODIAC_SIGNS[idx]


def _houses_from_sign(target_sign: str, ref_sign: str) -> int:
    """Return 1-based house number of target_sign from ref_sign.

    If ref_sign = "Aries" and target_sign = "Aries" → 1.
    If ref_sign = "Aries" and target_sign = "Taurus" → 2, etc.
    """
    return ((_sign_index(target_sign) - _sign_index(ref_sign)) % 12) + 1


def _approximate_saturn_sign_periods(
    saturn_lon_at_birth: float,
    birth_dt: datetime,
    years: int = 100,
) -> List[Dict[str, Any]]:
    """Approximate Saturn's sign transits for 0-100 years from birth.

    Uses Saturn's mean motion (~12.2° per year sidereal) with a correction
    for unequal sign transit durations.  Saturn spends ~2.0 years in the
    fastest signs (around aphelion, currently near Sagittarius) and ~2.9
    years in the slowest (around perihelion, currently near Gemini).

    A ``retrograde_buffer_days`` field is added to each period indicating
    the approximate uncertainty window at sign boundaries caused by
    Saturn's retrograde motion (~4.5 months/year, ~6-7° arc).

    Returns list of dicts: {sign, start_date, end_date, …}.
    """
    # Saturn mean daily motion
    saturn_daily_motion = 360.0 / (SATURN_SIDEREAL_PERIOD_YEARS * DAYS_PER_YEAR)

    # ── Unequal sign transit duration factors ──
    # Saturn's orbit speed varies; these factors (relative to the mean
    # ~2.455 years per sign) are calibrated from historical ephemeris data.
    # Values > 1 mean Saturn spends longer in that sign.
    _SIGN_DURATION_FACTOR: Dict[str, float] = {
        "Aries":       0.88,
        "Taurus":      0.92,
        "Gemini":      1.18,   # slowest zone (near perihelion)
        "Cancer":      1.15,
        "Leo":         1.08,
        "Virgo":       1.00,
        "Libra":       0.93,
        "Scorpio":     0.88,
        "Sagittarius": 0.82,   # fastest zone (near aphelion)
        "Capricorn":   0.85,
        "Aquarius":    0.90,
        "Pisces":      0.95,
    }
    # Saturn retrograde produces ± boundary uncertainty of ~3-4 months
    _RETROGRADE_BUFFER_DAYS: int = 105  # ~3.5 months

    periods: List[Dict[str, Any]] = []
    current_sign = _sign_from_longitude(saturn_lon_at_birth)
    current_sign_idx = _sign_index(current_sign)

    # Time Saturn takes to reach end of current sign
    degrees_in_current = 30.0 - (saturn_lon_at_birth % 30.0)
    fraction_done = (saturn_lon_at_birth % 30.0) / 30.0
    factor = _SIGN_DURATION_FACTOR.get(current_sign, 1.0)
    days_to_next = (degrees_in_current / saturn_daily_motion) * factor

    cursor = birth_dt
    end_limit = birth_dt + timedelta(days=years * DAYS_PER_YEAR)

    # First (partial) sign
    sign_end = cursor + timedelta(days=days_to_next)
    if sign_end > end_limit:
        sign_end = end_limit

    periods.append({
        "sign": current_sign,
        "sign_index": current_sign_idx,
        "start_date": cursor.strftime("%Y-%m-%d"),
        "end_date": sign_end.strftime("%Y-%m-%d"),
        "start_dt": cursor,
        "end_dt": sign_end,
        "retrograde_buffer_days": _RETROGRADE_BUFFER_DAYS,
    })
    cursor = sign_end

    # Subsequent full signs
    while cursor < end_limit:
        current_sign_idx = (current_sign_idx + 1) % 12
        current_sign = ZODIAC_SIGNS[current_sign_idx]
        factor = _SIGN_DURATION_FACTOR.get(current_sign, 1.0)
        days_in_sign = (30.0 / saturn_daily_motion) * factor
        sign_end = cursor + timedelta(days=days_in_sign)
        if sign_end > end_limit:
            sign_end = end_limit

        periods.append({
            "sign": current_sign,
            "sign_index": current_sign_idx,
            "start_date": cursor.strftime("%Y-%m-%d"),
            "end_date": sign_end.strftime("%Y-%m-%d"),
            "start_dt": cursor,
            "end_dt": sign_end,
            "retrograde_buffer_days": _RETROGRADE_BUFFER_DAYS,
        })
        cursor = sign_end

    return periods


def _compute_severity(
    phase: str,
    natal_saturn_strength: float,
    natal_moon_strength: float,
    moon_sign: str,
    transit_sign: str,
    ashtakavarga_bindus: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute severity score (0-100) for a Sade Sati / Dhaiya phase.

    Factors:
    - Phase type (peak = most severe)
    - Natal Saturn strength (strong = less severe)
    - Natal Moon strength (weak Moon = more severe)
    - Saturn's dignity in transit sign
    - Ashtakavarga bindus of transit sign (higher = less severe)
    """
    base_severity = {
        PHASE_RISING: 50,
        PHASE_PEAK: 80,
        PHASE_SETTING: 40,
        DHAIYA_4TH: 45,
        DHAIYA_8TH: 55,
        ASHTAMA_SHANI: 60,
    }.get(phase, 50)

    # Natal Saturn strength modifier (0-100 scale → -20 to +10)
    saturn_mod = 0
    if natal_saturn_strength >= 70:
        saturn_mod = -15  # Strong Saturn reduces severity
    elif natal_saturn_strength >= 50:
        saturn_mod = -5
    elif natal_saturn_strength < 30:
        saturn_mod = +10  # Weak Saturn increases severity

    # Moon strength modifier
    moon_mod = 0
    if natal_moon_strength < 30:
        moon_mod = +10  # Weak Moon = more vulnerable
    elif natal_moon_strength >= 70:
        moon_mod = -10  # Strong Moon = more resilient

    # Saturn's dignity in transit sign
    transit_mod = 0
    if transit_sign == SATURN_EXALTED_SIGN:
        transit_mod = -15  # Exalted Saturn is more benign
    elif transit_sign in SATURN_OWN_SIGNS:
        transit_mod = -10  # Own sign Saturn is more controlled
    elif transit_sign == SATURN_DEBILITATED_SIGN:
        transit_mod = +10  # Debilitated Saturn is more malefic

    # Ashtakavarga bindus (0-8 scale)
    bav_mod = 0
    if ashtakavarga_bindus is not None:
        if ashtakavarga_bindus >= 5:
            bav_mod = -10
        elif ashtakavarga_bindus >= 3:
            bav_mod = -3
        elif ashtakavarga_bindus <= 1:
            bav_mod = +10

    severity = base_severity + saturn_mod + moon_mod + transit_mod + bav_mod
    severity = max(0, min(100, severity))

    # Label
    if severity >= 70:
        label = "Severe"
    elif severity >= 50:
        label = "Moderate"
    elif severity >= 30:
        label = "Mild"
    else:
        label = "Light"

    return {
        "severity_score": severity,
        "severity_label": label,
        "factors": {
            "base": base_severity,
            "saturn_strength_mod": saturn_mod,
            "moon_strength_mod": moon_mod,
            "transit_dignity_mod": transit_mod,
            "ashtakavarga_mod": bav_mod,
        },
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_sade_sati_timeline(
    natal_moon_lon: float,
    saturn_lon_at_birth: float,
    birth_dt: datetime,
    natal_saturn_strength: float = 50.0,
    natal_moon_strength: float = 50.0,
    ashtakavarga_bindus: Optional[Dict[str, int]] = None,
    years: int = 100,
) -> Dict[str, Any]:
    """Compute the full Sade Sati and Dhaiya timeline.

    Parameters
    ----------
    natal_moon_lon : float
        Sidereal longitude of natal Moon (0-360).
    saturn_lon_at_birth : float
        Sidereal longitude of Saturn at birth.
    birth_dt : datetime
        Date/time of birth.
    natal_saturn_strength : float
        Shadbala-derived strength of natal Saturn (0-100).
    natal_moon_strength : float
        Shadbala-derived strength of natal Moon (0-100).
    ashtakavarga_bindus : dict, optional
        SAV or BAV bindus per sign {sign_name: int}.
    years : int
        Timeline span (default 100).

    Returns
    -------
    dict with sade_sati_periods, dhaiya_periods, current_phase, summary.
    """
    moon_sign = _sign_from_longitude(natal_moon_lon)
    moon_sign_idx = _sign_index(moon_sign)

    # Signs relevant to Sade Sati
    sign_12th = ZODIAC_SIGNS[(moon_sign_idx - 1) % 12]  # 12th from Moon
    sign_1st = moon_sign                                  # Over Moon
    sign_2nd = ZODIAC_SIGNS[(moon_sign_idx + 1) % 12]   # 2nd from Moon

    # Signs for Dhaiya
    sign_4th = ZODIAC_SIGNS[(moon_sign_idx + 3) % 12]
    sign_8th = ZODIAC_SIGNS[(moon_sign_idx + 7) % 12]

    # Get Saturn's sign transit timeline
    saturn_periods = _approximate_saturn_sign_periods(saturn_lon_at_birth, birth_dt, years)

    sade_sati_periods: List[Dict[str, Any]] = []
    dhaiya_periods: List[Dict[str, Any]] = []
    current_phase: Optional[Dict[str, Any]] = None
    now = datetime.now()

    # Track consecutive Sade Sati phases to group into 7.5-year cycles
    active_cycle: List[Dict[str, Any]] = []
    cycle_number = 0

    for sp in saturn_periods:
        transit_sign = sp["sign"]
        h_from_moon = _houses_from_sign(transit_sign, moon_sign)

        phase = None
        phase_type = None

        if transit_sign == sign_12th:
            phase = PHASE_RISING
            phase_type = "sade_sati"
        elif transit_sign == sign_1st:
            phase = PHASE_PEAK
            phase_type = "sade_sati"
        elif transit_sign == sign_2nd:
            phase = PHASE_SETTING
            phase_type = "sade_sati"
        elif transit_sign == sign_4th:
            phase = DHAIYA_4TH
            phase_type = "dhaiya"
        elif transit_sign == sign_8th:
            phase = DHAIYA_8TH
            phase_type = "dhaiya"

        if phase is None:
            # If we had an active Sade Sati cycle, close it
            if active_cycle:
                cycle_number += 1
                sade_sati_periods.append({
                    "cycle_number": cycle_number,
                    "phases": list(active_cycle),
                    "start_date": active_cycle[0]["start_date"],
                    "end_date": active_cycle[-1]["end_date"],
                    "age_at_start": _age_at_date(birth_dt, active_cycle[0]["start_dt"]),
                    "age_at_end": _age_at_date(birth_dt, active_cycle[-1]["end_dt"]),
                })
                active_cycle = []
            continue

        # Compute severity
        bav = None
        if ashtakavarga_bindus and transit_sign in ashtakavarga_bindus:
            bav = ashtakavarga_bindus[transit_sign]

        severity = _compute_severity(
            phase, natal_saturn_strength, natal_moon_strength,
            moon_sign, transit_sign, bav
        )

        phase_info = {
            "phase": phase,
            "transit_sign": transit_sign,
            "house_from_moon": h_from_moon,
            "start_date": sp["start_date"],
            "end_date": sp["end_date"],
            "start_dt": sp["start_dt"],
            "end_dt": sp["end_dt"],
            "severity": severity,
            "remedies": SADE_SATI_REMEDIES.get(phase, []),
        }

        # Check if current date falls in this phase
        if sp["start_dt"] <= now <= sp["end_dt"]:
            current_phase = {
                "phase": phase,
                "phase_type": phase_type,
                "transit_sign": transit_sign,
                "start_date": sp["start_date"],
                "end_date": sp["end_date"],
                "severity": severity,
                "remedies": SADE_SATI_REMEDIES.get(phase, []),
            }

        if phase_type == "sade_sati":
            active_cycle.append(phase_info)
        elif phase_type == "dhaiya":
            dhaiya_periods.append({
                "type": phase,
                "transit_sign": transit_sign,
                "house_from_moon": h_from_moon,
                "start_date": sp["start_date"],
                "end_date": sp["end_date"],
                "age_at_start": _age_at_date(birth_dt, sp["start_dt"]),
                "severity": severity,
                "remedies": SADE_SATI_REMEDIES.get(phase, []),
            })

    # Close any remaining active cycle
    if active_cycle:
        cycle_number += 1
        sade_sati_periods.append({
            "cycle_number": cycle_number,
            "phases": list(active_cycle),
            "start_date": active_cycle[0]["start_date"],
            "end_date": active_cycle[-1]["end_date"],
            "age_at_start": _age_at_date(birth_dt, active_cycle[0]["start_dt"]),
            "age_at_end": _age_at_date(birth_dt, active_cycle[-1]["end_dt"]),
        })

    # Clean up: remove datetime objects from output (not JSON-serializable)
    for cycle in sade_sati_periods:
        for ph in cycle.get("phases", []):
            ph.pop("start_dt", None)
            ph.pop("end_dt", None)

    # Summary
    total_cycles = len(sade_sati_periods)
    total_dhaiya = len(dhaiya_periods)

    return {
        "natal_moon_sign": moon_sign,
        "natal_saturn_sign": _sign_from_longitude(saturn_lon_at_birth),
        "natal_saturn_strength": natal_saturn_strength,
        "natal_moon_strength": natal_moon_strength,
        "sade_sati": {
            "total_cycles": total_cycles,
            "periods": sade_sati_periods,
        },
        "dhaiya": {
            "total_periods": total_dhaiya,
            "periods": dhaiya_periods,
        },
        "current_phase": current_phase,
        "summary": {
            "total_sade_sati_cycles": total_cycles,
            "total_dhaiya_periods": total_dhaiya,
            "currently_active": current_phase is not None,
            "current_phase_label": (
                current_phase["phase"] if current_phase else "none"
            ),
        },
        "accuracy_note": (
            "Transit dates are approximated using Saturn's mean motion with "
            "sign-specific duration factors. Actual dates may vary by "
            "±3-4 months due to retrograde motion. For precise transit "
            "dates, use a full ephemeris calculation."
        ),
    }


def _age_at_date(birth_dt: datetime, target_dt: datetime) -> float:
    """Compute approximate age at a target date."""
    delta = (target_dt - birth_dt).total_seconds()
    return round(delta / (DAYS_PER_YEAR * 86400), 1)


def compute_sade_sati_from_kundali(
    planets: Dict[str, Any],
    houses: Dict[str, Any],
    birth_dt: datetime,
    strengths: Optional[Dict[str, Any]] = None,
    ashtakavarga: Optional[Dict[str, Any]] = None,
    years: int = 100,
) -> Dict[str, Any]:
    """Convenience: extract values from standard kundali data structures."""
    moon = planets.get("Moon", {})
    saturn = planets.get("Saturn", {})
    moon_lon = moon.get("longitude", 0.0)
    saturn_lon = saturn.get("longitude", 0.0)

    saturn_strength = 50.0
    moon_strength = 50.0
    if strengths:
        saturn_strength = strengths.get("Saturn", {}).get("score", 50.0)
        moon_strength = strengths.get("Moon", {}).get("score", 50.0)

    # Extract SAV bindus per sign if available
    bav_map = None
    if ashtakavarga:
        sav = ashtakavarga.get("sav") or ashtakavarga.get("SAV")
        if isinstance(sav, dict):
            bav_map = {}
            for sign, val in sav.items():
                if isinstance(val, (int, float)):
                    bav_map[sign] = int(val)

    return compute_sade_sati_timeline(
        natal_moon_lon=moon_lon,
        saturn_lon_at_birth=saturn_lon,
        birth_dt=birth_dt,
        natal_saturn_strength=saturn_strength,
        natal_moon_strength=moon_strength,
        ashtakavarga_bindus=bav_map,
        years=years,
    )
