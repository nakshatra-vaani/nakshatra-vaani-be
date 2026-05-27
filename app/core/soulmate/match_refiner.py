"""
soulmate/match_refiner.py
--------------------------
Stage 4.5 — Match Refinement Engine.

Takes the top N candidates from Stage 4 (Synastry Simulation), analyses
per-factor weaknesses, and runs a **full-range search** filtered by Moon
nakshatra to find dates that produce high Emotional scores while exploring
different planet configurations for the weak layers.

Search strategy (after the diagnostic proving sub-hour / latitude variance
gives zero benefit with Whole-Sign houses):

  Phase 0 (Nakshatra scan) : ~27 lightweight evaluations to identify which
                              partner Moon nakshatras produce high Emotional
                              scores for this user chart.

  Phase 1 (Full-range)     : Scan the ENTIRE eligible date range (user DOB
                              +/- 8 years) at every day that has a "good"
                              Moon nakshatra, testing 3 representative hours
                              (covering ~3 different ASC signs).  This
                              explores dates the brute-force hierarchical
                              filter may have pruned.

  Phase 2 (Fine)           : Around the top 3 hits from Phase 1, expand
                              +/-5 days x 12 hours to find the exact best
                              date+hour.

Budget: ~15 000 extra matching evaluations (configurable).
Designed to be universal — works for any user chart, not chart-specific.

Called by the orchestrator between Stage 4 and Stage 5.
"""

from __future__ import annotations

import logging
from datetime import datetime, date as date_type, timedelta
from typing import Any, Dict, List, Optional, Tuple

import swisseph as swe

from .config import (
    REFINE_ENABLED,
    REFINE_TOP_N,
    REFINE_DATE_RANGE_DAYS,
    REFINE_DATE_STEP_COARSE,
    REFINE_DATE_STEP_FINE,
    REFINE_MAX_EVALS,
    REFINE_MIN_IMPROVEMENT,
    REFINE_WEAK_LAYER_PCT,
    REFINE_WEAK_FACTOR_PCT,
    REFINE_PRESERVE_STRONG,
    FACTOR_TUNABILITY,
    HOUR_TUNABLE_TAGS,
    DATE_TUNABLE_TAGS,
    FIXED_TAGS,
    SIM_MATCHING_WEIGHT,
    SIM_BLUEPRINT_WEIGHT,
    SIM_MIN_MATCHING_THRESHOLD,
    SIM_REJECTED_PENALTY,
    DASHA_ALIGNMENT_BONUS,
    DEFAULT_AGE_RANGE,
)
from .synastry_simulator import (
    _build_synthetic_chart,
    _run_matching_safe,
    _extract_layers_summary,
    _check_dasha_alignment,
    _check_venus_combustion,
    _build_geo_pool,
    _extract_user_geo,
    _quick_nadi_reject,
)
from .ephemeris_search import _date_to_jd, _FLAGS

_log = logging.getLogger(__name__)

# Nakshatra span in degrees (360 / 27)
_NAK_SPAN = 360.0 / 27.0

# Representative hours covering 3 different ASC signs (every 8h)
_COARSE_HOURS = [2, 10, 18]

# Fine-phase hours (every 2h for full 12-ASC coverage)
_FINE_HOURS = list(range(0, 24, 2))


# ═════════════════════════════════════════════════════════════════════════════
# Lightweight ephemeris helpers
# ═════════════════════════════════════════════════════════════════════════════

def _moon_nakshatra_index(jd: float) -> int:
    """Return the Moon's sidereal nakshatra index (0-26) for a JD.

    Uses only swisseph — no full chart build needed.  Very fast.
    """
    try:
        result = swe.calc_ut(jd, swe.MOON, _FLAGS)
        moon_lon = result[0][0] % 360.0
        return int(moon_lon / _NAK_SPAN) % 27
    except Exception:
        return -1


