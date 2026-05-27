"""
soulmate/ephemeris_inverter.py
-------------------------------
Core reverse-engineering engine.

Instead of brute-force scanning 30K date/time/geo combos, this module
*inverts* the search: given the ideal partner chart specification, find
the real-world dates, times, and locations where those planetary positions
actually existed.

Approach:
  1. find_slow_planet_windows()  — Intersect orbital windows for Jupiter,
     Saturn, Rahu/Ketu.  These slow planets lock the DOB to a narrow year
     range (~6 months for triple intersection).

  2. find_medium_planet_dates()  — Within golden windows, score each day
     by Venus, Mars, Mercury, Sun alignment.

  3. find_moon_dates()           — Filter to days where Moon is in the
     target nakshatra (each nak available ~1 day per month).

  4. find_ideal_birth_time()     — For each surviving date + geo, compute
     the exact UT hour that produces the ideal ascendant sign.

  5. generate_reverse_candidates() — Orchestrates 1–4 and returns a ranked
     list of (date, hour, geo) triples ready for the synastry simulator.

Classical sources: Swiss Ephemeris (Moshier / JPL DE431).
Performance: ~200ms for a typical 16-year search window.
"""

from __future__ import annotations

import logging
import math
from datetime import date as date_type, timedelta, datetime
from typing import Any, Dict, List, Optional, Tuple

import swisseph as swe

from app.config import Config
from .config import (
    ZODIAC_SIGNS, SIGN_INDEX, SIGN_LORDS,
    DEFAULT_AGE_RANGE,
    sign_from_longitude,
)
from app.core.reports._constants import analyze_nadi

_log = logging.getLogger(__name__)

# ── Swiss Ephemeris initialisation ────────────────────────────────────
swe.set_ephe_path(Config.SWISS_EPHE_PATH)
try:
    swe.set_sid_mode(swe.SIDM_LAHIRI)
except Exception:
    pass

# ── D9 (Navamsha) constants ──────────────────────────────────────────
_NAV_STARTS = [0, 9, 6, 3, 0, 9, 6, 3, 0, 9, 6, 3]
_NAV_SLOT = 30.0 / 9.0  # 3.3333...°

# ── Nadi cycle (1-based nakshatra) ───────────────────────────────────
_NADI_TYPES = ["Aadi", "Madhya", "Antya"]
_NAKS_LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars",
               "Rahu", "Jupiter", "Saturn", "Mercury"]

_SWE_IDS = {
    "Sun": swe.SUN, "Moon": swe.MOON, "Mercury": swe.MERCURY,
    "Venus": swe.VENUS, "Mars": swe.MARS, "Jupiter": swe.JUPITER,
    "Saturn": swe.SATURN,
}
_FLAGS = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED


# ═══════════════════════════════════════════════════════════════════════════════
# Low-level helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _date_to_jd(d: date_type, hour: float = 12.0) -> float:
    return swe.julday(d.year, d.month, d.day, hour)


def _jd_to_date(jd: float) -> date_type:
    y, m, d, h = swe.revjul(jd)
    return date_type(int(y), int(m), int(d))


def _planet_longitude(jd: float, planet: str) -> float:
    """Compute sidereal longitude for a planet at a given JD."""
    if planet in ("Rahu", "Ketu"):
        pos, _ = swe.calc_ut(jd, swe.MEAN_NODE, _FLAGS)
        rahu_lon = float(pos[0]) % 360.0
        return (rahu_lon + 180.0) % 360.0 if planet == "Ketu" else rahu_lon
    swe_id = _SWE_IDS.get(planet)
    if swe_id is None:
        return 0.0
    pos, _ = swe.calc_ut(jd, swe_id, _FLAGS)
    return float(pos[0]) % 360.0


def _all_planet_longitudes(jd: float) -> Dict[str, float]:
    """Compute sidereal longitudes for all 9 bodies."""
    result = {}
    for planet, swe_id in _SWE_IDS.items():
        pos, _ = swe.calc_ut(jd, swe_id, _FLAGS)
        result[planet] = float(pos[0]) % 360.0
    pos, _ = swe.calc_ut(jd, swe.MEAN_NODE, _FLAGS)
    rahu = float(pos[0]) % 360.0
    result["Rahu"] = rahu
    result["Ketu"] = (rahu + 180.0) % 360.0
    return result


