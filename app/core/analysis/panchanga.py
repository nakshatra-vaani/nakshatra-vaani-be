"""Panchanga — the five limbs of Vedic time-keeping.

Computes for any given Julian Day / datetime + geographic location:

1. **Tithi**   – lunar day (1–30), based on Moon–Sun elongation (each Tithi = 12°).
2. **Vara**    – weekday (Sunday–Saturday).
3. **Nakshatra** – Moon's asterism (1–27), each 13°20′ of sidereal zodiac.
4. **Yoga**    – Sun + Moon longitudes mod 360° / 13°20′ → 27 yogas.
5. **Karana**  – half-tithi (each 6°), 60 per lunar month but only 11 names cycle.

Additionally provides:
- Rahu Kalam, Yamagandam, Gulika Kalam (inauspicious sub-day periods)
- Sunrise / Sunset (approximate, for sub-day timing)
- Tithi classification (Nanda, Bhadra, Jaya, Rikta, Purna)
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NAKSHATRA_SPAN: float = 13.0 + 1.0 / 3.0  # 13°20′

TITHI_SPAN: float = 12.0  # degrees of Moon–Sun elongation per tithi

YOGA_SPAN: float = 13.0 + 1.0 / 3.0  # same as nakshatra span

KARANA_SPAN: float = 6.0  # half a tithi

from app.core.analysis.astrology_constants import (
    SIGN_NAMES, NAKSHATRA_NAMES, TITHI_NAMES, YOGA_NAMES,
    VARA_NAMES, VARA_LORDS
)

TITHI_TYPES: List[str] = ["Nanda", "Bhadra", "Jaya", "Rikta", "Purna"]

KARANA_NAMES_MOVABLE: List[str] = [
    "Bava", "Balava", "Kaulava", "Taitila", "Gara", "Vanija", "Vishti",
]
KARANA_NAMES_FIXED: List[str] = [
    "Shakuni", "Chatushpada", "Naga", "Kimstughna",
]

# Rahu Kalam order: which 1/8th period (0-based after sunrise) is Rahu Kalam
# for each weekday (Mon=0 .. Sun=6 BUT we use Sun=0):
# Sun=8th slot(7), Mon=2nd(1), Tue=7th(6), Wed=5th(4), Thu=4th(3), Fri=3rd(2), Sat=6th(5)
# Traditional: Mon=2, Sat=3, Fri=4, Wed=5, Thu=6, Tue=7, Sun=8 → 0-indexed slots:
RAHU_KALAM_SLOT: Dict[int, int] = {
    0: 7,  # Sunday  – 8th slot
    1: 1,  # Monday  – 2nd slot
    2: 6,  # Tuesday – 7th slot
    3: 4,  # Wednesday – 5th slot
    4: 3,  # Thursday – 4th slot
    5: 2,  # Friday  – 3rd slot
    6: 5,  # Saturday – 6th slot
}

# Yamagandam slots (1/8th of day)
YAMAGANDAM_SLOT: Dict[int, int] = {
    0: 4,  # Sunday
    1: 3,  # Monday
    2: 2,  # Tuesday
    3: 1,  # Wednesday
    4: 0,  # Thursday
    5: 6,  # Friday
    6: 5,  # Saturday
}

# Gulika (Mandi) Kalam slots
GULIKA_SLOT: Dict[int, int] = {
    0: 6,  # Sunday
    1: 5,  # Monday
    2: 4,  # Tuesday
    3: 3,  # Wednesday
    4: 2,  # Thursday
    5: 1,  # Friday
    6: 0,  # Saturday
}


# ---------------------------------------------------------------------------
# Sunrise / Sunset approximation
# ---------------------------------------------------------------------------

def _estimate_sunrise_sunset(
    year: int, month: int, day: int,
    lat: float, lon: float,
    tz_offset_hours: float = 5.5,  # IST default
) -> Tuple[datetime, datetime]:
    """Approximate sunrise and sunset using the simplified solar equation.

    Good to ±5 minutes for most Indian latitudes. Returns datetimes in the
    given UTC offset.
    """
    # Day of year
    n = (datetime(year, month, day) - datetime(year, 1, 1)).days + 1

    # Solar declination (radians)
    decl = math.radians(23.44 * math.sin(math.radians(360.0 / 365.0 * (n + 284))))
    lat_rad = math.radians(lat)

    # Hour angle
    cos_ha = -math.tan(lat_rad) * math.tan(decl)
    cos_ha = max(-1.0, min(1.0, cos_ha))  # clamp for polar regions
    ha = math.degrees(math.acos(cos_ha))

    # Solar noon in UTC (hour)
    solar_noon_utc = 12.0 - lon / 15.0

    sunrise_utc = solar_noon_utc - ha / 15.0
    sunset_utc = solar_noon_utc + ha / 15.0

    base = datetime(year, month, day, tzinfo=timezone.utc)
    sunrise = base + timedelta(hours=sunrise_utc + tz_offset_hours)
    sunset = base + timedelta(hours=sunset_utc + tz_offset_hours)

    # Strip tzinfo for simplicity
    return sunrise.replace(tzinfo=None), sunset.replace(tzinfo=None)


def _day_duration_hours(sunrise: datetime, sunset: datetime) -> float:
    return (sunset - sunrise).total_seconds() / 3600.0


# ---------------------------------------------------------------------------
# Core Panchanga computations
# ---------------------------------------------------------------------------

def _compute_tithi(moon_lon: float, sun_lon: float) -> Dict[str, Any]:
    """Compute Tithi from Moon–Sun elongation."""
    elongation = (moon_lon - sun_lon) % 360.0
    tithi_num = int(elongation / TITHI_SPAN) + 1  # 1..30
    if tithi_num > 30:
        tithi_num = 30

    tithi_name = TITHI_NAMES[tithi_num - 1]
    paksha = "Shukla" if tithi_num <= 15 else "Krishna"
    tithi_in_paksha = tithi_num if tithi_num <= 15 else tithi_num - 15
    tithi_type = TITHI_TYPES[(tithi_in_paksha - 1) % 5]

    # Percentage completed within current tithi
    pct = ((elongation % TITHI_SPAN) / TITHI_SPAN) * 100.0

    return {
        "tithi_number": tithi_num,
        "tithi_name": tithi_name,
        "paksha": paksha,
        "tithi_in_paksha": tithi_in_paksha,
        "tithi_type": tithi_type,
        "elongation": round(elongation, 4),
        "percent_elapsed": round(pct, 2),
    }


def _compute_nakshatra(moon_lon: float) -> Dict[str, Any]:
    """Compute Moon's nakshatra."""
    nak_idx = int(moon_lon / NAKSHATRA_SPAN) % 27  # 0-based
    nak_num = nak_idx + 1  # 1-based
    nak_name = NAKSHATRA_NAMES[nak_idx]
    pada = int((moon_lon % NAKSHATRA_SPAN) / (NAKSHATRA_SPAN / 4.0)) + 1
    if pada > 4:
        pada = 4
    pct = ((moon_lon % NAKSHATRA_SPAN) / NAKSHATRA_SPAN) * 100.0

    return {
        "nakshatra_number": nak_num,
        "nakshatra_name": nak_name,
        "pada": pada,
        "percent_elapsed": round(pct, 2),
        "moon_longitude": round(moon_lon, 4),
    }


