"""Muhurta — Electional Astrology Engine.

Scores the auspiciousness of a given date/time/location for a specific
activity type using Panchanga data plus transit overlay.

Activity types supported:
  marriage, business, travel, medical, education, property,
  griha_pravesh, naming_ceremony, investment, general

Scoring dimensions (out of 100):
  1. Tithi quality          (0-20)
  2. Nakshatra suitability  (0-20)
  3. Yoga quality           (0-15)
  4. Karana quality          (0-10)
  5. Vara (weekday) match    (0-10)
  6. Inauspicious period check (0-10)  — penalty if in Rahu Kalam etc.
  7. Vishti (Bhadra) Karana penalty (0-5)
  8. Activity-specific rules (0-10)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.analysis.panchanga import (
    compute_panchanga,
    NAKSHATRA_NAMES,
    TITHI_NAMES,
    VARA_NAMES,
)
from app.core.analysis.astrology_constants import SIGN_NAMES as _SIGNS

# ---------------------------------------------------------------------------
# Activity types
# ---------------------------------------------------------------------------

ACTIVITY_TYPES: List[str] = [
    "marriage", "business", "travel", "medical", "education",
    "property", "griha_pravesh", "naming_ceremony", "investment", "general",
]

# ---------------------------------------------------------------------------
# Nakshatra suitability per activity (classical rules)
# ---------------------------------------------------------------------------

# Nakshatras grouped by general nature
_FIXED_NAKSHATRAS = {"Rohini", "Uttara Phalguni", "Uttara Ashadha", "Uttara Bhadrapada"}
_MOVABLE_NAKSHATRAS = {"Ashwini", "Pushya", "Hasta", "Punarvasu", "Swati", "Shravana",
                       "Dhanishta", "Shatabhisha"}
_SOFT_NAKSHATRAS = {"Mrigashira", "Chitra", "Anuradha", "Revati"}
_SHARP_NAKSHATRAS = {"Ardra", "Ashlesha", "Jyeshtha", "Mula"}
_FIERCE_NAKSHATRAS = {"Bharani", "Magha", "Purva Phalguni", "Purva Ashadha", "Purva Bhadrapada"}
_MIXED_NAKSHATRAS = {"Krittika", "Vishakha"}

_ACTIVITY_NAKSHATRA_MAP: Dict[str, set] = {
    "marriage": _FIXED_NAKSHATRAS | _SOFT_NAKSHATRAS | {"Magha", "Hasta", "Swati",
                "Anuradha", "Mrigashira", "Revati", "Rohini", "Uttara Phalguni",
                "Uttara Ashadha", "Uttara Bhadrapada"},
    "business": _MOVABLE_NAKSHATRAS | _FIXED_NAKSHATRAS | {"Chitra", "Anuradha", "Vishakha"},
    "travel": _MOVABLE_NAKSHATRAS | {"Mrigashira", "Revati", "Punarvasu", "Ashwini"},
    "medical": {"Ashwini", "Pushya", "Hasta", "Rohini", "Mrigashira", "Shravana",
                "Dhanishta", "Punarvasu", "Revati"},
    "education": {"Ashwini", "Pushya", "Shravana", "Hasta", "Swati", "Punarvasu",
                  "Rohini", "Mrigashira", "Chitra", "Anuradha", "Revati",
                  "Uttara Phalguni", "Uttara Ashadha", "Uttara Bhadrapada"},
    "property": _FIXED_NAKSHATRAS | {"Rohini", "Mrigashira", "Pushya", "Uttara Phalguni",
                "Uttara Ashadha", "Uttara Bhadrapada", "Shravana", "Dhanishta"},
    "griha_pravesh": _FIXED_NAKSHATRAS | {"Rohini", "Pushya", "Hasta", "Shravana",
                     "Dhanishta", "Uttara Phalguni", "Uttara Ashadha", "Uttara Bhadrapada"},
    "naming_ceremony": {"Ashwini", "Rohini", "Mrigashira", "Pushya", "Hasta",
                        "Chitra", "Swati", "Shravana", "Dhanishta", "Punarvasu",
                        "Revati", "Uttara Phalguni", "Uttara Ashadha"},
    "investment": _MOVABLE_NAKSHATRAS | _FIXED_NAKSHATRAS | {"Vishakha", "Anuradha"},
    "general": _FIXED_NAKSHATRAS | _MOVABLE_NAKSHATRAS | _SOFT_NAKSHATRAS,
}

# ---------------------------------------------------------------------------
# Vara (weekday) suitability per activity
# ---------------------------------------------------------------------------

_ACTIVITY_VARA_MAP: Dict[str, set] = {
    "marriage": {"Monday", "Wednesday", "Thursday", "Friday"},
    "business": {"Wednesday", "Thursday", "Friday"},
    "travel": {"Monday", "Wednesday", "Friday"},
    "medical": {"Monday", "Wednesday", "Thursday", "Sunday"},
    "education": {"Wednesday", "Thursday", "Friday"},
    "property": {"Monday", "Thursday", "Friday"},
    "griha_pravesh": {"Monday", "Wednesday", "Thursday", "Friday"},
    "naming_ceremony": {"Monday", "Wednesday", "Thursday", "Friday"},
    "investment": {"Wednesday", "Thursday", "Friday"},
    "general": {"Monday", "Wednesday", "Thursday", "Friday"},
}

# Tuesdays and Saturdays generally avoided for auspicious activities
_GENERALLY_INAUSPICIOUS_VARAS = {"Tuesday", "Saturday"}

# ---------------------------------------------------------------------------
# Tithi suitability per activity
# ---------------------------------------------------------------------------

# Good Shukla tithis for most activities: 2, 3, 5, 7, 10, 11, 12, 13, 15 (Purnima)
_AUSPICIOUS_TITHIS = {2, 3, 5, 7, 10, 11, 12, 13, 15}
# Avoid: 4 (Chaturthi), 8 (Ashtami), 9 (Navami), 14 (Chaturdashi), 30 (Amavasya)
_INAUSPICIOUS_TITHIS = {4, 9, 14, 30}

# ---------------------------------------------------------------------------
# Tarabala — Nakshatra count from birth star (9 Tara categories)
# ---------------------------------------------------------------------------

TARA_NAMES = [
    "",                # placeholder (1-indexed)
    "Janma",           # 1 — Birth star — inauspicious
    "Sampat",          # 2 — Wealth — auspicious
    "Vipat",           # 3 — Danger — inauspicious
    "Kshema",          # 4 — Well-being — auspicious
    "Pratyari",        # 5 — Obstacles — inauspicious
    "Sadhaka",         # 6 — Achievement — auspicious
    "Vadha",           # 7 — Death — inauspicious
    "Mitra",           # 8 — Friend — auspicious
    "Ati-Mitra",       # 9 — Very friendly — auspicious
]

# Even-numbered Taras + 9 are auspicious; odd-numbered (1,3,5,7) are inauspicious
_AUSPICIOUS_TARAS = {2, 4, 6, 8, 9}
_INAUSPICIOUS_TARAS = {1, 3, 5, 7}

# ---------------------------------------------------------------------------
# Chandrabala — favorable Moon-transit houses from natal Moon
# ---------------------------------------------------------------------------

# Houses (from natal Moon) that are favorable for the transit Moon
_CHANDRABALA_GOOD = {1, 3, 6, 7, 10, 11}
_CHANDRABALA_BAD = {2, 5, 8, 9, 12}

# ---------------------------------------------------------------------------
# Dagdha Tithi (Burnt Tithis) — inauspicious tithi + vara combos
# ---------------------------------------------------------------------------

# Format: {vara_name: set of tithi_in_paksha values that are dagdha}
_DAGDHA_TITHI: Dict[str, set] = {
    "Sunday":    {12},
    "Monday":    {11},
    "Tuesday":   {5},
    "Wednesday": {3},
    "Thursday":  {6},
    "Friday":    {8},
    "Saturday":  {9},
}

# ---------------------------------------------------------------------------
# Panchak — Moon in last 5 nakshatras (Dhanishta 4th pada to Revati)
# Nakshatra numbers: Dhanishta=23, Shatabhisha=24, Purva Bhadrapada=25,
#                     Uttara Bhadrapada=26, Revati=27
# ---------------------------------------------------------------------------

_PANCHAK_NAKSHATRAS = {23, 24, 25, 26, 27}


# ---------------------------------------------------------------------------
# Scoring functions
# ---------------------------------------------------------------------------

def _score_tithi(tithi: Dict[str, Any], activity: str) -> Dict[str, Any]:
    """Score tithi (0-20)."""
    tnum = tithi.get("tithi_number", 1)
    ttype = tithi.get("tithi_type", "")
    paksha = tithi.get("paksha", "Shukla")

    score = 10  # baseline

    # Shukla paksha preferred for most auspicious activities
    if paksha == "Shukla":
        score += 3
    else:
        score -= 2

    # Tithi type bonus
    type_bonus = {"Nanda": 3, "Bhadra": 4, "Jaya": 3, "Purna": 2, "Rikta": -5}
    score += type_bonus.get(ttype, 0)

    # Specific tithi checks
    tithi_in_paksha = tithi.get("tithi_in_paksha", 1)
    if tithi_in_paksha in _AUSPICIOUS_TITHIS:
        score += 3
    elif tithi_in_paksha in _INAUSPICIOUS_TITHIS or tnum in _INAUSPICIOUS_TITHIS:
        score -= 5

    # Purnima good for marriage/spiritual; Amavasya bad
    if tnum == 15 and activity in ("marriage", "naming_ceremony", "griha_pravesh"):
        score += 3
    if tnum == 30:
        score -= 5

    score = max(0, min(20, score))
    return {"score": score, "max": 20, "detail": f"{tithi.get('tithi_name', '')} ({ttype})"}


def _score_nakshatra(nakshatra: Dict[str, Any], activity: str) -> Dict[str, Any]:
    """Score nakshatra suitability (0-20)."""
    nak_name = nakshatra.get("nakshatra_name", "")
    good_naks = _ACTIVITY_NAKSHATRA_MAP.get(activity, _ACTIVITY_NAKSHATRA_MAP["general"])

    if nak_name in good_naks:
        score = 18
        quality = "excellent"
    elif nak_name in _SHARP_NAKSHATRAS or nak_name in _FIERCE_NAKSHATRAS:
        score = 4
        quality = "unfavorable"
    else:
        score = 10
        quality = "neutral"

    return {
        "score": score,
        "max": 20,
        "nakshatra": nak_name,
        "pada": nakshatra.get("pada", 1),
        "quality": quality,
    }


def _score_yoga(yoga: Dict[str, Any]) -> Dict[str, Any]:
    """Score Nitya Yoga (0-15)."""
    quality = yoga.get("quality", "neutral")
    yoga_name = yoga.get("yoga_name", "")

    quality_scores = {"auspicious": 13, "neutral": 8, "inauspicious": 2}
    score = quality_scores.get(quality, 8)

    return {"score": score, "max": 15, "yoga": yoga_name, "quality": quality}


def _score_karana(karana: Dict[str, Any]) -> Dict[str, Any]:
    """Score Karana (0-10)."""
    kname = karana.get("karana_name", "")
    is_vishti = karana.get("is_vishti_bhadra", False)
    ktype = karana.get("karana_type", "movable")

    if is_vishti:
        score = 0
        note = "Vishti (Bhadra) Karana — highly inauspicious"
    elif ktype == "fixed":
        score = 3
        note = f"Fixed karana: {kname}"
    else:
        score = 8
        note = f"Movable karana: {kname}"

    return {"score": score, "max": 10, "karana": kname, "note": note}


def _score_vara(vara: Dict[str, Any], activity: str) -> Dict[str, Any]:
    """Score weekday (0-10)."""
    vara_name = vara.get("vara_name", "Monday")
    good_varas = _ACTIVITY_VARA_MAP.get(activity, _ACTIVITY_VARA_MAP["general"])

    if vara_name in good_varas:
        score = 9
        quality = "favorable"
    elif vara_name in _GENERALLY_INAUSPICIOUS_VARAS:
        score = 2
        quality = "unfavorable"
    else:
        score = 5
        quality = "neutral"

    return {
        "score": score,
        "max": 10,
        "vara": vara_name,
        "lord": vara.get("vara_lord", ""),
        "quality": quality,
    }


def _score_inauspicious_periods(
    panchanga: Dict[str, Any],
    dt: datetime,
) -> Dict[str, Any]:
    """Penalty if the given time falls within Rahu Kalam, Yamagandam, or Gulika (0-10)."""
    periods = panchanga.get("inauspicious_periods", {})
    current_time = dt.strftime("%H:%M")
    penalties: List[str] = []

    for period_name in ("rahu_kalam", "yamagandam", "gulika_kalam"):
        p = periods.get(period_name, {})
        if p and p.get("start") and p.get("end"):
            if p["start"] <= current_time <= p["end"]:
                penalties.append(period_name.replace("_", " ").title())

    if penalties:
        score = max(0, 10 - len(penalties) * 4)
    else:
        score = 10

    return {
        "score": score,
        "max": 10,
        "in_inauspicious_period": len(penalties) > 0,
        "triggered": penalties,
    }


def _score_vishti_penalty(karana: Dict[str, Any]) -> Dict[str, Any]:
    """Extra penalty for Vishti Karana (0-5)."""
    is_vishti = karana.get("is_vishti_bhadra", False)
    score = 0 if is_vishti else 5
    return {"score": score, "max": 5, "vishti_active": is_vishti}


def _score_activity_specific(
    panchanga: Dict[str, Any],
    activity: str,
) -> Dict[str, Any]:
    """Activity-specific bonuses/penalties (0-10)."""
    score = 5  # baseline
    notes: List[str] = []

    tithi = panchanga.get("tithi", {})
    nakshatra = panchanga.get("nakshatra", {})
    vara = panchanga.get("vara", {})

    if activity == "marriage":
        # Extra: check for Mrigashira, Rohini, Revati, Anuradha — TOP marriage nakshatras
        top_marriage = {"Mrigashira", "Rohini", "Revati", "Anuradha", "Uttara Phalguni",
                        "Uttara Ashadha", "Uttara Bhadrapada", "Hasta", "Swati", "Magha"}
        if nakshatra.get("nakshatra_name") in top_marriage:
            score += 3
            notes.append(f"{nakshatra['nakshatra_name']} is excellent for marriage")
        # Thursday (Guru Vara) preferred
        if vara.get("vara_name") == "Thursday":
            score += 2
            notes.append("Thursday (Guru Vara) is ideal for marriage")

    elif activity == "business":
        if vara.get("vara_name") == "Wednesday":
            score += 2
            notes.append("Mercury day favors business")

    elif activity == "education":
        # Wednesday (Mercury) or Thursday (Jupiter) ideal
        if vara.get("vara_name") in ("Wednesday", "Thursday"):
            score += 2
            notes.append(f"{vara['vara_name']} favors education")
        if nakshatra.get("nakshatra_name") in ("Hasta", "Shravana", "Pushya"):
            score += 3
            notes.append(f"{nakshatra['nakshatra_name']} is excellent for learning")

    elif activity == "travel":
        if nakshatra.get("nakshatra_name") in ("Ashwini", "Mrigashira", "Punarvasu", "Revati"):
            score += 3
            notes.append(f"{nakshatra['nakshatra_name']} is favorable for travel")

    elif activity == "medical":
        if nakshatra.get("nakshatra_name") in ("Ashwini", "Pushya", "Hasta"):
            score += 3
            notes.append(f"{nakshatra['nakshatra_name']} (healing nakshatra)")

    elif activity == "property" or activity == "griha_pravesh":
        if nakshatra.get("nakshatra_name") in _FIXED_NAKSHATRAS:
            score += 3
            notes.append("Fixed nakshatra — excellent for property/home")

    score = max(0, min(10, score))
    return {"score": score, "max": 10, "notes": notes}


# ---------------------------------------------------------------------------
# Tarabala scoring (requires natal Moon nakshatra)
# ---------------------------------------------------------------------------

def _score_tarabala(
    transit_nakshatra: Dict[str, Any],
    natal_nakshatra_num: int,
) -> Dict[str, Any]:
    """Score Tarabala — star-count from natal Moon's nakshatra (0-10).

    Count from natal nakshatra (inclusive) to transit nakshatra.
    Divide by 9 → remainder (1-9) gives the Tara category.
    """
    transit_num = transit_nakshatra.get("nakshatra_number", 1)  # 1-based
    # Count is 1-based inclusive
    count = ((transit_num - natal_nakshatra_num) % 27) + 1
    tara_num = ((count - 1) % 9) + 1  # 1 to 9

    tara_name = TARA_NAMES[tara_num] if 1 <= tara_num <= 9 else "Unknown"

    if tara_num in _AUSPICIOUS_TARAS:
        score = 9
        quality = "auspicious"
    elif tara_num in _INAUSPICIOUS_TARAS:
        score = 2
        quality = "inauspicious"
    else:
        score = 5
        quality = "neutral"

    return {
        "score": score,
        "max": 10,
        "tara_number": tara_num,
        "tara_name": tara_name,
        "count_from_birth": count,
        "quality": quality,
    }


# ---------------------------------------------------------------------------
# Chandrabala scoring (requires natal Moon sign)
# ---------------------------------------------------------------------------

def _score_chandrabala(
    transit_moon_sign: str,
    natal_moon_sign: str,
) -> Dict[str, Any]:
    """Score Chandrabala — Moon's transit house from natal Moon (0-10).

    Favorable houses: 1, 3, 6, 7, 10, 11.
    Unfavorable: 2, 5, 8, 9, 12.  Neutral: 4.
    """
    try:
        transit_idx = NAKSHATRA_NAMES.index(transit_moon_sign)  # won't work for signs
    except ValueError:
        transit_idx = -1


    try:
        t_idx = _SIGNS.index(transit_moon_sign)
        n_idx = _SIGNS.index(natal_moon_sign)
    except ValueError:
        return {"score": 5, "max": 10, "house": 0, "quality": "unknown",
                "note": "Could not determine Moon signs"}

    house = ((t_idx - n_idx) % 12) + 1  # 1-based

    if house in _CHANDRABALA_GOOD:
        score = 9
        quality = "favorable"
    elif house in _CHANDRABALA_BAD:
        score = 2
        quality = "unfavorable"
    else:
        score = 5
        quality = "neutral"

    return {
        "score": score,
        "max": 10,
        "transit_house_from_moon": house,
        "transit_moon_sign": transit_moon_sign,
        "natal_moon_sign": natal_moon_sign,
        "quality": quality,
    }


# ---------------------------------------------------------------------------
# Dosha checks (no natal data needed)
# ---------------------------------------------------------------------------

def _check_dagdha_tithi(
    tithi: Dict[str, Any],
    vara: Dict[str, Any],
) -> Dict[str, Any]:
    """Check for Dagdha (Burnt) Tithi — inauspicious tithi-vara combinations."""
    vara_name = vara.get("vara_name", "")
    tithi_in_paksha = tithi.get("tithi_in_paksha", 0)
    dagdha_set = _DAGDHA_TITHI.get(vara_name, set())
    is_dagdha = tithi_in_paksha in dagdha_set

    return {
        "is_dagdha": is_dagdha,
        "penalty": -3 if is_dagdha else 0,
        "detail": (f"Dagdha Tithi: {tithi.get('tithi_name', '')} on {vara_name} — "
                   "avoid important initiations") if is_dagdha else "",
    }


def _check_panchak(
    nakshatra: Dict[str, Any],
) -> Dict[str, Any]:
    """Check for Panchak — Moon in last 5 nakshatras (Dhanishta to Revati)."""
    nak_num = nakshatra.get("nakshatra_number", 0)
    is_panchak = nak_num in _PANCHAK_NAKSHATRAS

    return {
        "is_panchak": is_panchak,
        "penalty": -3 if is_panchak else 0,
        "detail": (f"Panchak active ({nakshatra.get('nakshatra_name', '')}) — "
                   "avoid travel/south-facing, construction, fuel collection") if is_panchak else "",
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_muhurta(
    moon_lon: float,
    sun_lon: float,
    dt: datetime,
    activity: str = "general",
    lat: float = 28.6139,
    lon: float = 77.2090,
    tz_offset_hours: float = 5.5,
    natal_moon_nakshatra_num: Optional[int] = None,
    natal_moon_sign: Optional[str] = None,
) -> Dict[str, Any]:
    """Score the auspiciousness of a date/time for a given activity.

    Parameters
    ----------
    moon_lon, sun_lon : float
        Sidereal longitudes.
    dt : datetime
        Target datetime.
    activity : str
        One of ACTIVITY_TYPES.
    lat, lon : float
        Geographic coordinates for sunrise/sunset.
    tz_offset_hours : float
        UTC offset.
    natal_moon_nakshatra_num : int, optional
        1-based nakshatra number of natal Moon (for Tarabala).
    natal_moon_sign : str, optional
        Zodiac sign of natal Moon (for Chandrabala).

    Returns
    -------
    dict with panchanga, scoring breakdown, total score, label, recommendations.
    """
    if activity not in ACTIVITY_TYPES:
        activity = "general"

    # Get Panchanga
    panchanga = compute_panchanga(moon_lon, sun_lon, dt, lat, lon, tz_offset_hours)

    # Score each dimension
    tithi_score = _score_tithi(panchanga["tithi"], activity)
    nakshatra_score = _score_nakshatra(panchanga["nakshatra"], activity)
    yoga_score = _score_yoga(panchanga["yoga"])
    karana_score = _score_karana(panchanga["karana"])
    vara_score = _score_vara(panchanga["vara"], activity)
    inauspicious_score = _score_inauspicious_periods(panchanga, dt)
    vishti_score = _score_vishti_penalty(panchanga["karana"])
    activity_score = _score_activity_specific(panchanga, activity)

    # Base total (out of 100)
    total = (
        tithi_score["score"] + nakshatra_score["score"] + yoga_score["score"] +
        karana_score["score"] + vara_score["score"] + inauspicious_score["score"] +
        vishti_score["score"] + activity_score["score"]
    )
    max_score = 100

    scoring: Dict[str, Any] = {
        "tithi": tithi_score,
        "nakshatra": nakshatra_score,
        "yoga": yoga_score,
        "karana": karana_score,
        "vara": vara_score,
        "inauspicious_periods": inauspicious_score,
        "vishti_penalty": vishti_score,
        "activity_specific": activity_score,
    }

    # --- Tarabala (optional — needs natal nakshatra) ---
    if natal_moon_nakshatra_num is not None:
        tarabala = _score_tarabala(panchanga["nakshatra"], natal_moon_nakshatra_num)
        scoring["tarabala"] = tarabala
        total += tarabala["score"]
        max_score += tarabala["max"]

    # --- Chandrabala (optional — needs natal Moon sign) ---
    # Derive transit Moon sign from longitude
    if natal_moon_sign is not None:
        transit_sign = _SIGNS[int(moon_lon / 30.0) % 12]
        chandrabala = _score_chandrabala(transit_sign, natal_moon_sign)
        scoring["chandrabala"] = chandrabala
        total += chandrabala["score"]
        max_score += chandrabala["max"]

    # --- Dosha checks (no natal data needed) ---
    dagdha = _check_dagdha_tithi(panchanga["tithi"], panchanga["vara"])
    panchak = _check_panchak(panchanga["nakshatra"])

    dosha_penalty = dagdha["penalty"] + panchak["penalty"]
    total = max(0, total + dosha_penalty)

    doshas: Dict[str, Any] = {
        "dagdha_tithi": dagdha,
        "panchak": panchak,
        "total_dosha_penalty": dosha_penalty,
    }

    # Normalize score to percentage for consistent labeling
    pct = (total / max_score * 100) if max_score > 0 else 0

    # Label
    if pct >= 80:
        label = "Highly Auspicious"
    elif pct >= 60:
        label = "Auspicious"
    elif pct >= 45:
        label = "Moderately Auspicious"
    elif pct >= 30:
        label = "Below Average"
    else:
        label = "Inauspicious"

    # Recommendations
    recommendations: List[str] = []
    if inauspicious_score["in_inauspicious_period"]:
        recommendations.append("Avoid this time — within inauspicious period(s): " +
                                ", ".join(inauspicious_score["triggered"]))
    if vishti_score["vishti_active"]:
        recommendations.append("Vishti (Bhadra) Karana active — strongly avoid important activities")
    if nakshatra_score["quality"] == "unfavorable":
        recommendations.append(f"{nakshatra_score['nakshatra']} is not ideal for {activity}")
    if vara_score["quality"] == "unfavorable":
        recommendations.append(f"{vara_score['vara']} is generally inauspicious for {activity}")
    if dagdha["is_dagdha"]:
        recommendations.append(dagdha["detail"])
    if panchak["is_panchak"]:
        recommendations.append(panchak["detail"])
    if (natal_moon_nakshatra_num is not None and
            scoring.get("tarabala", {}).get("quality") == "inauspicious"):
        recommendations.append(
            f"Tarabala ({scoring['tarabala']['tara_name']}) is inauspicious — "
            "consider a different nakshatra transit")
    if (natal_moon_sign is not None and
            scoring.get("chandrabala", {}).get("quality") == "unfavorable"):
        recommendations.append(
            f"Chandrabala unfavorable (Moon in house "
            f"{scoring['chandrabala']['transit_house_from_moon']} from natal Moon)")
    if pct >= 70:
        recommendations.append(f"Good muhurta for {activity}")

    return {
        "activity": activity,
        "total_score": total,
        "max_score": max_score,
        "percentage": round(pct, 1),
        "label": label,
        "panchanga": panchanga,
        "scoring": scoring,
        "doshas": doshas,
        "recommendations": recommendations,
    }


def compute_muhurta_from_planets(
    planets: Dict[str, Any],
    dt: datetime,
    activity: str = "general",
    lat: float = 28.6139,
    lon: float = 77.2090,
    tz_offset_hours: float = 5.5,
    natal_moon_nakshatra_num: Optional[int] = None,
    natal_moon_sign: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience: extract Moon/Sun from planets dict."""
    moon_lon = planets.get("Moon", {}).get("longitude", 0.0)
    sun_lon = planets.get("Sun", {}).get("longitude", 0.0)
    return compute_muhurta(
        moon_lon, sun_lon, dt, activity, lat, lon, tz_offset_hours,
        natal_moon_nakshatra_num=natal_moon_nakshatra_num,
        natal_moon_sign=natal_moon_sign,
    )
