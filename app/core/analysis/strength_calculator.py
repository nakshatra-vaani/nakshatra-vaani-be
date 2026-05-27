"""
strength_calculator.py
----------------------
Computes planetary strength (0–100) using a multi-component Shadbala model:
  1. Sthana Bala   — positional dignity (exaltation, own sign, friendship)
  2. Dig Bala      — directional strength (kendra/trikona/dusthana)
  3. Kala Bala     — temporal strength (weekday, hora, masa, abda, ayana)
  4. Chesta Bala   — motional strength (speed ratio + retrograde bonus)
  5. Naisargika Bala — fixed natural strength per planet (BPHS text values)
  6. Drik Bala     — aspectual strength (net benefic/malefic aspects received)
"""

from math import floor, sin, radians
import json
import os
import logging
from datetime import datetime, date as date_type
from typing import Dict, Any, Tuple, Optional, List

from app.core.analysis.astrology_constants import (
    SIGN_LORDS, NATURAL_BENEFICS, NATURAL_MALEFICS, SIGN_NAMES
)
from app.core.analysis.astrology_helpers import get_house_no as _planet_house_no

from .ashtakavarga import (
    compute_ashtakavarga,
    compute_reduced_ashtakavarga,
    sign_name_to_idx,
    idx_to_sign_name,
    sav_label,
    bav_label,
)
from .dignity_resolver import (
    resolve_planet_dignity,
    check_combustion_mitigation,
    enrich_natal_with_dignity,
    get_resolved_dignity,
)

logger = logging.getLogger(__name__)

# friendships (used by strength logic)
_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
def _load_json_safe(filename: str):
    path = os.path.join(_DATA_DIR, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        logger.warning("Could not load %s", path)
        return {}

_FRIENDS_DATA = _load_json_safe("friendships.json")
FRIENDS = _FRIENDS_DATA or {}

# -------------------------------------------------------------
# Naisargika Bala  (Natural / Inherent Strength — BPHS ch.27)
# Fixed values in virupas (60 virupas = 1 rupa).
# Scale: Sun strongest (60), Moon (51.43), Mars (17.14),
#        Mercury (25.71), Jupiter (34.29), Venus (42.86), Saturn (8.57)
# Normalised to 0-100 for internal scoring.
# -------------------------------------------------------------
_NAISARGIKA_VIRUPAS: Dict[str, float] = {
    "Sun":     60.00,
    "Moon":    51.43,
    "Mars":    17.14,
    "Mercury": 25.71,
    "Jupiter": 34.29,
    "Venus":   42.86,
    "Saturn":   8.57,
    "Rahu":     8.57,   # treated equal to Saturn (BPHS does not list shadow planets)
    "Ketu":     8.57,
}
_NAISARGIKA_MAX = max(_NAISARGIKA_VIRUPAS.values())  # 60.0 for normalisation

def calc_naisargika_bala(planet: str) -> float:
    """Return Naisargika Bala for *planet* on a 0–100 scale."""
    v = _NAISARGIKA_VIRUPAS.get(planet, 8.57)
    return round((v / _NAISARGIKA_MAX) * 100.0, 2)


# -------------------------------------------------------------
# Kala Bala  (Temporal Strength — BPHS ch.27)
# Sub-components implemented:
#   a) Vara Bala   — weekday lord
#   b) Hora Bala   — planetary hour lord
#   c) Masa Bala   — month lord (simplified: Sun for Uttarayana, Moon for Dakshinayana)
#   d) Abda Bala   — year lord (weekday of year start)
#   e) Ayana Bala  — declination-based (benefics strong in Uttarayana, malefics in Dakshinayana)
# Each sub-component yields 0-15 points → total 0-75, normalised to 0–100.
# -------------------------------------------------------------

# BPHS weekday lordship: Sun=0 (Sunday) .. Saturn=6 (Saturday)
_WEEKDAY_LORDS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]