def _compute_yoga(moon_lon: float, sun_lon: float) -> Dict[str, Any]:
    """Compute Nitya Yoga (Sun + Moon longitudes)."""
    combined = (moon_lon + sun_lon) % 360.0
    yoga_idx = int(combined / YOGA_SPAN) % 27  # 0-based
    yoga_num = yoga_idx + 1
    yoga_name = YOGA_NAMES[yoga_idx]
    pct = ((combined % YOGA_SPAN) / YOGA_SPAN) * 100.0

    # Classify auspiciousness
    # Generally auspicious: Priti(2), Ayushman(3), Saubhagya(4), Shobhana(5),
    # Sukarma(7), Dhriti(8), Harshana(14), Siddhi(16), Shiva(20), Siddha(21),
    # Sadhya(22), Shubha(23), Shukla(24), Brahma(25), Indra(26)
    auspicious_yogas = {2, 3, 4, 5, 7, 8, 14, 16, 20, 21, 22, 23, 24, 25, 26}
    inauspicious_yogas = {1, 6, 9, 10, 13, 15, 17, 19, 27}  # Vishkambha, Atiganda, Shula, etc.

    if yoga_num in auspicious_yogas:
        quality = "auspicious"
    elif yoga_num in inauspicious_yogas:
        quality = "inauspicious"
    else:
        quality = "neutral"

    return {
        "yoga_number": yoga_num,
        "yoga_name": yoga_name,
        "quality": quality,
        "percent_elapsed": round(pct, 2),
    }


