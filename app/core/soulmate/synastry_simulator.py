"""
soulmate/synastry_simulator.py
-------------------------------
Stage 4 — Synastry Simulation Engine.

For each surviving DOB window from Stage 3, this module:
  1. Picks the representative midpoint date + 3 birth-times (6h, 12h, 18h UT)
  2. Computes a lightweight hypothetical natal chart (planets + houses)
  3. Generates D9 from the hypothetical D1
  4. Runs the full 7-layer matching engine against the USER's real chart
  5. Blends matching_score (90%) + blueprint_score (10%) into a combined score
  6. Returns the Top-N results sorted by combined score

This is the most computationally expensive stage.  `MAX_SIMULATIONS` caps
the total number of chart calculations.

Classical matching layers: Nadi, Bhakut, Guna, Yoni, Vashya, Tara, Maitri
(routed through the existing `matching.py` engine).
"""

from __future__ import annotations

import logging
from datetime import datetime, date as date_type, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.config import Config
from app.core.calculators.planet_calculator import calculate_planets
from app.core.calculators.derived_params import add_details
from app.core.calculators.house_calculator import calculate_houses
from app.core.charts import generate_d9_from_d1
from app.core.reports.matching import generate_matching_report
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity

from .config import (
    REPRESENTATIVE_TIMES,
    SIM_MATCHING_WEIGHT, SIM_BLUEPRINT_WEIGHT,
    SIM_MIN_MATCHING_THRESHOLD, SIM_REJECTED_PENALTY,
    MAX_SIMULATIONS, TOP_N_RESULTS,
    LAGNA_TARGETING_ENABLED, DASHA_ALIGNMENT_BONUS,
    SIGN_INDEX, ZODIAC_SIGNS, SIGN_LORDS,
    sign_from_longitude,
)
from app.core.reports._constants import analyze_nadi
from .ephemeris_search import _date_to_jd

import swisseph as swe

_log = logging.getLogger(__name__)

# ── Nakshatra lord sequence for Nadi exception check ──
_NADI_NAK_LORDS = [
    "Ketu", "Venus", "Sun", "Moon", "Mars",
    "Rahu", "Jupiter", "Saturn", "Mercury",
]
_SIGN_NAMES_12 = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]


# ═════════════════════════════════════════════════════════════════════════════
# Helpers
# ═════════════════════════════════════════════════════════════════════════════

def _quick_nadi_reject(natal_a: Dict[str, Any], jd: float) -> bool:
    """Ultra-fast Nadi Dosh pre-check using raw Swiss Ephemeris.

    Returns True if the candidate would definitely be rejected by the Nadi
    filter — skipping the expensive full chart build + 7-layer matching.

    Uses only a single ``swe.calc_ut`` call (~0.01 ms) instead of the
    full ``_build_synthetic_chart`` (~1.8 ms) + ``_run_matching_safe``
    (~2.0 ms) pipeline.  Conservative: returns ``False`` (no reject) on
    any ambiguity so that no valid match is accidentally discarded.
    """
    try:
        moon_a = (natal_a.get("planets") or {}).get("Moon") or {}
        user_nak_idx = moon_a.get("nakshatra_index")
        user_rashi = moon_a.get("rashi", "")
        if not user_nak_idx:
            return False

        # ── Candidate Moon position from Swiss Ephemeris ──
        from .ephemeris_search import _FLAGS
        result = swe.calc_ut(jd, swe.MOON, _FLAGS)
        cand_moon_lon = result[0][0] % 360.0
        cand_nak_idx = int(cand_moon_lon / (360.0 / 27.0)) % 27 + 1  # 1-based
        cand_sign_idx = int(cand_moon_lon / 30.0) % 12
        cand_rashi = _SIGN_NAMES_12[cand_sign_idx]

        # ── Nadi check via centralized helper ──
        res = analyze_nadi(user_nak_idx, cand_nak_idx, rashi_a=user_rashi, rashi_b=cand_rashi)
        
        # Return True (reject) only if dosh is present AND not cancelled
        return bool(res.get("dosh_present") and not res.get("cancelled"))
    except Exception:
        return False

def _midpoint_date(window: Dict[str, Any]) -> date_type:
    """Return the midpoint date of a DOB window."""
    try:
        start = datetime.strptime(str(window["start_date"]), "%Y-%m-%d").date()
        end = datetime.strptime(str(window["end_date"]), "%Y-%m-%d").date()
        mid = start + (end - start) / 2
        return mid
    except Exception:
        try:
            return datetime.strptime(str(window["start_date"]), "%Y-%m-%d").date()
        except Exception:
            return date_type(2000, 1, 1)