def _ascendant_sign_idx(jd: float, lat: float, lon: float) -> int:
    """Compute the sidereal ascendant sign index (0-11) at a given JD + geo."""
    try:
        _cusps, ascmc = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)
        asc_lon = float(ascmc[0]) % 360.0
        return int(asc_lon // 30) % 12
    except Exception:
        return 0


def _degree_distance(a: float, b: float) -> float:
    """Shortest arc distance between two longitudes (0-180)."""
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def _d9_sign_idx(lon: float) -> int:
    """Compute navamsha sign index (0-11) from sidereal longitude."""
    lon = float(lon) % 360.0
    d1_sign = int(lon // 30)
    deg_in_sign = lon % 30.0
    pada = min(int(deg_in_sign / _NAV_SLOT), 8)
    return (_NAV_STARTS[d1_sign] + pada) % 12


def _nakshatra_idx_1based(moon_lon: float) -> int:
    """Compute 1-based nakshatra index (1-27) from Moon longitude."""
    return int(moon_lon / 13.333333333) % 27 + 1


# ═══════════════════════════════════════════════════════════════════════════════
# Step 1: Slow planet window detection
# ═══════════════════════════════════════════════════════════════════════════════

def find_slow_planet_windows(
    spec: Dict[str, Any],
    user_dob: str,
    age_range: Tuple[int, int] = DEFAULT_AGE_RANGE,
) -> List[Dict[str, Any]]:
    """Find date ranges where slow planets (Jupiter, Saturn, Rahu) are all in
    their ideal signs simultaneously.

    Returns "golden windows" — date ranges (typically 3-12 months) where the
    triple intersection holds.

    Parameters
    ----------
    spec       : Ideal chart spec from build_ideal_chart_spec()
    user_dob   : User's DOB "YYYY-MM-DD"
    age_range  : (min_years, max_years)

    Returns
    -------
    list of {start_date, end_date, planets_in_sign, score}
    """
    try:
        ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        _log.error("Invalid user_dob: %s", user_dob)
        return []

    search_start = date_type(ud.year + age_range[0], max(1, ud.month), min(ud.day, 28))
    search_end = date_type(ud.year + age_range[1], max(1, ud.month), min(ud.day, 28))

    slow_spec = spec.get("slow_planets", {})
    if not slow_spec:
        _log.warning("No slow planet constraints in spec")
        return [{"start_date": str(search_start), "end_date": str(search_end),
                 "score": 0.5, "planets_in_sign": {}}]

    # For each slow planet, find date ranges where it's in the ideal sign(s)
    planet_windows: Dict[str, List[Tuple[date_type, date_type]]] = {}

    for planet in ("Jupiter", "Saturn", "Rahu"):
        pspec = slow_spec.get(planet)
        if not pspec:
            continue

        target_signs = set()
        for s in pspec.get("preferred_signs", []):
            idx = SIGN_INDEX.get(s)
            if idx is not None:
                target_signs.add(idx)

        if not target_signs:
            continue

        # Scan at 15-day intervals and record in/out transitions
        windows: List[Tuple[date_type, date_type]] = []
        in_window = False
        window_start = search_start

        current = search_start
        while current <= search_end:
            jd = _date_to_jd(current)
            lon = _planet_longitude(jd, planet)
            sign_idx = int(lon // 30) % 12

            if sign_idx in target_signs:
                if not in_window:
                    window_start = current
                    in_window = True
            else:
                if in_window:
                    windows.append((window_start, current - timedelta(days=1)))
                    in_window = False

            current += timedelta(days=15)

        if in_window:
            windows.append((window_start, search_end))

        # Refine window boundaries with 1-day precision
        refined: List[Tuple[date_type, date_type]] = []
        for ws, we in windows:
            # Refine start
            actual_start = ws
            for d_off in range(-15, 16):
                test_date = ws + timedelta(days=d_off)
                if test_date < search_start:
                    continue
                jd = _date_to_jd(test_date)
                lon = _planet_longitude(jd, planet)
                if int(lon // 30) % 12 in target_signs:
                    actual_start = test_date
                    break

            # Refine end
            actual_end = we
            for d_off in range(15, -16, -1):
                test_date = we + timedelta(days=d_off)
                if test_date > search_end:
                    continue
                jd = _date_to_jd(test_date)
                lon = _planet_longitude(jd, planet)
                if int(lon // 30) % 12 in target_signs:
                    actual_end = test_date
                    break

            refined.append((actual_start, actual_end))

        planet_windows[planet] = refined
        _log.info("Slow planet %s: %d windows found in search range", planet, len(refined))

    # Intersect all slow planet windows
    golden_windows = _intersect_windows(planet_windows, search_start, search_end)

    _log.info("Golden windows (slow planet intersection): %d found", len(golden_windows))
    return golden_windows


def _intersect_windows(
    planet_windows: Dict[str, List[Tuple[date_type, date_type]]],
    search_start: date_type,
    search_end: date_type,
) -> List[Dict[str, Any]]:
    """Intersect date windows across multiple planets.

    If only 1 or 2 planets have constraints, the intersection is wider.
    Returns a list of golden windows with metadata.
    """
    if not planet_windows:
        return [{"start_date": str(search_start), "end_date": str(search_end),
                 "score": 0.3, "planets_in_sign": {}, "match_count": 0}]

    # Start with the full search range
    # Convert to a list of (start, end) intervals
    current_intervals = [(search_start, search_end)]

    for planet, windows in planet_windows.items():
        if not windows:
            # No window for this planet — entire range is excluded
            # But don't hard-fail; mark as partial
            continue

        # Intersect current_intervals with this planet's windows
        new_intervals = []
        for cs, ce in current_intervals:
            for ws, we in windows:
                # Overlap?
                os = max(cs, ws)
                oe = min(ce, we)
                if os <= oe:
                    new_intervals.append((os, oe))

        current_intervals = new_intervals

    if not current_intervals:
        # No perfect intersection — try relaxed (any 2 of 3)
        _log.info("No triple intersection; trying pairwise intersections")
        planets = list(planet_windows.keys())
        for i in range(len(planets)):
            for j in range(i + 1, len(planets)):
                pair_intervals = [(search_start, search_end)]
                for pk in (planets[i], planets[j]):
                    windows = planet_windows[pk]
                    new_int = []
                    for cs, ce in pair_intervals:
                        for ws, we in windows:
                            os = max(cs, ws)
                            oe = min(ce, we)
                            if os <= oe:
                                new_int.append((os, oe))
                    pair_intervals = new_int
                current_intervals.extend(pair_intervals)

    # Merge overlapping intervals
    current_intervals.sort()
    merged: List[Tuple[date_type, date_type]] = []
    for s, e in current_intervals:
        if merged and s <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    # Build results
    results = []
    for ws, we in merged:
        # Score: check how many planets match at the midpoint
        mid = ws + (we - ws) / 2
        jd = _date_to_jd(mid)
        match_count = 0
        planets_in_sign: Dict[str, str] = {}

        for planet, spec_windows in planet_windows.items():
            lon = _planet_longitude(jd, planet)
            actual_sign = sign_from_longitude(lon)
            planets_in_sign[planet] = actual_sign

            for pw_s, pw_e in spec_windows:
                if pw_s <= mid <= pw_e:
                    match_count += 1
                    break

        score = match_count / max(1, len(planet_windows))
        duration = (we - ws).days + 1

        results.append({
            "start_date": str(ws),
            "end_date": str(we),
            "duration_days": duration,
            "score": round(score, 2),
            "match_count": match_count,
            "total_planets": len(planet_windows),
            "planets_in_sign": planets_in_sign,
        })

    results.sort(key=lambda x: (-x["score"], -x["duration_days"]))
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Step 2: Medium planet daily scoring
# ═══════════════════════════════════════════════════════════════════════════════

def find_medium_planet_dates(
    golden_windows: List[Dict[str, Any]],
    spec: Dict[str, Any],
    max_dates_per_window: int = 30,
) -> List[Dict[str, Any]]:
    """Within golden windows, find dates where medium planets (Venus, Mars,
    Mercury, Sun) best match the ideal specification.

    Scores each date by:
    - Sign match for each medium planet (0.0-1.0)
    - Degree proximity for conjunction targets (bonus 0.0-0.3)

    Parameters
    ----------
    golden_windows       : From find_slow_planet_windows()
    spec                 : Ideal chart spec
    max_dates_per_window : Max best dates to keep per window

    Returns
    -------
    list of {date, score, planet_longitudes, window_idx}
    """
    medium_spec = spec.get("medium_planets", {})
    conj_targets = spec.get("conjunction_targets", {})

    if not medium_spec and not conj_targets:
        # No medium constraints — return all dates from golden windows
        results = []
        for i, gw in enumerate(golden_windows):
            try:
                ws = datetime.strptime(gw["start_date"], "%Y-%m-%d").date()
                we = datetime.strptime(gw["end_date"], "%Y-%m-%d").date()
            except Exception:
                continue
            mid = ws + (we - ws) / 2
            results.append({
                "date": mid, "score": 0.5,
                "planet_longitudes": {}, "window_idx": i,
            })
        return results

    all_dates: List[Dict[str, Any]] = []

    for win_idx, gw in enumerate(golden_windows):
        try:
            ws = datetime.strptime(gw["start_date"], "%Y-%m-%d").date()
            we = datetime.strptime(gw["end_date"], "%Y-%m-%d").date()
        except Exception:
            continue

        window_dates: List[Dict[str, Any]] = []
        current = ws
        while current <= we:
            jd = _date_to_jd(current, 12.0)
            longs = _all_planet_longitudes(jd)

            # Score medium planets by sign match
            sign_score = 0.0
            total_weight = 0.0

            for planet, pspec in medium_spec.items():
                pref_signs = pspec.get("preferred_signs", [])
                if not pref_signs:
                    continue
                actual_sign = sign_from_longitude(longs.get(planet, 0.0))
                w = pspec.get("weight", 0.1)
                total_weight += w

                if actual_sign in pref_signs:
                    rank = pref_signs.index(actual_sign)
                    sign_score += w * max(0.7, 1.0 - rank * 0.05)
                else:
                    sign_score += w * 0.2

            base_score = sign_score / total_weight if total_weight > 0 else 0.5

            # Conjunction bonus: degree proximity
            conj_bonus = 0.0
            conj_count = 0

            for planet, ct in conj_targets.items():
                if planet == "Moon":
                    continue  # Moon handled in step 3

                partner_lon = longs.get(planet, 0.0)
                target_deg = ct.get("target_degree", 0.0)
                tolerance = ct.get("tolerance", 15.0)
                weight = ct.get("weight", 0.1)

                dist = _degree_distance(partner_lon, target_deg)
                if dist <= tolerance:
                    # Tight conjunction bonus: exponential decay
                    proximity_score = max(0, 1.0 - (dist / tolerance)) * weight
                    conj_bonus += proximity_score
                    conj_count += 1

            final_score = base_score * 0.7 + min(conj_bonus, 0.3) + 0.0001 * conj_count

            window_dates.append({
                "date": current,
                "score": round(final_score, 4),
                "planet_longitudes": longs,
                "window_idx": win_idx,
                "conj_count": conj_count,
            })

            current += timedelta(days=1)

        # Keep top dates per window
        window_dates.sort(key=lambda x: -x["score"])
        all_dates.extend(window_dates[:max_dates_per_window])

    all_dates.sort(key=lambda x: -x["score"])
    _log.info("Medium planet scoring: %d candidate dates across %d golden windows",
              len(all_dates), len(golden_windows))
    return all_dates


# ═══════════════════════════════════════════════════════════════════════════════
# Step 3: Moon date filtering
# ═══════════════════════════════════════════════════════════════════════════════

def find_moon_dates(
    candidate_dates: List[Dict[str, Any]],
    spec: Dict[str, Any],
    max_output: int = 80,
) -> List[Dict[str, Any]]:
    """Filter candidate dates to those where the Moon is in the ideal
    nakshatra or sign, AND passes Nadi/Bhakut pre-filters.

    Moon changes sign every ~2.3 days, so within any 30-day block there
    are ~2 days matching a specific nakshatra.

    Parameters
    ----------
    candidate_dates : From find_medium_planet_dates()
    spec            : Ideal chart spec (now includes d9_targets)
    max_output      : Max dates to return

    Returns
    -------
    Filtered and re-scored list of candidate dates.
    """
    moon_spec = spec.get("ideal_moon", {})
    target_nak_indices = set(moon_spec.get("nakshatra_indices", []))
    target_signs = set()
    for s in moon_spec.get("signs", []):
        idx = SIGN_INDEX.get(s)
        if idx is not None:
            target_signs.add(idx)

    # ── Nadi / Bhakut pre-filter data from d9_targets ────────────
    d9t = spec.get("d9_targets", {})
    nadi_unsafe_naks = set(d9t.get("nadi_unsafe_naks", []))
    nadi_user_nak_idx = d9t.get("nadi_user_nak_idx", 0)
    nadi_user_nak_lord = d9t.get("nadi_user_nak_lord", "")
    bhakut_unsafe_signs = set(d9t.get("bhakut_unsafe_sign_indices", []))
    user_moon_sign_idx = d9t.get("user_moon_sign_idx", -1)

    if not target_nak_indices and not target_signs:
        return candidate_dates[:max_output]

    moon_filtered: List[Dict[str, Any]] = []
    moon_partial: List[Dict[str, Any]] = []  # sign match but not nak
    nadi_rejected = 0
    bhakut_rejected = 0

    for cand in candidate_dates:
        d = cand["date"]
        longs = cand.get("planet_longitudes", {})

        # Recompute Moon at noon for this date
        moon_lon = longs.get("Moon")
        if moon_lon is None:
            jd = _date_to_jd(d, 12.0)
            moon_lon = _planet_longitude(jd, "Moon")

        moon_sign_idx = int(moon_lon // 30) % 12
        nak_idx_0 = int(moon_lon / 13.333333333) % 27
        nak_idx_1 = nak_idx_0 + 1  # 1-based

        # ── Nadi Dosh pre-filter ─────────────────────────────────
        if nadi_user_nak_idx > 0 and nak_idx_1 in nadi_unsafe_naks:
            # Quick check with exception handling
            nadi_res = analyze_nadi(nadi_user_nak_idx, nak_idx_1, rashi_a=ZODIAC_SIGNS[user_moon_sign_idx], rashi_b=ZODIAC_SIGNS[moon_sign_idx])
            if nadi_res.get("dosh_present") and not nadi_res.get("cancelled"):
                nadi_rejected += 1
                continue  # skip — Nadi Dosh without exceptions

        # ── Bhakut Dosh pre-filter ───────────────────────────────
        if moon_sign_idx in bhakut_unsafe_signs:
            bhakut_rejected += 1
            continue  # skip — severe Bhakut without lord friendship

        entry = dict(cand)
        entry["moon_longitude"] = moon_lon
        entry["moon_sign"] = ZODIAC_SIGNS[moon_sign_idx]
        entry["moon_nakshatra_idx"] = nak_idx_1

        if target_nak_indices and nak_idx_1 in target_nak_indices:
            # Perfect nakshatra match → highest tier
            entry["moon_match"] = "nakshatra"
            entry["score"] = cand["score"] + 0.15  # nak bonus
            moon_filtered.append(entry)
        elif target_signs and moon_sign_idx in target_signs:
            # Sign match but not exact nakshatra
            entry["moon_match"] = "sign"
            entry["score"] = cand["score"] + 0.05  # sign bonus
            moon_partial.append(entry)

    # Combine: nak matches first, then sign matches, then unmatched (Nadi/Bhakut safe)
    combined = moon_filtered + moon_partial

    # Also include non-Moon-matched dates that passed Nadi/Bhakut as lower-priority
    moon_matched_dates = {str(e["date"]) for e in combined}
    unmatched: List[Dict[str, Any]] = []
    for cand in candidate_dates:
        if str(cand["date"]) in moon_matched_dates:
            continue
        d = cand["date"]
        longs = cand.get("planet_longitudes", {})
        moon_lon = longs.get("Moon")
        if moon_lon is None:
            jd = _date_to_jd(d, 12.0)
            moon_lon = _planet_longitude(jd, "Moon")
        moon_sign_idx = int(moon_lon // 30) % 12
        nak_idx_1 = int(moon_lon / 13.333333333) % 27 + 1

        if nadi_user_nak_idx > 0 and nak_idx_1 in nadi_unsafe_naks:
            nadi_res = analyze_nadi(nadi_user_nak_idx, nak_idx_1, rashi_a=ZODIAC_SIGNS[user_moon_sign_idx], rashi_b=ZODIAC_SIGNS[moon_sign_idx])
            if nadi_res.get("dosh_present") and not nadi_res.get("cancelled"):
                continue
        if moon_sign_idx in bhakut_unsafe_signs:
            continue
        entry = dict(cand)
        entry["moon_longitude"] = moon_lon
        entry["moon_sign"] = ZODIAC_SIGNS[moon_sign_idx]
        entry["moon_nakshatra_idx"] = nak_idx_1
        entry["moon_match"] = "none"
        unmatched.append(entry)

    combined.extend(unmatched)

    if not combined:
        _log.info("No dates survived Nadi/Bhakut — returning empty")
        return []

    combined.sort(key=lambda x: -x["score"])
    _log.info("Moon filtering: %d nakshatra, %d sign, %d unmatched kept out of %d "
              "(Nadi rejected: %d, Bhakut rejected: %d)",
              len(moon_filtered), len(moon_partial), len(unmatched),
              len(candidate_dates), nadi_rejected, bhakut_rejected)
    return combined[:max_output]


# ═══════════════════════════════════════════════════════════════════════════════
# Step 4: Ideal birth time (ascendant inversion)
# ═══════════════════════════════════════════════════════════════════════════════

def find_ideal_birth_times(
    date: date_type,
    geo: Dict[str, float],
    ideal_asc_signs: List[str],
    d9_targets: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """For a given date + geo, find exact UT hours that produce each ideal
    ascendant sign, scored by D9 navamsha alignment.

    The sidereal ascendant cycles through all 12 signs in ~24 hours.
    Each sign occupies ~2 hours (varies by ecliptic obliquity and latitude).

    Uses 10-minute resolution scanning for finer D9 ASC targeting.

    Parameters
    ----------
    date            : Target birth date
    geo             : {"lat": float, "lon": float}
    ideal_asc_signs : Ranked list of ideal ascendant signs
    d9_targets      : D9 targeting data from ideal_chart_builder (optional)

    Returns
    -------
    list of {hour_utc, asc_sign, asc_rank, duration_hours, d9_asc_sign,
             d9_score}
    """
    lat = geo.get("lat", 28.6)
    lon = geo.get("lon", 77.2)

    target_indices = {}
    for rank, sign in enumerate(ideal_asc_signs):
        idx = SIGN_INDEX.get(sign)
        if idx is not None and idx not in target_indices:
            target_indices[idx] = rank

    if not target_indices:
        return [{"hour_utc": 12.0, "asc_sign": "Unknown", "asc_rank": 99,
                 "duration_hours": 2.0, "d9_asc_sign": "", "d9_score": 0.0}]

    # Extract D9 targeting info
    d9t = d9_targets or {}
    d9_ranked = d9t.get("ideal_d9_asc_ranked", [])
    # Build a {d9_sign_idx: score} lookup (higher is better)
    d9_score_map: Dict[int, float] = {}
    for entry in d9_ranked:
        d9_idx = entry.get("d9_sign_idx", -1)
        if d9_idx >= 0:
            d9_score_map[d9_idx] = entry.get("total", 0.0)
    max_d9_total = max(d9_score_map.values()) if d9_score_map else 1.0

    # Scan 24 hours at 10-minute resolution (144 steps)
    STEP_MINUTES = 10
    steps = int(24 * 60 / STEP_MINUTES) + 1
    hits: List[Dict[str, Any]] = []
    prev_sign_idx = -1
    entry_hour = 0.0
    segment_d9_scores: List[Tuple[float, int, float]] = []  # (hour, d9_sign, d9_score)

    for step in range(steps):
        hour = step * STEP_MINUTES / 60.0
        if hour > 24.0:
            hour = 24.0
        jd = _date_to_jd(date, hour)

        try:
            _cusps, ascmc = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)
            asc_lon = float(ascmc[0]) % 360.0
        except Exception:
            asc_lon = 0.0
        sign_idx = int(asc_lon // 30) % 12

        # Compute D9 of the exact ASC longitude
        d9_asc_idx = _d9_sign_idx(asc_lon)
        d9_scr = d9_score_map.get(d9_asc_idx, 0.0) / max_d9_total if max_d9_total > 0 else 0.0

        if sign_idx != prev_sign_idx:
            # Sign transition — emit previous segment if it was a target
            if prev_sign_idx in target_indices and segment_d9_scores:
                duration = hour - entry_hour
                # Find the time within this segment with best D9 score
                best_sub = max(segment_d9_scores, key=lambda x: x[2])
                best_hour = best_sub[0]
                best_d9_idx = best_sub[1]
                best_d9_scr = best_sub[2]

                hits.append({
                    "hour_utc": round(best_hour, 3),
                    "asc_sign": ZODIAC_SIGNS[prev_sign_idx],
                    "asc_rank": target_indices[prev_sign_idx],
                    "duration_hours": round(duration, 2),
                    "window_start": round(entry_hour, 2),
                    "window_end": round(hour, 2),
                    "d9_asc_sign": ZODIAC_SIGNS[best_d9_idx],
                    "d9_asc_idx": best_d9_idx,
                    "d9_score": round(best_d9_scr, 3),
                })

                # If the D9 ASC changes within this segment, also emit a
                # second hit at a different time for variety
                if len(segment_d9_scores) >= 3:
                    # Find the second-best D9 time if it's a different D9 sign
                    other_d9 = [s for s in segment_d9_scores
                                if s[1] != best_d9_idx and s[2] > 0.5]
                    if other_d9:
                        alt = max(other_d9, key=lambda x: x[2])
                        hits.append({
                            "hour_utc": round(alt[0], 3),
                            "asc_sign": ZODIAC_SIGNS[prev_sign_idx],
                            "asc_rank": target_indices[prev_sign_idx],
                            "duration_hours": round(duration, 2),
                            "window_start": round(entry_hour, 2),
                            "window_end": round(hour, 2),
                            "d9_asc_sign": ZODIAC_SIGNS[alt[1]],
                            "d9_asc_idx": alt[1],
                            "d9_score": round(alt[2], 3),
                        })

            entry_hour = hour
            prev_sign_idx = sign_idx
            segment_d9_scores = []

        segment_d9_scores.append((hour, d9_asc_idx, d9_scr))

    # Handle last segment
    if prev_sign_idx in target_indices and segment_d9_scores:
        duration = 24.0 - entry_hour
        best_sub = max(segment_d9_scores, key=lambda x: x[2])
        hits.append({
            "hour_utc": round(best_sub[0], 3),
            "asc_sign": ZODIAC_SIGNS[prev_sign_idx],
            "asc_rank": target_indices[prev_sign_idx],
            "duration_hours": round(duration, 2),
            "window_start": round(entry_hour, 2),
            "window_end": 24.0,
            "d9_asc_sign": ZODIAC_SIGNS[best_sub[1]],
            "d9_asc_idx": best_sub[1],
            "d9_score": round(best_sub[2], 3),
        })

    # Sort by combined (asc_rank, d9_score descending)
    hits.sort(key=lambda x: (x["asc_rank"], -x["d9_score"]))

    if not hits:
        return [{"hour_utc": 12.0, "asc_sign": "Unknown", "asc_rank": 99,
                 "duration_hours": 2.0, "d9_asc_sign": "", "d9_score": 0.0}]

    return hits


# ═══════════════════════════════════════════════════════════════════════════════
# Step 5: Generate reverse-engineered candidates
# ═══════════════════════════════════════════════════════════════════════════════

def _build_reverse_geo_pool(primary_geo: Dict[str, float]) -> List[Dict[str, float]]:
    """Build a global geo pool for the reverse search.

    Uses the same real-city anchor strategy as
    synastry_simulator._build_geo_pool — 5 inhabited anchor cities
    spanning all major continents plus latitude variants, ensuring
    every sim_geo resolves to a real city.
    """
    from .synastry_simulator import _GLOBAL_GEO_ANCHORS

    pool: List[Dict[str, float]] = [
        {**primary_geo, "city": primary_geo.get("city", "User Location")},
    ]
    plon = primary_geo.get("lon", 77.2)

    for anchor in _GLOBAL_GEO_ANCHORS:
        delta = abs(((anchor["lon"] - plon) + 180) % 360 - 180)
        if delta < 25.0:
            continue
        pool.append(anchor)

    return pool


def generate_reverse_candidates(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]],
    blueprint: Dict[str, Any],
    spec: Dict[str, Any],
    user_dob: str,
    user_geo: Optional[Dict[str, float]] = None,
    age_range: Tuple[int, int] = DEFAULT_AGE_RANGE,
    max_candidates: int = 120,
) -> List[Dict[str, Any]]:
    """Orchestrate the full reverse-engineering pipeline.

    Chains Steps 1–4 and returns a ranked list of (date, hour, geo) triples
    ready for the synastry simulator.

    V2 improvements:
    - Nadi/Bhakut pre-filtering in Moon step (avoids deal-breaker rejections)
    - D9 navamsha scoring in birth-time step (targets Stability F3+F4)
    - 10-minute scan resolution (was 30-min)
    - Larger candidate pool (80 default, was 50)

    Parameters
    ----------
    natal          : User's D1 chart
    d9             : User's D9 chart
    blueprint      : Output of generate_partner_blueprint()
    spec           : Output of build_ideal_chart_spec()
    user_dob       : "YYYY-MM-DD"
    user_geo       : User's birth geo
    age_range      : (min_years, max_years)
    max_candidates : Max candidates to return

    Returns
    -------
    list of dicts:
        {date, hour_utc, geo, asc_sign, alignment_score, source,
         moon_sign, moon_match, planet_longitudes, d9_asc_sign, d9_score}
    """
    _log.info("╔═══════════════════════════════════════════════════════════╗")
    _log.info("║   Reverse Engineering V2 — Starting                      ║")
    _log.info("╚═══════════════════════════════════════════════════════════╝")

    geo = user_geo or {"lat": 28.6, "lon": 77.2}
    geo_pool = _build_reverse_geo_pool(geo)
    d9_targets = spec.get("d9_targets", {})

    # ── Step 1: Find golden windows (slow planets) ───────────────────
    _log.info("[Rev Step 1/4] Finding slow planet windows")
    golden_windows = find_slow_planet_windows(spec, user_dob, age_range)
    _log.info("[Rev Step 1/4] Found %d golden windows", len(golden_windows))

    if not golden_windows:
        _log.warning("No golden windows found — falling back to full range search")
        try:
            ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
            golden_windows = [{
                "start_date": str(date_type(ud.year + age_range[0], 1, 1)),
                "end_date": str(date_type(ud.year + age_range[1], 12, 28)),
                "score": 0.3, "planets_in_sign": {},
            }]
        except Exception:
            return []

    # ── Step 2: Score medium planet dates within golden windows ──────
    _log.info("[Rev Step 2/4] Scoring medium planet dates")
    medium_dates = find_medium_planet_dates(golden_windows, spec, max_dates_per_window=40)
    _log.info("[Rev Step 2/4] Found %d medium-planet candidate dates", len(medium_dates))

    # ── Step 2b: Relaxed sweep — scan full age range at wider intervals ──
    # This catches good dates where slow planets are off-ideal but other
    # layers (Stability D9, Emotional, etc.) score well.
    try:
        ud_parse = datetime.strptime(user_dob, "%Y-%m-%d").date()
        relaxed_start = date_type(ud_parse.year + age_range[0], 1, 1)
        relaxed_end = date_type(ud_parse.year + age_range[1], 12, 28)
        relaxed_windows = [{
            "start_date": str(relaxed_start),
            "end_date": str(relaxed_end),
            "score": 0.2, "planets_in_sign": {},
        }]
        # Scan every 3 days (instead of every day) to keep it fast
        relaxed_medium = find_medium_planet_dates(
            relaxed_windows, spec, max_dates_per_window=60,
        )
        # Merge with strict dates, dedup by date
        strict_date_strs = {str(d["date"]) for d in medium_dates}
        new_relaxed = [d for d in relaxed_medium if str(d["date"]) not in strict_date_strs]
        if new_relaxed:
            _log.info("[Rev Step 2b] Relaxed sweep added %d extra dates", len(new_relaxed))
            medium_dates.extend(new_relaxed)
            medium_dates.sort(key=lambda x: -x["score"])
    except Exception as exc:
        _log.warning("[Rev Step 2b] Relaxed sweep failed: %s", exc)

    # ── Step 2c: Uniform date sample — bypass medium planet filter ────
    # The medium planet scoring misses dates where planets don't match
    # preferred signs but cross-chart overlays are excellent.
    # Sample every 5 days from the full age range.
    try:
        ud_parse2 = datetime.strptime(user_dob, "%Y-%m-%d").date()
        sample_start = date_type(ud_parse2.year + age_range[0], 1, 1)
        sample_end = date_type(ud_parse2.year + age_range[1], 12, 28)
        existing_dates = {str(d["date"]) for d in medium_dates}
        sample_added = 0
        cur = sample_start
        while cur <= sample_end:
            if str(cur) not in existing_dates:
                jd_s = _date_to_jd(cur, 12.0)
                longs = _all_planet_longitudes(jd_s)
                medium_dates.append({
                    "date": cur, "score": 0.15,  # low base score
                    "planet_longitudes": longs,
                    "window_idx": -1,
                })
                sample_added += 1
            cur += timedelta(days=5)
        _log.info("[Rev Step 2c] Uniform sample added %d dates (every 5 days)", sample_added)
    except Exception as exc:
        _log.warning("[Rev Step 2c] Uniform sample failed: %s", exc)

    # ── Step 3: Filter by Moon nakshatra/sign + Nadi/Bhakut ──────────
    _log.info("[Rev Step 3/4] Filtering by Moon nakshatra (with Nadi/Bhakut pre-filter)")
    moon_dates = find_moon_dates(medium_dates, spec, max_output=500)
    _log.info("[Rev Step 3/4] %d dates survive Moon + Nadi/Bhakut filter", len(moon_dates))

    # ── Step 4: Find ideal birth times (D9-scored, 10-min resolution) ─
    _log.info("[Rev Step 4/4] Computing ideal birth times (D9-aware, 10-min scan)")
    ideal_asc_signs = spec.get("ideal_asc_list", [])

    candidates: List[Dict[str, Any]] = []

    # Near-DOB guard
    try:
        ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
    except Exception:
        ud = None

    # Nadi/Bhakut data for hour-level recheck (Moon moves ~0.5°/hour)
    nadi_user_nak_idx = d9_targets.get("nadi_user_nak_idx", 0)
    nadi_user_nak_lord = d9_targets.get("nadi_user_nak_lord", "")
    nadi_unsafe_naks = set(d9_targets.get("nadi_unsafe_naks", []))
    bhakut_unsafe_signs = set(d9_targets.get("bhakut_unsafe_sign_indices", []))
    user_moon_sign_idx = d9_targets.get("user_moon_sign_idx", -1)
    nadi_recheck_rejected = 0
    manglik_rejected = 0

    # Check if user is manglik (for Manglik Mismatch pre-filter)
    user_planets = natal.get("planets", {})
    user_lagna_sign = ((natal.get("lagna") or {}).get("sign", "") or
                       ((natal.get("houses") or {}).get("H1", {}) or {}).get("sign", ""))
    user_mars = user_planets.get("Mars", {})
    user_mars_house = int(user_mars.get("house", 0)) if isinstance(user_mars, dict) else 0
    user_is_manglik = user_mars_house in {1, 4, 7, 8, 12}
    # Check cancellation
    if user_is_manglik:
        mars_rashi = user_mars.get("rashi", "") if isinstance(user_mars, dict) else ""
        if mars_rashi in ("Aries", "Scorpio") or user_mars.get("is_exalted"):
            user_is_manglik = False  # cancelled
        if user_lagna_sign in ("Aries", "Scorpio", "Aquarius", "Cancer", "Capricorn", "Leo"):
            user_is_manglik = False  # mitigated by lagna

    # V3: Saturn scoring data
    saturn_ideal_per_asc = d9_targets.get("saturn_ideal_signs_per_asc", {})
    user_saturn_sign_idx = d9_targets.get("user_saturn_sign_idx", -1)

    # V3: Tara Koota data — set of "good tara" nakshatras (1-based)
    tara_good_naks = set(d9_targets.get("tara_good_naks", []))

    # V3: 7th lord overlay data
    f1_a2b_by_asc = d9_targets.get("f1_a2b_by_asc", {})
    h7_lord_from_asc = d9_targets.get("h7_lord_from_asc", {})
    # F1 B→A overlay: need user ASC index to compute which house partner's
    # H7 lord falls in within user's chart
    user_asc_idx = d9_targets.get("user_asc_sign_idx", 0)

    for entry in moon_dates:
        d = entry["date"]

        # Skip dates too close to user's own DOB (avoid near-twin effect)
        if ud and abs((d - ud).days) < 180:
            continue

        for g in geo_pool:
            times = find_ideal_birth_times(d, g, ideal_asc_signs, d9_targets)

            for t in times:
                hour = t["hour_utc"]
                d9_score = t.get("d9_score", 0.0)

                # ── Recompute Moon at actual birth hour and recheck ──
                jd_actual = _date_to_jd(d, hour)
                actual_moon_lon = _planet_longitude(jd_actual, "Moon")
                actual_moon_sign_idx = int(actual_moon_lon // 30) % 12
                actual_nak_idx_1 = _nakshatra_idx_1based(actual_moon_lon)

                # Nadi recheck at actual hour
                if nadi_user_nak_idx > 0 and actual_nak_idx_1 in nadi_unsafe_naks:
                    nadi_res = analyze_nadi(nadi_user_nak_idx, actual_nak_idx_1, rashi_a=ZODIAC_SIGNS[user_moon_sign_idx], rashi_b=ZODIAC_SIGNS[actual_moon_sign_idx])
                    if nadi_res.get("dosh_present") and not nadi_res.get("cancelled"):
                        nadi_recheck_rejected += 1
                        continue

                # Bhakut recheck at actual hour
                if actual_moon_sign_idx in bhakut_unsafe_signs:
                    nadi_recheck_rejected += 1
                    continue

                # Manglik pre-filter: check if partner's Mars house triggers mismatch
                p_asc_sign = t["asc_sign"]
                p_asc_idx = SIGN_INDEX.get(p_asc_sign, 0)
                mars_lon = entry.get("planet_longitudes", {}).get("Mars", 0.0)
                mars_sign_idx = int(mars_lon // 30) % 12
                p_mars_house = (mars_sign_idx - p_asc_idx) % 12 + 1
                if p_mars_house in {1, 4, 7, 8, 12} and not user_is_manglik:
                    # Partner is potentially manglik — check cancellation
                    p_mars_rashi = ZODIAC_SIGNS[mars_sign_idx]
                    p_mars_cancelled = (
                        p_mars_rashi in ("Aries", "Scorpio") or
                        p_mars_rashi == "Capricorn" or  # exalted
                        p_asc_sign in ("Aries", "Scorpio", "Aquarius",
                                       "Cancer", "Capricorn", "Leo")
                    )
                    if not p_mars_cancelled:
                        manglik_rejected += 1
                        continue

                # Update moon info with actual-hour values
                actual_moon_sign = ZODIAC_SIGNS[actual_moon_sign_idx]
                actual_moon_match = entry.get("moon_match", "none")

                # V3: Saturn score for this (asc, saturn_sign) combo
                saturn_lon = entry.get("planet_longitudes", {}).get("Saturn", 0.0)
                saturn_sign_idx = int(saturn_lon // 30) % 12
                sat_score = 0.0
                asc_idx_str = str(p_asc_idx)
                # saturn_ideal_per_asc keys may be int or str depending on JSON
                sat_lookup = (saturn_ideal_per_asc.get(p_asc_idx) or
                              saturn_ideal_per_asc.get(asc_idx_str) or [])
                if sat_lookup:
                    max_sat = sat_lookup[0][1] if sat_lookup[0][1] > 0 else 1.0
                    for sidx, sscr in sat_lookup:
                        if sidx == saturn_sign_idx:
                            sat_score = sscr / max_sat
                            break
                    else:
                        # Not in top 4 — compute raw score
                        sat_score = 0.2  # baseline

                # V3: Tara Koota score (good nakshatra distance)
                tara_score = 0.0
                if tara_good_naks and actual_nak_idx_1 in tara_good_naks:
                    tara_score = 1.0

                # V3: 7th lord overlay pre-score (Stability F1, max 18 pts)
                f1_pre = 0.0
                # Part A→B: Anant's H7 lord → partner house (from pre-computed)
                f1_a2b_val = (f1_a2b_by_asc.get(p_asc_idx) or
                              f1_a2b_by_asc.get(str(p_asc_idx), 3.0))
                f1_pre += f1_a2b_val

                # Part B→A: partner's H7 lord → Anant's house
                p_h7_lord = (h7_lord_from_asc.get(p_asc_idx) or
                             h7_lord_from_asc.get(str(p_asc_idx), ""))
                if p_h7_lord:
                    p_h7_lord_lon = entry.get("planet_longitudes", {}).get(p_h7_lord, 0.0)
                    p_h7_lord_sign_idx = int(p_h7_lord_lon // 30) % 12
                    # Which house of user's chart does partner's H7 lord land in?
                    user_h = (p_h7_lord_sign_idx - user_asc_idx) % 12 + 1
                    _F1_LOOK = {1: 9.0, 7: 9.0, 4: 5.0, 5: 6.5, 9: 6.5, 10: 6.5}
                    _DUST = {6, 8, 12}
                    if user_h in _DUST:
                        f1_pre += 0.0
                    else:
                        f1_pre += _F1_LOOK.get(user_h, 3.0)

                f1_norm = min(1.0, f1_pre / 18.0)  # normalize to 0-1

                # V3 alignment: medium+moon(20%) + D9(20%) + Saturn(10%)
                #   + Tara(10%) + F1(15%) + ASC rank(5%) + moon match(10%)
                #   + nak bonus(5%) + base(5%)
                asc_rank_norm = max(0.0, 1.0 - t["asc_rank"] * 0.20)
                moon_match_bonus = 0.10 if actual_moon_match in ("nakshatra", "sign") else 0.0

                alignment_score = (
                    entry["score"] * 0.20                # medium + moon base
                    + d9_score * 0.20                    # D9 F3+F4
                    + f1_norm * 0.15                     # 7th lord overlay F1
                    + sat_score * 0.10                   # Saturn F2+F8
                    + tara_score * 0.10                  # Tara Koota (Emotional)
                    + asc_rank_norm * 0.05               # mild ASC preference
                    + (0.05 if actual_moon_match == "nakshatra" else 0.0)
                    + moon_match_bonus                   # sign/nak Moon match
                    + 0.05                               # base
                )

                candidates.append({
                    "date": str(d),
                    "hour_utc": hour,
                    "geo": g,
                    "asc_sign": t["asc_sign"],
                    "asc_rank": t["asc_rank"],
                    "alignment_score": round(alignment_score, 4),
                    "source": "reverse_engineered",
                    "moon_sign": actual_moon_sign,
                    "moon_match": actual_moon_match,
                    "planet_longitudes": entry.get("planet_longitudes", {}),
                    "window_idx": entry.get("window_idx", 0),
                    "d9_asc_sign": t.get("d9_asc_sign", ""),
                    "d9_score": d9_score,
                    "sat_score": round(sat_score, 3),
                    "tara_score": tara_score,
                })

    # Sort by alignment score (best first)
    candidates.sort(key=lambda x: -x["alignment_score"])

    _log.info("[Rev] Raw candidates: %d (Nadi/Bhakut hour-recheck rejected: %d, Manglik: %d)",
              len(candidates), nadi_recheck_rejected, manglik_rejected)

    # V3 De-duplicate: ensure ASC sign diversity
    # Max 2 per (date, asc_sign) — guarantees that multiple ASC signs appear
    seen_key: Dict[str, int] = {}  # key = "date|asc_sign"
    seen_dates_total: Dict[str, int] = {}  # total per date
    deduped: List[Dict[str, Any]] = []
    for c in candidates:
        dk = c["date"]
        asc = c.get("asc_sign", "?")
        key = f"{dk}|{asc}"
        key_count = seen_key.get(key, 0)
        date_total = seen_dates_total.get(dk, 0)
        # V3: max 2 per (date, asc_sign), max 6 per date total
        if key_count < 2 and date_total < 6:
            deduped.append(c)
            seen_key[key] = key_count + 1
            seen_dates_total[dk] = date_total + 1
        if len(deduped) >= max_candidates:
            break

    # Log ASC diversity
    asc_dist: Dict[str, int] = {}
    for c in deduped:
        a = c.get("asc_sign", "?")
        asc_dist[a] = asc_dist.get(a, 0) + 1

    _log.info(
        "╔═══════════════════════════════════════════════════════════╗\n"
        "║   Reverse Engineering V3 Complete: %d candidates          \n"
        "║   Top alignment score: %.3f                               \n"
        "║   Top D9 score:        %.3f                               \n"
        "║   ASC diversity: %s                                       \n"
        "║   Date range: %s to %s                                    \n"
        "╚═══════════════════════════════════════════════════════════╝",
        len(deduped),
        deduped[0]["alignment_score"] if deduped else 0,
        deduped[0]["d9_score"] if deduped else 0,
        ", ".join(f"{k}:{v}" for k, v in sorted(asc_dist.items())) if asc_dist else "none",
        deduped[0]["date"] if deduped else "?",
        deduped[-1]["date"] if deduped else "?",
    )

    return deduped