def _compute_karana(moon_lon: float, sun_lon: float) -> Dict[str, Any]:
    """Compute Karana (half-tithi).

    There are 60 karanas per lunar month:
    - Karana 1 of Tithi 1 (Shukla Pratipada, first half) = Kimstughna (fixed)
    - Karanas 2–57 cycle through 7 movable names (Bava..Vishti) × 8 cycles
    - Karanas 58–60 = Shakuni, Chatushpada, Naga (fixed)
    """
    elongation = (moon_lon - sun_lon) % 360.0
    karana_idx = int(elongation / KARANA_SPAN)  # 0-based, 0..59

    if karana_idx == 0:
        karana_name = "Kimstughna"
        karana_type = "fixed"
    elif 1 <= karana_idx <= 56:
        movable_idx = (karana_idx - 1) % 7
        karana_name = KARANA_NAMES_MOVABLE[movable_idx]
        karana_type = "movable"
    elif karana_idx == 57:
        karana_name = "Shakuni"
        karana_type = "fixed"
    elif karana_idx == 58:
        karana_name = "Chatushpada"
        karana_type = "fixed"
    else:  # 59
        karana_name = "Naga"
        karana_type = "fixed"

    # Vishti (Bhadra) is the 7th movable karana — considered inauspicious
    is_vishti = karana_name == "Vishti"
    pct = ((elongation % KARANA_SPAN) / KARANA_SPAN) * 100.0

    return {
        "karana_number": karana_idx + 1,  # 1-based
        "karana_name": karana_name,
        "karana_type": karana_type,
        "is_vishti_bhadra": is_vishti,
        "percent_elapsed": round(pct, 2),
    }


