"""
soulmate/ephemeris_search.py
-----------------------------
Stage 3 — Ephemeris-based DOB Range Search Engine.

Scans the Swiss Ephemeris to find real-world date ranges where the ideal
partner planetary configuration (from Stage 2) actually existed.

Uses a 3-pass hierarchical search:
  Pass 1 (coarse)  — Monthly samples, score slow planets (Jupiter/Saturn/Rahu/Ketu)
  Pass 2 (fine)    — Daily samples in surviving windows, add medium planets
  Pass 3 (ultra)   — 2-hourly samples, Moon + Ascendant estimation

Performance: ~600ms total for a 16-year search window on modern hardware.

Classical source: Swiss Ephemeris (Moshier / JPL DE431).
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, date as date_type
from typing import Any, Dict, List, Optional, Tuple

import swisseph as swe

from app.config import Config
from .config import (
    ZODIAC_SIGNS, SIGN_ELEMENT, ELEMENT_COMPAT, ELEMENT_SIGNS,
    PLANET_EXALTATION, PLANET_DEBILITATION, PLANET_OWN_SIGNS,
    SLOW_PLANETS, MEDIUM_PLANETS, FAST_PLANETS,
    EPHE_COARSE_STEP_DAYS, EPHE_FINE_STEP_DAYS, EPHE_ULTRA_STEP_HOURS,
    EPHE_PASS1_THRESHOLD, EPHE_PASS2_THRESHOLD, EPHE_PASS3_THRESHOLD,
    EPHE_COARSE_EXPAND_DAYS, MAX_DOB_WINDOWS,
    DEFAULT_AGE_RANGE,
    sign_from_longitude, sign_to_element,
)

_log = logging.getLogger(__name__)

# ── Swiss Ephemeris initialisation (idempotent) ──────────────────────
swe.set_ephe_path(Config.SWISS_EPHE_PATH)
try:
    swe.set_sid_mode(swe.SIDM_LAHIRI)
except Exception:
    pass

_SWE_IDS = {
    "Sun": swe.SUN, "Moon": swe.MOON, "Mercury": swe.MERCURY,
    "Venus": swe.VENUS, "Mars": swe.MARS, "Jupiter": swe.JUPITER,
    "Saturn": swe.SATURN,
}
_FLAGS = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED


# ═══════════════════════════════════════════════════════════════════════════════
# Low-level ephemeris helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _date_to_jd(d: date_type, hour: float = 12.0) -> float:
    """Convert a Python date + fractional hour (UT) to Julian Day."""
    return swe.julday(d.year, d.month, d.day, hour)


def _jd_to_date(jd: float) -> date_type:
    """Convert JD back to a Python date (ignoring time)."""
    y, m, d, h = swe.revjul(jd)
    return date_type(int(y), int(m), int(d))


def _planet_longitude(jd: float, planet: str) -> float:
    """Compute sidereal longitude for a planet at a given JD."""
    if planet in ("Rahu", "Ketu"):
        pos, _ = swe.calc_ut(jd, swe.MEAN_NODE, _FLAGS)
        rahu_lon = float(pos[0]) % 360.0
        if planet == "Ketu":
            return (rahu_lon + 180.0) % 360.0
        return rahu_lon
    swe_id = _SWE_IDS.get(planet)
    if swe_id is None:
        return 0.0
    pos, _ = swe.calc_ut(jd, swe_id, _FLAGS)
    return float(pos[0]) % 360.0


def _all_planet_longitudes(jd: float) -> Dict[str, float]:
    """Compute sidereal longitudes for all 9 bodies at a given JD."""
    result = {}
    for planet in list(_SWE_IDS.keys()):
        pos, _ = swe.calc_ut(jd, _SWE_IDS[planet], _FLAGS)
        result[planet] = float(pos[0]) % 360.0
    # Rahu / Ketu
    pos, _ = swe.calc_ut(jd, swe.MEAN_NODE, _FLAGS)
    rahu = float(pos[0]) % 360.0
    result["Rahu"] = rahu
    result["Ketu"] = (rahu + 180.0) % 360.0
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Constraint scoring
# ═══════════════════════════════════════════════════════════════════════════════

def _match_quality(actual_sign: str, preferred_signs: List[str],
                   avoid_signs: List[str]) -> float:
    """Score how well an actual sign matches the blueprint constraint.

    Returns
    -------
    float : 0.0 – 1.0
        1.0  = exact match (sign in preferred list top ranks)
        0.85 = compatible element
        0.50 = neutral
        0.15 = incompatible
        0.00 = in avoid list
    """
    if actual_sign in avoid_signs:
        return 0.0

    if actual_sign in preferred_signs:
        # Rank-based bonus: higher rank → higher score
        rank = preferred_signs.index(actual_sign)
        return max(0.75, 1.0 - rank * 0.03)

    # Element compatibility fallback
    actual_elem = sign_to_element(actual_sign)
    # Check against elements of preferred signs
    if preferred_signs:
        pref_elem = sign_to_element(preferred_signs[0])
        compat = ELEMENT_COMPAT.get(actual_elem, {}).get(pref_elem, 0.5)
        if compat >= 0.8:
            return 0.85
        elif compat >= 0.5:
            return 0.50
        else:
            return 0.15
    return 0.50


def _score_constraints(longitudes: Dict[str, float],
                       constraints: List[Dict[str, Any]],
                       planet_filter: Optional[List[str]] = None) -> float:
    """Score a set of planetary longitudes against blueprint constraints.

    Parameters
    ----------
    longitudes    : {planet_name: sidereal longitude}
    constraints   : from blueprint["planet_constraints"]
    planet_filter : if set, only score constraints for these planets

    Returns
    -------
    float : weighted score 0.0 – 1.0
    """
    total_weight = 0.0
    weighted_sum = 0.0

    for c in constraints:
        planet = c.get("planet", "")
        if planet_filter and planet not in planet_filter:
            continue

        lon = longitudes.get(planet)
        if lon is None:
            continue

        actual_sign = sign_from_longitude(lon)
        quality = _match_quality(
            actual_sign,
            c.get("preferred_signs", []),
            c.get("avoid_signs", []),
        )
        w = c.get("weight", 0.1)
        weighted_sum += quality * w
        total_weight += w

    if total_weight == 0:
        return 0.5
    return weighted_sum / total_weight


# ═══════════════════════════════════════════════════════════════════════════════
# 3-pass hierarchical search
# ═══════════════════════════════════════════════════════════════════════════════

def search_dob_ranges(
    blueprint: Dict[str, Any],
    user_dob: str,
    age_range: Optional[Tuple[int, int]] = None,
) -> List[Dict[str, Any]]:
    """Search the ephemeris for DOB ranges matching the partner blueprint.

    Parameters
    ----------
    blueprint  : output of generate_partner_blueprint()
    user_dob   : user's DOB string "YYYY-MM-DD"
    age_range  : (min_years, max_years) relative to user DOB, e.g. (-8, +8)

    Returns
    -------
    list of DOBWindow dicts sorted by blueprint_score descending:
        {start_date, end_date, blueprint_score, slow_score, medium_score,
         moon_score, planet_signs, duration_days}
    """
    if age_range is None:
        age_range = DEFAULT_AGE_RANGE

    constraints = blueprint.get("planet_constraints", [])
    if not constraints:
        _log.warning("No planet constraints in blueprint — returning empty windows")
        return []

    # Determine search date range from user DOB ± age_range
    try:
        ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        _log.error("Invalid user_dob: %s", user_dob)
        return []

    search_start = date_type(ud.year + age_range[0], max(1, ud.month), min(ud.day, 28))
    search_end   = date_type(ud.year + age_range[1], max(1, ud.month), min(ud.day, 28))

    _log.info("Ephemeris search: %s to %s (%d days)",
              search_start, search_end, (search_end - search_start).days)

    # ── PASS 1: Coarse scan — monthly, slow planets ─────────────────
    coarse_hits: List[Tuple[date_type, float, Dict[str, float]]] = []

    current = search_start
    while current <= search_end:
        jd = _date_to_jd(current)
        longs = _all_planet_longitudes(jd)
        score = _score_constraints(longs, constraints, SLOW_PLANETS)
        if score >= EPHE_PASS1_THRESHOLD:
            coarse_hits.append((current, score, longs))
        current += timedelta(days=EPHE_COARSE_STEP_DAYS)

    _log.info("Pass 1 (coarse): %d / %d monthly samples above threshold %.2f",
              len(coarse_hits),
              (search_end - search_start).days // EPHE_COARSE_STEP_DAYS + 1,
              EPHE_PASS1_THRESHOLD)

    if not coarse_hits:
        return []

    # ── PASS 2: Fine scan — daily, slow + medium planets ─────────────
    # Build non-overlapping windows around each coarse hit
    fine_windows: List[Tuple[date_type, date_type]] = []
    for hit_date, _, _ in coarse_hits:
        wstart = max(search_start, hit_date - timedelta(days=EPHE_COARSE_EXPAND_DAYS))
        wend = min(search_end, hit_date + timedelta(days=EPHE_COARSE_EXPAND_DAYS))
        # Merge with previous window if overlapping
        if fine_windows and wstart <= fine_windows[-1][1]:
            fine_windows[-1] = (fine_windows[-1][0], max(fine_windows[-1][1], wend))
        else:
            fine_windows.append((wstart, wend))

    all_planets_filter = SLOW_PLANETS + MEDIUM_PLANETS
    fine_hits: List[Tuple[date_type, float, Dict[str, float]]] = []

    for wstart, wend in fine_windows:
        cur = wstart
        while cur <= wend:
            jd = _date_to_jd(cur)
            longs = _all_planet_longitudes(jd)
            score = _score_constraints(longs, constraints, all_planets_filter)
            if score >= EPHE_PASS2_THRESHOLD:
                fine_hits.append((cur, score, longs))
            cur += timedelta(days=EPHE_FINE_STEP_DAYS)

    _log.info("Pass 2 (fine): %d daily samples above threshold %.2f",
              len(fine_hits), EPHE_PASS2_THRESHOLD)

    if not fine_hits:
        # Fall back to best coarse hits
        coarse_hits.sort(key=lambda x: x[1], reverse=True)
        return _build_windows_from_hits(coarse_hits[:MAX_DOB_WINDOWS], constraints, "coarse")

    # ── PASS 3: Ultra-fine — 2-hourly, include Moon ──────────────────
    ultra_hits: List[Tuple[date_type, float, float, Dict[str, float]]] = []

    for hit_date, fine_score, _ in fine_hits:
        best_hour_score = 0.0
        best_hour = 12.0
        best_longs: Dict[str, float] = {}

        for hour_offset in range(0, 24, EPHE_ULTRA_STEP_HOURS):
            jd = _date_to_jd(hit_date, float(hour_offset))
            longs = _all_planet_longitudes(jd)
            score = _score_constraints(longs, constraints)  # all planets
            if score > best_hour_score:
                best_hour_score = score
                best_hour = float(hour_offset)
                best_longs = longs

        if best_hour_score >= EPHE_PASS3_THRESHOLD:
            ultra_hits.append((hit_date, best_hour_score, best_hour, best_longs))

    _log.info("Pass 3 (ultra): %d date-time samples above threshold %.2f",
              len(ultra_hits), EPHE_PASS3_THRESHOLD)

    if not ultra_hits:
        fine_hits.sort(key=lambda x: x[1], reverse=True)
        return _build_windows_from_hits(fine_hits[:MAX_DOB_WINDOWS], constraints, "fine")

    # Sort by score descending
    ultra_hits.sort(key=lambda x: x[1], reverse=True)

    # Merge consecutive dates into windows
    return _merge_into_windows(ultra_hits, constraints)


# ═══════════════════════════════════════════════════════════════════════════════
# Window construction helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _build_windows_from_hits(
    hits: List[Tuple],
    constraints: List[Dict[str, Any]],
    pass_name: str,
) -> List[Dict[str, Any]]:
    """Convert raw (date, score, longitudes) hits into DOBWindow dicts."""
    windows: List[Dict[str, Any]] = []
    for hit in hits[:MAX_DOB_WINDOWS]:
        d = hit[0]
        score = hit[1]
        longs = hit[2] if len(hit) > 2 and isinstance(hit[2], dict) else {}
        if isinstance(hit[2], float) and len(hit) > 3:
            longs = hit[3]

        planet_signs = {p: sign_from_longitude(lon) for p, lon in longs.items()} if longs else {}

        windows.append({
            "start_date": str(d),
            "end_date": str(d + timedelta(days=EPHE_COARSE_STEP_DAYS if pass_name == "coarse" else 1)),
            "blueprint_score": round(score * 100, 1),
            "pass": pass_name,
            "planet_signs": planet_signs,
            "duration_days": EPHE_COARSE_STEP_DAYS if pass_name == "coarse" else 1,
        })
    return windows


def _merge_into_windows(
    ultra_hits: List[Tuple[date_type, float, float, Dict[str, float]]],
    constraints: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Merge consecutive daily ultra-hits into broader DOB windows."""
    if not ultra_hits:
        return []

    # Sorted by date for merging
    by_date = sorted(ultra_hits, key=lambda x: x[0])

    windows: List[Dict[str, Any]] = []
    current_start = by_date[0][0]
    current_end = by_date[0][0]
    best_score = by_date[0][1]
    best_hour = by_date[0][2]
    best_longs = by_date[0][3]
    scores_in_window: List[float] = [by_date[0][1]]

    for i in range(1, len(by_date)):
        d, score, hour, longs = by_date[i]
        if (d - current_end).days <= 2:
            # Extend window
            current_end = d
            scores_in_window.append(score)
            if score > best_score:
                best_score = score
                best_hour = hour
                best_longs = longs
        else:
            # Finalize window
            windows.append(_finalize_window(
                current_start, current_end, best_score, best_hour, best_longs, scores_in_window
            ))
            # Start new
            current_start = d
            current_end = d
            best_score = score
            best_hour = hour
            best_longs = longs
            scores_in_window = [score]

    # Final window
    windows.append(_finalize_window(
        current_start, current_end, best_score, best_hour, best_longs, scores_in_window
    ))

    # Sort by best_score descending and limit
    windows.sort(key=lambda w: w["blueprint_score"], reverse=True)
    return windows[:MAX_DOB_WINDOWS]


