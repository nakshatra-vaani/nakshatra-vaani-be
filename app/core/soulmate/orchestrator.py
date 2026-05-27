"""
soulmate/orchestrator.py
-------------------------
Main orchestrator for the 6-stage Soul Partner Discovery pipeline.

Chains the stages:
  1. Relationship DNA Extraction
  2. Ideal Partner Blueprint Generation
  3. Ephemeris-based DOB Range Search
  4. Synastry Simulation
  5. Dasha Timing & Age Filter
  6. Geographic Probability Estimation

This is the single entry-point for the entire module.  Pure computation —
no DB or IO.  Called by soulmate_service.py.
"""

from __future__ import annotations

import logging
import math
import random
from datetime import datetime, timezone, date as date_type, timedelta
from typing import Any, Dict, List, Optional

from .relationship_dna import extract_relationship_dna
from .partner_blueprint import generate_partner_blueprint
from .ephemeris_search import search_dob_ranges, search_chemistry_windows
from .synastry_simulator import simulate_top_matches, quick_exploration_scan
from .ideal_chart_builder import build_ideal_chart_spec
from .ephemeris_inverter import generate_reverse_candidates
from .timing_filter import apply_timing_filter
from .geographic_engine import estimate_geographic_zones
from .match_refiner import refine_top_matches, refinement_stats
from .config import (
    verdict_for_blueprint, DEFAULT_AGE_RANGE, NUM_SAMPLE_PROFILES,
    SAMPLE_CITIES, SAMPLE_CITIES_DEFAULT, SAMPLE_TIME_LABELS,
    sign_from_longitude, ZODIAC_SIGNS,
    REFINE_ENABLED,
)

_log = logging.getLogger(__name__)

# ── Default timezone offset (IST) for converting UT hours to local ──
_DEFAULT_TZ_OFFSET = 5.5  # hours


def _hour_to_time_label(h: int) -> str:
    """Map an hour (0-23) to a human-readable time-of-day label."""
    if h < 6:
        return "Early Morning"
    if h < 9:
        return "Morning"
    if h < 12:
        return "Late Morning"
    if h < 13:
        return "Noon"
    if h < 15:
        return "Afternoon"
    if h < 17:
        return "Late Afternoon"
    if h < 19:
        return "Evening"
    if h < 21:
        return "Night"
    return "Late Night"


def _find_nearest_city(
    lat: float, lon: float,
) -> tuple:
    """Find the nearest city tuple (name, state, lat, lon) from SAMPLE_CITIES.

    Uses the haversine formula for correct great-circle distance so that
    negative-longitude cities (e.g. London −0.13°) are not artificially
    favoured by raw Euclidean math on geographic coordinates.
    """
    best_dist = float("inf")
    best_tuple = ("Unknown", "Unknown", lat, lon)

    all_cities: list = []
    for _dir, dist_dict in SAMPLE_CITIES.items():
        for _cat, city_list in dist_dict.items():
            all_cities.extend(city_list)
    for _cat, city_list in SAMPLE_CITIES_DEFAULT.items():
        all_cities.extend(city_list)

    lat1 = math.radians(lat)
    lon1 = math.radians(lon)
    for ct in all_cities:
        lat2 = math.radians(ct[2])
        lon2 = math.radians(ct[3])
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = (math.sin(dlat / 2) ** 2
             + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2)
        d = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        if d < best_dist:
            best_dist = d
            best_tuple = ct

    return best_tuple