def _compute_vara(
    dt: datetime,
    sunrise: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute Vara (weekday).

    In Vedic astrology the day (Vara) changes at **sunrise**, not midnight.
    If the birth / event time is before sunrise, the Vedic weekday is still
    the *previous* calendar day.
    """
    effective_dt = dt
    if sunrise is not None and dt < sunrise:
        # Before sunrise → Vedic day is the previous calendar day
        effective_dt = dt - timedelta(days=1)

    # Python: Monday=0 .. Sunday=6
    # Vedic: Sunday=0 .. Saturday=6
    py_wd = effective_dt.weekday()
    vedic_wd = (py_wd + 1) % 7  # Sunday=0
    before_sunrise = sunrise is not None and dt < sunrise
    result: Dict[str, Any] = {
        "vara_number": vedic_wd + 1,  # 1-based
        "vara_name": VARA_NAMES[vedic_wd],
        "vara_lord": VARA_LORDS[vedic_wd],
    }
    if before_sunrise:
        result["note"] = "Birth before sunrise; Vedic day is previous calendar day"
    return result


# ---------------------------------------------------------------------------
# Inauspicious periods
# ---------------------------------------------------------------------------

def _compute_inauspicious_periods(
    dt: datetime,
    lat: float,
    lon: float,
    tz_offset_hours: float = 5.5,
) -> Dict[str, Any]:
    """Compute Rahu Kalam, Yamagandam, and Gulika Kalam."""
    sunrise, sunset = _estimate_sunrise_sunset(
        dt.year, dt.month, dt.day, lat, lon, tz_offset_hours
    )
    day_dur = (sunset - sunrise).total_seconds()
    slot_dur = day_dur / 8.0  # each slot = 1/8 of the day

    # Use sunrise-adjusted weekday (Vedic day starts at sunrise)
    effective_dt = dt if dt >= sunrise else dt - timedelta(days=1)
    py_wd = effective_dt.weekday()
    vedic_wd = (py_wd + 1) % 7  # Sunday=0

    def _slot_window(slot: int) -> Dict[str, str]:
        start = sunrise + timedelta(seconds=slot * slot_dur)
        end = start + timedelta(seconds=slot_dur)
        return {"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")}

    rahu = _slot_window(RAHU_KALAM_SLOT[vedic_wd])
    yama = _slot_window(YAMAGANDAM_SLOT[vedic_wd])
    gulika = _slot_window(GULIKA_SLOT[vedic_wd])

    return {
        "sunrise": sunrise.strftime("%H:%M"),
        "sunset": sunset.strftime("%H:%M"),
        "rahu_kalam": rahu,
        "yamagandam": yama,
        "gulika_kalam": gulika,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_panchanga(
    moon_lon: float,
    sun_lon: float,
    dt: datetime,
    lat: float = 28.6139,
    lon: float = 77.2090,
    tz_offset_hours: float = 5.5,
) -> Dict[str, Any]:
    """Compute full Panchanga for a given moment.

    Parameters
    ----------
    moon_lon : float
        Sidereal longitude of the Moon (0–360).
    sun_lon : float
        Sidereal longitude of the Sun (0–360).
    dt : datetime
        The date/time to compute for.
    lat, lon : float
        Geographic coordinates (default: Delhi, India).
    tz_offset_hours : float
        UTC offset (default: 5.5 for IST).

    Returns
    -------
    dict with keys: tithi, nakshatra, yoga, karana, vara,
                    inauspicious_periods, summary.
    """
    tithi = _compute_tithi(moon_lon, sun_lon)
    nakshatra = _compute_nakshatra(moon_lon)
    yoga = _compute_yoga(moon_lon, sun_lon)
    karana = _compute_karana(moon_lon, sun_lon)

    # Compute sunrise first so Vara uses the Vedic day boundary
    sunrise, _ = _estimate_sunrise_sunset(
        dt.year, dt.month, dt.day, lat, lon, tz_offset_hours
    )
    vara = _compute_vara(dt, sunrise=sunrise)

    inauspicious = _compute_inauspicious_periods(dt, lat, lon, tz_offset_hours)

    # Overall summary
    summary = (
        f"{vara['vara_name']}, {tithi['tithi_name']}, "
        f"{nakshatra['nakshatra_name']} (Pada {nakshatra['pada']}), "
        f"{yoga['yoga_name']} Yoga, {karana['karana_name']} Karana"
    )

    return {
        "tithi": tithi,
        "nakshatra": nakshatra,
        "yoga": yoga,
        "karana": karana,
        "vara": vara,
        "inauspicious_periods": inauspicious,
        "summary": summary,
        "input": {
            "moon_longitude": round(moon_lon, 4),
            "sun_longitude": round(sun_lon, 4),
            "date": dt.strftime("%Y-%m-%d"),
            "time": dt.strftime("%H:%M"),
            "latitude": lat,
            "longitude": lon,
        },
    }


def compute_panchanga_from_planets(
    planets: Dict[str, Any],
    dt: datetime,
    lat: float = 28.6139,
    lon: float = 77.2090,
    tz_offset_hours: float = 5.5,
) -> Dict[str, Any]:
    """Convenience: extract Moon/Sun longitudes from planets dict."""
    moon_lon = planets.get("Moon", {}).get("longitude", 0.0)
    sun_lon = planets.get("Sun", {}).get("longitude", 0.0)
    return compute_panchanga(moon_lon, sun_lon, dt, lat, lon, tz_offset_hours)