# Planetary hour sequence (repeats)
_HORA_SEQUENCE = ["Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars"]

# Benefics gain ayana strength during Uttarayana (roughly Jan–Jun), malefics during Dakshinayana
_BENEFIC_SET_KALA = {"Jupiter", "Venus", "Mercury", "Moon"}
_MALEFIC_SET_KALA = {"Sun", "Mars", "Saturn", "Rahu", "Ketu"}


def _weekday_lord(dt: datetime) -> str:
    """Return the Vara (weekday) lord for the given datetime."""
    # Python weekday: Mon=0..Sun=6.  Jyotish: Sun=0..Sat=6.
    # Map: Mon→Moon(1), Tue→Mars(2), Wed→Mercury(3), Thu→Jupiter(4),
    #       Fri→Venus(5), Sat→Saturn(6), Sun→Sun(0)
    py_wd = dt.weekday()  # Mon=0
    jyotish_map = [1, 2, 3, 4, 5, 6, 0]  # Mon→1(Moon) .. Sun→0(Sun)
    return _WEEKDAY_LORDS[jyotish_map[py_wd]]


def _hora_lord(dt: datetime) -> str:
    """
    Return the planetary hour lord at the given datetime.
    Simplified: the first hora of the day belongs to the weekday lord,
    then cycles through the hora sequence.
    Each hora ≈ 1 hour (24 horas per day, starting at sunrise ≈ 06:00).
    """
    vl = _weekday_lord(dt)
    # sunrise approximation
    hour_since_sunrise = (dt.hour - 6) % 24
    # find starting index of weekday lord in hora sequence
    try:
        start_idx = _HORA_SEQUENCE.index(vl)
    except ValueError:
        start_idx = 0
    hora_idx = (start_idx + hour_since_sunrise) % 7
    return _HORA_SEQUENCE[hora_idx]


def _is_uttarayana(dt: datetime) -> bool:
    """True if date falls in Uttarayana (approx Makar Sankranti Jan 14 – Jul 16)."""
    doy = dt.timetuple().tm_yday
    return 14 <= doy <= 197  # approx Jan 14 – Jul 16


def calc_kala_bala(planet: str, birth_dt: Optional[datetime] = None) -> float:
    """
    Return Kala Bala for *planet* on a 0–100 scale.

    If *birth_dt* is None, returns a neutral 50.
    """
    if birth_dt is None:
        return 50.0

    # Ensure we have a datetime object
    if isinstance(birth_dt, date_type) and not isinstance(birth_dt, datetime):
        birth_dt = datetime.combine(birth_dt, datetime.min.time())

    score = 0.0

    # (a) Vara Bala — weekday lord gets 15 pts
    if _weekday_lord(birth_dt) == planet:
        score += 15.0

    # (b) Hora Bala — hora lord gets 15 pts
    if _hora_lord(birth_dt) == planet:
        score += 15.0

    # (c) Masa Bala — Uttarayana → Sun gets 15, Dakshinayana → Moon gets 15
    uttarayana = _is_uttarayana(birth_dt)
    if uttarayana and planet == "Sun":
        score += 15.0
    elif not uttarayana and planet == "Moon":
        score += 15.0

    # (d) Abda Bala — weekday lord of the year's first day gets 15 pts
    try:
        year_start = datetime(birth_dt.year, 1, 1)
        if _weekday_lord(year_start) == planet:
            score += 15.0
    except Exception:
        pass

    # (e) Ayana Bala — benefics strong in Uttarayana, malefics in Dakshinayana
    #     Scale: 0-15 using sinusoidal approximation of declination
    doy = birth_dt.timetuple().tm_yday
    # Declination-like sinusoidal factor: peaks at summer solstice (~172)
    decl_factor = sin(radians((doy - 80) * (360.0 / 365.25)))  # -1..+1
    if planet in _BENEFIC_SET_KALA:
        # Benefics gain up to 15 in Uttarayana (positive declination)
        score += max(0.0, decl_factor * 15.0)
    elif planet in _MALEFIC_SET_KALA:
        # Malefics gain up to 15 in Dakshinayana (negative declination)
        score += max(0.0, -decl_factor * 15.0)

    # Normalise 0-75 → 0-100
    return round(min(100.0, (score / 75.0) * 100.0), 2)