def _finalize_window(
    start: date_type,
    end: date_type,
    best_score: float,
    best_hour: float,
    longs: Dict[str, float],
    scores: List[float],
) -> Dict[str, Any]:
    """Build a DOBWindow dict from merged hit data."""
    planet_signs = {p: sign_from_longitude(lon) for p, lon in longs.items()}
    avg_score = sum(scores) / len(scores) if scores else 0

    return {
        "start_date": str(start),
        "end_date": str(end),
        "duration_days": max(1, (end - start).days + 1),
        "blueprint_score": round(best_score * 100, 1),
        "avg_score": round(avg_score * 100, 1),
        "best_birth_hour_utc": best_hour,
        "pass": "ultra",
        "planet_signs": planet_signs,
        "planet_elements": {p: sign_to_element(s) for p, s in planet_signs.items()},
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Cross-generation chemistry scan
# ═══════════════════════════════════════════════════════════════════════════════

def search_chemistry_windows(
    natal: Dict[str, Any],
    user_dob: str,
    age_range: Optional[Tuple[int, int]] = None,
    existing_windows: Optional[List[Dict[str, Any]]] = None,
    max_extra: int = 10,
) -> List[Dict[str, Any]]:
    """Find additional DOB windows based on fast-planet CHEMISTRY potential.

    The standard ``search_dob_ranges`` focuses on slow-planet blueprint
    alignment.  This complementary search finds dates from ANY year where
    Venus, Mars, and Moon occupy signs that maximise romantic / emotional /
    intimate chemistry with the user — regardless of slow-planet match.

    Approach
    --------
    1. Extract the user's Venus sign, Mars sign, and Moon sign.
    2. Define "chemistry targets":
       - Partner Venus near user's Mars longitude (Venus-Mars conjunction)
       - Partner Mars near user's Venus longitude (Mars-Venus conjunction)
       - Partner Moon in user's Moon sign (Moon-Moon conjunction)
    3. Scan each year's dates at 15-day intervals checking these conditions.
    4. Score each date by how many chemistry targets it meets.
    5. Return the top-scoring dates as 1-week windows, excluding dates
       already covered by existing_windows.

    Parameters
    ----------
    natal             : User's D1 chart dict
    user_dob          : "YYYY-MM-DD"
    age_range         : (min_years, max_years)
    existing_windows  : Windows from search_dob_ranges (to avoid duplicates)
    max_extra         : Maximum exploration windows to return

    Returns
    -------
    list of DOBWindow dicts (same shape as search_dob_ranges output)
    """
    if age_range is None:
        age_range = DEFAULT_AGE_RANGE

    try:
        ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return []

    # Extract user's planet longitudes and signs
    user_planets = natal.get("planets") or {}
    user_venus_lon = _safe_lon(user_planets.get("Venus"))
    user_mars_lon = _safe_lon(user_planets.get("Mars"))
    user_moon_lon = _safe_lon(user_planets.get("Moon"))

    if user_venus_lon is None and user_mars_lon is None and user_moon_lon is None:
        return []

    user_moon_sign_idx = int(user_moon_lon // 30) % 12 if user_moon_lon is not None else -1
    user_venus_sign_idx = int(user_venus_lon // 30) % 12 if user_venus_lon is not None else -1
    user_mars_sign_idx = int(user_mars_lon // 30) % 12 if user_mars_lon is not None else -1

    # Build set of dates already covered by existing windows
    covered_dates: set = set()
    for w in (existing_windows or []):
        try:
            ws = datetime.strptime(str(w["start_date"]), "%Y-%m-%d").date()
            we = datetime.strptime(str(w["end_date"]), "%Y-%m-%d").date()
            d = ws
            while d <= we:
                covered_dates.add(d)
                d += timedelta(days=1)
        except Exception:
            pass

    # Search range
    search_start = date_type(ud.year + age_range[0], max(1, ud.month), min(ud.day, 28))
    search_end = date_type(ud.year + age_range[1], max(1, ud.month), min(ud.day, 28))

    # Scan every 3 days across the full range (Moon changes sign ~every 2.5 days)
    near_dob_skip = 60  # skip within 60 days of user DOB
    candidates: List[Tuple[float, date_type, Dict[str, float]]] = []

    current = search_start
    while current <= search_end:
        if abs((current - ud).days) < near_dob_skip:
            current += timedelta(days=3)
            continue

        # Skip dates already in existing windows
        if current in covered_dates:
            current += timedelta(days=3)
            continue

        try:
            jd = _date_to_jd(current, 12.0)
            longs = _all_planet_longitudes(jd)

            chemistry_score = 0.0

            # 1. Partner Venus near user Mars sign (50 pts → Venus-Mars conjunction)
            if user_mars_lon is not None:
                partner_venus_lon = longs.get("Venus", 0)
                pv_sign = int(partner_venus_lon // 30) % 12
                if pv_sign == user_mars_sign_idx:
                    # Same sign → chemistry potential
                    deg_diff = abs(partner_venus_lon - user_mars_lon)
                    if deg_diff > 180:
                        deg_diff = 360 - deg_diff
                    if deg_diff < 5:
                        chemistry_score += 50   # tight conjunction
                    elif deg_diff < 15:
                        chemistry_score += 35   # same sign, close
                    else:
                        chemistry_score += 20   # same sign

            # 2. Partner Mars near user Venus sign (40 pts → Mars-Venus conjunction)
            if user_venus_lon is not None:
                partner_mars_lon = longs.get("Mars", 0)
                pm_sign = int(partner_mars_lon // 30) % 12
                if pm_sign == user_venus_sign_idx:
                    deg_diff = abs(partner_mars_lon - user_venus_lon)
                    if deg_diff > 180:
                        deg_diff = 360 - deg_diff
                    if deg_diff < 5:
                        chemistry_score += 40
                    elif deg_diff < 15:
                        chemistry_score += 28
                    else:
                        chemistry_score += 15

            # 3. Partner Moon in user Moon sign (30 pts → Moon-Moon conjunction)
            if user_moon_lon is not None:
                partner_moon_lon = longs.get("Moon", 0)
                pm_moon_sign = int(partner_moon_lon // 30) % 12
                if pm_moon_sign == user_moon_sign_idx:
                    chemistry_score += 30

            # 4. Partner Venus exalted or in own sign (10 pts → relationship strength)
            partner_venus_sign = sign_from_longitude(longs.get("Venus", 0))
            if partner_venus_sign == "Pisces":  # exaltation
                chemistry_score += 10
            elif partner_venus_sign in ("Taurus", "Libra"):  # own sign
                chemistry_score += 7

            if chemistry_score >= 25:
                candidates.append((chemistry_score, current, longs))

        except Exception:
            pass

        current += timedelta(days=3)

    # Sort by chemistry score descending
    candidates.sort(key=lambda x: x[0], reverse=True)

    _log.info("Chemistry scan: %d candidates found (threshold >= 25) from %s to %s",
              len(candidates), search_start, search_end)

    # Build windows from top candidates
    windows: List[Dict[str, Any]] = []
    used_months: set = set()  # avoid clustering in same month

    for score, d, longs in candidates[:max_extra * 3]:
        month_key = (d.year, d.month)
        if month_key in used_months:
            continue
        used_months.add(month_key)

        planet_signs = {p: sign_from_longitude(lon) for p, lon in longs.items()}
        windows.append({
            "start_date": str(d - timedelta(days=3)),
            "end_date": str(d + timedelta(days=3)),
            "duration_days": 7,
            "blueprint_score": round(score, 1),  # chemistry score, not blueprint
            "avg_score": round(score, 1),
            "best_birth_hour_utc": 12.0,
            "pass": "chemistry",
            "planet_signs": planet_signs,
            "planet_elements": {p: sign_to_element(s) for p, s in planet_signs.items()},
        })

        if len(windows) >= max_extra:
            break

    _log.info("Chemistry windows: %d added", len(windows))
    return windows


def _safe_lon(planet_data) -> Optional[float]:
    """Extract longitude from planet dict or None."""
    if isinstance(planet_data, dict):
        lon = planet_data.get("longitude")
        if lon is not None:
            try:
                return float(lon) % 360.0
            except (TypeError, ValueError):
                pass
    return None