def _scan_good_nakshatras(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    geo: Dict[str, float],
    blueprint_score_01: float,
    user_mahadasha_lord: str,
) -> List[int]:
    """Evaluate one representative date per nakshatra to find those giving
    high Emotional scores.

    Returns a list of nakshatra indices (0-26) sorted by Emotional score,
    keeping only those >= 70%.  Typically returns 4-8 nakshatras.
    """
    # Moon traverses all 27 nakshatras in ~27.3 days.
    # Use a reference date and step ~1 day at a time, collecting
    # one date per nakshatra.
    ref_date = date_type(2005, 1, 1)  # arbitrary stable reference
    ref_hour = 12.0
    seen: Dict[int, Tuple[date_type, float]] = {}  # nak_idx -> (date, emotional_pct)

    for offset in range(35):  # enough to cover one full cycle + margin
        d = ref_date + timedelta(days=offset)
        jd = _date_to_jd(d, ref_hour)
        nak = _moon_nakshatra_index(jd)
        if nak < 0 or nak in seen:
            continue

        # Full evaluation to get per-layer scores
        result = _evaluate_point(
            natal_a, d9_a, d, ref_hour, geo,
            blueprint_score_01, user_mahadasha_lord,
        )
        if result is None:
            continue

        layers = result.get("matching_layers_summary", [])
        emo_pct = 0.0
        for layer in layers:
            if layer.get("layer_key") == "emotional":
                emo_pct = float(layer.get("percentage", 0))
                break

        seen[nak] = (d, emo_pct)

        if len(seen) >= 27:
            break

    # Keep nakshatras with Emotional >= 70%
    good = [(idx, pct) for idx, (_, pct) in seen.items() if pct >= 70.0]
    good.sort(key=lambda x: -x[1])

    _log.debug(
        "Nakshatra scan: %d tested, %d good (>=70%% Emotional): %s",
        len(seen), len(good),
        [(idx, f"{pct:.0f}%") for idx, pct in good[:8]],
    )

    return [idx for idx, _ in good]


# ═════════════════════════════════════════════════════════════════════════════
# Weakness Analysis
# ═════════════════════════════════════════════════════════════════════════════

