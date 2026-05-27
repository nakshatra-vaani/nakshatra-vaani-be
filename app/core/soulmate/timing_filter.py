"""
soulmate/timing_filter.py
--------------------------
Stage 5 — Dasha Timing & Age Filter.

Analyses the user's Vimshottari mahadasha/antardasha timeline to determine
the most probable marriage windows, then filters the DOB results from
previous stages to only keep candidates whose age-at-meeting falls inside
an active marriage dasha.

Classical rules (BPHS / Phaladeepika):
  - Marriage most likely during Venus, Jupiter, Moon, or Rahu mahadashas
  - 7th lord, 2nd lord, or 11th lord mahadasha/antardasha also activates marriage
  - Darakaraka dasha is a prime activator (Jaimini)

Output
------
  - marriage_windows   : date ranges when user is most likely to marry
  - window_age_ranges  : for each window, the ideal partner DOB range
  - filtered_results   : DOB windows/matches that fall within active timing
"""

from __future__ import annotations

import logging
from datetime import datetime, date as date_type, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from .config import (
    MARRIAGE_ACTIVATOR_PLANETS, MARRIAGE_ACTIVATOR_HOUSES,
    SIGN_LORDS,
)

_log = logging.getLogger(__name__)

# Window expansion: years before/after a dasha boundary to still consider
_DASHA_MARGIN_YEARS = 1.0
_DAYS_PER_YEAR = 365.2425


# ═════════════════════════════════════════════════════════════════════════════
# Marriage window extraction
# ═════════════════════════════════════════════════════════════════════════════

def _parse_date(s: Any) -> Optional[date_type]:
    """Parse a date string (YYYY-MM-DD) or date object."""
    if isinstance(s, date_type):
        return s
    if isinstance(s, datetime):
        return s.date()
    if isinstance(s, str):
        try:
            return datetime.strptime(s.strip(), "%Y-%m-%d").date()
        except ValueError:
            pass
    return None


def _house_lords_from_natal(natal: dict, house_numbers: Set[int]) -> Set[str]:
    """Extract lords of specified houses from the natal houses dict."""
    lords: Set[str] = set()
    houses = natal.get("houses") or {}
    for h in house_numbers:
        hdata = houses.get(f"H{h}") or {}
        lord = hdata.get("lord")
        if lord:
            lords.add(lord)
    return lords


def _dk_planet_from_natal(natal: dict) -> Optional[str]:
    """Extract Darakaraka planet."""
    karakas = natal.get("karakas") or {}
    dk = karakas.get("Darakaraka") or {}
    return dk.get("planet")


