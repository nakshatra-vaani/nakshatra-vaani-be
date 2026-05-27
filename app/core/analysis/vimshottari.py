from __future__ import annotations
from datetime import datetime, timedelta, timezone, date as date_type, time as time_type
from typing import List, Dict, Any
import math
import json
import os
import logging
import re

logger = logging.getLogger(__name__)

from app.core.analysis.astrology_constants import (
    VIMSHOTTARI_DURATIONS as MAHADASHA_YEARS,
    VIMSHOTTARI_SEQUENCE as MAHA_SEQUENCE
)

# exact nakshatra span in degrees (13°20')
DEFAULT_NAKSHATRA_SIZE = 13.333333333333334
DAYS_PER_YEAR = 365.2425

# load nakshatra definitions from nakshatras.json
_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
_NAK_FILE = os.path.join(_DATA_DIR, "nakshatras.json")


def _load_nakshatras() -> List[Dict[str, Any]]:
    try:
        with open(_NAK_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        out = []
        for k in sorted(raw, key=lambda kk: int(kk)):
            item = raw[k]
            start = float(item.get("start_deg", 0.0))
            end = float(item.get("end_deg", start + DEFAULT_NAKSHATRA_SIZE))
            name = item.get("name", "")
            lord = item.get("lord", "")
            out.append({"index": int(k) - 1, "start": start, "end": end, "name": name, "lord": lord})
        if len(out) == 27:
            logger.info("[VIMSHOTTARI] Loaded %d nakshatras from file", len(out))
            return out
        logger.warning("[VIMSHOTTARI] nakshatras.json unexpected length=%d, falling back", len(out))
    except Exception as exc:
        logger.warning("[VIMSHOTTARI] Failed loading nakshatras.json: %s", exc)

    # fallback synthetic list
    lords_cycle = [
        "Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury",
        "Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury",
        "Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury"
    ]
    fallback = []
    for i in range(27):
        s = i * DEFAULT_NAKSHATRA_SIZE
        fallback.append({
            "index": i,
            "start": s,
            "end": s + DEFAULT_NAKSHATRA_SIZE,
            "name": f"Nak{i+1}",
            "lord": lords_cycle[i]
        })
    return fallback


NAKSHATRAS = _load_nakshatras()


def _days_from_years(years: float) -> float:
    return years * DAYS_PER_YEAR


def _format_date(dt: datetime) -> str:
    return dt.date().isoformat()


def _find_nakshatra_by_long(moon: float) -> Dict[str, Any]:
    m = float(moon) % 360.0
    for nk in NAKSHATRAS:
        s = float(nk["start"])
        e = float(nk["end"])
        if s < e:
            if s <= m < e:
                return nk
        else:
            if m >= s or m < e:
                return nk
    return NAKSHATRAS[0]


def _parse_date(d):
    """Parse dob to datetime.date"""
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date_type):
        return d
    if isinstance(d, str):
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(d, fmt).date()
            except Exception:
                continue
    raise ValueError(f"Unsupported dob format: {type(d).__name__} = {d!r}")


def _parse_time(t):
    """Parse birth time to datetime.time"""
    if isinstance(t, time_type):
        return t
    if isinstance(t, str):
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(t, fmt).time()
            except Exception:
                continue
    raise ValueError(f"Unsupported time format: {type(t).__name__} = {t!r}")


def build_birth_dt(dob, t, tzval) -> datetime:
    """
    Construct timezone-aware or naive birth datetime.
    Accepts:
      dob   : date | datetime | str (YYYY-MM-DD)
      t     : time | str (HH:MM or HH:MM:SS)
      tzval : tzinfo | str (+05:30) | float/int (hours offset) | None
    Returns: datetime
    """
    try:
        parsed_date = _parse_date(dob)
    except Exception as e:
        logger.warning("[VIMSHOTTARI] dob parse failed (%s), using today", e)
        parsed_date = datetime.utcnow().date()

    try:
        parsed_time = _parse_time(t)
    except Exception as e:
        logger.warning("[VIMSHOTTARI] time parse failed (%s), using midnight", e)
        parsed_time = time_type(0, 0, 0)

    base = datetime.combine(parsed_date, parsed_time)
    logger.debug("[VIMSHOTTARI] build_birth_dt base=%s tzval=%r (type=%s)", base, tzval, type(tzval).__name__)

    # tzval is already a tzinfo instance
    if isinstance(tzval, datetime.tzinfo if False else type(None)):
        pass  # handled below
    if hasattr(tzval, "utcoffset") and callable(tzval.utcoffset):
        return base.replace(tzinfo=tzval)

    # tzval as offset string like "+05:30" or "-04:00"
    if isinstance(tzval, str):
        m = re.match(r'([+-])\s*(\d{1,2}):?(\d{2})', tzval.strip())
        if m:
            sign, hh, mm = m.groups()
            off_min = int(hh) * 60 + int(mm)
            if sign == "-":
                off_min = -off_min
            return base.replace(tzinfo=timezone(timedelta(minutes=off_min)))

    # tzval numeric hours offset (e.g. 5.5 for IST)
    if isinstance(tzval, (int, float)):
        off_min = int(float(tzval) * 60)
        return base.replace(tzinfo=timezone(timedelta(minutes=off_min)))

    # fallback: naive local birth datetime (no tz)
    logger.warning("[VIMSHOTTARI] tzval not recognized (%r), using naive datetime", tzval)
    return base