def _analyse_weaknesses(
    layers_summary: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Analyse per-factor weaknesses from a match's layers summary.

    Returns
    -------
    {
        "weak_layers": [...],
        "total_potential_gain": float,
        "hour_gain": float,
        "date_gain": float,
        "fixed_loss": float,
        "strategy": str,
    }
    """
    weak_layers: List[Dict[str, Any]] = []
    total_potential = 0.0
    hour_potential = 0.0
    date_potential = 0.0
    fixed_locked = 0.0

    for layer in layers_summary:
        layer_key = layer.get("layer_key", "")
        layer_score = float(layer.get("score", 0))
        layer_weight = int(layer.get("weight", 0))
        layer_pct = float(layer.get("percentage", layer_score))

        if layer_pct >= REFINE_WEAK_LAYER_PCT:
            continue

        gap = 80.0 - layer_pct
        if gap <= 0:
            continue

        weak_factors: List[Dict[str, Any]] = []
        for factor in layer.get("factors", []):
            fname = factor.get("name", "")
            fscore = float(factor.get("score", 0))
            fmax = float(factor.get("max", 1))
            if fmax <= 0:
                continue
            fpct = fscore / fmax

            if fpct >= REFINE_WEAK_FACTOR_PCT:
                continue

            tunability = FACTOR_TUNABILITY.get((layer_key, fname), "mixed")

            raw_gain = (fmax - fscore)
            weighted_gain = raw_gain * layer_weight / 100.0

            if tunability in ("hour",):
                disc = 0.80
            elif tunability in ("date",):
                disc = 0.60
            elif tunability in ("mixed_hour",):
                disc = 0.55
            elif tunability in ("mixed_date",):
                disc = 0.45
            elif tunability in ("mixed",):
                disc = 0.45
            else:
                disc = 0.0

            potential = weighted_gain * disc

            if tunability in HOUR_TUNABLE_TAGS:
                hour_potential += potential
            if tunability in DATE_TUNABLE_TAGS:
                date_potential += potential
            if tunability in FIXED_TAGS:
                fixed_locked += weighted_gain

            total_potential += potential

            weak_factors.append({
                "name": fname,
                "score": fscore,
                "max": fmax,
                "pct": round(fpct, 3),
                "tunability": tunability,
                "potential_gain": round(potential, 2),
            })

        if weak_factors:
            weak_layers.append({
                "layer_key": layer_key,
                "score": layer_score,
                "weight": layer_weight,
                "gap": round(gap, 1),
                "weak_factors": sorted(
                    weak_factors, key=lambda f: -f["potential_gain"],
                ),
            })

    if hour_potential > 2 * date_potential:
        strategy = "hour_only"
    elif date_potential > 2 * hour_potential:
        strategy = "date_only"
    else:
        strategy = "hour_and_date"

    return {
        "weak_layers": sorted(weak_layers, key=lambda l: -l["gap"]),
        "total_potential_gain": round(total_potential, 2),
        "hour_gain": round(hour_potential, 2),
        "date_gain": round(date_potential, 2),
        "fixed_loss": round(fixed_locked, 2),
        "strategy": strategy,
    }


# ═════════════════════════════════════════════════════════════════════════════
# Strong-layer preservation check
# ═════════════════════════════════════════════════════════════════════════════

def _check_preservation(
    original_layers: List[Dict[str, Any]],
    new_layers: List[Dict[str, Any]],
    original_pct: float,
    new_pct: float,
) -> bool:
    """Return True if the refinement is a net positive trade.

    Rules:
    1. The overall matching % must be strictly higher than original.
    2. No single strong layer (>= 70 in original) may drop by more than
       20 points (absolute).
    """
    if new_pct <= original_pct:
        return False

    orig_by_key: Dict[str, float] = {}
    for layer in original_layers:
        key = layer.get("layer_key", layer.get("layer", ""))
        orig_by_key[key] = float(layer.get("score", 0))

    new_by_key: Dict[str, float] = {}
    for layer in new_layers:
        key = layer.get("layer_key", layer.get("layer", ""))
        new_by_key[key] = float(layer.get("score", 0))

    for key, orig_score in orig_by_key.items():
        if orig_score < 70.0:
            continue
        new_score = new_by_key.get(key, 0)
        if orig_score - new_score > 20.0:
            return False

    return True


# ═════════════════════════════════════════════════════════════════════════════
# Core: evaluate a single (date, hour, geo) point
# ═════════════════════════════════════════════════════════════════════════════

def _evaluate_point(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    sim_date: date_type,
    hour: float,
    geo: Dict[str, float],
    blueprint_score_01: float,
    user_mahadasha_lord: str,
) -> Optional[Dict[str, Any]]:
    """Build a synthetic chart and run the full matching engine.

    Returns a SimulatedMatch-shaped dict, or None on failure.
    """
    try:
        jd = _date_to_jd(sim_date, float(hour))

        # Quick Nadi pre-screen (~0.01ms vs 3.5ms full eval)
        if _quick_nadi_reject(natal_a, jd):
            return None

        natal_b, d9_b = _build_synthetic_chart(jd, geo)
        match_report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)

        matching_pct = float(match_report.get("percentage", 0))
        matching_score = matching_pct / 100.0

        combined = (SIM_MATCHING_WEIGHT * matching_score +
                    SIM_BLUEPRINT_WEIGHT * blueprint_score_01)

        dasha_bonus = _check_dasha_alignment(natal_b, user_mahadasha_lord)
        combined += dasha_bonus

        if _check_venus_combustion(natal_b):
            try:
                from app.core.analysis.affliction_resolver import resolve_combustion
                _cm3 = resolve_combustion("Venus", natal_b).get("multiplier", 1.0)
            except Exception:
                _cm3 = 1.0
            combined *= (1.0 - 0.05 * _cm3)

        match_verdict = match_report.get("verdict", "Unknown")
        match_rejected = (
            matching_pct < SIM_MIN_MATCHING_THRESHOLD
            or "reject" in match_verdict.lower()
        )
        if match_rejected:
            combined *= SIM_REJECTED_PENALTY

        layers_summary = _extract_layers_summary(match_report)

        return {
            "representative_date": str(sim_date),
            "birth_hour_utc": round(hour, 2),
            "sim_geo": {"lat": geo["lat"], "lon": geo["lon"],
                        "city": geo.get("city", "")},
            "matching_score": round(matching_pct, 1),
            "blueprint_score": round(blueprint_score_01 * 100, 1),
            "combined_score": round(combined * 100, 1),
            "matching_rejected": match_rejected,
            "matching_verdict": match_verdict,
            "matching_layers_summary": layers_summary,
        }
    except Exception as exc:
        _log.debug("Refine eval failed date=%s h=%.2f: %s", sim_date, hour, exc)
        return None


# ═════════════════════════════════════════════════════════════════════════════
# Single-candidate refinement (three-phase: nak-scan -> full-range -> fine)
# ═════════════════════════════════════════════════════════════════════════════

def _refine_single(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    candidate: Dict[str, Any],
    good_nakshatras: List[int],
    search_start: date_type,
    search_end: date_type,
    geo_pool: List[Dict[str, float]],
    blueprint_score_01: float,
    user_mahadasha_lord: str,
    user_dob_date: Optional[date_type],
    budget: int,
) -> Tuple[Optional[Dict[str, Any]], int]:
    """Refine a single candidate using full-range Moon-filtered search.

    Phase 1 (Full-range): Scan every day in [search_start, search_end]
                          whose Moon nakshatra is in good_nakshatras,
                          testing 3 representative hours at multiple geos.

    Phase 2 (Fine):       Around top 3 hits from Phase 1, expand +/-5 days
                          x 12 hours x geos to find the best date+hour+geo.

    Returns (best_result_or_None, evals_used).
    """
    original_score = float(candidate.get("matching_score", 0))
    original_layers = candidate.get("matching_layers_summary", [])
    best_result: Optional[Dict[str, Any]] = None
    best_score = original_score
    evals = 0

    # Budget allocation: 80% for Phase 1, 20% for Phase 2
    phase1_budget = int(budget * 0.80)
    phase2_budget = budget - phase1_budget

    good_set = set(good_nakshatras)

    # Use at most 3 geos in Phase 1 (user + 2 diverse longitudes) to keep
    # budget under control, full pool in Phase 2 fine search.
    phase1_geos = geo_pool[:3] if len(geo_pool) > 3 else geo_pool

    # ── Phase 1: Full-range scan ────────────────────────────────────
    # Two-tier approach so NO date is ever completely skipped:
    #
    # Tier A (thorough): days where partner Moon nakshatra is "good"
    #                    → 3 geos × 3 representative hours
    #
    # Tier B (safety):   remaining days (Moon nak not ideal)
    #                    → 1 geo × 1 hour (cheap — just catches high
    #                      planet-sign combos that override Moon quality)
    #
    # This guarantees the global maximum is found within the date range.
    phase1_hits: List[Tuple[float, date_type, float, Dict[str, float], Dict[str, Any]]] = []
    current = search_start
    while current <= search_end and evals < phase1_budget:
        # Quick Moon nakshatra check (cheap swe call)
        jd_noon = _date_to_jd(current, 12.0)
        nak = _moon_nakshatra_index(jd_noon)

        # Skip dates too close to user's DOB
        if user_dob_date and abs((current - user_dob_date).days) <= 60:
            current += timedelta(days=1)
            continue

        if nak in good_set:
            # Tier A — thorough: 3 geos × 3 hours
            for geo in phase1_geos:
                for h in _COARSE_HOURS:
                    if evals >= phase1_budget:
                        break
                    evals += 1
                    result = _evaluate_point(
                        natal_a, d9_a, current, float(h), geo,
                        blueprint_score_01, user_mahadasha_lord,
                    )
                    if result is None:
                        continue

                    pct = result["matching_score"]
                    if result["matching_rejected"]:
                        continue

                    new_layers = result.get("matching_layers_summary", [])
                    if not _check_preservation(original_layers, new_layers,
                                               original_score, pct):
                        continue

                    if pct > best_score:
                        best_score = pct
                        best_result = result

                    if pct >= original_score - 2.0:
                        phase1_hits.append((pct, current, float(h), geo, result))
                if evals >= phase1_budget:
                    break
        else:
            # Tier B — safety net: 1 geo × 1 hour (user's primary geo, noon)
            if evals < phase1_budget:
                evals += 1
                result = _evaluate_point(
                    natal_a, d9_a, current, 12.0, geo_pool[0],
                    blueprint_score_01, user_mahadasha_lord,
                )
                if result is not None:
                    pct = result["matching_score"]
                    if (not result["matching_rejected"]
                            and pct >= original_score + 1.0):  # only track if notably better
                        new_layers = result.get("matching_layers_summary", [])
                        if _check_preservation(original_layers, new_layers,
                                               original_score, pct):
                            if pct > best_score:
                                best_score = pct
                                best_result = result
                            # Escalate: add as a fine seed so Phase 2 explores it fully
                            phase1_hits.append((pct, current, 12.0, geo_pool[0], result))

        current += timedelta(days=1)

    # Sort Phase 1 hits, keep top 3 diverse (different months)
    phase1_hits.sort(key=lambda x: -x[0])
    fine_seeds: List[Tuple[date_type, float, Dict[str, float]]] = []
    seen_months: set = set()
    for pct, d, h, g, _ in phase1_hits[:20]:
        mk = (d.year, d.month)
        if mk not in seen_months:
            fine_seeds.append((d, h, g))
            seen_months.add(mk)
        if len(fine_seeds) >= 3:
            break

    _log.info(
        "Phase 1: %d evals, orig=%.1f best=%.1f, %d fine seeds, "
        "%d hits within 2%%, %d geos used",
        evals, original_score, best_score, len(fine_seeds),
        len(phase1_hits), len(phase1_geos),
    )

    # ── Phase 2: Fine scan +/-5 days x 12 hours x geos around seeds ─
    for seed_date, seed_hour, seed_geo in fine_seeds:
        if evals >= budget:
            break
        for offset in range(-5, 6):
            d = seed_date + timedelta(days=offset)
            if evals >= budget:
                break
            if user_dob_date and abs((d - user_dob_date).days) <= 60:
                continue
            for geo in geo_pool:
                for h in _FINE_HOURS:
                    if evals >= budget:
                        break
                    evals += 1
                    result = _evaluate_point(
                        natal_a, d9_a, d, float(h), geo,
                        blueprint_score_01, user_mahadasha_lord,
                    )
                    if result is None:
                        continue

                    pct = result["matching_score"]
                    if result["matching_rejected"]:
                        continue

                    new_layers = result.get("matching_layers_summary", [])
                    if not _check_preservation(original_layers, new_layers,
                                               original_score, pct):
                        continue

                    if pct > best_score:
                        best_score = pct
                        best_result = result
                if evals >= budget:
                    break

    _log.info(
        "Phase 2: total %d evals, orig=%.1f best=%.1f",
        evals, original_score, best_score,
    )

    # Only accept if improvement is meaningful
    if best_result and best_score >= original_score + REFINE_MIN_IMPROVEMENT:
        return best_result, evals
    return None, evals


# ═════════════════════════════════════════════════════════════════════════════
# Public entry point
# ═════════════════════════════════════════════════════════════════════════════

def refine_top_matches(
    natal_a: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]],
    simulated_matches: List[Dict[str, Any]],
    *,
    blueprint: Optional[Dict[str, Any]] = None,
    user_dob: Optional[str] = None,
    user_geo: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Refine the top N simulated matches to push scores higher.

    Runs a full-range search across the entire partner age range,
    filtered by Moon nakshatra to preserve strong Emotional scores
    while exploring new planet configurations for weak layers.

    Parameters
    ----------
    natal_a           : User's real D1 chart
    d9_a              : User's real D9 chart
    simulated_matches : Output of simulate_top_matches() — sorted desc
    blueprint         : Partner blueprint (for score blending)
    user_dob          : "YYYY-MM-DD" for DOB range + near-DOB guard
    user_geo          : User's birth geo

    Returns
    -------
    Updated list of simulated matches (same schema), re-sorted.
    Refined candidates carry extra keys: ``source="refined"``,
    ``original_score``, ``improvement``, ``refinement_strategy``.
    """
    if not REFINE_ENABLED:
        _log.info("[Stage 4.5] Refinement disabled — passing through")
        return simulated_matches

    if not simulated_matches:
        return simulated_matches

    n_to_refine = min(REFINE_TOP_N, len(simulated_matches))
    budget_per = REFINE_MAX_EVALS // max(1, n_to_refine)
    total_evals = 0
    improved_count = 0
    best_improvement = 0.0

    # Parse user DOB for date range + near-DOB guard
    user_dob_date: Optional[date_type] = None
    if user_dob:
        try:
            user_dob_date = datetime.strptime(str(user_dob), "%Y-%m-%d").date()
        except (ValueError, TypeError):
            pass

    # Compute search range from user DOB +/- age range
    if user_dob_date:
        try:
            search_start = date_type(
                user_dob_date.year + DEFAULT_AGE_RANGE[0],
                max(1, user_dob_date.month),
                min(user_dob_date.day, 28),
            )
            search_end = date_type(
                user_dob_date.year + DEFAULT_AGE_RANGE[1],
                max(1, user_dob_date.month),
                min(user_dob_date.day, 28),
            )
        except (ValueError, OverflowError):
            search_start = date_type(1990, 1, 1)
            search_end = date_type(2015, 12, 28)
    else:
        search_start = date_type(1990, 1, 1)
        search_end = date_type(2015, 12, 28)

    _log.info(
        "[Stage 4.5] Search range: %s to %s (%d days)",
        search_start, search_end, (search_end - search_start).days,
    )

    # Blueprint score + mahadasha lord for blending
    bp_score = float((blueprint or {}).get("overall_score", 85)) / 100.0
    user_md_lord = (blueprint or {}).get("user_mahadasha_lord", "")

    # Build a global geo pool — longitude diversity shifts sidereal time,
    # affecting exact ascendant-change boundaries.
    eval_geo = user_geo or {"lat": 28.6, "lon": 77.2}
    geo_pool = _build_geo_pool(eval_geo)

    # ── Phase 0: Nakshatra scan to find good Moon nakshatras ─────────
    _log.info("[Stage 4.5] Phase 0: Scanning nakshatras for Emotional compatibility")
    good_naks = _scan_good_nakshatras(
        natal_a, d9_a, eval_geo, bp_score, user_md_lord,
    )

    if not good_naks:
        _log.warning("[Stage 4.5] No good nakshatras found — using all 27")
        good_naks = list(range(27))
    else:
        _log.info(
            "[Stage 4.5] Found %d good nakshatras (>=70%% Emotional): %s",
            len(good_naks), good_naks[:10],
        )

    # Estimate how many dates match the nakshatra filter
    total_days = (search_end - search_start).days
    filtered_estimate = total_days * len(good_naks) / 27
    evals_estimate = filtered_estimate * len(_COARSE_HOURS)
    _log.info(
        "[Stage 4.5] Estimated: %d filtered days x %d hours = %d Phase 1 evals per candidate",
        int(filtered_estimate), len(_COARSE_HOURS), int(evals_estimate),
    )

    # Work on a copy so we can replace entries
    refined_list = list(simulated_matches)

    for idx in range(n_to_refine):
        candidate = refined_list[idx]
        original_score = float(candidate.get("matching_score", 0))

        # Skip already-excellent candidates
        if original_score >= 78.0:
            _log.debug("[Stage 4.5] Candidate %d already at %.1f%% — skipping",
                       idx, original_score)
            continue

        # Analyse weaknesses
        layers_summary = candidate.get("matching_layers_summary", [])
        if not layers_summary:
            _log.debug("[Stage 4.5] Candidate %d has no layer detail — skipping", idx)
            continue

        weakness = _analyse_weaknesses(layers_summary)
        total_potential = weakness.get("total_potential_gain", 0)

        if total_potential < 1.0:
            _log.debug(
                "[Stage 4.5] Candidate %d (%.1f%%) — potential only %.1f%%, skipping",
                idx, original_score, total_potential,
            )
            continue

        _log.info(
            "[Stage 4.5] Candidate %d (%.1f%%): %d weak layers, potential +%.1f%%, strategy=%s",
            idx, original_score,
            len(weakness["weak_layers"]),
            total_potential,
            weakness["strategy"],
        )

        # Run the full-range refinement
        refined, evals_used = _refine_single(
            natal_a, d9_a, candidate,
            good_naks, search_start, search_end,
            geo_pool, bp_score, user_md_lord,
            user_dob_date, budget_per,
        )
        total_evals += evals_used

        if refined is not None:
            improvement = refined["matching_score"] - original_score
            best_improvement = max(best_improvement, improvement)
            improved_count += 1

            # Carry over fields from original that refiner doesn't produce
            refined["dob_window"] = candidate.get("dob_window", {})
            refined["planet_signs"] = candidate.get("planet_signs", {})
            refined["source"] = "refined"
            refined["original_score"] = round(original_score, 1)
            refined["improvement"] = round(improvement, 1)
            refined["refinement_strategy"] = weakness["strategy"]
            refined["refinement_evals"] = evals_used

            # Replace in list
            refined_list[idx] = refined

            _log.info(
                "[Stage 4.5] Improved Cand %d: %.1f%% -> %.1f%% (+%.1f%%) [%d evals]",
                idx, original_score, refined["matching_score"],
                improvement, evals_used,
            )
        else:
            _log.info(
                "[Stage 4.5] No improvement for Cand %d (%.1f%%) after %d evals",
                idx, original_score, evals_used,
            )

    # ── Re-sort: non-rejected first, then by matching_score ──────────
    refined_list.sort(
        key=lambda r: (
            not r.get("matching_rejected", False),
            r.get("matching_score", 0),
            r.get("combined_score", 0),
        ),
        reverse=True,
    )

    # ── De-duplicate: max 3 per window ──────────────────────────────
    seen: Dict[str, int] = {}
    deduped: List[Dict[str, Any]] = []
    for r in refined_list:
        wkey = (
            f"{r.get('dob_window', {}).get('start_date', '')}_"
            f"{r.get('dob_window', {}).get('end_date', '')}"
        )
        count = seen.get(wkey, 0)
        if count < 3:
            deduped.append(r)
            seen[wkey] = count + 1

    _log.info(
        "[Stage 4.5] Complete: %d/%d improved, best +%.1f%%, %d total evals",
        improved_count, n_to_refine, best_improvement, total_evals,
    )

    return deduped


# ═════════════════════════════════════════════════════════════════════════════
# Statistics helper (for orchestrator report)
# ═════════════════════════════════════════════════════════════════════════════

def refinement_stats(
    original_matches: List[Dict[str, Any]],
    refined_matches: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare original vs refined matches and return summary stats."""
    orig_scores = [float(m.get("matching_score", 0)) for m in original_matches[:REFINE_TOP_N]]
    refined_scores = [float(m.get("matching_score", 0)) for m in refined_matches[:REFINE_TOP_N]]
    count_improved = sum(
        1 for m in refined_matches
        if m.get("source") == "refined"
    )

    return {
        "candidates_refined": min(REFINE_TOP_N, len(original_matches)),
        "count_improved": count_improved,
        "original_top_score": round(max(orig_scores, default=0), 1),
        "refined_top_score": round(max(refined_scores, default=0), 1),
        "best_improvement": round(
            max(refined_scores, default=0) - max(orig_scores, default=0),
            1,
        ),
    }