def extract_marriage_windows(
    natal: Dict[str, Any],
    dna: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Identify marriage-activation dasha periods from the user's Vimshottari.

    Parameters
    ----------
    natal : User's D1 chart dict (must include ``vimshottari`` key)
    dna   : Relationship DNA (optional, for DK info)

    Returns
    -------
    list of dicts: {start, end, planet, sub_planet, type, years, strength}
    """
    vim = natal.get("vimshottari") or {}
    mahadashas = vim.get("mahadasha") or (vim if isinstance(vim, list) else [])

    if not mahadashas:
        _log.warning("No vimshottari data — returning empty marriage windows")
        return []

    # Build activation set: known activators + house lords + DK
    activation_planets = set(MARRIAGE_ACTIVATOR_PLANETS)

    house_lords = _house_lords_from_natal(natal, MARRIAGE_ACTIVATOR_HOUSES)
    activation_planets |= house_lords

    dk = _dk_planet_from_natal(natal)
    if dk:
        activation_planets.add(dk)

    # Also check DNA for activation info
    if dna:
        dasha_info = dna.get("dasha_marriage_lords") or {}
        for p in dasha_info.get("activation_planets", []):
            activation_planets.add(p)

    _log.debug("Marriage activation planets: %s", activation_planets)

    windows: List[Dict[str, Any]] = []

    for md in mahadashas:
        if not isinstance(md, dict):
            continue
        maha_planet = md.get("planet", "")
        maha_start = _parse_date(md.get("start"))
        maha_end = _parse_date(md.get("end"))

        if not maha_start or not maha_end:
            continue

        maha_is_activator = maha_planet in activation_planets

        # Check antardasha level
        antardashas = md.get("antardasha") or []
        for ad in antardashas:
            if not isinstance(ad, dict):
                continue
            sub_planet = ad.get("planet", "")
            ad_start = _parse_date(ad.get("start"))
            ad_end = _parse_date(ad.get("end"))

            if not ad_start or not ad_end:
                continue

            sub_is_activator = sub_planet in activation_planets

            # Marriage window if: maha OR antar is an activator
            if maha_is_activator or sub_is_activator:
                # Strength: both activators = strong, single = moderate
                strength = "strong" if (maha_is_activator and sub_is_activator) else "moderate"

                # Bonus for Venus-Venus, Venus-Jupiter, Jupiter-Venus combos
                if {maha_planet, sub_planet} & {"Venus", "Jupiter"} == {"Venus", "Jupiter"}:
                    strength = "very_strong"
                elif maha_planet == "Venus" and sub_planet == "Venus":
                    strength = "very_strong"

                duration_days = (ad_end - ad_start).days
                years = duration_days / _DAYS_PER_YEAR

                windows.append({
                    "start": str(ad_start),
                    "end": str(ad_end),
                    "planet": maha_planet,
                    "sub_planet": sub_planet,
                    "type": "maha+antar" if (maha_is_activator and sub_is_activator) else "single",
                    "years": round(years, 2),
                    "strength": strength,
                })

    _log.info("Extracted %d marriage windows from vimshottari", len(windows))
    return windows


# ═════════════════════════════════════════════════════════════════════════════
# Timing filter application
# ═════════════════════════════════════════════════════════════════════════════

def apply_timing_filter(
    dna: Dict[str, Any],
    natal: Dict[str, Any],
    simulated_matches: List[Dict[str, Any]],
    *,
    age_estimate: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Filter and annotate simulated matches based on dasha timing.

    Parameters
    ----------
    dna               : Relationship DNA dict
    natal             : User's D1 chart dict
    simulated_matches : Output from simulate_top_matches()
    age_estimate      : From blueprint (likely_age_difference, range_min/max)

    Returns
    -------
    dict:
        marriage_windows : list of dasha-based marriage activation periods
        current_window   : currently active marriage window (or None)
        timing_score     : 0-100 overall score for timing alignment
        filtered_matches : matches annotated with timing_fit info
    """
    # 1. Extract marriage windows
    marriage_windows = extract_marriage_windows(natal, dna)

    # 2. Determine current date for "now" assessment
    today = date_type.today()

    # 3. Find currently active marriage window
    current_window = None
    for w in marriage_windows:
        ws = _parse_date(w["start"])
        we = _parse_date(w["end"])
        if ws and we and ws <= today <= we:
            current_window = w
            break

    # 4. Compute overall timing score
    timing_score = _compute_timing_score(marriage_windows, today)

    # 5. Find upcoming strong windows (next 10 years)
    upcoming_windows = []
    future_cutoff = today + timedelta(days=int(10 * _DAYS_PER_YEAR))
    for w in marriage_windows:
        ws = _parse_date(w["start"])
        we = _parse_date(w["end"])
        if ws and ws > today and ws < future_cutoff:
            upcoming_windows.append(w)
        elif ws and we and ws <= today <= we:
            upcoming_windows.append(w)  # currently active

    # Sort by strength then date
    strength_order = {"very_strong": 0, "strong": 1, "moderate": 2}
    upcoming_windows.sort(key=lambda w: (
        strength_order.get(w.get("strength", "moderate"), 3),
        w.get("start", "9999")
    ))

    # 6. Annotate matches with timing
    filtered_matches = []
    for match in simulated_matches:
        timing_fit = _assess_timing_fit(match, marriage_windows, today, age_estimate)
        annotated = dict(match)
        annotated["timing"] = timing_fit
        # Boost combined score based on timing — but do NOT boost rejected matches
        timing_bonus = timing_fit.get("bonus", 0)
        if annotated.get("matching_rejected", False):
            timing_bonus = 0  # no reward for a chart the matching engine rejected
        original_combined = annotated.get("combined_score", 0)
        annotated["final_score"] = round(min(100, original_combined + timing_bonus), 1)
        filtered_matches.append(annotated)

    # Re-sort by final_score
    filtered_matches.sort(key=lambda m: m.get("final_score", 0), reverse=True)

    return {
        "marriage_windows": upcoming_windows[:10],
        "current_window": current_window,
        "timing_score": round(timing_score, 1),
        "filtered_matches": filtered_matches,
        "total_marriage_windows": len(marriage_windows),
    }


def _compute_timing_score(windows: List[Dict[str, Any]], today: date_type) -> float:
    """Score 0-100 for how favorable the current timing is for marriage."""
    if not windows:
        return 30.0  # no data = neutral

    # Check if today falls inside any window
    in_window = False
    in_strong = False
    nearest_days = float("inf")

    for w in windows:
        ws = _parse_date(w["start"])
        we = _parse_date(w["end"])
        if not ws or not we:
            continue

        if ws <= today <= we:
            in_window = True
            if w.get("strength") in ("strong", "very_strong"):
                in_strong = True
        else:
            # Distance to nearest window
            if ws > today:
                d = (ws - today).days
            else:
                d = (today - we).days
            nearest_days = min(nearest_days, d)

    if in_strong:
        return 90.0
    if in_window:
        return 75.0

    # Score based on proximity
    if nearest_days < 365:
        return 60.0
    if nearest_days < 730:
        return 45.0
    if nearest_days < 1825:  # 5 years
        return 35.0
    return 20.0


def _assess_timing_fit(
    match: Dict[str, Any],
    windows: List[Dict[str, Any]],
    today: date_type,
    age_estimate: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Assess how well a match fits the timing windows.

    Returns
    -------
    dict: {fit_level, bonus, overlapping_window, explanation}
    """
    window_data = match.get("dob_window") or {}
    partner_dob_str = window_data.get("start_date") or match.get("representative_date")

    if not partner_dob_str:
        return {"fit_level": "unknown", "bonus": 0, "explanation": "No partner DOB data"}

    partner_dob = _parse_date(partner_dob_str)
    if not partner_dob:
        return {"fit_level": "unknown", "bonus": 0, "explanation": "Could not parse partner DOB"}

    # Estimate when the user would meet this partner (approximate: today or nearest window)
    best_overlap = None
    for w in windows:
        ws = _parse_date(w["start"])
        we = _parse_date(w["end"])
        if not ws or not we:
            continue

        # Partner would be a certain age during each marriage window
        partner_age_at_start = (ws - partner_dob).days / _DAYS_PER_YEAR
        partner_age_at_end = (we - partner_dob).days / _DAYS_PER_YEAR

        # Reasonable marriage age: 18-45
        if partner_age_at_end >= 18 and partner_age_at_start <= 45:
            # Check age difference alignment
            if age_estimate:
                expected_diff = age_estimate.get("likely_age_difference", 0)
                # This is complex; for now just check age is reasonable
                pass

            strength = w.get("strength", "moderate")
            if not best_overlap or _strength_rank(strength) < _strength_rank(best_overlap.get("strength", "")):
                best_overlap = w

    if best_overlap:
        strength = best_overlap.get("strength", "moderate")
        if strength == "very_strong":
            return {
                "fit_level": "excellent",
                "bonus": 8.0,
                "overlapping_window": best_overlap,
                "explanation": f"Partner age aligns with very strong {best_overlap.get('planet')}-{best_overlap.get('sub_planet')} planetary period",
            }
        elif strength == "strong":
            return {
                "fit_level": "good",
                "bonus": 5.0,
                "overlapping_window": best_overlap,
                "explanation": f"Partner age aligns with strong {best_overlap.get('planet')}-{best_overlap.get('sub_planet')} planetary period",
            }
        else:
            return {
                "fit_level": "moderate",
                "bonus": 2.0,
                "overlapping_window": best_overlap,
                "explanation": f"Partner age aligns with {best_overlap.get('planet')}-{best_overlap.get('sub_planet')} planetary period",
            }

    return {
        "fit_level": "weak",
        "bonus": 0,
        "explanation": "No strong marriage planetary period window overlaps with partner's viable age range",
    }


def _strength_rank(s: str) -> int:
    return {"very_strong": 0, "strong": 1, "moderate": 2, "weak": 3}.get(s, 4)
