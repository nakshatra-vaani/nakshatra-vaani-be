"""
transit_scorer.py
-----------------
Scores a calendar day (or a range of days) against a natal chart using:

  1. SAV bindu count for each transit planet's sign          (0-8  → weight 35%)
  2. Transit planet strength (dignity, combust, retro)       (0-100 → weight 25%)
  3. Transit ↔ natal aspects                                 (count / nature → weight 25%)
  4. Active Vimshottari dasha/antardasha boost               (0-20  → weight 15%)

Reuses (no code duplication):
  planet_calculator.calculate_planets()   - transit positions
  derived_params.add_details()            - rashi / nakshatra for transit planets
  aspects_analyzer.find_aspects()         - transit↔natal aspects
  strength_calculator.calc_strength()     - transit planet dignity score
  ashtakavarga.compute_ashtakavarga()     - SAV/BAV (computed once from natal)
  vimshottari.MAHADASHA_YEARS / MAHA_SEQUENCE - dasha weight

Public API
----------
    score_transit_day(natal_planets, natal_houses, transit_jd, natal_sav, vimshottari_data, birth_dt)
        → DayScore dict

    score_transit_range(natal_planets, natal_houses, start_jd, end_jd, natal_sav,
                        vimshottari_data, birth_dt, step_days=1)
        → list[DayScore]

    get_natal_sav(natal_planets, natal_houses)
        → ashtakavarga result dict  (convenience; call once, pass to score_*)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta, date
from typing import Any, Dict, List, Optional, Union

import swisseph as swe

from app.core.calculators import planet_calculator, derived_params
from app.core.analysis import strength_calculator
from app.core.analysis.ashtakavarga import (
    compute_ashtakavarga,
    compute_reduced_ashtakavarga,
    sign_name_to_idx,
    CLASSICAL_PLANETS,
)
from app.core.analysis.vimshottari import MAHADASHA_YEARS, MAHA_SEQUENCE

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Weight constants — 8 components, must sum to 1.0
# ---------------------------------------------------------------------------
# Classical sources that each component implements:
#   Parashara BPHS ch.28   → W_GOCHAR (Moon-based transit favorability + Vedha)
#   Parashara BPHS         → W_SAV, W_BAV (Ashtakavarga); W_LORD (Gochar Phala lagna)
#   Mantreswara ch.5       → W_TARA (9-Tara Bala from natal Moon nakshatra)
#   General Vedic practice → W_STRENGTH (Shadbala-lite + Chesta Bala)
#                            W_ASPECT   (Parashara drishti, orb-decay)
#                            W_DASHA    (Vimshottari alignment)
W_SAV       = 0.13   # SAV overall bindu support for transit sign (Parashara Ashtakavarga)
W_BAV       = 0.09   # per-planet BAV bindu for transit sign (Bhinnashtakavarga)
W_GOCHAR    = 0.18   # Moon-based Gochar Phala with Vedha obstruction (BPHS ch.28)
W_STRENGTH  = 0.12   # transit planet dignity + Chesta Bala (resolver-enriched)
W_ASPECT    = 0.12   # transit↔natal aspect quality (Parashara drishti, orb-decay)
W_DASHA     = 0.14   # active Vimshottari dasha/antardasha alignment
W_TARA      = 0.09   # 9-Tara Bala from natal Moon nakshatra (Mantreswara Phaladeepika)
W_LORD      = 0.06   # chart-specific functional lordship (trikona/dusthana/lagna)
W_HIT       = 0.07   # exact degree hit: transit planet within 2° of natal planet (1.00 total)

# Normalisation bases
BAV_MAX  = 8.0    # max bindus per sign per planet in BAV
SAV_NORM = 56.0   # max SAV total per sign (7 planets × 8)

# Classical single-sign lords (Parashara) — no outer planets, no nodes.
# Used by _transit_lord_score without importing strength_calculator.
_SIGN_LORDS = {
    "Aries": "Mars",     "Taurus": "Venus",   "Gemini": "Mercury",
    "Cancer": "Moon",    "Leo": "Sun",         "Virgo": "Mercury",
    "Libra": "Venus",    "Scorpio": "Mars",    "Sagittarius": "Jupiter",
    "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}

# Classical Vedic aspect angles per planet (mirrors aspects_analyzer).
# Kept local so _aspect_score never relies on T_-prefix fallback.
_TRANSIT_ASPECT_DEGREES = {
    "Sun":     [180],
    "Moon":    [180],
    "Mercury": [180],
    "Venus":   [180],
    "Mars":    [90, 180, 210],
    "Jupiter": [120, 180, 240],
    "Saturn":  [60, 180, 270],
    "Rahu":    [120, 180, 240],
    "Ketu":    [120, 180, 240],
}

# ---------------------------------------------------------------------------
# Gochar Phala: favorable house positions from natal Moon (BPHS ch.28)
# ---------------------------------------------------------------------------
_GOCHAR_FAVORABLE: Dict[str, set] = {
    "Sun":     {3, 6, 10, 11},
    "Moon":    {1, 3, 6, 7, 10, 11},
    "Mars":    {3, 6, 11},
    "Mercury": {2, 4, 6, 8, 10, 11},
    "Jupiter": {2, 5, 7, 9, 11},
    "Venus":   {1, 2, 3, 4, 5, 8, 9, 11, 12},
    "Saturn":  {3, 6, 11},
    "Rahu":    {3, 6, 10, 11},
    "Ketu":    {3, 6, 11},
}

# Vedha (obstruction) pairs: planet → {favorable_house: vedha_house}.
# If a second transiting planet is in the Vedha sign the favorable
# result is cancelled (BPHS / Muhurta Chintamani).
_VEDHA_PAIRS: Dict[str, Dict[int, int]] = {
    "Sun":     {3: 9,  6: 12, 10: 4, 11: 5},
    "Moon":    {1: 5,  3: 9,  6: 12, 7: 2,  10: 4, 11: 8},
    "Mars":    {3: 12, 6: 9,  11: 5},
    "Mercury": {2: 5,  4: 3,  6: 9,  8: 1,  10: 8, 11: 12},
    "Jupiter": {2: 12, 5: 4,  7: 3,  9: 10, 11: 8},
    "Venus":   {1: 8,  2: 7,  3: 1,  4: 10, 5: 9,  8: 5,  9: 11, 11: 6, 12: 3},
    "Saturn":  {3: 12, 6: 9,  11: 5},
    "Rahu":    {3: 12, 6: 9,  10: 4, 11: 5},
    "Ketu":    {3: 12, 6: 9,  11: 5},
}

# ---------------------------------------------------------------------------
# 9-Tara Bala scores (0-indexed: 0=Janma … 8=Parama Mitra)
# Sources: Mantreswara Phaladeepika ch.5, BPHS Tara chapter
# ---------------------------------------------------------------------------
_ZODIAC_12 = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
# Tara 1-Janma(mixed) 2-Sampat(good) 3-Vipat(bad) 4-Kshema(good)
# 5-Pratyak(obstacle) 6-Sadhana(good) 7-Naidhana(danger) 8-Mitra(good) 9-ParamaMitra(best)
_TARA_SCORES = [40, 80, 10, 75, 20, 70, 5, 80, 95]   # index 0-8


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _jd_to_date(jd: float) -> date:
    """Convert Julian Day number to calendar date."""
    y, m, d_, _ = swe.revjul(jd)
    return date(int(y), int(m), int(d_))


def _date_to_jd(d: Union[date, datetime, str]) -> float:
    """Convert calendar date / datetime / ISO string to Julian Day."""
    if isinstance(d, str):
        d = datetime.fromisoformat(d.split("T")[0]).date()
    if isinstance(d, datetime):
        d = d.date()
    return swe.julday(d.year, d.month, d.day, 0.0)


def _lagna_sign(natal_houses: dict) -> Optional[str]:
    h1 = (natal_houses or {}).get("H1", {})
    if isinstance(h1, dict):
        return h1.get("sign") or h1.get("rashi")
    return None


def _find_active_dasha(vimshottari_data: Optional[list], target_date: date) -> Dict[str, Optional[str]]:
    """
    Return the active maha, antardasha, and pratyantardasha planets on ``target_date``.
    vimshottari_data: list of mahadasha dicts (from generate_vimshottari_from_components).
    """
    result = {"maha": None, "antar": None, "pratyantar": None}
    if not vimshottari_data:
        return result
    for maha in vimshottari_data:
        try:
            ms = date.fromisoformat(str(maha["start"])[:10])
            me = date.fromisoformat(str(maha["end"])[:10])
        except Exception:
            continue
        if ms <= target_date <= me:
            result["maha"] = maha["planet"]
            for antar in (maha.get("antardasha") or []):
                try:
                    as_ = date.fromisoformat(str(antar["start"])[:10])
                    ae  = date.fromisoformat(str(antar["end"])[:10])
                except Exception:
                    continue
                if as_ <= target_date <= ae:
                    result["antar"] = antar["planet"]
                    # Pratyantardasha lookup (3rd level)
                    for prat in (antar.get("pratyantardasha") or []):
                        try:
                            ps = date.fromisoformat(str(prat["start"])[:10])
                            pe = date.fromisoformat(str(prat["end"])[:10])
                        except Exception:
                            continue
                        if ps <= target_date <= pe:
                            result["pratyantar"] = prat["planet"]
                            break
                    break
            break
    return result


def _dasha_boost(transit_planet: str, active_dasha: Dict[str, Optional[str]],
                  natal_planets: Optional[dict] = None) -> int:
    """
    0-20 bonus if transit planet is the maha, antardasha, or pratyantardasha lord.
    Maha lord = +20, Antar lord = +12, Pratyantar lord = +6, cap at +20.

    Dasha lord natal strength modifier: if the mahadasha lord is natally strong
    (strength >= 65) the boost is amplified by 25%; if weak (< 35), reduced by 25%.
    """
    boost = 0
    if active_dasha.get("maha") == transit_planet:
        boost = max(boost, 20)
    if active_dasha.get("antar") == transit_planet:
        boost = max(boost, 12)
    if active_dasha.get("pratyantar") == transit_planet:
        boost = max(boost, 6)

    # Natal strength modifier for dasha lord (BPHS: strong dasha lord amplifies transit)
    if boost > 0 and natal_planets and active_dasha.get("maha") == transit_planet:
        maha_lord = active_dasha.get("maha", "")
        nd = natal_planets.get(maha_lord) or {}
        natal_str = nd.get("strength") or nd.get("shadbala_score") or 50
        if natal_str >= 65:
            boost = min(20, int(boost * 1.25))
        elif natal_str < 35:
            boost = max(0, int(boost * 0.75))

    return boost


def _aspect_score(transit_planet: str, transit_data: dict, natal_planets: dict) -> float:
    """
    Score the benefic/malefic quality of aspects FROM one transit planet TO natal planets.

    Uses classical sign-based Parashara drishti with orb-decay weighting.
    Each aspected natal planet contributes ±score * strength (0–1).

    NOTE: Previously used a T_-prefix trick which caused Jupiter/Mars/Saturn
    to fall back to the default 180° aspect only — that bug is now fixed by
    looking up aspect degrees directly from ``_TRANSIT_ASPECT_DEGREES``.

    Returns a net score capped at ±30 (used as offset from neutral 50).
    """
    BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}
    MALEFICS = {"Saturn", "Mars", "Sun", "Rahu", "Ketu"}

    asp_angles = _TRANSIT_ASPECT_DEGREES.get(transit_planet, [180])
    t_lon = float(transit_data.get("longitude", 0.0))

    net = 0.0
    for asp_deg in asp_angles:
        for natal_pname, natal_pdata in natal_planets.items():
            if not isinstance(natal_pdata, dict):
                continue
            n_lon = float(natal_pdata.get("longitude", 0.0))
            fwd = (n_lon - t_lon) % 360.0
            deviation = abs(fwd - asp_deg)
            if deviation > 180:
                deviation = 360 - deviation
            # Classical sign-based: aspect is live within one full sign (30°)
            if deviation <= 30.0:
                strength = round(max(0.0, 1.0 - deviation / 30.0), 3)
                if natal_pname in BENEFICS:
                    net += 10 * strength
                elif natal_pname in MALEFICS:
                    net -= 8  * strength

    return max(-30.0, min(30.0, net))


def _tara_bala_score(
    transit_nak_idx: Optional[int],
    natal_moon_nak_idx: Optional[int],
) -> float:
    """
    Score (0–100) via the full 9-Tara cycle from natal Moon's nakshatra.
    Source: Mantreswara Phaladeepika ch.5 / BPHS Tara chapter.

    Taras (1-based, cycling every 9 nakshatras from natal Moon's nakshatra):
      1-Janma (mixed/troubled)  2-Sampat (wealth, auspicious)
      3-Vipat (calamity)        4-Kshema (well-being, auspicious)
      5-Pratyak (obstacle)      6-Sadhana (achievement, auspicious)
      7-Naidhana (danger)       8-Mitra (friend, auspicious)
      9-Parama Mitra (best)     → cycle repeats for nakshatra 10-27

    Inputs are 1-based nakshatra indices (1–27).
    """
    if transit_nak_idx is None or natal_moon_nak_idx is None:
        return 50.0
    t_idx = (int(transit_nak_idx) - 1) % 27
    m_idx = (int(natal_moon_nak_idx) - 1) % 27
    tara_pos = ((t_idx - m_idx) % 27) % 9   # 0-based 0..8
    return float(_TARA_SCORES[tara_pos])


def _gochar_moon_score(
    t_planet: str,
    t_rashi: Optional[str],
    natal_moon_rashi: Optional[str],
    all_transit_rashis: Dict[str, Optional[str]],
) -> float:
    """
    Score (0–100) from classical Gochar Phala (BPHS ch.28).

    Each planet has specific favorable / unfavorable positions counted from the
    natal Moon sign (Janma Rashi).  This is the primary classical transit
    evaluation rule — more authoritative than lagna-based methods.

    Additionally applies the Vedha (obstruction) rule: if any *other* transiting
    planet is in the Vedha sign for the active favorable position, the favorable
    result is cancelled and the score reverts to neutral (50).
    """
    if not t_rashi or not natal_moon_rashi:
        return 50.0
    try:
        moon_idx = _ZODIAC_12.index(natal_moon_rashi)
        t_idx    = _ZODIAC_12.index(t_rashi)
    except ValueError:
        return 50.0

    house_from_moon = ((t_idx - moon_idx) % 12) + 1   # 1–12

    favorable    = _GOCHAR_FAVORABLE.get(t_planet, set())
    is_favorable = house_from_moon in favorable
    base         = 75.0 if is_favorable else 28.0

    # Vedha check: only relevant when currently favorable
    if is_favorable:
        vedha_house = _VEDHA_PAIRS.get(t_planet, {}).get(house_from_moon)
        if vedha_house is not None:
            vedha_sign_idx  = (moon_idx + vedha_house - 1) % 12
            vedha_sign_name = _ZODIAC_12[vedha_sign_idx]
            for other_p, other_rashi in all_transit_rashis.items():
                if other_p != t_planet and other_rashi == vedha_sign_name:
                    return 50.0   # obstructed — cancel favorable result

    return base


def _transit_lord_score(
    t_planet: str,
    t_rashi: Optional[str],
    natal_houses: dict,
) -> int:
    """
    Score 0–20 based on Gochar Phala (Parashara transit house-lord rules).

    Rules (max of all matching rules, not additive):
      +15  transit planet IS the natal lagna lord
      +12  transit planet is physically in the natal lagna sign
      +10  transit planet IS the lord of any kendra (H4/H7/H10) or trikona (H5/H9)
       +8  transit planet is in any sign owned by the natal lagna lord
    """
    if not isinstance(natal_houses, dict):
        return 0

    def _house_sign(key: str) -> Optional[str]:
        h = natal_houses.get(key, {})
        if isinstance(h, dict):
            return h.get("sign") or h.get("rashi")
        return None

    lagna_sign = _house_sign("H1")
    lagna_lord = _SIGN_LORDS.get(lagna_sign) if lagna_sign else None
    result = 0

    # Rule 1: transit planet IS the lagna lord
    if lagna_lord and t_planet == lagna_lord:
        result = max(result, 15)

    # Rule 2: transit planet is in the natal lagna sign
    if lagna_sign and t_rashi == lagna_sign:
        result = max(result, 12)

    # Rule 3: transit planet IS a kendra or trikona lord
    for hkey in ("H4", "H5", "H7", "H9", "H10"):
        h_sign = _house_sign(hkey)
        lord = _SIGN_LORDS.get(h_sign) if h_sign else None
        if lord and t_planet == lord:
            result = max(result, 10)

    # Rule 4: transit planet is in a sign owned by the lagna lord
    if lagna_lord and t_rashi:
        if _SIGN_LORDS.get(t_rashi) == lagna_lord:
            result = max(result, 8)

    return min(result, 20)


# ---------------------------------------------------------------------------
# New helpers — functional lordship, Sade Sati, exact hit, Bhava Madhya
# ---------------------------------------------------------------------------

_SLOW_PLANETS = frozenset({"Jupiter", "Saturn", "Rahu", "Ketu"})


def _build_house_lordships(natal_houses: dict) -> Dict[str, List[int]]:
    """Return {planet: [house_numbers_it_owns]} for the given natal house structure."""
    lordships: Dict[str, List[int]] = {}
    for h_num in range(1, 13):
        h_data = natal_houses.get(f"H{h_num}") or {}
        if isinstance(h_data, dict):
            sign = h_data.get("sign") or h_data.get("rashi")
            lord = _SIGN_LORDS.get(sign) if sign else None
            if lord:
                lordships.setdefault(lord, []).append(h_num)
    return lordships


def _functional_lord_modifier(t_planet: str, natal_houses: dict) -> int:
    """
    Chart-specific functional benefic/malefic modifier for transit planet lordship.

    Returns an integer in [-15, +10] added to _transit_lord_score to give the
    full chart-specific house-lord score.

    Logic (BPHS functional benefic rules):
      - Pure trikona lord (owns H5 or H9, but NOT H1): +8
        (H1 is already rewarded by _transit_lord_score rule 1 as the lagna lord)
      - Dusthana lord (owns H6/H8/H12) AND is NOT the lagna lord: -10 per dusthana,
        capped at -15 total.
    """
    if not isinstance(natal_houses, dict):
        return 0
    lordships = _build_house_lordships(natal_houses)
    owned = lordships.get(t_planet, [])
    if not owned:
        return 0

    is_lagna_lord = (1 in owned)
    modifier = 0

    # Trikona bonus (H5/H9, not H1 which already yields +15 in _transit_lord_score)
    if any(h in owned for h in (5, 9)) and not is_lagna_lord:
        modifier += 8

    # Dusthana penalty — only applies when NOT the lagna lord
    if not is_lagna_lord:
        dusthanas = [h for h in owned if h in {6, 8, 12}]
        modifier -= min(10 * len(dusthanas), 15)

    return max(-15, min(10, modifier))


def _saturn_moon_phase(
    all_transit_rashis: Dict[str, Optional[str]],
    natal_moon_rashi: Optional[str],
) -> Dict[str, Any]:
    """
    Compute Sade Sati / Dhaiya phase for Saturn and Ashtama flags for Saturn & Jupiter.

    Sade Sati (BPHS): Saturn in H12/H1/H2 from natal Moon — 7.5-year period.
    Dhaiya: Saturn in H4 or H8 from natal Moon — 2.5-year sub-periods.
    Ashtama Shani: Saturn in H8 from natal Moon — extreme inauspiciousness.
    Ashtama Guru:  Jupiter in H8 from natal Moon — challenges in expansion.

    Returns a dict with:
      sade_sati_phase  : str | None  ("sade_sati_start" | "sade_sati_peak" | "sade_sati_exit")
      dhaiya_phase     : str | None  ("dhaiya_4" | "dhaiya_8")
      ashtama_shani    : bool
      ashtama_guru     : bool
      saturn_delta     : int   score penalty already applied to Saturn's composite
      guru_delta       : int   score penalty already applied to Jupiter's composite
    """
    result: Dict[str, Any] = {
        "sade_sati_phase": None,
        "dhaiya_phase":    None,
        "ashtama_shani":   False,
        "ashtama_guru":    False,
        "saturn_delta":    0,
        "guru_delta":      0,
    }
    if not natal_moon_rashi or natal_moon_rashi not in _ZODIAC_12:
        return result

    moon_idx = _ZODIAC_12.index(natal_moon_rashi)

    # Saturn analysis
    sat_rashi = all_transit_rashis.get("Saturn")
    if sat_rashi and sat_rashi in _ZODIAC_12:
        sat_idx = _ZODIAC_12.index(sat_rashi)
        h_from_moon = ((sat_idx - moon_idx) % 12) + 1
        if h_from_moon == 12:
            result["sade_sati_phase"] = "sade_sati_start"
            result["saturn_delta"]    = -10
        elif h_from_moon == 1:
            result["sade_sati_phase"] = "sade_sati_peak"
            result["saturn_delta"]    = -20
        elif h_from_moon == 2:
            result["sade_sati_phase"] = "sade_sati_exit"
            result["saturn_delta"]    = -10
        elif h_from_moon == 4:
            result["dhaiya_phase"]  = "dhaiya_4"
            result["saturn_delta"]  = -8
        elif h_from_moon == 8:
            result["ashtama_shani"] = True
            result["saturn_delta"]  = -12
            # Note: H8 is NOT part of Sade Sati; it's the separate Ashtama Shani

    # Jupiter analysis (Ashtama Guru only)
    jup_rashi = all_transit_rashis.get("Jupiter")
    if jup_rashi and jup_rashi in _ZODIAC_12:
        jup_idx = _ZODIAC_12.index(jup_rashi)
        if ((jup_idx - moon_idx) % 12) + 1 == 8:
            result["ashtama_guru"] = True
            result["guru_delta"]   = -12

    return result


def _exact_hit_score(
    t_planet: str,
    t_lon: float,
    natal_planets: dict,
) -> float:
    """
    Score (0–100) for exact degree proximity of a transit planet to natal planets.

    Triggers: conjunction (|Δ| < 2°) or opposition (|Δ − 180°| < 2°).
    Orb decays linearly from 1.0 at 0° to 0.0 at 2°.

    Nature:
      Benefic transit → benefic natal  : +30 (activation, strong positive)
      Malefic transit → benefic natal  : −25 (suppression / affliction)
      Malefic transit → malefic natal  :  +5 (mutual activation — challenging but powerful)
      Benefic transit → malefic natal  : −10 (minor challenge)
      Rahu/Ketu exact conjunction      : −15 (eclipse-point trigger on benefic natal planet)
                                          +10 (on malefic — intensifies, still problematic)

    Returns score with 50 as neutral; range roughly 20–80.
    """
    BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}
    MALEFICS = {"Saturn", "Mars", "Sun", "Rahu", "Ketu"}

    is_t_benef = t_planet in BENEFICS
    is_t_malef = not is_t_benef

    max_hit = 0.0

    for n_planet, n_data in natal_planets.items():
        if not isinstance(n_data, dict):
            continue
        n_lon = float(n_data.get("longitude", 0.0))

        # Signed shortest arc
        raw = (t_lon - n_lon) % 360.0
        delta = raw if raw <= 180.0 else 360.0 - raw   # 0–180 (conjunction)
        delta_opp = abs(delta - 180.0)                  # distance from exact opposition
        min_delta = min(delta, delta_opp)

        if min_delta > 2.0:
            continue

        strength = 1.0 - (min_delta / 2.0)

        is_n_benef = n_planet in BENEFICS
        is_n_malef = not is_n_benef

        if t_planet in {"Rahu", "Ketu"} and delta < 2.0:
            hit = (-15.0 if is_n_benef else 10.0) * strength
        elif is_t_benef and is_n_benef:
            hit = 30.0 * strength
        elif is_t_malef and is_n_benef:
            hit = -25.0 * strength
        elif is_t_malef and is_n_malef:
            hit = 5.0 * strength
        else:   # benef transit, malef natal
            hit = -10.0 * strength

        if abs(hit) > abs(max_hit):
            max_hit = hit

    return max(0.0, min(100.0, 50.0 + max_hit))


def _bhava_madhya_factor(t_lon: float) -> float:
    """
    Bhava Madhya (house midpoint) positional strength multiplier.

    In Whole-Sign houses every sign spans exactly 30° and the midpoint sits at 15°
    into the sign.  A planet is strongest there (×1.15) and weakest at the cusp
    (0° or 30°, ×0.90).  Linear interpolation across the 15° range.

    Applied only to slow-moving planets (Jupiter, Saturn, Rahu, Ketu) where the
    within-sign position is stable enough to be meaningful.
    """
    deg = t_lon % 30.0
    d   = abs(deg - 15.0)                  # 0 at midpoint, 15 at cusp
    return round(1.15 - (0.25 * d / 15.0), 4)   # 1.15 → 0.90


def _retrograde_dusthana_delta(
    pname: str,
    pdata: dict,
    t_rashi: Optional[str],
    natal_houses: dict,
) -> int:
    """
    Extra score modifier for retrograde planets in house-sensitive positions.

    Replaces the flat +5 retrograde bonus in calc_strength with:
      Malefic retro in dusthana (H6/H8/H12 from lagna) : −10
      Benefic retro in trikona  (H1/H5/H9 from lagna)  :  +8
      All other retro                                   :   0
    """
    if not pdata.get("retro"):
        return 0
    if not t_rashi:
        return 0
    lagna_sign = _lagna_sign(natal_houses)
    if not lagna_sign or lagna_sign not in _ZODIAC_12 or t_rashi not in _ZODIAC_12:
        return 0

    lag_idx = _ZODIAC_12.index(lagna_sign)
    t_idx   = _ZODIAC_12.index(t_rashi)
    house   = ((t_idx - lag_idx) % 12) + 1

    MALEFICS = {"Saturn", "Mars", "Sun", "Rahu", "Ketu"}
    BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}

    if pname in MALEFICS and house in {6, 8, 12}:
        return -10
    if pname in BENEFICS and house in {1, 5, 9}:
        return +8
    return 0


# ---------------------------------------------------------------------------
# Convenience: compute natal SAV once
# ---------------------------------------------------------------------------

def get_natal_sav(natal_planets: dict, natal_houses: dict) -> Optional[dict]:
    """
    Compute and return the full Ashtakavarga result for the natal chart,
    including Trikona + Ekadhipathya reductions.
    Returns None silently on failure (transit scoring will skip BAV/SAV component).
    """
    lag = _lagna_sign(natal_houses)
    if not lag:
        logger.warning("[TRANSIT] Cannot compute natal SAV: lagna sign not found in H1")
        return None
    try:
        return compute_reduced_ashtakavarga(natal_planets, lag)
    except Exception as e:
        logger.warning("[TRANSIT] compute_reduced_ashtakavarga failed: %s", e)
        return None


# ---------------------------------------------------------------------------
# Core: score a single day
# ---------------------------------------------------------------------------

def score_transit_day(
    natal_planets: dict,
    natal_houses: dict,
    transit_jd: float,
    natal_sav: Optional[dict] = None,
    vimshottari_data: Optional[list] = None,
    *,
    natal_enriched: Optional[dict] = None,      # pre-enriched natal (dignity + afflictions)
    _transit_planets_override: Optional[dict] = None,   # for testing
) -> dict:
    """
    Score a single Julian Day against the natal chart.

    Parameters
    ----------
    natal_planets   : enriched natal planet dicts (with ``rashi`` from add_details)
    natal_houses    : natal house structure (with H1.sign for lagna)
    transit_jd      : Julian Day of the transit day
    natal_sav       : pre-computed ashtakavarga result (call get_natal_sav once)
    vimshottari_data: list of mahadasha dicts from generate_vimshottari_from_components

    Returns
    -------
    DayScore dict:
        date, jd, transit_planets, overall_score (0-100), label, active_dasha
    """
    # 1. Transit planet positions
    if _transit_planets_override is not None:
        t_planets = _transit_planets_override
    else:
        try:
            t_planets = planet_calculator.calculate_planets(transit_jd)
        except Exception as e:
            logger.error("[TRANSIT] calculate_planets failed: %s", e)
            t_planets = {}

    try:
        t_planets = derived_params.add_details(t_planets)
    except Exception:
        pass

    # 2. Transit planet strengths — pass resolver context for NBR, dig bala, vargottama
    try:
        t_natal_ctx = {"planets": t_planets, "houses": natal_houses}
        t_strengths = strength_calculator.calc_strength(t_planets, natal_houses, natal=t_natal_ctx)
    except Exception:
        t_strengths = {}

    # 3. Active dasha on this date
    t_date = _jd_to_date(transit_jd)
    active_dasha = _find_active_dasha(vimshottari_data, t_date)

    # 4. Natal Moon data — Gochar Phala / Tara Bala reference (BPHS)
    natal_moon_nak_lord: Optional[str] = None
    natal_moon_rashi:    Optional[str] = None
    natal_moon_nak_idx:  Optional[int] = None
    if isinstance(natal_planets.get("Moon"), dict):
        natal_moon_nak_lord = natal_planets["Moon"].get("nakshatra_lord")
        natal_moon_rashi    = natal_planets["Moon"].get("rashi")
        natal_moon_nak_idx  = natal_planets["Moon"].get("nakshatra_index")

    # All transit rashis — needed for Vedha obstruction checking
    all_t_rashis: Dict[str, Optional[str]] = {
        pn: pd.get("rashi") for pn, pd in t_planets.items() if isinstance(pd, dict)
    }

    # Sade Sati / Dhaiya / Ashtama Shani / Ashtama Guru (BPHS ch.28)
    saturn_moon_info = _saturn_moon_phase(all_t_rashis, natal_moon_rashi)

    # 5. Per-planet scoring
    planet_scores: dict = {}
    total_weighted = 0.0
    count = 0

    for pname, pdata in t_planets.items():
        if not isinstance(pdata, dict):
            continue

        t_rashi    = pdata.get("rashi")
        t_sign_idx = sign_name_to_idx(str(t_rashi)) if t_rashi else None

        # --- SAV component (Parashara Ashtakavarga — overall sign support) ---
        sav_score = 50.0   # neutral if SAV unavailable
        bav_val   = 0
        if natal_sav and t_sign_idx is not None:
            sav_count = natal_sav["SAV"][t_sign_idx]
            sav_score = (sav_count / SAV_NORM) * 100    # 0–100
            if pname in natal_sav["BAV"]:
                bav_val = natal_sav["BAV"][pname][t_sign_idx]

        # --- BAV component (per-planet Bhinnashtakavarga bindu) ---
        # Classical rule: a transit through a sign with high personal BAV
        # is more powerful than SAV alone (Mantreswara, Phaladeepika ch.5).
        bav_score = (bav_val / BAV_MAX) * 100 if natal_sav else 50.0   # 0–100

        # --- Strength component (resolver-enriched: NBR, dig bala, vargottama, combust) ---
        strength_score = float(t_strengths.get(pname, {}).get("strength", 50))
        # Sade Sati / Ashtama delta (only for Saturn / Jupiter)
        if pname == "Saturn":
            strength_score = max(0.0, min(100.0, strength_score + saturn_moon_info["saturn_delta"]))
        elif pname == "Jupiter":
            strength_score = max(0.0, min(100.0, strength_score + saturn_moon_info["guru_delta"]))
        # Retrograde-dusthana intensifier (replaces flat +5 from calc_strength)
        retro_delta = _retrograde_dusthana_delta(pname, pdata, t_rashi, natal_houses)
        strength_score = max(0.0, min(100.0, strength_score + retro_delta))

        # --- Aspect component (Parashara drishti, orb-decay weighted) ---
        asp_net   = _aspect_score(pname, pdata, natal_planets)
        asp_score = 50.0 + asp_net             # 50 ± 30

        # --- Dasha component (Vimshottari alignment) ---
        db          = _dasha_boost(pname, active_dasha, natal_planets)
        dasha_score = 50.0 + db               # 50–70

        # --- Moon-based Gochar Phala (BPHS ch.28 — primary classical transit rule) ---
        gochar_score = _gochar_moon_score(pname, t_rashi, natal_moon_rashi, all_t_rashis)

        # --- 9-Tara Bala (Mantreswara — nakshatra cycle from natal Moon) ---
        t_nak_lord = pdata.get("nakshatra_lord")
        t_nak_idx  = pdata.get("nakshatra_index")
        tara_score = _tara_bala_score(t_nak_idx, natal_moon_nak_idx)

        # --- Transit-lord component (lagna-lord + chart-specific functional lordship) ---
        lord_boost = _transit_lord_score(pname, t_rashi, natal_houses)
        lord_boost += _functional_lord_modifier(pname, natal_houses)
        lord_boost  = max(-20, min(20, lord_boost))
        lord_score  = 50.0 + lord_boost        # 30–70

        # --- Exact degree hit (within 2°: transit ↔ natal planet) ---
        t_lon_float = float(pdata.get("longitude", 0.0))
        hit_score   = _exact_hit_score(pname, t_lon_float, natal_planets)

        # --- 9-component composite (BPHS + Mantreswara + Vimshottari + degree precision) ---
        composite = (
            W_SAV      * sav_score +
            W_BAV      * bav_score +
            W_GOCHAR   * gochar_score +
            W_STRENGTH * strength_score +
            W_ASPECT   * asp_score +
            W_DASHA    * dasha_score +
            W_TARA     * tara_score +
            W_LORD     * lord_score +
            W_HIT      * hit_score
        )
        composite = max(0.0, min(100.0, composite))

        # Bhava Madhya multiplier — slow planets only (position within sign matters)
        if pname in _SLOW_PLANETS:
            composite = max(0.0, min(100.0, composite * _bhava_madhya_factor(t_lon_float)))

        # Tara name for display
        tara_names = ["Janma","Sampat","Vipat","Kshema","Pratyak","Sadhana","Naidhana","Mitra","Parama Mitra"]
        tara_pos   = (((int(t_nak_idx or 1) - 1) - ((int(natal_moon_nak_idx or 1) - 1))) % 27) % 9 if (t_nak_idx and natal_moon_nak_idx) else None

        planet_scores[pname] = {
            "transit_sign":      t_rashi,
            "transit_sign_idx":  t_sign_idx,
            "sav_bindus":        int(natal_sav["SAV"][t_sign_idx]) if (natal_sav and t_sign_idx is not None) else None,
            "bav_bindus":        bav_val if natal_sav else None,
            "chesta_bala":       pdata.get("chesta_bala"),
            "nakshatra":         pdata.get("nakshatra"),
            "nakshatra_lord":    t_nak_lord,
            "house_from_moon":   (((_ZODIAC_12.index(t_rashi) - _ZODIAC_12.index(natal_moon_rashi)) % 12) + 1) if (t_rashi and natal_moon_rashi and t_rashi in _ZODIAC_12 and natal_moon_rashi in _ZODIAC_12) else None,
            "gochar_favorable":  ((((_ZODIAC_12.index(t_rashi) - _ZODIAC_12.index(natal_moon_rashi)) % 12) + 1) in _GOCHAR_FAVORABLE.get(pname, set())) if (t_rashi and natal_moon_rashi and t_rashi in _ZODIAC_12 and natal_moon_rashi in _ZODIAC_12) else None,
            "tara":              tara_names[tara_pos] if tara_pos is not None else None,
            "strength_score":    int(strength_score),
            "aspect_net":        round(asp_net, 1),
            "dasha_boost":       db,
            "lord_boost":        lord_boost,
            "hit_score":         round(hit_score, 1),
            "retro_delta":       retro_delta,
            "score":             round(composite, 1),
        }
        total_weighted += composite
        count += 1

    overall = round(total_weighted / count, 1) if count else 50.0

    # ── Double transit rule (BPHS: Jupiter + Saturn must both activate) ──
    # When both Jupiter and Saturn transit the same house from natal Moon,
    # or both score >= 60, it signals a major life event activation window.
    jup_score = planet_scores.get("Jupiter", {}).get("score", 0)
    sat_score = planet_scores.get("Saturn", {}).get("score", 0)
    jup_house_from_moon = planet_scores.get("Jupiter", {}).get("house_from_moon")
    sat_house_from_moon = planet_scores.get("Saturn", {}).get("house_from_moon")
    double_transit_active = False
    if jup_score >= 60 and sat_score >= 60:
        double_transit_active = True
        overall = min(100.0, overall + 3.0)  # amplify when both activate
    elif jup_house_from_moon and sat_house_from_moon and jup_house_from_moon == sat_house_from_moon:
        double_transit_active = True
        overall = min(100.0, overall + 2.0)  # same house = fated activation

    # ── Multi-planet activation window ──
    # Count slow planets (Jupiter, Saturn, Rahu, Ketu) scoring >= 62
    _SLOW_ACTIVATORS = {"Jupiter", "Saturn", "Rahu", "Ketu"}
    high_slow_count = sum(1 for p in _SLOW_ACTIVATORS
                          if planet_scores.get(p, {}).get("score", 0) >= 62)
    multi_planet_window = high_slow_count >= 3
    if multi_planet_window:
        overall = min(100.0, overall + 2.0)

    if overall >= 68:
        label = "Highly Favorable"
    elif overall >= 55:
        label = "Favorable"
    elif overall >= 45:
        label = "Neutral"
    elif overall >= 32:
        label = "Mildly Challenging"
    else:
        label = "Challenging"

    return {
        "date":            t_date.isoformat(),
        "jd":              round(transit_jd, 4),
        "overall_score":   overall,
        "label":           label,
        "active_dasha":    active_dasha,
        "sade_sati_phase": saturn_moon_info["sade_sati_phase"],
        "dhaiya_phase":    saturn_moon_info["dhaiya_phase"],
        "ashtama_shani":   saturn_moon_info["ashtama_shani"],
        "ashtama_guru":    saturn_moon_info["ashtama_guru"],
        "double_transit":  double_transit_active,
        "multi_planet_window": multi_planet_window,
        "transit_planets": planet_scores,
    }


# ---------------------------------------------------------------------------
# Range scorer
# ---------------------------------------------------------------------------

def score_transit_range(
    natal_planets: dict,
    natal_houses:  dict,
    start_jd:      float,
    end_jd:        float,
    natal_sav:     Optional[dict] = None,
    vimshottari_data: Optional[list] = None,
    step_days:     int = 1,
    natal_enriched: Optional[dict] = None,
) -> List[dict]:
    """
    Score every ``step_days`` day between start_jd and end_jd (inclusive).

    Returns a list of DayScore dicts, sorted ascending by date.
    Each DayScore may include an ``ingresses`` key listing any planets that
    changed sign on that day (with an ``is_major`` flag for Jupiter and Saturn).
    Performance note: each step calls planet_calculator (Swiss Ephemeris) once.
    For ranges > 90 days keep step_days ≥ 3 to stay fast.
    """
    if natal_sav is None:
        natal_sav = get_natal_sav(natal_planets, natal_houses)

    results: List[dict] = []
    prev_rashis: Dict[str, Optional[str]] = {}   # for ingress detection
    jd = start_jd
    while jd <= end_jd + 0.01:
        day_score = score_transit_day(
            natal_planets, natal_houses, jd, natal_sav, vimshottari_data,
            natal_enriched=natal_enriched,
        )

        # Detect sign ingresses (planet crossing into a new rashi)
        ingresses = []
        for pname, pdata in day_score.get("transit_planets", {}).items():
            curr_sign = pdata.get("transit_sign")
            prev_sign = prev_rashis.get(pname)
            if prev_sign is not None and curr_sign and curr_sign != prev_sign:
                ingresses.append({
                    "planet":    pname,
                    "from_sign": prev_sign,
                    "to_sign":   curr_sign,
                    "is_major":  pname in {"Jupiter", "Saturn"},
                })
            prev_rashis[pname] = curr_sign

        if ingresses:
            day_score["ingresses"] = ingresses

        results.append(day_score)
        jd += step_days

    return results