def _build_pratyantardasha(
    antar_planet: str, antar_years: float, antar_start: datetime
) -> List[Dict[str, Any]]:
    """
    Compute Pratyantardasha (3rd-level) sub-periods for a given antardasha.

    The pratyantardasha sequence starts from the antardasha lord and cycles
    through the same 9-planet Vimshottari sequence.

    Duration of each pratyantardasha =
        (pratyantardasha_lord_years / 120) * antar_years
    """
    prat_list: List[Dict[str, Any]] = []
    try:
        prat_start_idx = MAHA_SEQUENCE.index(antar_planet)
    except ValueError:
        prat_start_idx = 0

    prat_acc = 0.0
    prat_current_dt = antar_start

    for _ in range(len(MAHA_SEQUENCE)):
        prat_planet = MAHA_SEQUENCE[prat_start_idx % len(MAHA_SEQUENCE)]
        prat_base_years = MAHADASHA_YEARS[prat_planet]
        prat_years = (prat_base_years / 120.0) * antar_years
        if prat_acc + prat_years > antar_years:
            prat_years = max(0.0, antar_years - prat_acc)

        prat_start = prat_current_dt
        prat_end = prat_start + timedelta(days=_days_from_years(prat_years))
        prat_list.append({
            "planet": prat_planet,
            "start": _format_date(prat_start),
            "end": _format_date(prat_end),
            "years": round(prat_years, 8),
        })
        prat_acc += prat_years
        prat_current_dt = prat_end
        prat_start_idx += 1
        if prat_acc >= antar_years - 1e-9:
            break

    return prat_list


def generate_vimshottari(moon_longitude_deg: float, birth_dt: datetime) -> Dict[str, Any]:
    """
    Generate Vimshottari mahadasha + antardasha timeline (up to 120 years).
    Inputs:
      - moon_longitude_deg : 0..360 sidereal Moon longitude
      - birth_dt           : datetime (naive or tz-aware)
    Output:
      {"mahadasha": [ {planet, start, end, years, antardasha: [...]} ]}
    """
    moon = float(moon_longitude_deg) % 360.0
    nak = _find_nakshatra_by_long(moon)
    starting_lord = nak.get("lord") or MAHA_SEQUENCE[0]

    nak_start = float(nak["start"])
    elapsed = moon - nak_start
    if elapsed < 0:
        elapsed += 360.0
    nak_size = max(
        float(nak["end"]) - float(nak["start"]),
        DEFAULT_NAKSHATRA_SIZE
    )
    fraction_remaining = max(0.0, min(1.0, (nak_size - elapsed) / nak_size))
    first_balance_years = fraction_remaining * MAHADASHA_YEARS.get(starting_lord, 0.0)

    logger.info(
        "[VIMSHOTTARI] Moon=%.4f° | Nak=%s | Lord=%s | balance=%.4f yrs | birth=%s",
        moon, nak.get("name"), starting_lord, first_balance_years, birth_dt.date()
    )

    # always start dasha from birth day (00:00:00)
    try:
        birth_start = birth_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    except Exception:
        birth_start = birth_dt

    mahadashas = []
    total_years_acc = 0.0
    current_dt = birth_start

    try:
        seq_start_idx = MAHA_SEQUENCE.index(starting_lord)
    except ValueError:
        seq_start_idx = 0

    idx = seq_start_idx
    first = True

    while total_years_acc < 120.0 - 1e-9:
        planet = MAHA_SEQUENCE[idx % len(MAHA_SEQUENCE)]
        dur_years = first_balance_years if first else MAHADASHA_YEARS[planet]
        first = False

        # cap to 120 year total
        remaining_for_120 = 120.0 - total_years_acc
        if dur_years > remaining_for_120:
            dur_years = remaining_for_120

        start_dt = current_dt
        end_dt = start_dt + timedelta(days=_days_from_years(dur_years))

        # Antardasha: same sequence starting from maha lord
        antardashas = []
        try:
            sub_idx = MAHA_SEQUENCE.index(planet)
        except ValueError:
            sub_idx = 0
        ant_acc = 0.0
        ant_current_dt = start_dt

        for _ in range(len(MAHA_SEQUENCE)):
            sub_planet = MAHA_SEQUENCE[sub_idx % len(MAHA_SEQUENCE)]
            sub_years = MAHADASHA_YEARS[sub_planet]
            ant_years = (sub_years / 120.0) * dur_years
            if ant_acc + ant_years > dur_years:
                ant_years = max(0.0, dur_years - ant_acc)

            ant_start = ant_current_dt
            ant_end = ant_start + timedelta(days=_days_from_years(ant_years))

            # --- Pratyantardasha (3rd level) ---
            prat_list = _build_pratyantardasha(sub_planet, ant_years, ant_start)

            antardashas.append({
                "planet": sub_planet,
                "start": _format_date(ant_start),
                "end": _format_date(ant_end),
                "years": round(ant_years, 8),
                "pratyantardasha": prat_list,
            })
            ant_acc += ant_years
            ant_current_dt = ant_end
            sub_idx += 1
            if ant_acc >= dur_years - 1e-9:
                break

        mahadashas.append({
            "planet": planet,
            "start": _format_date(start_dt),
            "end": _format_date(end_dt),
            "years": round(dur_years, 8),
            "antardasha": antardashas
        })

        total_years_acc += dur_years
        current_dt = end_dt
        idx += 1
        if len(mahadashas) > 50:
            break

    return {"mahadasha": mahadashas}


def generate_vimshottari_from_components(
    moon_longitude_deg: float,
    dob,
    t,
    tzval
) -> Dict[str, Any]:
    """
    Convenience wrapper: build birth datetime from raw inputs and generate Vimshottari.
    Inputs:
      moon_longitude_deg : sidereal Moon longitude
      dob                : date | datetime | str
      t                  : time | str
      tzval              : tzinfo | str | float | None
    """
    birth_dt = build_birth_dt(dob, t, tzval)
    logger.info("[VIMSHOTTARI] birth_dt resolved to: %s", birth_dt)
    return generate_vimshottari(moon_longitude_deg, birth_dt)