def _find_moon_target_dates(
    window: Dict[str, Any],
    preferred_moon_signs: List[str],
    max_dates: int = 3,
    preferred_nakshatras: Optional[List[int]] = None,
) -> List[date_type]:
    """Find dates within a DOB window where the Moon is in a preferred sign/nak.

    The Moon changes sign every ~2.5 days and nakshatra every ~1 day.
    We scan through the window at 1-day intervals, prioritising dates where
    the Moon falls in one of the preferred NAKSHATRAS (if given), then
    falling back to preferred SIGNS, then the window midpoint.

    Parameters
    ----------
    preferred_nakshatras : 1-based nakshatra indices to prioritise.
        When provided, dates where Moon is in these nakshatras are ranked
        higher than dates merely matching the sign.

    Falls back to the window midpoint if no preferred-sign dates are found.
    """
    try:
        start = datetime.strptime(str(window["start_date"]), "%Y-%m-%d").date()
        end = datetime.strptime(str(window["end_date"]), "%Y-%m-%d").date()
    except Exception:
        return [_midpoint_date(window)]

    target_indices = set()
    for s in preferred_moon_signs:
        idx = SIGN_INDEX.get(s)
        if idx is not None:
            target_indices.add(idx)

    if not target_indices:
        return [_midpoint_date(window)]

    # Build nakshatra index set for priority targeting
    target_naks = set(preferred_nakshatras) if preferred_nakshatras else set()

    # Scan at noon UT each day, categorising each date
    nak_dates: List[date_type] = []    # Tier 1: Moon in preferred nakshatra
    sign_dates: List[date_type] = []   # Tier 2: Moon in preferred sign only
    d = start
    while d <= end:
        try:
            jd = _date_to_jd(d, 12.0)
            flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL
            lon, _ = swe.calc_ut(jd, swe.MOON, flags)
            moon_lon = float(lon[0]) % 360.0
            moon_sign_idx = int(moon_lon // 30) % 12
            if moon_sign_idx in target_indices:
                # Check nakshatra (each nakshatra = 13°20' = 13.3333°)
                nak_idx_0 = int(moon_lon / 13.333333333) % 27
                nak_idx_1 = nak_idx_0 + 1  # convert to 1-based
                if target_naks and nak_idx_1 in target_naks:
                    nak_dates.append(d)
                else:
                    sign_dates.append(d)
        except Exception:
            pass
        d += timedelta(days=1)

    # Prioritise nakshatra-targeted dates, then sign-only dates
    if nak_dates:
        good_dates = nak_dates
        _log.debug("Found %d nakshatra-targeted dates + %d sign-only dates",
                    len(nak_dates), len(sign_dates))
    elif sign_dates:
        good_dates = sign_dates
    else:
        return [_midpoint_date(window)]

    # Spread selections across the range of good dates
    if len(good_dates) <= max_dates:
        return good_dates
    step = len(good_dates) / max_dates
    return [good_dates[int(i * step)] for i in range(max_dates)]


# ── Vimshottari sequence for accurate current-mahadasha computation ──
_MAHA_SEQUENCE = ["Sun", "Moon", "Mars", "Rahu", "Jupiter",
                  "Saturn", "Mercury", "Ketu", "Venus"]
_MAHA_YEARS = {
    "Sun": 6, "Moon": 10, "Mars": 7, "Rahu": 18, "Jupiter": 16,
    "Saturn": 19, "Mercury": 17, "Ketu": 7, "Venus": 20,
}
_TOTAL_CYCLE_YEARS = 120  # sum of all mahadasha years
_NAK_SPAN_DEG = 13.333333333  # 360 / 27


def _compute_current_mahadasha(
    moon_lon: float, birth_nak_lord: str, birth_jd: float,
) -> str:
    """Return the Vimshottari mahadasha lord running *today* for a chart.

    Parameters
    ----------
    moon_lon       : Sidereal Moon longitude at birth (degrees)
    birth_nak_lord : Lord of the birth nakshatra
    birth_jd       : Julian Day of birth
    """
    from datetime import date as _date

    # Remaining fraction of birth nakshatra
    nak_start = (moon_lon // _NAK_SPAN_DEG) * _NAK_SPAN_DEG
    traversed_frac = (moon_lon - nak_start) / _NAK_SPAN_DEG
    remaining_frac = 1.0 - traversed_frac

    # Balance of first mahadasha (birth_nak_lord) in years
    first_lord_total = _MAHA_YEARS.get(birth_nak_lord, 0)
    first_balance = first_lord_total * remaining_frac

    # Elapsed years from birth to today
    today = _date.today()
    birth_date_approx = _date.fromordinal(
        int(birth_jd - 1721424.5)  # JD → ordinal (approx)
    )
    elapsed_years = (today - birth_date_approx).days / 365.25

    # Walk through mahadasha sequence starting at birth_nak_lord
    try:
        start_idx = _MAHA_SEQUENCE.index(birth_nak_lord)
    except ValueError:
        return birth_nak_lord  # fallback

    remaining = elapsed_years - first_balance
    if remaining <= 0:
        return birth_nak_lord  # still in first dasha

    # Cycle through subsequent dashas
    idx = (start_idx + 1) % 9
    for _ in range(9):
        lord = _MAHA_SEQUENCE[idx]
        period = _MAHA_YEARS[lord]
        if remaining <= period:
            return lord
        remaining -= period
        idx = (idx + 1) % 9

    # Should not reach here within 120-year cycle
    return birth_nak_lord


# ═════════════════════════════════════════════════════════════════════════════
# Lagna-targeted time selection
# ═════════════════════════════════════════════════════════════════════════════

def _compute_lagna_targeted_times(
    sim_date: "date_type",
    geo: Dict[str, float],
    ideal_lagna_signs: List[str],
) -> List[int]:
    """Return birth hours (0-23) that produce one of the ideal partner lagnas.

    Uses Swiss Ephemeris sidereal ascendant calculation.  The ascendant
    changes sign roughly every 2 hours, so we scan all 24 hours at 1-hour
    resolution and collect those whose sidereal ascendant falls in an
    ideal lagna sign.

    Falls back to REPRESENTATIVE_TIMES if no ideal lagna is found.

    Parameters
    ----------
    sim_date         : The date to compute for
    geo              : {"lat": float, "lon": float}
    ideal_lagna_signs: List of preferred partner lagna signs (best first)

    Returns
    -------
    list of int hours (0-23), prioritised by lagna rank, deduped.
    """
    if not ideal_lagna_signs:
        return list(REPRESENTATIVE_TIMES)

    target_indices = set()
    sign_rank = {}  # sign_index → rank (lower is better)
    for rank, sign in enumerate(ideal_lagna_signs):
        idx = SIGN_INDEX.get(sign)
        if idx is not None:
            target_indices.add(idx)
            if idx not in sign_rank:
                sign_rank[idx] = rank

    lat = geo.get("lat", 28.6)
    lon = geo.get("lon", 77.2)

    # Scan 24 hours at 1-hour intervals
    hits: List[tuple] = []  # (rank, hour)
    for hour in range(24):
        try:
            jd = _date_to_jd(sim_date, float(hour))
            cusps, ascmc = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)
            asc_lon = float(ascmc[0]) % 360.0
            asc_sign_idx = int(asc_lon // 30) % 12
            if asc_sign_idx in target_indices:
                hits.append((sign_rank.get(asc_sign_idx, 99), hour))
        except Exception:
            pass

    if not hits:
        _log.debug("No ideal lagna times found for %s at (%.1f, %.1f) — falling back",
                    sim_date, lat, lon)
        return list(REPRESENTATIVE_TIMES)

    # Sort by rank (best lagna first), then spread across the day
    hits.sort(key=lambda x: (x[0], x[1]))
    selected_hours = list(dict.fromkeys(h for _, h in hits))

    _log.debug("Lagna-targeted times for %s: %s (from %d hits)",
               sim_date, selected_hours, len(hits))
    return selected_hours


def _check_dasha_alignment(
    natal_b: Dict[str, Any],
    user_mahadasha_lord: str,
) -> float:
    """Return a dasha alignment bonus (0.0 or DASHA_ALIGNMENT_BONUS).

    Awards a bonus when the synthetic chart's current mahadasha lord
    is the same as or friendly with the user's mahadasha lord.
    """
    if not user_mahadasha_lord:
        return 0.0

    vim = natal_b.get("vimshottari") or {}
    cm = vim.get("current_mahadasha") or {}
    partner_lord = cm.get("lord", "") if isinstance(cm, dict) else ""
    if not partner_lord:
        return 0.0

    if partner_lord == user_mahadasha_lord:
        return DASHA_ALIGNMENT_BONUS

    # Check friendship
    try:
        from app.core.reports.matching.config import FRIENDSHIPS
        friends = FRIENDSHIPS.get(user_mahadasha_lord, {}).get("friends", [])
        if partner_lord in friends:
            return DASHA_ALIGNMENT_BONUS * 0.6  # partial bonus for friends
    except ImportError:
        pass

    return 0.0


def _check_venus_combustion(natal_b: Dict[str, Any]) -> bool:
    """Check if Venus is combust (within 10° of Sun) in the synthetic chart.

    Combust Venus per BPHS severely weakens romantic / marriage capacity.
    Returns True if Venus is combust.
    """
    planets = natal_b.get("planets") or {}
    venus = planets.get("Venus") or {}
    sun = planets.get("Sun") or {}
    if not isinstance(venus, dict) or not isinstance(sun, dict):
        return False
    v_lng = venus.get("longitude")
    s_lng = sun.get("longitude")
    if v_lng is None or s_lng is None:
        return False
    diff = abs(float(v_lng) - float(s_lng))
    if diff > 180:
        diff = 360 - diff
    return diff < 10.0  # classical combustion range for Venus


def _build_synthetic_chart(jd: float, geo: Dict[str, float]) -> Tuple[Dict, Dict]:
    """Compute a lightweight natal chart (D1 + D9) for a hypothetical DOB.

    Parameters
    ----------
    jd  : Julian Day (UT) for the birth moment
    geo : {"lat": float, "lon": float}

    Returns
    -------
    (natal_dict, d9_dict) — both in the standard shape expected by the
    matching engine.
    """
    # Planets
    planets = calculate_planets(jd)
    planets = add_details(planets)

    # Houses (Whole Sign via Config.HOUSE_SYSTEM)
    houses = calculate_houses(jd, geo, planets=planets)

    # ── Critical fix: write house number back into each planet dict ──
    # calculate_houses() assigns planets to houses["H{n}"]["planets"] but
    # does NOT write the house number into the planet dict itself.
    # The matching synastry engine reads planet.get("house") which is None
    # unless we explicitly populate it here.
    for h_key, h_data in houses.items():
        if not h_key.startswith("H"):
            continue
        try:
            h_num = int(h_key[1:])
        except (ValueError, IndexError):
            continue
        for pname in h_data.get("planets", []):
            if pname in planets and isinstance(planets[pname], dict):
                planets[pname]["house"] = h_num

    # Assemble a minimal natal dict matching what generate_matching_report expects
    natal = {
        "planets": planets,
        "houses": houses,
        "strengths": {},
        "karakas": {},
        "ashtakavarga": {},
        "vimshottari": {},
        "meta": {"synthetic": True, "jd": jd},
    }

    # Attempt strength calculation (non-critical but affects 3+ layers)
    try:
        from app.core.analysis.strength_calculator import calc_strength
        natal["strengths"] = calc_strength(planets, houses)
    except Exception as _exc:
        _log.warning("Strength calc FAILED for synthetic chart jd=%.2f: %s", jd, _exc)

    # Attempt karakas (non-critical but affects Karma layer ~36 pts)
    try:
        from app.core.analysis.karakas import calculate_chara_karakas
        # Pass `planets` dict (planet_name → {longitude, ...}), NOT `natal`.
        # calculate_chara_karakas expects a mapping of planet → longitude/dict.
        natal["karakas"] = calculate_chara_karakas(planets)
    except Exception as _exc:
        _log.warning("Karakas calc FAILED for synthetic chart jd=%.2f: %s", jd, _exc)

    # Attempt Vimshottari dasha computation (non-critical)
    # The Karma layer's Dasha Alignment factor (12 pts) defaults to 6/12
    # when vimshottari data is missing.  Computing at least the current
    # mahadasha can earn up to 12 pts instead of the default 6.
    try:
        moon_data = planets.get("Moon", {})
        moon_lon = moon_data.get("longitude") if isinstance(moon_data, dict) else None
        if moon_lon is not None:
            from app.core.analysis.vimshottari import _find_nakshatra_by_long, MAHADASHA_YEARS, MAHA_SEQUENCE, DAYS_PER_YEAR
            nak = _find_nakshatra_by_long(float(moon_lon))
            nak_lord = nak.get("lord", "")
            if nak_lord:
                # Compute which mahadasha is CURRENTLY running for this
                # synthetic person.  The Vimshottari sequence starts at the
                # birth nakshatra lord with a balance proportional to the
                # Moon's remaining travel through that nakshatra.
                current_lord = _compute_current_mahadasha(
                    moon_lon, nak_lord, jd,
                )
                natal["vimshottari"] = {
                    "current_mahadasha": {
                        "lord": current_lord,
                        "source": "synthetic_computed",
                    },
                    "birth_nakshatra": nak.get("name", ""),
                    "birth_nakshatra_lord": nak_lord,
                }
    except Exception:
        _log.debug("Vimshottari calc skipped for synthetic chart jd=%.2f", jd)

    # ── Derive active_dasha from current mahadasha (if computed) ──
    # Some layers may read natal["active_dasha"] via matching_service injection.
    cm = (natal.get("vimshottari") or {}).get("current_mahadasha") or {}
    if cm.get("lord"):
        natal["active_dasha"] = {"maha": cm["lord"], "source": "synthetic"}

    # D9
    try:
        d9 = generate_d9_from_d1(planets, houses)
        # ── Fix: patch house numbers + sign field onto D9 planets ──
        # The D9 generator populates d9["houses"]["H{n}"]["planets"] but does
        # NOT write house/sign back into the planet dict.  The matching engine's
        # overlay functions (D9 Nodal Alignment, D9 Lagna etc.) need these.
        d9_houses = d9.get("houses", {})
        d9_planets = d9.get("planets", {})
        for h_key, h_data in d9_houses.items():
            if not h_key.startswith("H"):
                continue
            try:
                h_num = int(h_key[1:])
            except (ValueError, IndexError):
                continue
            for pname in h_data.get("planets", []):
                if pname in d9_planets and isinstance(d9_planets[pname], dict):
                    d9_planets[pname]["house"] = h_num
        # Ensure "sign" mirrors "rashi" (some code reads one, some the other)
        for pname, pdata in d9_planets.items():
            if isinstance(pdata, dict) and pdata.get("rashi") and not pdata.get("sign"):
                pdata["sign"] = pdata["rashi"]
    except Exception:
        _log.debug("D9 generation skipped for synthetic chart jd=%.2f", jd)
        d9 = {}

    # Enrich natal with centralized dignity & affliction resolution
    try:
        enrich_natal_with_dignity(natal)
    except Exception:
        _log.debug("Dignity enrichment skipped for synthetic chart jd=%.2f", jd)
    try:
        from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
        enrich_natal_with_afflictions(natal, d9)
    except Exception:
        _log.debug("Affliction enrichment skipped for synthetic chart jd=%.2f", jd)

    return natal, d9


def _run_matching_safe(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    d9_b: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run the matching engine with full error protection.

    Skips the 'score' (Marriage Score) filter because synthetic charts have
    no marriage report — both scores would default to 0.0 causing instant
    rejection.  The other three filters (nadi, manglik, bhakut) still apply.
    """
    try:
        report = generate_matching_report(
            natal_a, natal_b,
            d9_a=d9_a, d9_b=d9_b,
            selected_filters=["nadi", "manglik", "bhakut"],
        )
        return report
    except Exception as exc:
        _log.warning("Matching engine failed: %s", exc)
        return {"percentage": 0, "verdict": "Error", "layers": []}


def _ensure_current_mahadasha(natal: Dict[str, Any]) -> None:
    """Ensure ``natal["vimshottari"]["current_mahadasha"]`` is populated.

    Many stored charts carry the full mahadasha period list but omit the
    convenience ``current_mahadasha`` key that the Karma layer reads.
    This helper derives it from the period list using today's date.
    """
    vim = natal.get("vimshottari")
    if not isinstance(vim, dict):
        return
    if vim.get("current_mahadasha"):
        return  # already present

    periods = vim.get("mahadasha", [])
    if not periods:
        return

    from datetime import date as _date
    today = _date.today().isoformat()

    for period in periods:
        start = period.get("start", "")
        end = period.get("end", "")
        planet = period.get("planet", "")
        if start and end and planet and start <= today <= end:
            vim["current_mahadasha"] = {"lord": planet, "source": "derived_from_periods"}
            _log.debug("Derived current_mahadasha: %s (from period list)", planet)
            return

    # Fallback: if no period contains today (e.g. future dates), use the first
    if periods and periods[0].get("planet"):
        vim["current_mahadasha"] = {
            "lord": periods[0]["planet"],
            "source": "fallback_first_period",
        }


# ═════════════════════════════════════════════════════════════════════════════
# Exploration scan — fast grid search using the real matching engine
# ═════════════════════════════════════════════════════════════════════════════

def quick_exploration_scan(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    user_dob: str,
    *,
    user_geo: Optional[Dict[str, float]] = None,
    age_range: Tuple[int, int] = (-8, 8),
    existing_windows: Optional[List[Dict[str, Any]]] = None,
    scan_step_days: int = 10,
    hours: Tuple[int, ...] = (3, 7, 11, 15, 19, 23),
    threshold: float = 57.0,
    max_extra: int = 20,
) -> List[Dict[str, Any]]:
    """Find high-matching dates the blueprint/chemistry scans missed.

    Runs the REAL 7-layer matching engine on a coarse date grid across the
    full search range.  Any date producing a non-rejected matching % above
    ``threshold`` becomes an exploration window fed into the main simulator
    for full multi-geo, multi-hour evaluation.

    Cost: ~200 dates × 6 hours × 2 geos ≈ 2400 matching evals ≈ 6-8s.
    This is cheap insurance against the slow-planet search missing entire
    eras that happen to produce excellent overlay chemistry.

    Parameters
    ----------
    natal_a           : User's real D1 chart
    d9_a              : User's D9 chart
    user_dob          : "YYYY-MM-DD"
    user_geo          : User's birth geo for ascendant-aware scanning.
                        Falls back to mid-India latitude if absent.
    age_range         : (min_years, max_years) relative to user DOB
    existing_windows  : Windows already found (to avoid duplicates)
    scan_step_days    : Gap between scan dates (default 20 → ~18 dates/year)
    hours             : Representative hours to test
    threshold         : Minimum matching % (non-rejected) to keep
    max_extra         : Maximum exploration windows to return

    Returns
    -------
    list of DOBWindow dicts (same shape as search_dob_ranges output)
    """
    try:
        ud = datetime.strptime(user_dob, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return []

    search_start = date_type(ud.year + age_range[0], max(1, ud.month), min(ud.day, 28))
    search_end = date_type(ud.year + age_range[1], max(1, ud.month), min(ud.day, 28))
    near_dob_skip = 60

    # Build set of months already covered by existing windows
    covered_months: set = set()
    for w in (existing_windows or []):
        try:
            ws = datetime.strptime(str(w["start_date"]), "%Y-%m-%d").date()
            covered_months.add((ws.year, ws.month))
            we = datetime.strptime(str(w["end_date"]), "%Y-%m-%d").date()
            covered_months.add((we.year, we.month))
        except Exception:
            pass

    # Use the global geo pool — covers user's location plus diverse
    # worldwide latitudes/longitudes for full ascendant-sidereal coverage.
    # The ideal partner can be born anywhere on Earth.
    primary_scan_geo = user_geo or _extract_user_geo(natal_a) or {"lat": 28.6, "lon": 77.2}
    scan_geos = _build_geo_pool(primary_scan_geo)

    candidates: List[Tuple[float, date_type, int]] = []  # (pct, date, hour)
    evals = 0

    current = search_start
    while current <= search_end:
        if abs((current - ud).days) < near_dob_skip:
            current += timedelta(days=scan_step_days)
            continue

        # Skip months already well-covered by existing windows
        month_key = (current.year, current.month)
        if month_key in covered_months:
            current += timedelta(days=scan_step_days)
            continue

        for hour in hours:
            for scan_geo in scan_geos:
                try:
                    jd = _date_to_jd(current, float(hour))
                    # Quick Nadi pre-screen before expensive full eval
                    if _quick_nadi_reject(natal_a, jd):
                        evals += 1
                        continue
                    natal_b, d9_b = _build_synthetic_chart(jd, scan_geo)
                    report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                    pct = float(report.get("percentage", 0))
                    verdict = report.get("verdict", "")
                    rejected = (pct < 50 or "reject" in verdict.lower())
                    evals += 1

                    if not rejected and pct >= threshold:
                        candidates.append((pct, current, hour))
                except Exception:
                    pass

        current += timedelta(days=scan_step_days)

    candidates.sort(key=lambda x: -x[0])

    _log.info("Exploration scan: %d evals, %d candidates above %.0f%% threshold",
              evals, len(candidates), threshold)

    # Convert to DOB windows, one per month
    used_months: set = set()
    windows: List[Dict[str, Any]] = []

    for pct, d, hour in candidates:
        mk = (d.year, d.month)
        if mk in used_months or mk in covered_months:
            continue
        used_months.add(mk)

        windows.append({
            "start_date": str(d - timedelta(days=10)),
            "end_date": str(d + timedelta(days=10)),
            "duration_days": 21,
            "blueprint_score": round(pct, 1),  # use matching % as score
            "avg_score": round(pct, 1),
            "best_birth_hour_utc": float(hour),
            "pass": "exploration",
            "planet_signs": {},
            "planet_elements": {},
        })

        if len(windows) >= max_extra:
            break

    _log.info("Exploration windows: %d added (from %d candidates)", len(windows), len(candidates))
    return windows


# ═════════════════════════════════════════════════════════════════════════════
# Main simulation
# ═════════════════════════════════════════════════════════════════════════════

def simulate_top_matches(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    dob_windows: List[Dict[str, Any]],
    *,
    user_geo: Optional[Dict[str, float]] = None,
    top_n: int = TOP_N_RESULTS,
    blueprint: Optional[Dict[str, Any]] = None,
    user_dob: Optional[str] = None,
    targeted_candidates: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Simulate synastry for the best DOB windows and return top matches.

    Parameters
    ----------
    natal_a     : User's real D1 chart dict
    d9_a        : User's real D9 chart dict
    dob_windows : Output from search_dob_ranges() — sorted by blueprint_score
    user_geo    : {"lat": ..., "lon": ...} for house calculation of synthetic
                  charts.  Falls back to a neutral latitude if absent.
    top_n       : Number of top results to return.
    blueprint   : Partner blueprint (optional).  When provided, we use
                  ``ideal_moon_signs`` to target dates within each window
                  where the Moon is actually in a compatible sign (instead
                  of blindly picking the midpoint).
    targeted_candidates : Optional list of pre-computed (date, hour, geo)
                  triples from the reverse-engineering module.  These bypass
                  the hour × geo iteration loop — they already have the
                  ideal birth time and location pre-computed.

    Returns
    -------
    list of SimulatedMatch dicts:
        {dob_window, birth_hour_utc, matching_score, blueprint_score,
         combined_score, matching_verdict, matching_layers_summary,
         planet_signs}
    """
    if not dob_windows and not targeted_candidates:
        _log.info("No DOB windows or targeted candidates to simulate")
        return []

    # ── Ensure user chart has current_mahadasha for Karma scoring ──
    _ensure_current_mahadasha(natal_a)

    # Determine geo for synthetic chart houses
    geo = user_geo or _extract_user_geo(natal_a) or {"lat": 28.6, "lon": 77.2}  # Default: Delhi

    # ── Near-DOB guard: skip candidate dates within 60 days of user DOB ──
    # Matching the user to near-identical birth charts produces degenerate
    # "self-matches" that score high on planet factors but fail on
    # personality compatibility (same Nadi, same signs).
    _user_dob_date: Optional[date_type] = None
    if user_dob:
        try:
            _user_dob_date = datetime.strptime(str(user_dob), "%Y-%m-%d").date()
        except Exception:
            pass

    # Preferred Moon signs for date targeting
    # Preferred Moon signs and nakshatras for date targeting
    pref_moon_signs = (blueprint or {}).get("ideal_moon_signs", [])
    pref_nakshatras = (blueprint or {}).get("ideal_moon_nakshatras", [])

    # Lagna-targeted time selection
    ideal_lagna_signs = (blueprint or {}).get("ideal_lagna_signs", []) if LAGNA_TARGETING_ENABLED else []
    use_lagna_targeting = bool(ideal_lagna_signs)

    # User mahadasha lord for dasha alignment bonus
    user_mahadasha_lord = (blueprint or {}).get("user_mahadasha_lord", "")

    # ── Multi-geo sampling for ascendant diversity ──
    # Different latitudes produce different ascendants at the same time.
    # This ~triples the ascendant coverage without changing the search dates.
    alt_geos = _build_geo_pool(geo)

    # Estimate sims per window for cap calculation
    # With 24-hour resolution + lagna targeting + diversity dates, we get
    # ~5-7 dates per window × 24 hours × 4 geos = ~480-672 sims/window.
    est_times = len(REPRESENTATIVE_TIMES)  # 24 with 1-hour resolution
    est_dates = 5  # average dates per window after Moon targeting + diversity
    sims_per_window = max(1, est_dates * est_times * max(1, len(alt_geos)))
    max_windows = max(1, MAX_SIMULATIONS // sims_per_window)
    windows_to_sim = dob_windows[:max_windows]

    _log.info("Simulating %d DOB windows × ~%d times × %d geos = up to %d chart pairs (lagna_targeting=%s)",
              len(windows_to_sim), est_times, len(alt_geos),
              len(windows_to_sim) * sims_per_window, use_lagna_targeting)

    results: List[Dict[str, Any]] = []

    for window in windows_to_sim:
        blueprint_score = float(window.get("blueprint_score", 0)) / 100.0  # normalize to 0-1

        # ── Find candidate dates where Moon is in a preferred nakshatra/sign ──
        if pref_moon_signs:
            candidate_dates = _find_moon_target_dates(
                window, pref_moon_signs, max_dates=5,
                preferred_nakshatras=pref_nakshatras,
            )
        else:
            candidate_dates = [_midpoint_date(window)]

        # ── Add diversity dates — evenly spaced across the window ──────────
        # Moon targeting may skip dates whose value comes from lagna overlay
        # rather than Moon sign.  Adding 2 evenly-spaced dates ensures
        # coverage of the full window regardless of Moon position.
        try:
            ws = datetime.strptime(str(window["start_date"]), "%Y-%m-%d").date()
            we = datetime.strptime(str(window["end_date"]), "%Y-%m-%d").date()
            span = (we - ws).days
            if span > 4:
                # Add dates at ~1/3 and ~2/3 of the window
                d1 = ws + timedelta(days=max(1, span // 3))
                d2 = ws + timedelta(days=max(2, 2 * span // 3))
                for dd in (d1, d2):
                    if dd not in candidate_dates:
                        candidate_dates.append(dd)
        except Exception:
            pass

        # Filter out dates too close to user's own DOB (self-match guard)
        if _user_dob_date:
            candidate_dates = [
                d for d in candidate_dates
                if abs((d - _user_dob_date).days) > 60
            ]
            if not candidate_dates:
                continue  # skip this entire window

        # Prefer window's best_birth_hour if available
        best_hour = window.get("best_birth_hour_utc")

        for sim_date in candidate_dates:
            for sim_geo in alt_geos:
                # ── Select times: always include representative, add lagna-refined ──
                if use_lagna_targeting:
                    lagna_times = _compute_lagna_targeted_times(
                        sim_date, sim_geo, ideal_lagna_signs,
                    )
                    # Start with all representative times (proven coverage),
                    # then add unique lagna-refined hours in between.
                    times_to_try = list(REPRESENTATIVE_TIMES)
                    for lt in lagna_times:
                        if lt not in times_to_try:
                            times_to_try.append(lt)
                elif best_hour is not None:
                    times_to_try = [best_hour]
                else:
                    times_to_try = list(REPRESENTATIVE_TIMES)

                for hour in times_to_try:
                    jd = _date_to_jd(sim_date, float(hour))

                    # ── Quick Nadi pre-screen (~0.01ms vs 3.5ms full eval) ──
                    if _quick_nadi_reject(natal_a, jd):
                        continue

                    # Build synthetic chart
                    natal_b, d9_b = _build_synthetic_chart(jd, sim_geo)

                    # Run 7-layer matching
                    match_report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                    matching_pct = float(match_report.get("percentage", 0))
                    matching_score = matching_pct / 100.0  # normalize to 0-1

                    # Blend scores — matching (real compatibility) dominates
                    combined = (SIM_MATCHING_WEIGHT * matching_score +
                                SIM_BLUEPRINT_WEIGHT * blueprint_score)

                    # Dasha alignment bonus
                    dasha_bonus = _check_dasha_alignment(natal_b, user_mahadasha_lord)
                    combined += dasha_bonus

                    # Venus combustion penalty — combust Venus severely
                    # damages romantic/marriage capacity per BPHS
                    # Mitigated if Venus retro/own-sign/Jupiter-aspected
                    venus_combust = _check_venus_combustion(natal_b)
                    if venus_combust:
                        try:
                            from app.core.analysis.affliction_resolver import resolve_combustion
                            _cm = resolve_combustion("Venus", natal_b).get("multiplier", 1.0)
                        except Exception:
                            _cm = 1.0
                        combined *= (1.0 - 0.05 * _cm)  # 0-5% penalty scaled by cancellation

                    # Apply penalty when matching engine rejects the pair
                    match_verdict = match_report.get("verdict", "Unknown")
                    match_rejected = (
                        matching_pct < SIM_MIN_MATCHING_THRESHOLD
                        or "reject" in match_verdict.lower()
                    )
                    if match_rejected:
                        combined *= SIM_REJECTED_PENALTY

                    sim_result = {
                        "dob_window": {
                            "start_date": window.get("start_date"),
                            "end_date": window.get("end_date"),
                            "duration_days": window.get("duration_days", 1),
                        },
                        "representative_date": str(sim_date),
                        "birth_hour_utc": hour,
                        "sim_geo": {"lat": sim_geo["lat"], "lon": sim_geo["lon"],
                                     "city": sim_geo.get("city", "")},
                        "matching_score": round(matching_pct, 1),
                        "blueprint_score": round(blueprint_score * 100, 1),
                        "combined_score": round(combined * 100, 1),
                        "matching_rejected": match_rejected,
                        "matching_verdict": match_verdict,
                        "matching_layers_summary": _extract_layers_summary(match_report),
                        "planet_signs": window.get("planet_signs", {}),
                    }

                    # Collect all non-trivial results globally
                    if matching_pct >= 35.0:
                        results.append(sim_result)

    # ── Process targeted (reverse-engineered) candidates ────────────────
    # These arrive with exact (date, hour_utc, geo) pre-computed by the
    # ephemeris inverter.  No hour × geo iteration needed.
    if targeted_candidates:
        _log.info("Processing %d reverse-engineered targeted candidates",
                  len(targeted_candidates))
        tc_bp_score = float((blueprint or {}).get("overall_score", 85)) / 100.0
        for tc in targeted_candidates:
            try:
                tc_date_str = tc.get("date")
                tc_hour = float(tc.get("hour_utc", 12.0))
                tc_geo = tc.get("geo") or geo
                if isinstance(tc_date_str, str):
                    tc_date = datetime.strptime(tc_date_str, "%Y-%m-%d").date()
                else:
                    tc_date = tc_date_str

                # Self-match guard
                if _user_dob_date and abs((tc_date - _user_dob_date).days) <= 60:
                    continue

                jd = _date_to_jd(tc_date, tc_hour)
                natal_b, d9_b = _build_synthetic_chart(jd, tc_geo)
                match_report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                matching_pct = float(match_report.get("percentage", 0))
                matching_score = matching_pct / 100.0

                combined = (SIM_MATCHING_WEIGHT * matching_score +
                            SIM_BLUEPRINT_WEIGHT * tc_bp_score)

                dasha_bonus = _check_dasha_alignment(natal_b, user_mahadasha_lord)
                combined += dasha_bonus

                venus_combust = _check_venus_combustion(natal_b)
                if venus_combust:
                    try:
                        from app.core.analysis.affliction_resolver import resolve_combustion
                        _cm2 = resolve_combustion("Venus", natal_b).get("multiplier", 1.0)
                    except Exception:
                        _cm2 = 1.0
                    combined *= (1.0 - 0.05 * _cm2)

                match_verdict = match_report.get("verdict", "Unknown")
                match_rejected = (
                    matching_pct < SIM_MIN_MATCHING_THRESHOLD
                    or "reject" in match_verdict.lower()
                )
                if match_rejected:
                    combined *= SIM_REJECTED_PENALTY

                sim_result = {
                    "dob_window": {
                        "start_date": tc_date_str,
                        "end_date": tc_date_str,
                        "duration_days": 1,
                    },
                    "representative_date": str(tc_date),
                    "birth_hour_utc": tc_hour,
                    "sim_geo": {"lat": tc_geo.get("lat", 0), "lon": tc_geo.get("lon", 0),
                                 "city": tc_geo.get("city", "")},
                    "matching_score": round(matching_pct, 1),
                    "blueprint_score": round(tc_bp_score * 100, 1),
                    "combined_score": round(combined * 100, 1),
                    "matching_rejected": match_rejected,
                    "matching_verdict": match_verdict,
                    "matching_layers_summary": _extract_layers_summary(match_report),
                    "planet_signs": tc.get("planet_signs", {}),
                    "source": "reverse_engineered",
                    "inverter_score": tc.get("score", 0),
                }

                if matching_pct >= 35.0:
                    results.append(sim_result)
            except Exception as exc:
                _log.warning("Targeted candidate failed: %s — %s", tc, exc)

        _log.info("After reverse-engineering: %d total results", len(results))

    # ── Sort: non-rejected first, then by matching_score ──
    # Non-rejected matches are the primary value; rejected matches are kept
    # as secondary context but should not consume top-N slots.

    # ── Score stability adjustment (light) ──
    # Flag extreme outliers within a window.  Since profiles now carry the
    # exact sim hour + geo, the "cherry-picked" hour IS the correct one
    # for chart reproduction.  We only dampen truly extreme outliers
    # (>15 pts above window median) with a gentle 85/15 blend.
    _window_scores: Dict[str, List[float]] = {}
    for r in results:
        wkey = f"{r['dob_window'].get('start_date')}_{r['dob_window'].get('end_date')}"
        _window_scores.setdefault(wkey, []).append(r["matching_score"])

    for r in results:
        wkey = f"{r['dob_window'].get('start_date')}_{r['dob_window'].get('end_date')}"
        scores_in_window = sorted(_window_scores.get(wkey, [r["matching_score"]]))
        n = len(scores_in_window)
        if n >= 3:
            median = scores_in_window[n // 2]
            best = r["matching_score"]
            # Only dampen extreme outliers (>15 pts above median)
            if best > median + 20:
                # Light blend: 90% best + 10% median — preserve genuine peaks
                adjusted = 0.90 * best + 0.10 * median
                r["matching_score"] = round(adjusted, 1)
                r["combined_score"] = round(
                    (SIM_MATCHING_WEIGHT * (adjusted / 100.0) +
                     SIM_BLUEPRINT_WEIGHT * (r.get("blueprint_score", 0) / 100.0)
                    ) * 100, 1)
                r["score_adjusted"] = True

    results.sort(
        key=lambda r: (
            not r.get("matching_rejected", False),  # True (non-rej) > False
            r["matching_score"],
            r["combined_score"],
        ),
        reverse=True,
    )

    # De-duplicate: keep at most 3 results per window to ensure variety
    seen_windows: Dict[str, int] = {}
    deduped: List[Dict[str, Any]] = []
    for r in results:
        wkey = f"{r['dob_window'].get('start_date')}_{r['dob_window'].get('end_date')}"
        count = seen_windows.get(wkey, 0)
        if count < 3:
            deduped.append(r)
            seen_windows[wkey] = count + 1
        if len(deduped) >= top_n * 3:
            break

    # ── Diversity-aware greedy selection ─────────────────────────────
    # Prevents the top-N from clustering in a single (year, geo-bucket).
    # A candidate from a new bucket is preferred over additional entries
    # from an already-represented bucket, unless its score is much lower.
    #
    # Bucket key = (year, geo_band) where geo_band discretises longitude
    # into 5 bands of 72° each (matching the 5 anchor cities).
    def _bucket_key(r: Dict[str, Any]) -> str:
        d = r.get("representative_date", "2000-01-01")
        year = d[:4]
        geo = r.get("sim_geo") or {}
        lon = geo.get("lon", 0.0)
        band = int(((lon + 180) % 360) // 72)   # 0-4
        return f"{year}_{band}"

    _CLUSTER_PENALTY = 0.02   # 2 pts per extra slot from same bucket
    bucket_counts: Dict[str, int] = {}
    selected: List[Dict[str, Any]] = []
    for r in deduped:
        if r.get("matching_rejected", False):
            # Rejected results go to the end, no diversity logic needed
            selected.append(r)
            continue
        bk = _bucket_key(r)
        prior = bucket_counts.get(bk, 0)
        effective = r["matching_score"] - (_CLUSTER_PENALTY * 100 * prior)
        r["_diversity_score"] = round(effective, 2)
        bucket_counts[bk] = prior + 1

    # Re-sort non-rejected by diversity-adjusted score, then prune
    non_rejected = [r for r in deduped if not r.get("matching_rejected", False)]
    rejected = [r for r in deduped if r.get("matching_rejected", False)]
    non_rejected.sort(key=lambda r: r.get("_diversity_score", r["matching_score"]), reverse=True)
    final = (non_rejected + rejected)[:top_n]

    # Clean up temp keys
    for r in final:
        r.pop("_diversity_score", None)

    _log.info("Simulation complete: %d raw results, top matching=%.1f%%",
              len(results), final[0]["matching_score"] if final else 0)

    return final[:top_n]


# ═════════════════════════════════════════════════════════════════════════════
# Internal helpers
# ═════════════════════════════════════════════════════════════════════════════

def _extract_user_geo(natal: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Try to extract lat/lon from the user's natal meta."""
    meta = natal.get("meta") or {}
    lat = meta.get("lat") or meta.get("latitude")
    lon = meta.get("lon") or meta.get("lng") or meta.get("longitude")
    if lat is not None and lon is not None:
        try:
            return {"lat": float(lat), "lon": float(lon)}
        except (TypeError, ValueError):
            pass
    return None


# ── Global geo anchors for ascendant diversity ──────────────────────────
# Five real cities spanning 5 continents and 3 latitude bands.
# Longitudes are ~55-80° apart → each pair shifts local sidereal time
# by 3.5-5.3 hours, collectively covering all 12 ASC signs even with
# a coarse 6-hour birth-time sweep.
# Latitude diversity (equatorial / mid-north / south) ensures short-
# ascension signs (e.g. Pisces/Aries at 50°N) are reachable.
_GLOBAL_GEO_ANCHORS: List[Dict[str, Any]] = [
    {"lat": 51.51, "lon":   -0.13, "city": "London"},       # Europe
    {"lat": 40.71, "lon":  -74.01, "city": "New York"},      # N. America
    {"lat":-23.55, "lon":  -46.63, "city": "São Paulo"},     # S. America
    {"lat":  1.35, "lon":  103.82, "city": "Singapore"},     # SE Asia / equatorial
    {"lat": 35.68, "lon":  139.69, "city": "Tokyo"},         # E. Asia
]


def _build_geo_pool(primary_geo: Dict[str, float]) -> List[Dict[str, float]]:
    """Build a global pool of real-city geo coordinates for ASC diversity.

    In Whole-Sign houses the rising sign depends on local sidereal time
    (driven by longitude) and — to a lesser extent — observer latitude.
    We use **5 real inhabited anchor cities** spread across all major
    continents plus the user's own location.

    Why real cities instead of raw ±120° offsets:
    • Every sim_geo is a valid human birthplace → Nominatim / nearest-
      city lookup returns a meaningful city name, not an ocean point.
    • Three distinct latitudes (equatorial, mid-north, south) capture
      sign-duration differences missed by single-latitude pools.
    • Anchors are spaced 55-80° apart in longitude (3.5-5.3 h sidereal
      offset), so the 8-hour birth-time sweep × 6 geos covers all 12
      ASC signs for every candidate date.

    Returns a list of 6 geo dicts (primary + 5 global anchors), each
    carrying an optional ``city`` key for downstream display.
    """
    pool: List[Dict[str, float]] = [
        {**primary_geo, "city": primary_geo.get("city", "User Location")},
    ]
    plon = primary_geo.get("lon", 77.2)

    for anchor in _GLOBAL_GEO_ANCHORS:
        # Skip anchor if its longitude is within 25° of the primary
        # (would add no sidereal-time diversity)
        delta = abs(((anchor["lon"] - plon) + 180) % 360 - 180)
        if delta < 25.0:
            continue
        pool.append(anchor)

    return pool


def _extract_layers_summary(match_report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract a rich summary of each matching layer including per-factor detail.

    Preserves ``factors``, ``weight``, and ``layer_key`` so that downstream
    modules (e.g. the Stage 4.5 Match Refiner) can analyse per-factor
    weaknesses without re-running the matching engine.
    """
    layers = match_report.get("layers") or []
    summary = []
    for layer in layers:
        entry: Dict[str, Any] = {
            "layer": layer.get("layer", layer.get("layer_key", "?")),
            "layer_key": layer.get("layer_key", ""),
            "score": layer.get("score", 0),
            "percentage": layer.get("percentage", 0),
            "weight": layer.get("weight", 0),
        }
        # Preserve full factor-level detail for weakness analysis
        factors = layer.get("factors")
        if factors:
            entry["factors"] = [
                {
                    "name": f.get("name", ""),
                    "max": f.get("max", 0),
                    "score": f.get("score", 0),
                    "detail": f.get("detail", ""),
                }
                for f in factors
                if isinstance(f, dict)
            ]
        else:
            entry["factors"] = []
        summary.append(entry)
    return summary