def _extract_user_geo_from_natal(natal: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Extract lat/lon from natal chart metadata."""
    meta = natal.get("meta") or {}
    lat = meta.get("lat") or meta.get("latitude")
    lon = meta.get("lon") or meta.get("lng") or meta.get("longitude")
    if lat is not None and lon is not None:
        try:
            return {"lat": float(lat), "lon": float(lon)}
        except (TypeError, ValueError):
            pass
    return None


def generate_soul_partner_report(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]] = None,
    marriage_report: Optional[Dict[str, Any]] = None,
    loyalty_report: Optional[Dict[str, Any]] = None,
    *,
    age_range_min: int = DEFAULT_AGE_RANGE[0],
    age_range_max: int = DEFAULT_AGE_RANGE[1],
    gender: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the full 6-stage Soul Partner Discovery pipeline.

    Parameters
    ----------
    natal           : User's D1 chart dict (from astro_kundalis)
    d9              : User's D9 chart dict (optional)
    marriage_report : User's pre-computed marriage report (optional)
    loyalty_report  : User's pre-computed loyalty report (optional)
    age_range_min   : Min age offset (negative = younger partner)
    age_range_max   : Max age offset (positive = older partner)
    gender          : "male" / "female" / None (for future extensions)

    Returns
    -------
    dict with keys:
        dna, blueprint, dob_windows, simulated_matches, timing,
        geographic, top_matches, verdict, summary, computed_at
    """
    _log.info("╔═══════════════════════════════════════════════════════════╗")
    _log.info("║   Soul Partner Discovery Pipeline — Starting             ║")
    _log.info("╚═══════════════════════════════════════════════════════════╝")

    report: Dict[str, Any] = {}

    # ── Stage 1: Relationship DNA ────────────────────────────────────
    _log.info("[Stage 1/6] Extracting Relationship DNA")
    try:
        dna = extract_relationship_dna(
            natal,
            d9=d9,
            marriage_report=marriage_report,
            loyalty_report=loyalty_report,
        )
        report["dna"] = dna
        _log.info("[Stage 1/6] ✓ DNA extracted — personality: %s",
                  dna.get("personality_summary", "?")[:80])
    except Exception:
        _log.exception("[Stage 1/6] ✗ DNA extraction failed")
        dna = {}
        report["dna"] = {"error": "DNA extraction failed"}

    # ── Stage 2: Partner Blueprint ───────────────────────────────────
    _log.info("[Stage 2/6] Generating Partner Blueprint")
    try:
        blueprint = generate_partner_blueprint(dna, natal, d9=d9)
        report["blueprint"] = {
            "planet_constraints_count": len(blueprint.get("planet_constraints", [])),
            "ideal_moon_signs": blueprint.get("ideal_moon_signs", []),
            "ideal_venus_signs": blueprint.get("ideal_venus_signs", []),
            "ideal_lagna_elements": blueprint.get("ideal_lagna_elements", []),
            "must_avoid": blueprint.get("must_avoid", []),
            "age_estimate": blueprint.get("age_estimate", {}),
            "personality_profile": blueprint.get("personality_profile", ""),
        }
        _log.info("[Stage 2/6] ✓ Blueprint generated — %d constraints, %d avoid rules",
                  len(blueprint.get("planet_constraints", [])),
                  len(blueprint.get("must_avoid", [])))
    except Exception:
        _log.exception("[Stage 2/6] ✗ Blueprint generation failed")
        blueprint = {}
        report["blueprint"] = {"error": "Blueprint generation failed"}

    # ── Stage 2.5: Reverse Engineering — Ideal Chart Spec ────────────
    _log.info("[Stage 2.5] Building Ideal Chart Specification")
    ideal_spec: Dict[str, Any] = {}
    reverse_candidates: List[Dict[str, Any]] = []

    user_dob = _extract_dob(natal)
    user_geo = _extract_user_geo_from_natal(natal)

    if blueprint and user_dob:
        try:
            ideal_spec = build_ideal_chart_spec(natal, d9, blueprint)
            report["ideal_spec"] = {
                "ideal_asc": ideal_spec.get("ideal_asc", ""),
                "ideal_asc_list": ideal_spec.get("ideal_asc_list", []),
                "ideal_moon": {
                    "best_sign": (ideal_spec.get("ideal_moon") or {}).get("best_sign", ""),
                    "best_nakshatra_idx": (ideal_spec.get("ideal_moon") or {}).get("best_nakshatra_idx", 0),
                },
                "slow_planets": {
                    p: v.get("best_sign", "") for p, v in ideal_spec.get("slow_planets", {}).items()
                },
                "conjunction_targets": len(ideal_spec.get("conjunction_targets", {})),
            }
            _log.info("[Stage 2.5] ✓ Ideal spec: ASC=%s, Moon=%s",
                      ideal_spec.get("ideal_asc", "?"),
                      (ideal_spec.get("ideal_moon") or {}).get("best_sign", "?"))

            # Generate reverse-engineered candidates
            reverse_candidates = generate_reverse_candidates(
                natal, d9, blueprint, ideal_spec,
                user_dob=user_dob,
                user_geo=user_geo,
                age_range=(age_range_min, age_range_max),
                max_candidates=50,
            )
            report["reverse_engineering"] = {
                "candidates_found": len(reverse_candidates),
                "top_alignment_score": (
                    reverse_candidates[0]["alignment_score"]
                    if reverse_candidates else 0
                ),
            }
            _log.info("[Stage 2.5] ✓ Reverse engineering: %d candidates (top=%.3f)",
                      len(reverse_candidates),
                      reverse_candidates[0]["alignment_score"] if reverse_candidates else 0)
        except Exception:
            _log.exception("[Stage 2.5] ✗ Reverse engineering failed (non-critical)")
            report["reverse_engineering"] = {"error": "Reverse engineering failed"}
    else:
        _log.warning("[Stage 2.5] Skipped — no blueprint or DOB")

    # ── Stage 3: Ephemeris Search ────────────────────────────────────
    _log.info("[Stage 3/6] Scanning Ephemeris for DOB Ranges")
    dob_windows: List[Dict[str, Any]] = []

    if blueprint and user_dob:
        try:
            dob_windows = search_dob_ranges(
                blueprint,
                user_dob,
                age_range=(age_range_min, age_range_max),
            )

            # ── Cross-generation chemistry scan ──
            # Finds high-chemistry dates that the slow-planet search misses
            # (e.g. dates from different Rahu/Saturn cycles with excellent
            # Venus-Mars / Moon-Moon conjunction potential).
            try:
                chem_windows = search_chemistry_windows(
                    natal,
                    user_dob,
                    age_range=(age_range_min, age_range_max),
                    existing_windows=dob_windows,
                    max_extra=10,
                )
                if chem_windows:
                    dob_windows.extend(chem_windows)
                    _log.info("[Stage 3/6] Added %d chemistry-scan windows", len(chem_windows))
            except Exception:
                _log.exception("[Stage 3/6] Chemistry scan failed (non-critical)")

            # ── Exploration scan: real matching engine on a coarse grid ──
            # Finds high-scoring dates from different planetary eras that
            # neither the slow-planet ephemeris search nor the chemistry
            # proxy can detect.  Cost: ~2400 matching evals ≈ 6-8 seconds.
            try:
                exploration_windows = quick_exploration_scan(
                    natal, d9,
                    user_dob,
                    user_geo=_extract_user_geo_from_natal(natal),
                    age_range=(age_range_min, age_range_max),
                    existing_windows=dob_windows,
                    max_extra=10,
                )
                if exploration_windows:
                    dob_windows.extend(exploration_windows)
                    _log.info("[Stage 3/6] Added %d exploration-scan windows",
                              len(exploration_windows))
            except Exception:
                _log.exception("[Stage 3/6] Exploration scan failed (non-critical)")

            report["dob_windows"] = {
                "count": len(dob_windows),
                "top_5": dob_windows[:5],
                "search_range": f"{user_dob} ± ({age_range_min}, +{age_range_max}) years",
            }
            _log.info("[Stage 3/6] ✓ Found %d DOB windows", len(dob_windows))
        except Exception:
            _log.exception("[Stage 3/6] ✗ Planetary position search failed")
            report["dob_windows"] = {"count": 0, "error": "Planetary position search failed"}
    else:
        report["dob_windows"] = {"count": 0, "error": "No blueprint or DOB available"}
        _log.warning("[Stage 3/6] Skipped — no blueprint or DOB")

    # ── Stage 4: Synastry Simulation ─────────────────────────────────
    _log.info("[Stage 4/6] Running Synastry Simulation")
    simulated_matches: List[Dict[str, Any]] = []

    if dob_windows or reverse_candidates:
        try:
            simulated_matches = simulate_top_matches(
                natal, d9,
                dob_windows,
                blueprint=blueprint,
                user_dob=user_dob,
                targeted_candidates=reverse_candidates,
            )
            report["simulated_matches"] = {
                "count": len(simulated_matches),
                "top_3": simulated_matches[:3],
                "reverse_engineered_in_top": sum(
                    1 for m in simulated_matches[:10]
                    if m.get("source") == "reverse_engineered"
                ),
            }
            _log.info("[Stage 4/6] ✓ Simulated %d matches — top combined=%.1f (rev_eng=%d in top10)",
                      len(simulated_matches),
                      simulated_matches[0]["combined_score"] if simulated_matches else 0,
                      report["simulated_matches"]["reverse_engineered_in_top"])
        except Exception:
            _log.exception("[Stage 4/6] ✗ Synastry simulation failed")
            report["simulated_matches"] = {"count": 0, "error": "Simulation failed"}
    else:
        report["simulated_matches"] = {"count": 0, "note": "No DOB windows to simulate"}
        _log.warning("[Stage 4/6] Skipped — no DOB windows")

    # ── Stage 4.5: Match Refinement ────────────────────────────────────
    if REFINE_ENABLED and simulated_matches:
        _log.info("[Stage 4.5/6] Running Match Refinement")
        try:
            pre_refine = list(simulated_matches)
            simulated_matches = refine_top_matches(
                natal, d9,
                simulated_matches,
                blueprint=blueprint,
                user_dob=user_dob,
                user_geo=_extract_user_geo_from_natal(natal),
            )
            stats = refinement_stats(pre_refine, simulated_matches)
            report["refinement"] = stats
            _log.info(
                "[Stage 4.5/6] ✓ Refined %d/%d — top %.1f%% → %.1f%% (best +%.1f%%)",
                stats["count_improved"],
                stats["candidates_refined"],
                stats["original_top_score"],
                stats["refined_top_score"],
                stats["best_improvement"],
            )
        except Exception:
            _log.exception("[Stage 4.5/6] ✗ Match refinement failed (non-critical)")
            report["refinement"] = {"error": "Refinement failed"}
    else:
        report["refinement"] = {"note": "Disabled or no matches to refine"}

    # ── Stage 5: Timing Filter ───────────────────────────────────────
    _log.info("[Stage 5/6] Applying Timing Filter")
    timing_result: Dict[str, Any] = {}
    filtered_matches = simulated_matches  # default: unfiltered

    if simulated_matches:
        try:
            timing_result = apply_timing_filter(
                dna, natal, simulated_matches,
                age_estimate=blueprint.get("age_estimate"),
            )
            filtered_matches = timing_result.get("filtered_matches", simulated_matches)
            report["timing"] = {
                "timing_score": timing_result.get("timing_score", 0),
                "current_window": timing_result.get("current_window"),
                "marriage_windows_upcoming": timing_result.get("marriage_windows", [])[:5],
                "total_marriage_windows": timing_result.get("total_marriage_windows", 0),
            }
            _log.info("[Stage 5/6] ✓ Timing score: %.1f — %d marriage windows found",
                      timing_result.get("timing_score", 0),
                      timing_result.get("total_marriage_windows", 0))
        except Exception:
            _log.exception("[Stage 5/6] ✗ Timing filter failed")
            report["timing"] = {"error": "Timing filter failed"}
    else:
        report["timing"] = {"note": "No matches to filter"}
        _log.warning("[Stage 5/6] Skipped — no simulated matches")

    # ── Stage 6: Geographic Estimation ───────────────────────────────
    _log.info("[Stage 6/6] Estimating Geographic Zones")
    try:
        geo = estimate_geographic_zones(natal, d9=d9, dna=dna)
        report["geographic"] = geo
        _log.info("[Stage 6/6] ✓ Primary direction: %s (confidence: %.0f%%)",
                  geo.get("primary_direction", "?"),
                  geo.get("direction_confidence", 0))
    except Exception:
        _log.exception("[Stage 6/6] ✗ Geographic estimation failed")
        report["geographic"] = {"error": "Geographic estimation failed"}

    # ── Assemble final report ────────────────────────────────────────
    report["top_matches"] = filtered_matches[:25]

    # ── Enrich top matches with city / country / timezone ────────────
    _enrich_matches_with_location(report["top_matches"])

    # ── Sample Partner Profiles ──────────────────────────────────────
    # Generate concrete example DOBs, times, and locations for the user.
    sample_profiles = _generate_sample_profiles(
        dob_windows=dob_windows,
        simulated_matches=filtered_matches,
        geo_result=report.get("geographic") or {},
        blueprint=blueprint,
        num_profiles=NUM_SAMPLE_PROFILES,
    )
    report["sample_profiles"] = sample_profiles

    # Overall score: weighted combination of best match + timing + DNA quality
    overall_score = _compute_overall_score(
        dna, filtered_matches, timing_result
    )
    report["overall_score"] = round(overall_score, 1)
    report["verdict"] = verdict_for_blueprint(overall_score)

    # Summary
    report["summary"] = _build_summary(report, dna, blueprint, timing_result)

    # Disclaimer
    report["disclaimer"] = (
        "This analysis uses classical Vedic astrological principles combined "
        "with astronomical planetary position data. "
        "Results indicate planetary compatibility patterns and should be treated "
        "as one factor among many in relationship decisions. This is not a "
        "guarantee of romantic compatibility or marriage timing."
    )

    report["computed_at"] = datetime.now(timezone.utc).isoformat()

    _log.info("╔═══════════════════════════════════════════════════════════╗")
    _log.info("║   Soul Partner Report Complete — Score: %.1f  Verdict: %s",
              overall_score, report["verdict"])
    _log.info("╚═══════════════════════════════════════════════════════════╝")

    return report


# ═════════════════════════════════════════════════════════════════════════════
# Internal helpers
# ═════════════════════════════════════════════════════════════════════════════

def _enrich_matches_with_location(matches: List[Dict[str, Any]]) -> None:
    """Add city, country, timezone, and local birth time to each match.

    Only called on top-N results (not all 30K simulations) to limit
    Nominatim reverse-geocoding calls.  The geo_handler caches results
    at 0.1° resolution so repeated coords (e.g. same geo pool entry)
    are resolved only once.
    """
    try:
        from app.core.calculators.geo_handler import reverse_geocode
    except ImportError:
        _log.warning("reverse_geocode not available — skipping location enrichment")
        return

    for m in matches:
        geo = m.get("sim_geo") or {}
        lat = geo.get("lat")
        lon = geo.get("lon")
        if lat is None or lon is None:
            continue

        try:
            loc = reverse_geocode(float(lat), float(lon))
        except Exception:
            loc = {"city": "Unknown", "country": "Unknown",
                   "timezone": "Asia/Kolkata", "timezone_offset": 5.5}

        m["city"] = loc.get("city", "Unknown")
        m["country"] = loc.get("country", "Unknown")
        m["timezone"] = loc.get("timezone", "Asia/Kolkata")

        # Convert birth_hour_utc → local time string with timezone abbreviation
        hour_utc = m.get("birth_hour_utc")
        tz_offset = loc.get("timezone_offset", 5.5)
        if hour_utc is not None:
            try:
                import pytz
                tz = pytz.timezone(loc["timezone"])
                # Build a UTC datetime for the representative date + hour
                dob_str = m.get("representative_date", "2000-01-01")
                dt_utc = datetime.strptime(
                    f"{dob_str} {int(hour_utc):02d}:00", "%Y-%m-%d %H:%M"
                ).replace(tzinfo=timezone.utc)
                dt_local = dt_utc.astimezone(tz)
                # e.g. "16:30 IST"  or "11:00 +0530"
                m["birth_time_local"] = dt_local.strftime("%H:%M %Z")
                m["birth_time_utc"] = f"{int(hour_utc):02d}:00 UTC"
            except Exception:
                # Fallback: manual offset
                local_h = (hour_utc + tz_offset) % 24
                h = int(local_h)
                mins = int((local_h - h) * 60)
                sign = "+" if tz_offset >= 0 else "-"
                m["birth_time_local"] = f"{h:02d}:{mins:02d} UTC{sign}{abs(tz_offset):.1f}"
                m["birth_time_utc"] = f"{int(hour_utc):02d}:00 UTC"


def _extract_dob(natal: Dict[str, Any]) -> Optional[str]:
    """Extract DOB string from the natal chart meta."""
    meta = natal.get("meta") or {}
    dob = meta.get("dob") or meta.get("date_of_birth") or meta.get("birth_date")

    if isinstance(dob, (date_type, datetime)):
        return dob.strftime("%Y-%m-%d") if hasattr(dob, "strftime") else str(dob)

    if isinstance(dob, str):
        # Try to normalize
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(dob.strip(), fmt).strftime("%Y-%m-%d")
            except (ValueError, AttributeError):
                continue
        return dob  # return as-is, search_dob_ranges will handle

    return None


def _compute_overall_score(
    dna: Dict[str, Any],
    filtered_matches: List[Dict[str, Any]],
    timing_result: Dict[str, Any],
) -> float:
    """Compute a blended overall score for the report (0-100)."""
    # Best match score (40% weight)
    best_match = 0.0
    if filtered_matches:
        best_match = max(
            m.get("final_score", m.get("combined_score", 0))
            for m in filtered_matches
        )

    # DNA quality: average of top dimension scores (30% weight)
    dna_scores = []
    for dim in ("emotional", "romantic", "commitment", "dharma", "darakaraka"):
        dim_data = dna.get(dim) or {}
        s = dim_data.get("score", 50)
        if isinstance(s, (int, float)):
            dna_scores.append(float(s))
    dna_avg = sum(dna_scores) / len(dna_scores) if dna_scores else 50.0

    # Timing score (30% weight)
    timing_score = float(timing_result.get("timing_score", 50)) if timing_result else 50.0

    overall = best_match * 0.40 + dna_avg * 0.30 + timing_score * 0.30
    return min(100, max(0, overall))


# ─────────────────────────────────────────────────────────────────────────────
# Sample profile generator
# ─────────────────────────────────────────────────────────────────────────────

def _generate_sample_profiles(
    dob_windows: List[Dict[str, Any]],
    simulated_matches: List[Dict[str, Any]],
    geo_result: Dict[str, Any],
    blueprint: Dict[str, Any],
    num_profiles: int = NUM_SAMPLE_PROFILES,
) -> List[Dict[str, Any]]:
    """Generate concrete example partner profiles with DOB, time, and location.

    Picks representative dates from DOB windows, assigns plausible birth
    times, and selects cities matching the geographic estimation.

    Returns
    -------
    list of dicts:
        {dob, birth_time, birth_time_label, city, state_or_country,
         lat, lon, direction, distance_category, combined_score,
         moon_sign, venus_sign, personality_hint}
    """
    profiles: List[Dict[str, Any]] = []

    # Direction & distance from geo engine
    primary_dir = geo_result.get("primary_direction", "East")
    dist_est = geo_result.get("distance_estimate") or {}
    dist_cat = dist_est.get("category", "same_country")

    # All directions sorted by score (for variety)
    dir_scores = geo_result.get("direction_scores") or {}
    sorted_dirs = sorted(dir_scores.items(), key=lambda x: x[1], reverse=True)
    if not sorted_dirs:
        sorted_dirs = [(primary_dir, 1.0)]

    # Collect candidate dates from simulated matches (best first)
    date_pool: List[Dict[str, Any]] = []
    for m in simulated_matches[:15]:
        date_pool.append(m)

    # Also add raw DOB windows not in simulated matches
    used_dates = {m.get("representative_date") for m in date_pool}
    for w in dob_windows:
        try:
            start = datetime.strptime(str(w["start_date"]), "%Y-%m-%d").date()
            end = datetime.strptime(str(w["end_date"]), "%Y-%m-%d").date()
            mid = start + (end - start) / 2
            mid_str = str(mid)
            if mid_str not in used_dates:
                date_pool.append({
                    "representative_date": mid_str,
                    "blueprint_score": w.get("blueprint_score", 0),
                    "combined_score": w.get("blueprint_score", 0),
                    "planet_signs": w.get("planet_signs", {}),
                })
                used_dates.add(mid_str)
        except Exception:
            continue

    if not date_pool:
        return []

    # Shuffle time labels for fallback (entries without simulation data)
    time_pool = list(SAMPLE_TIME_LABELS)
    random.shuffle(time_pool)

    # Build profiles
    for i in range(min(num_profiles, len(date_pool))):
        source = date_pool[i]
        dob = source.get("representative_date", "2000-01-01")

        # ── Use actual simulation birth_hour_utc + sim_geo when available ──
        sim_hour = source.get("birth_hour_utc")
        sim_geo = source.get("sim_geo")  # {"lat": ..., "lon": ...}

        if sim_hour is not None and sim_geo:
            # Convert UT hour to local (IST) time for display
            local_decimal = float(sim_hour) + _DEFAULT_TZ_OFFSET
            date_offset = 0
            if local_decimal >= 24:
                local_decimal -= 24
                date_offset = 1
            elif local_decimal < 0:
                local_decimal += 24
                date_offset = -1

            local_h = int(local_decimal)
            local_m = int((local_decimal - local_h) * 60)
            time_str = f"{local_h:02d}:{local_m:02d}"
            time_label = _hour_to_time_label(local_h)

            # Adjust DOB if local time crosses midnight
            if date_offset != 0:
                try:
                    dob_date = datetime.strptime(str(dob), "%Y-%m-%d").date()
                    dob_date += timedelta(days=date_offset)
                    dob = str(dob_date)
                except Exception:
                    pass

            # Use simulation geo for consistent chart reproduction
            profile_lat = sim_geo.get("lat", 28.6)
            profile_lon = sim_geo.get("lon", 77.2)

            # Use pre-attached city name if available (from global anchor)
            sim_city = sim_geo.get("city", "")
            if sim_city and sim_city != "User Location":
                city_name = sim_city
                state_name = ""  # Nominatim enrichment fills real country
            else:
                # Find nearest known city for display name
                city_tuple = _find_nearest_city(profile_lat, profile_lon)
                city_name = city_tuple[0]
                state_name = city_tuple[1]
            # Override lat/lon with exact sim_geo (critical for chart match)
            profile_lat = float(sim_geo["lat"])
            profile_lon = float(sim_geo["lon"])
        else:
            # Fallback: random time + city pool for non-simulation entries
            time_str, time_label = time_pool[i % len(time_pool)]
            profile_lat = None  # set below from city_tuple
            profile_lon = None
            city_name = None
            state_name = None

        # Cycle through top directions for variety
        dir_name = sorted_dirs[i % len(sorted_dirs)][0] if sorted_dirs else primary_dir

        # If no sim_geo, pick a city from the pool
        if profile_lat is None:
            dist_options = [dist_cat]
            if dist_cat in ("same_country", "same_state"):
                dist_options.append("same_state")
                dist_options.append("same_country")
            elif dist_cat == "foreign":
                dist_options.extend(["same_country", "foreign"])
            elif dist_cat == "same_city":
                dist_options.extend(["same_city", "same_state"])
            chosen_dist = dist_options[i % len(dist_options)]

            city_pool_dir = SAMPLE_CITIES.get(dir_name, SAMPLE_CITIES_DEFAULT)
            city_list = city_pool_dir.get(chosen_dist, city_pool_dir.get("same_country", []))
            if not city_list:
                city_list = SAMPLE_CITIES_DEFAULT.get("same_country", [])
            city_tuple = city_list[i % len(city_list)]
            city_name = city_tuple[0]
            state_name = city_tuple[1]
            profile_lat = city_tuple[2]
            profile_lon = city_tuple[3]
        chosen_dist = dist_cat  # keep for output

        # Planet sign info from the DOB window
        planet_signs = source.get("planet_signs") or {}
        moon_sign = planet_signs.get("Moon", "")
        venus_sign = planet_signs.get("Venus", "")

        # Personality hint from blueprint
        profile_text = (blueprint or {}).get("personality_profile", "")

        score = source.get("combined_score", source.get("blueprint_score", 0))
        # Raw 7-layer matching score (what the matching API would return)
        raw_matching = source.get("matching_score", 0)

        profiles.append({
            "profile_number": i + 1,
            "dob": dob,
            "birth_time": time_str,
            "birth_time_label": time_label,
            "city": city_name,
            "state_or_country": state_name,
            "lat": profile_lat,
            "lon": profile_lon,
            "direction": dir_name,
            "distance_category": chosen_dist,
            "combined_score": round(float(score), 1),
            "matching_score": round(float(raw_matching), 1),
            "moon_sign": moon_sign,
            "venus_sign": venus_sign,
            "personality_hint": profile_text[:150] if profile_text else "",
            "source": source.get("source", "brute_force"),
        })

    return profiles


def _build_summary(
    report: Dict[str, Any],
    dna: Dict[str, Any],
    blueprint: Dict[str, Any],
    timing_result: Dict[str, Any],
) -> str:
    """Build a human-readable summary paragraph."""
    parts: List[str] = []

    score = report.get("overall_score", 0)
    verdict = report.get("verdict", "Unknown")
    parts.append(f"Soul Partner Discovery Score: {score:.0f}/100 — {verdict}.")

    # Personality summary
    ps = dna.get("personality_summary", "")
    if ps:
        parts.append(f"Your relational profile: {ps}")

    # Blueprint highlights
    bp = blueprint or report.get("blueprint") or {}
    profile = bp.get("personality_profile", "")
    if profile:
        parts.append(f"Ideal partner: {profile[:200]}")

    # DOB windows
    dob_info = report.get("dob_windows") or {}
    window_count = dob_info.get("count", 0)
    if window_count:
        parts.append(f"Found {window_count} potential partner DOB windows.")

    # Top match
    top_matches = report.get("top_matches") or []
    if top_matches:
        best = top_matches[0]
        parts.append(
            f"Best match: combined score {best.get('final_score', best.get('combined_score', 0)):.0f}/100 "
            f"(matching: {best.get('matching_score', 0):.0f}, blueprint: {best.get('blueprint_score', 0):.0f})."
        )

    # Timing
    if timing_result:
        ts = timing_result.get("timing_score", 0)
        cw = timing_result.get("current_window")
        if cw:
            parts.append(
                f"Currently in {cw.get('planet')}-{cw.get('sub_planet')} planetary period "
                f"({cw.get('strength', 'moderate')} marriage activation). "
                f"Timing score: {ts:.0f}/100."
            )
        else:
            parts.append(f"Marriage timing score: {ts:.0f}/100.")

    # Geographic
    geo = report.get("geographic") or {}
    primary_dir = geo.get("primary_direction")
    if primary_dir:
        distance = (geo.get("distance_estimate") or {}).get("label", "")
        parts.append(
            f"Geographic indication: {primary_dir} direction. {distance}"
        )

    # Sample profiles
    samples = report.get("sample_profiles") or []
    if samples:
        parts.append(f"{len(samples)} sample partner profiles generated with specific DOBs, times, and locations.")

    return " ".join(parts)