# -------------------------------------------------------------
# Drik Bala  (Aspectual Strength — BPHS ch.27)
# Net benefic vs malefic aspects received by the planet.
# Each full aspect from a benefic = +15, from malefic = -15.
# Partial aspects scaled by standard fractional strengths.
# Normalised to 0–100 (50 = neutral).
# -------------------------------------------------------------

_BENEFIC_SET_DRIK = {"Jupiter", "Venus", "Mercury", "Moon"}
_MALEFIC_SET_DRIK = {"Sun", "Mars", "Saturn", "Rahu", "Ketu"}

# Standard Graha Drishti degrees → fractional aspect strengths
# 180° = full (1.0), plus special aspects for Mars/Jupiter/Saturn
_BASE_ASPECT_DEGREES = [180]
_SPECIAL_ASPECTS: Dict[str, List[int]] = {
    "Mars":    [90, 210],     # 4th and 8th aspects (90° and 210° from planet)
    "Jupiter": [120, 240],    # 5th and 9th aspects
    "Saturn":  [60, 270],     # 3rd and 10th aspects
}


def calc_drik_bala(
    planet: str,
    planets: Dict[str, Any],
    houses: Optional[Dict[str, Any]] = None,
) -> float:
    """
    Return Drik Bala for *planet* on a 0–100 scale (50 = neutral).

    Aspects are determined by sign-distance (whole-sign approach).
    """
    target_data = planets.get(planet)
    if not isinstance(target_data, dict):
        return 50.0

    target_lon = target_data.get("longitude", 0.0)
    if target_lon is None:
        return 50.0
    target_lon = float(target_lon) % 360.0

    net_score = 0.0

    for other_planet, other_data in planets.items():
        if other_planet == planet:
            continue
        if not isinstance(other_data, dict):
            continue

        other_lon = other_data.get("longitude")
        if other_lon is None:
            continue
        other_lon = float(other_lon) % 360.0

        # Sign distance (whole-sign approach)
        target_sign = int(target_lon // 30)
        other_sign = int(other_lon // 30)
        sign_dist = (target_sign - other_sign) % 12
        # Convert sign distance to degrees (house-based)
        deg_dist = sign_dist * 30

        # Check if other aspects target planet
        has_aspect = False
        aspect_fraction = 0.0

        # 180° (7th house) — all planets cast this
        if sign_dist == 6:  # opposite sign
            has_aspect = True
            aspect_fraction = 1.0

        # Special aspects
        special = _SPECIAL_ASPECTS.get(other_planet, [])
        for sp_deg in special:
            # Mars 4th(3 signs=90°) and 8th(7 signs=210°)
            # Jupiter 5th(4 signs=120°) and 9th(8 signs=240°)
            # Saturn 3rd(2 signs=60°) and 10th(9 signs=270°)
            sp_sign_dist = round(sp_deg / 30)
            if sign_dist == sp_sign_dist:
                has_aspect = True
                aspect_fraction = max(aspect_fraction, 0.75)  # special aspects = 3/4 strength per BPHS

        if not has_aspect:
            continue

        # Determine benefic/malefic
        if other_planet in _BENEFIC_SET_DRIK:
            net_score += 15.0 * aspect_fraction
        elif other_planet in _MALEFIC_SET_DRIK:
            net_score -= 15.0 * aspect_fraction

    # Normalise: net_score range is roughly ±60 (4 aspects max × 15).
    # Map to 0-100: 50 is neutral, ±50 at extremes.
    result = 50.0 + (net_score / 60.0) * 50.0
    return round(max(0.0, min(100.0, result)), 2)


# -------------------------------------------------------------
def calc_strength(planets, houses, aspects=None, natal=None, d9=None, birth_dt=None):
    """
    Calculates strength for each planet on a 0–100 scale.
    Uses house membership from `houses` when available (preferred),
    falls back to degree->cusp matching otherwise.

    Full Shadbala model (6 components):
      1. Sthana Bala   — dignity resolver or raw exaltation/debilitation (±25)
      2. Dig Bala      — house-based strength (kendra/trikona/dusthana)
      3. Kala Bala     — temporal strength via birth datetime
      4. Chesta Bala   — speed-based motional strength
      5. Naisargika Bala — fixed natural strength per BPHS
      6. Drik Bala     — aspectual strength (net benefic/malefic aspects)

    When *natal* is provided, uses the dignity_resolver for nuanced
    evaluation (NBR, benefic protection, vargottama, etc.) instead of
    raw ±25 dignity penalties.

    When *birth_dt* is provided, computes Kala Bala (temporal) component.
    """
    # Pre-enrich if natal context available
    if natal is not None:
        enrich_natal_with_dignity(natal, d9)
    def _extract_longitude(val) -> Optional[float]:
        """Accept numeric, dict with 'longitude'/'lon'/'long', or numeric string."""
        try:
            if isinstance(val, (int, float)):
                return float(val)
            if isinstance(val, dict):
                for k in ("longitude", "lon", "long"):
                    if k in val:
                        return float(val[k])
            return float(val)
        except Exception:
            return None

    def _house_by_membership(planet_name: str) -> Optional[int]:
        """Prefer houses data: find house key containing the planet."""
        if not isinstance(houses, dict):
            return None
        for key, h in houses.items():
            if not isinstance(h, dict):
                continue
            pts = h.get("planets") or []
            if planet_name in pts:
                # expect keys like "H1" .. "H12" or numeric strings
                if isinstance(key, str) and key.upper().startswith("H"):
                    try:
                        return int(key[1:])
                    except Exception:
                        pass
                try:
                    return int(key)
                except Exception:
                    pass
        return None

    def get_house_for_planet(planet_long) -> int:
        """Determine which house a planet belongs to using cusps if membership not available."""
        # try house membership first
        return_by_membership = None
        try:
            # if caller provided planet name instead of long, skip here
            pass
        except Exception:
            pass

        lon = _extract_longitude(planet_long)
        if lon is None:
            return 1
        lon = float(lon) % 360.0

        # build cusp list from houses H1..H12
        cusps = []
        if isinstance(houses, dict):
            for i in range(1, 13):
                key = f"H{i}"
                h = houses.get(key)
                if isinstance(h, dict) and "degree" in h:
                    try:
                        cusps.append((i, float(h["degree"]) % 360.0))
                    except Exception:
                        continue

        if not cusps and isinstance(houses, dict) and "cusps" in houses:
            try:
                raw = houses.get("cusps") or []
                for i, deg in enumerate(raw[:12], start=1):
                    cusps.append((i, float(deg) % 360.0))
            except Exception:
                pass

        if not cusps:
            return 1

        cusps.sort(key=lambda x: x[1])
        for idx in range(len(cusps)):
            h_idx, deg1 = cusps[idx]
            _, deg2 = cusps[(idx + 1) % len(cusps)]
            if deg1 <= deg2:
                if deg1 <= lon < deg2:
                    return h_idx
            else:
                if lon >= deg1 or lon < deg2:
                    return h_idx
        return 1

    out = {}

    for planet, vals in planets.items():
        score = 50
        # determine house: prefer explicit membership in houses
        house_no = _house_by_membership(planet)
        # if membership not found, attempt to infer from planet data
        if house_no is None:
            # accept either dict entry or simple values
            longi = None
            if isinstance(vals, dict):
                longi = _extract_longitude(vals.get("longitude"))
            else:
                longi = _extract_longitude(vals)
            house_no = get_house_for_planet(longi)

        # proceed with existing scoring logic (use v as vals dict when available)
        v = vals if isinstance(vals, dict) else {}
        sign = v.get("rashi") if isinstance(v, dict) else None
        longi = _extract_longitude(v.get("longitude") if isinstance(v, dict) else v) or 0.0

        is_exalted = bool(v.get("is_exalted")) if isinstance(v, dict) else False
        is_debilitated = bool(v.get("is_debilitated")) if isinstance(v, dict) else False

        # Positional Strength adjustments — use dignity_resolver when available
        _resolved = get_resolved_dignity(planet, natal) if natal else {}
        if _resolved and _resolved.get("strength_modifier") is not None:
            # Dignity resolver provides a nuanced modifier (NBR, vargottama, etc.)
            score += _resolved["strength_modifier"]
        elif is_exalted:
            score += 25
        elif is_debilitated:
            score -= 25
        elif sign and SIGN_LORDS.get(sign) == planet:
            score += 15
        else:
            fr_data = FRIENDS.get(planet, {})
            if sign and SIGN_LORDS.get(sign) in fr_data.get("friends", []):
                score += 10
            elif sign and SIGN_LORDS.get(sign) in fr_data.get("enemies", []):
                score -= 10

        # House Strength
        if house_no in [1, 4, 7, 10]:
            score += 10
        elif house_no in [5, 9]:
            score += 8
        elif house_no in [6, 8, 12]:
            score -= 10

        # Retrograde / Combustion
        if isinstance(v, dict) and v.get("retro", False):
            score += 5
        # Combustion: scale penalty by severity (0 = not combust, 1 = exact conjunct → -20)
        # Use mitigated severity when dignity resolver is available
        if isinstance(v, dict):
            severity = float(v.get("combust_severity", 0.0))
            if severity > 0 and natal:
                cm = check_combustion_mitigation(planet, natal)
                mitigated = cm.get("mitigated_severity", severity)
                score -= int(mitigated * 20)
            elif severity > 0:
                score -= int(severity * 20)   # max -20 at exact conjunction
            elif v.get("is_combust", v.get("combust", False)):
                score -= 10   # fallback for data that pre-dates combust_severity

        # Chesta Bala: speed-based strength (100 = at/above mean speed, 0 = stationary)
        # Adds up to +10 when the planet is moving vigorously; subtracts up to -5 when very slow.
        if isinstance(v, dict) and "chesta_bala" in v:
            chesta = float(v["chesta_bala"])
            score += int((chesta - 50) * 0.10)   # ±5 contribution from speed

        # --- NEW Shadbala Components ---
        # (5) Naisargika Bala — fixed natural strength (contributes ±5)
        naisargika = calc_naisargika_bala(planet)
        score += int((naisargika - 50) * 0.10)   # ±5 from natural strength

        # (6) Kala Bala — temporal strength (contributes ±5)
        kala = calc_kala_bala(planet, birth_dt)
        score += int((kala - 50) * 0.10)   # ±5 from temporal strength

        # (7) Drik Bala — aspectual strength (contributes ±8)
        drik = calc_drik_bala(planet, planets, houses)
        score += int((drik - 50) * 0.16)   # ±8 from aspects

        score = max(0, min(100, score))

        if score >= 80:
            label = "Very Strong"
        elif score >= 60:
            label = "Strong"
        elif score >= 40:
            label = "Average"
        elif score >= 20:
            label = "Weak"
        else:
            label = "Very Weak"

        out[planet] = {
            "strength": round(score),
            "label": label,
            "house": int(house_no) if house_no is not None else 1,
            "sign": sign,
            "shadbala": {
                "naisargika": round(naisargika, 1),
                "kala": round(kala, 1),
                "drik": round(drik, 1),
            },
        }

    return out


# -------------------------------------------------------------
# Helper
# -------------------------------------------------------------


def _is_benefic_planet(planet: str, vals: Dict[str, Any]) -> bool:
    """Basic classification: natural benefics vs malefics. Can be extended with state checks."""
    if planet in NATURAL_BENEFICS:
        return True
    if planet in NATURAL_MALEFICS:
        return False
    # default neutral treated as non-benefic here
    return False


def assess_house_aspects(house_no: int, houses: Dict[str, Any], planets: Dict[str, Any], aspects: Optional[list] = None) -> Dict[str, Any]:
    """
    Determine which planets cast benefic or malefic aspects on a given house.
    Returns: {"benefic_planets": [...], "malefic_planets": [...], "net": int}

    Refinement: if a benefic planet aspects a house that contains one or more
    malefic planets (e.g. Ketu/Rahu/Mars/Saturn/Sun), the benefic influence is
    given extra weight (counted as 2) to reflect stronger mitigation/improvement.
    """
    benefics = []
    malefics = []
    seen = set()

    # gather planets physically in this house
    key = f"H{house_no}"
    house_planets = []
    if isinstance(houses, dict) and key in houses:
        h = houses[key] or {}
        house_planets = (h.get("planets") or []) if isinstance(h, dict) else []

    # determine if house contains any malefic planets (affects weighting)
    has_malefic_target = any(p in NATURAL_MALEFICS for p in house_planets)

    # gather from house drishti_incoming (enriched house data)
    if isinstance(houses, dict) and key in houses:
        h = houses[key] or {}
        incoming = h.get("drishti_incoming", []) if isinstance(h, dict) else []
        for dp in incoming:
            from_p = None
            if isinstance(dp, dict):
                from_p = dp.get("from_planet") or dp.get("from")
            elif hasattr(dp, "from_planet"):
                from_p = getattr(dp, "from_planet")
            if from_p:
                seen.add(from_p)

    # gather from generic aspects list (if provided)
    if aspects:
        for a in aspects:
            try:
                to_h = a.get("to_house") or a.get("to") or a.get("to_rashi")
                from_p = a.get("from") or a.get("from_planet")
            except Exception:
                continue
            if to_h is None or from_p is None:
                continue
            match = False
            if isinstance(to_h, int) and to_h == house_no:
                match = True
            if isinstance(to_h, str) and (to_h == key or to_h == str(house_no)):
                match = True
            if match and from_p:
                seen.add(from_p)

    # classify seen planets with weighting
    benefic_weight = 0
    malefic_count = 0
    for p in sorted(seen):
        vals = planets.get(p, {}) if isinstance(planets, dict) else {}
        if _is_benefic_planet(p, vals):
            benefics.append(p)
            # double-weight benefic aspect if house contains malefic planet(s)
            benefic_weight += 2 if has_malefic_target else 1
        else:
            malefics.append(p)
            malefic_count += 1

    net = benefic_weight - malefic_count
    return {"benefic_planets": benefics, "malefic_planets": malefics, "net": net}

# --- new: compute strength per house ---
def calc_house_strengths(planets: Dict[str, Any], houses: Dict[str, Any], aspects: List[Dict[str, Any]], natal: Optional[Dict] = None):
    """
    Compute a strength score (0–100) for each house (H1..H12).

    Scoring factors (in order):
      1. Base 35 + inherent house-type bonus (kendra +8, trikona +6)
      2. Planets physically occupying the house
         – natural classification: benefic +12, malefic -8
         – dignity: exalted +15, debilitated -12, retrograde +3
         – sign-lord relationship: friend +8, enemy -8
      3. House lord's strength and placement
         – lord exalted +15, debilitated -12
         – lord in own sign +8; friend sign +5, enemy sign -5
         – lord in kendra +20, trikona +15, dusthana (6/8/12) -15
      4. Sarvashtakavarga (SAV) bindu count for the house's sign
         – deviation from average 28 applied at 0.4× weight (±~11 pts max)
      5. Aspects on the house: net_aspect * 5

    Returns per house:
        strength, label, planets, net_aspect,
        sav         : SAV bindu count (0–56) for that house's sign
        sav_label   : qualitative SAV label
        bav         : {planet: bindu_count} for that house's sign (per planet BAV)

    NOTE: `aspects` is mandatory.
    """
    if aspects is None:
        raise ValueError("aspects parameter is required for calc_house_strengths")

    # ------------------------------------------------------------------
    # Compute Ashtakavarga (BAV + SAV) once for the whole chart
    # ------------------------------------------------------------------
    _ashta_result = None
    _sav_by_sign: List[int] = [0] * 12   # indexed by sign 0-11
    _bav_by_sign: Dict[str, List[int]] = {}  # planet -> [12 ints]

    try:
        # Lagna sign: prefer H1.sign, fall back to H1.rashi
        _h1 = (houses or {}).get("H1", {})
        _lagna_sign: Optional[str] = None
        if isinstance(_h1, dict):
            _lagna_sign = _h1.get("sign") or _h1.get("rashi")
        if _lagna_sign:
            _ashta_result = compute_reduced_ashtakavarga(planets, _lagna_sign)
            # Use reduced SAV/BAV when available, fall back to raw
            _sav_by_sign = _ashta_result.get("SAV_reduced") or _ashta_result["SAV"]
            _bav_by_sign = _ashta_result.get("BAV_reduced") or _ashta_result["BAV"]
        else:
            logger.debug("calc_house_strengths: lagna sign not found; skipping Ashtakavarga")
    except Exception as _e:
        logger.warning("Ashtakavarga computation failed: %s", _e)

    # Helper: find which house number a planet occupies via explicit membership
    def _local_planet_house_no(planet_name: str) -> Optional[int]:
        return _planet_house_no(planet_name, natal or {"houses": houses})

    out = {}
    for i in range(1, 13):
        key = f"H{i}"

        # --- 1. Base + house-type bonus ---
        base = 35
        if i in (1, 4, 7, 10):   # kendra
            base += 8
        elif i in (5, 9):          # trikona
            base += 6

        house_data = houses.get(key, {}) if isinstance(houses, dict) else {}
        pts = []
        if isinstance(house_data, dict):
            pts = house_data.get("planets", []) or []

        # --- 2. Planets occupying the house ---
        for p in pts:
            # natural benefic / malefic
            if p in NATURAL_BENEFICS:
                base += 12
            elif p in NATURAL_MALEFICS:
                base -= 8

            pvals = planets.get(p, {}) if isinstance(planets, dict) else {}
            if isinstance(pvals, dict):
                # dignity — use resolved dignity when available
                _p_resolved = get_resolved_dignity(p, natal) if natal else {}
                if _p_resolved and _p_resolved.get("strength_modifier") is not None:
                    # Scale: strength_calculator uses +15/-12 range for house, resolver uses +25/-25
                    # Scale proportionally: house_adj = resolved_mod * (12/25)
                    _h_mod = _p_resolved["strength_modifier"] * (12.0 / 25.0)
                    base += int(round(_h_mod))
                else:
                    if pvals.get("is_exalted"):
                        base += 15
                    if pvals.get("is_debilitated"):
                        base -= 12
                if pvals.get("retro"):
                    base += 3

                # relationship with the sign lord
                p_sign = pvals.get("rashi")
                if p_sign:
                    sign_lord = SIGN_LORDS.get(p_sign)
                    fr_data = FRIENDS.get(p, {})
                    if sign_lord and fr_data:
                        if sign_lord in fr_data.get("friends", []):
                            base += 8
                        elif sign_lord in fr_data.get("enemies", []):
                            base -= 8

        # --- 3. House lord strength & placement ---
        house_sign = None
        if isinstance(house_data, dict):
            house_sign = house_data.get("sign") or house_data.get("rashi")
        if house_sign:
            lord = SIGN_LORDS.get(house_sign)
            if lord:
                lord_vals = planets.get(lord, {}) if isinstance(planets, dict) else {}
                if isinstance(lord_vals, dict):
                    # lord's own dignity — use resolved dignity when available
                    _lord_resolved = get_resolved_dignity(lord, natal) if natal else {}
                    if _lord_resolved and _lord_resolved.get("strength_modifier") is not None:
                        _l_mod = _lord_resolved["strength_modifier"] * (12.0 / 25.0)
                        base += int(round(_l_mod))
                    elif lord_vals.get("is_exalted"):
                        base += 15
                    elif lord_vals.get("is_debilitated"):
                        base -= 12

                    # lord's sign relationship (own sign / friend / enemy)
                    lord_sign = lord_vals.get("rashi")
                    if lord_sign:
                        if SIGN_LORDS.get(lord_sign) == lord:
                            base += 8   # own sign
                        else:
                            fr_data = FRIENDS.get(lord, {})
                            if fr_data:
                                lord_sign_lord = SIGN_LORDS.get(lord_sign)
                                if lord_sign_lord in fr_data.get("friends", []):
                                    base += 5
                                elif lord_sign_lord in fr_data.get("enemies", []):
                                    base -= 5

                    # lord's house placement
                    lord_house = _local_planet_house_no(lord)
                    if lord_house is not None:
                        if lord_house in (1, 4, 7, 10):    # kendra
                            base += 20
                        elif lord_house in (5, 9):          # trikona
                            base += 15
                        elif lord_house in (6, 8, 12):      # dusthana
                            base -= 15

        # --- 4. Sarvashtakavarga (SAV) contribution ---
        # Resolve the sign occupied by this house (for SAV look-up)
        _house_sign_idx: Optional[int] = None
        if isinstance(house_data, dict):
            _sign_name = house_data.get("sign") or house_data.get("rashi")
            if _sign_name:
                _house_sign_idx = sign_name_to_idx(str(_sign_name))
        # Fallback: derive from lagna sign (H1 sign + house_no - 1)
        if _house_sign_idx is None and _ashta_result is not None:
            _h1d = (houses or {}).get("H1", {})
            _lag_name = (_h1d.get("sign") or _h1d.get("rashi")) if isinstance(_h1d, dict) else None
            if _lag_name:
                _lag_idx = sign_name_to_idx(str(_lag_name))
                if _lag_idx is not None:
                    _house_sign_idx = (_lag_idx + i - 1) % 12

        _sav_count = 0
        _bav_for_house: Dict[str, int] = {}
        if _house_sign_idx is not None:
            _sav_count = _sav_by_sign[_house_sign_idx]
            _bav_for_house = {
                p: _bav_by_sign[p][_house_sign_idx]
                for p in _bav_by_sign
            }
            # SAV adjustment: deviation from mean (28) scaled at 0.4×
            _sav_adj = round((_sav_count - 28) * 0.4)
            base += _sav_adj

        # --- 5. Aspects on the house ---
        aspect_info = assess_house_aspects(i, houses, planets, aspects=aspects)
        net_aspect = aspect_info.get("net", 0)
        base += net_aspect * 5

        # --- Normalise and label ---
        score = max(0, min(100, int(base)))
        if score >= 80:
            label = "Very Strong"
        elif score >= 60:
            label = "Strong"
        elif score >= 40:
            label = "Average"
        elif score >= 20:
            label = "Weak"
        else:
            label = "Very Weak"

        out[key] = {
            "strength": score,
            "label": label,
            "planets": list(pts),
            "net_aspect": net_aspect,
            "sav": _sav_count,
            "sav_label": sav_label(_sav_count) if _sav_count else "N/A",
            "bav": _bav_for_house,
        }
    return out
