"""Shared Vedic astrology constants and helpers for all report modules.

Centralises every lookup table and utility function that was previously
duplicated across health.py, wealth.py, children.py, education.py and
spirituality.py.  Importing from here eliminates ~100 duplicated lines
per report file and ensures consistency.

Also provides:
  - Functional benefic / malefic classification  (from remedies.py logic)
  - House-level aspect (drishti) lookup helpers
  - Ashtakavarga bindu integration helpers
"""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

# ═══════════════════════════════════════════════════════════════════════════
# ZODIAC — signs, lords, elements, qualities
# ═══════════════════════════════════════════════════════════════════════════

ZODIAC_SIGNS: List[str] = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

SIGN_INDEX: Dict[str, int] = {s: i for i, s in enumerate(ZODIAC_SIGNS)}

SIGN_LORDS: Dict[str, str] = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury",
    "Cancer": "Moon", "Leo": "Sun", "Virgo": "Mercury",
    "Libra": "Venus", "Scorpio": "Mars", "Sagittarius": "Jupiter",
    "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}

SIGN_ELEMENT: Dict[str, str] = {
    "Aries": "Fire", "Taurus": "Earth", "Gemini": "Air",
    "Cancer": "Water", "Leo": "Fire", "Virgo": "Earth",
    "Libra": "Air", "Scorpio": "Water", "Sagittarius": "Fire",
    "Capricorn": "Earth", "Aquarius": "Air", "Pisces": "Water",
}

SIGN_QUALITY: Dict[str, str] = {
    "Aries": "Cardinal", "Taurus": "Fixed", "Gemini": "Dual",
    "Cancer": "Cardinal", "Leo": "Fixed", "Virgo": "Dual",
    "Libra": "Cardinal", "Scorpio": "Fixed", "Sagittarius": "Dual",
    "Capricorn": "Cardinal", "Aquarius": "Fixed", "Pisces": "Dual",
}

# Sign quality groups (useful shortcuts)
FIXED_SIGNS: FrozenSet[str]   = frozenset({"Taurus", "Leo", "Scorpio", "Aquarius"})
MOVABLE_SIGNS: FrozenSet[str] = frozenset({"Aries", "Cancer", "Libra", "Capricorn"})
DUAL_SIGNS: FrozenSet[str]    = frozenset({"Gemini", "Virgo", "Sagittarius", "Pisces"})

PLANET_OWN_SIGNS: Dict[str, List[str]] = {
    "Sun": ["Leo"], "Moon": ["Cancer"],
    "Mars": ["Aries", "Scorpio"], "Mercury": ["Gemini", "Virgo"],
    "Jupiter": ["Sagittarius", "Pisces"], "Venus": ["Taurus", "Libra"],
    "Saturn": ["Capricorn", "Aquarius"],
    "Rahu": ["Aquarius"], "Ketu": ["Scorpio"],
}

EXALT_SIGN: Dict[str, str] = {
    "Sun": "Aries", "Moon": "Taurus", "Mars": "Capricorn",
    "Mercury": "Virgo", "Jupiter": "Cancer", "Venus": "Pisces",
    "Saturn": "Libra", "Rahu": "Taurus", "Ketu": "Scorpio",
}

DEBIL_SIGN: Dict[str, str] = {
    "Sun": "Libra", "Moon": "Scorpio", "Mars": "Cancer",
    "Mercury": "Pisces", "Jupiter": "Capricorn", "Venus": "Virgo",
    "Saturn": "Aries", "Rahu": "Scorpio", "Ketu": "Taurus",
}

# Moolatrikona signs (planet → sign)
MOOLATRIKONA_SIGN: Dict[str, str] = {
    "Sun": "Leo", "Moon": "Taurus", "Mars": "Aries",
    "Mercury": "Virgo", "Jupiter": "Sagittarius", "Venus": "Libra",
    "Saturn": "Aquarius",
}

# ═══════════════════════════════════════════════════════════════════════════
# NATURAL BENEFIC / MALEFIC
# ═══════════════════════════════════════════════════════════════════════════

NATURAL_MALEFICS: FrozenSet[str] = frozenset({"Sun", "Mars", "Saturn", "Rahu", "Ketu"})
NATURAL_BENEFICS: FrozenSet[str] = frozenset({"Jupiter", "Venus", "Mercury", "Moon"})
ALL_PLANETS: List[str] = [
    "Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu",
]

# ═══════════════════════════════════════════════════════════════════════════
# HOUSE GROUPS
# ═══════════════════════════════════════════════════════════════════════════

KENDRA: FrozenSet[int]   = frozenset({1, 4, 7, 10})
TRIKONA: FrozenSet[int]  = frozenset({1, 5, 9})
DUSTHANA: FrozenSet[int] = frozenset({6, 8, 12})
UPACHAYA: FrozenSet[int] = frozenset({3, 6, 10, 11})
MARAKA: FrozenSet[int]   = frozenset({2, 7})
MOKSHA_HOUSES: FrozenSet[int] = frozenset({4, 8, 12})

# ═══════════════════════════════════════════════════════════════════════════
# BODY PART MAPPING (classical Vedic — Kala Purusha)
# ═══════════════════════════════════════════════════════════════════════════

SIGN_BODY_PARTS: Dict[str, str] = {
    "Aries": "Head, Brain, Face",
    "Taurus": "Throat, Neck, Voice",
    "Gemini": "Shoulders, Arms, Lungs",
    "Cancer": "Chest, Stomach, Breasts",
    "Leo": "Heart, Spine, Upper Back",
    "Virgo": "Intestines, Digestive System",
    "Libra": "Kidneys, Lower Back, Skin",
    "Scorpio": "Reproductive Organs, Colon",
    "Sagittarius": "Hips, Thighs, Liver",
    "Capricorn": "Knees, Bones, Joints",
    "Aquarius": "Ankles, Calves, Circulation",
    "Pisces": "Feet, Lymphatic System, Immune",
}

# Ayurvedic dosha by sign element
ELEMENT_TO_DOSHA: Dict[str, str] = {
    "Fire": "Pitta",
    "Earth": "Kapha",
    "Air": "Vata",
    "Water": "Kapha",
}

# Fertile / barren signs
FERTILE_SIGNS: FrozenSet[str] = frozenset({
    "Cancer", "Scorpio", "Pisces", "Taurus", "Virgo", "Capricorn",
})
BARREN_SIGNS: FrozenSet[str] = frozenset({
    "Aries", "Leo", "Sagittarius", "Gemini", "Libra", "Aquarius",
})

# Intellectual signs (education module)
INTELLECTUAL_SIGNS: FrozenSet[str] = frozenset({
    "Gemini", "Virgo", "Libra", "Aquarius", "Sagittarius",
})

# Spiritual signs (spirituality module)
SPIRITUAL_SIGNS: FrozenSet[str] = frozenset({
    "Cancer", "Scorpio", "Pisces", "Sagittarius",
})

# Wealth-specific house groups
WEALTH_HOUSES: FrozenSet[int] = frozenset({2, 5, 9, 11})

# ═══════════════════════════════════════════════════════════════════════════
# COMBUSTION ORBS (degrees from Sun)
# ═══════════════════════════════════════════════════════════════════════════

COMBUST_ORBS: Dict[str, float] = {
    "Moon": 12.0, "Mars": 17.0, "Mercury": 14.0,
    "Jupiter": 11.0, "Venus": 10.0, "Saturn": 15.0,
}

# ═══════════════════════════════════════════════════════════════════════════
# DRISHTI (aspect) — sign-distance rules for each planet
# ═══════════════════════════════════════════════════════════════════════════

# Forward sign-distances (house gaps) where each planet casts aspect
DRISHTI_RULES: Dict[str, List[int]] = {
    "Sun": [7], "Moon": [7], "Mercury": [7], "Venus": [7],
    "Mars": [4, 7, 8], "Jupiter": [5, 7, 9], "Saturn": [3, 7, 10],
    "Rahu": [5, 7, 9], "Ketu": [5, 7, 9],
}


# ═══════════════════════════════════════════════════════════════════════════
# PLANET HEALTH SIGNIFICATIONS
# ═══════════════════════════════════════════════════════════════════════════

PLANET_HEALTH: Dict[str, str] = {
    "Sun": "Vitality, Heart, Eyes, Bones, Immune System",
    "Moon": "Mind, Fluids, Blood, Stomach, Fertility",
    "Mars": "Blood, Muscles, Surgery, Inflammation, Accidents",
    "Mercury": "Nervous System, Skin, Speech, Intellect",
    "Jupiter": "Liver, Fat, Growth, Diabetes, Tumors",
    "Venus": "Reproductive System, Kidneys, Eyes, Throat",
    "Saturn": "Chronic Disease, Bones, Teeth, Aging, Depression",
    "Rahu": "Mysterious Illness, Poison, Phobias, Addiction",
    "Ketu": "Skin Disease, Injuries, Spiritual Distress, Viral",
}


# ═══════════════════════════════════════════════════════════════════════════
# SAFE-ACCESS HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def safe_get(d: Any, *keys: str, default: Any = None) -> Any:
    """Safely traverse nested dicts."""
    for k in keys:
        if isinstance(d, dict):
            d = d.get(k, default)
        else:
            return default
    return d


# ═══════════════════════════════════════════════════════════════════════════
# HOUSE / SIGN / LORD LOOKUP HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def get_planet_house(planet_name: str, planets: Dict, houses: Dict) -> int:
    """Return 1-based house number for *planet_name*.  Falls back to 1."""
    p = planets.get(planet_name, {})
    h = p.get("house")
    if isinstance(h, int) and 1 <= h <= 12:
        return h
    if isinstance(h, str):
        try:
            return int(h.replace("H", ""))
        except (ValueError, TypeError):
            pass
    lon = p.get("longitude")
    if lon is not None:
        for i in range(1, 13):
            hdata = houses.get(f"H{i}", {})
            hsign = hdata.get("sign") or hdata.get("rashi")
            if hsign and hsign in SIGN_INDEX:
                idx = SIGN_INDEX[hsign]
                if idx * 30 <= float(lon) % 360 < (idx + 1) * 30:
                    return i
    return 1


def get_planets_in_house(house_num: int, planets: Dict, houses: Dict) -> List[str]:
    """List planet names occupying *house_num*."""
    return [
        p for p in planets
        if p not in ("Asc", "Ascendant", "asc")
        and get_planet_house(p, planets, houses) == house_num
    ]


def get_sign_of_house(house_num: int, houses: Dict) -> str:
    """Return zodiac sign on the cusp of *house_num*."""
    hdata = houses.get(f"H{house_num}", {})
    return hdata.get("sign") or hdata.get("rashi") or "Aries"


def get_house_lord(house_num: int, houses: Dict) -> str:
    """Return ruling planet of *house_num*."""
    return SIGN_LORDS.get(get_sign_of_house(house_num, houses), "")


def get_houses_owned(planet: str, houses: Dict) -> List[int]:
    """Return list of house numbers owned (lorded) by *planet*."""
    owned: List[int] = []
    for h in range(1, 13):
        if get_house_lord(h, houses) == planet:
            owned.append(h)
    return owned


# ═══════════════════════════════════════════════════════════════════════════
# STRENGTH / WEAKNESS HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def is_planet_strong(name: str, planets: Dict, houses: Dict, strengths: Dict) -> bool:
    """Planet is strong if exalted, in own sign, or strength score ≥ 60."""
    p = planets.get(name, {})
    sign = p.get("sign") or p.get("rashi") or ""
    if sign == EXALT_SIGN.get(name):
        return True
    if SIGN_LORDS.get(sign, "") == name:
        return True
    s = strengths.get(name, {})
    return s.get("score", s.get("total", 50)) >= 60


def is_planet_weak(name: str, planets: Dict, houses: Dict, strengths: Dict) -> bool:
    """Planet is weak if debilitated or strength score < 35."""
    p = planets.get(name, {})
    sign = p.get("sign") or p.get("rashi") or ""
    if sign == DEBIL_SIGN.get(name):
        return True
    s = strengths.get(name, {})
    return s.get("score", s.get("total", 50)) < 35


def is_combust(planet: str, planets: Dict) -> bool:
    """True if *planet* is within combustion orb of the Sun."""
    orb = COMBUST_ORBS.get(planet, 0)
    if orb == 0 or planet == "Sun":
        return False
    p_data = planets.get(planet, {})
    s_data = planets.get("Sun", {})
    if "is_combust" in p_data:
        return bool(p_data["is_combust"])
    try:
        diff = abs(float(p_data.get("longitude", 0)) - float(s_data.get("longitude", 0)))
        if diff > 180:
            diff = 360 - diff
        return diff <= orb
    except Exception:
        return False


def is_retrograde(planet: str, planets: Dict) -> bool:
    """True if planet is retrograde."""
    p = planets.get(planet, {})
    return bool(p.get("is_retrograde") or p.get("retrograde"))


def count_malefics_in_house(house_num: int, planets: Dict, houses: Dict) -> int:
    """Count natural malefics in *house_num*."""
    occupants = get_planets_in_house(house_num, planets, houses)
    return sum(1 for p in occupants if p in NATURAL_MALEFICS)


def count_benefics_in_house(house_num: int, planets: Dict, houses: Dict) -> int:
    """Count natural benefics in *house_num*."""
    occupants = get_planets_in_house(house_num, planets, houses)
    return sum(1 for p in occupants if p in NATURAL_BENEFICS)


# ═══════════════════════════════════════════════════════════════════════════
# FUNCTIONAL BENEFIC / MALEFIC CLASSIFICATION  (from BPHS logic)
# ═══════════════════════════════════════════════════════════════════════════

def classify_functional_nature(planet: str, houses: Dict) -> str:
    """Classify a planet's functional nature based on Lagna-specific lordship.

    Returns one of:
      lagna_lord, yogakaraka, trikona_lord, kendra_lord,
      maraka, malefic, neutral, nodes
    """
    if planet in ("Rahu", "Ketu"):
        return "nodes"

    owned = get_houses_owned(planet, houses)
    if not owned:
        return "neutral"
    owns_set = set(owned)

    if 1 in owns_set:
        return "lagna_lord"

    pure_kendra   = owns_set & {4, 7, 10}
    pure_trikona  = owns_set & {5, 9}
    pure_dusthana = owns_set & {6, 8, 12}

    # Yogakaraka: rules a kendra AND a trikona with no dusthana overlap
    clean_kendra  = pure_kendra  - DUSTHANA
    clean_trikona = pure_trikona - DUSTHANA
    if clean_kendra and clean_trikona:
        return "yogakaraka"

    # Trikona lord without 6th/8th contamination
    if pure_trikona and not (owns_set & {6, 8}):
        return "trikona_lord"

    # 6th lord without trikona → malefic
    if 6 in owns_set and not pure_trikona:
        return "malefic"

    # 8th lord without trikona → malefic
    if 8 in owns_set and not pure_trikona:
        return "malefic"

    # 7th lord alone (maraka) — no trikona
    if 7 in owns_set and not pure_trikona:
        if owns_set <= {2, 7}:
            return "maraka"

    # 2nd lord (mild maraka) without trikona
    if 2 in owns_set and not pure_trikona:
        if owns_set <= {2, 3, 6, 11}:
            return "maraka"

    # Kendra lords (4th, 10th) — neutral-positive
    if owns_set & {4, 10} and not pure_dusthana:
        return "kendra_lord"

    return "neutral"


def is_functional_benefic(planet: str, houses: Dict) -> bool:
    """True if the planet is functionally beneficial for this Lagna."""
    nature = classify_functional_nature(planet, houses)
    return nature in ("lagna_lord", "yogakaraka", "trikona_lord", "kendra_lord")


def is_functional_malefic(planet: str, houses: Dict) -> bool:
    """True if the planet is functionally malefic for this Lagna."""
    nature = classify_functional_nature(planet, houses)
    return nature in ("malefic", "maraka")


# ═══════════════════════════════════════════════════════════════════════════
# DRISHTI (ASPECT) HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def planets_aspecting_house(house_num: int, planets: Dict, houses: Dict) -> List[str]:
    """Return planet names that cast a Vedic aspect on *house_num*.

    Checks ALL planets (not just occupants) for their special aspects.
    """
    aspecting: List[str] = []
    for p_name in ALL_PLANETS:
        if p_name not in planets:
            continue
        p_house = get_planet_house(p_name, planets, houses)
        for dist in DRISHTI_RULES.get(p_name, [7]):
            target = ((p_house + dist - 2) % 12) + 1
            if target == house_num:
                aspecting.append(p_name)
                break          # avoid double-counting same planet
    return aspecting


def planet_aspects_house(planet: str, house_num: int, planets: Dict, houses: Dict) -> bool:
    """True if *planet* aspects *house_num* via Vedic drishti rules."""
    if planet not in planets:
        return False
    p_house = get_planet_house(planet, planets, houses)
    for dist in DRISHTI_RULES.get(planet, [7]):
        target = ((p_house + dist - 2) % 12) + 1
        if target == house_num:
            return True
    return False


def malefics_aspecting_house(house_num: int, planets: Dict, houses: Dict) -> List[str]:
    """Return natural malefics aspecting *house_num*."""
    return [p for p in planets_aspecting_house(house_num, planets, houses)
            if p in NATURAL_MALEFICS]


def benefics_aspecting_house(house_num: int, planets: Dict, houses: Dict) -> List[str]:
    """Return natural benefics aspecting *house_num*."""
    return [p for p in planets_aspecting_house(house_num, planets, houses)
            if p in NATURAL_BENEFICS]


def planet_aspects_planet(p1: str, p2: str, planets: Dict, houses: Dict) -> bool:
    """True if *p1* casts an aspect on *p2*."""
    h2 = get_planet_house(p2, planets, houses)
    return planet_aspects_house(p1, h2, planets, houses)


def are_conjunct(p1: str, p2: str, planets: Dict, houses: Dict) -> bool:
    """True if *p1* and *p2* occupy the same house."""
    return get_planet_house(p1, planets, houses) == get_planet_house(p2, planets, houses)


# ═══════════════════════════════════════════════════════════════════════════
# ASHTAKAVARGA HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def get_house_ashtakavarga_score(house_num: int, ashtakavarga: Optional[Dict]) -> Optional[int]:
    """Return SAV (Sarvashtakavarga) bindu count for *house_num*.

    ``ashtakavarga`` is the dict produced by ``compute_ashtakavarga()`` /
    ``compute_reduced_ashtakavarga()`` — keys are ``"H1"``..``"H12"`` or
    sign names.
    """
    if not ashtakavarga:
        return None
    # Try "sarva" / "sarvashtakavarga" sub-dict first
    sarva = ashtakavarga.get("sarva") or ashtakavarga.get("sarvashtakavarga") or ashtakavarga
    hk = f"H{house_num}"
    v = sarva.get(hk) or sarva.get(str(house_num))
    if v is not None:
        return int(v) if not isinstance(v, int) else v
    return None


def is_house_strong_by_ashtakavarga(house_num: int, ashtakavarga: Optional[Dict],
                                     threshold: int = 28) -> Optional[bool]:
    """True if SAV bindus for *house_num* ≥ threshold (default 28)."""
    score = get_house_ashtakavarga_score(house_num, ashtakavarga)
    if score is None:
        return None
    return score >= threshold


# ═══════════════════════════════════════════════════════════════════════════
# KEMADRUMA YOGA  (Moon isolation — affects multiple reports)
# ═══════════════════════════════════════════════════════════════════════════

def has_kemadruma_yoga(planets: Dict, houses: Dict) -> bool:
    """True if Moon has no planet (except Sun/Rahu/Ketu) in 2nd or 12th from it."""
    moon_house = get_planet_house("Moon", planets, houses)
    h2_from_moon = (moon_house % 12) + 1           # next house
    h12_from_moon = ((moon_house - 2) % 12) + 1    # previous house
    real_planets = {"Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
    occ_2  = set(get_planets_in_house(h2_from_moon, planets, houses)) & real_planets
    occ_12 = set(get_planets_in_house(h12_from_moon, planets, houses)) & real_planets
    if not occ_2 and not occ_12:
        return True
    return False


# ═══════════════════════════════════════════════════════════════════════════
# GAJAKESARI YOGA  (Jupiter in kendra from Moon — used by multiple reports)
# ═══════════════════════════════════════════════════════════════════════════

def has_gajakesari_yoga(planets: Dict, houses: Dict) -> bool:
    """True if Jupiter is in a kendra (1/4/7/10) from Moon."""
    moon_h = get_planet_house("Moon", planets, houses)
    jup_h  = get_planet_house("Jupiter", planets, houses)
    offset = ((jup_h - moon_h) % 12)     # 0-based gap
    return (offset + 1) in KENDRA         # 1-based kendra set


# ═══════════════════════════════════════════════════════════════════════════
# VIPARITA RAJA YOGA  (lords of 6/8/12 placed in each other's houses)
# ═══════════════════════════════════════════════════════════════════════════

def has_viparita_raja_yoga(planets: Dict, houses: Dict) -> bool:
    """True if any lord of 6/8/12 is placed in another 6/8/12 house."""
    dusthana_nums = [6, 8, 12]
    for h in dusthana_nums:
        lord = get_house_lord(h, houses)
        if not lord:
            continue
        lord_house = get_planet_house(lord, planets, houses)
        if lord_house in dusthana_nums and lord_house != h:
            return True
    return False


# ═══════════════════════════════════════════════════════════════════════════
# GURU-CHANDAL YOGA  (Jupiter + Rahu conjunction)
# ═══════════════════════════════════════════════════════════════════════════

def has_guru_chandal_yoga(planets: Dict, houses: Dict) -> bool:
    """True if Jupiter and Rahu are conjunct (same house)."""
    return are_conjunct("Jupiter", "Rahu", planets, houses)


# ═══════════════════════════════════════════════════════════════════════════
# SHARED ANALYSIS HELPERS (Kuja Dosha, Labeling)
# ═══════════════════════════════════════════════════════════════════════════

def compute_kuja_dosha(planets: Dict, lagna_sign: Optional[str] = None) -> Dict[str, Any]:
    """Detect Kuja Dosha (Mangal Dosha) — Mars in H1/H4/H7/H8/H12 from Lagna.

    Cancellation rules (Parashara / Muhurta Chintamani):
      1. Mars in own sign (Aries, Scorpio) or exalted (Capricorn)
      2. Jupiter conjunct Mars (same house)
      3. Jupiter in H1 or H7
      4. Venus in H7
      5. Moon in H1
      6. Lagna is Aries, Scorpio, Aquarius, Cancer, Capricorn, or Leo
    """
    mars = planets.get("Mars", {})
    if not isinstance(mars, dict):
        return {"present": False, "mars_house": None, "cancelled": False, "cancel_reasons": []}

    mars_house = int(mars["house"]) if mars.get("house") is not None else None
    dosha_houses = {1, 4, 7, 8, 12}
    present = mars_house in dosha_houses if mars_house else False

    if not present:
        return {"present": False, "mars_house": mars_house, "cancelled": False, "cancel_reasons": []}

    cancel_reasons: List[str] = []

    rashi = mars.get("rashi") or mars.get("sign") or ""
    if rashi in ("Aries", "Scorpio"):
        cancel_reasons.append("Mars_in_own_sign")
    if mars.get("is_exalted") or rashi == EXALT_SIGN.get("Mars"):
        cancel_reasons.append("Mars_exalted")

    _jup = planets.get("Jupiter") or {}
    jup_h = int(_jup.get("house", 0)) if _jup.get("house") else 0
    if jup_h and jup_h == mars_house:
        cancel_reasons.append("Jupiter_conjunct_Mars")
    if jup_h in (1, 7):
        cancel_reasons.append(f"Jupiter_in_H{jup_h}")

    _ven = planets.get("Venus") or {}
    if int(_ven.get("house", 0)) == 7:
        cancel_reasons.append("Venus_in_H7")

    _moo = planets.get("Moon") or {}
    if int(_moo.get("house", 0)) == 1:
        cancel_reasons.append("Moon_in_H1")

    mitigating = {"Aries", "Scorpio", "Aquarius", "Cancer", "Capricorn", "Leo"}
    if lagna_sign and lagna_sign in mitigating:
        cancel_reasons.append(f"Lagna_{lagna_sign}_mitigates_dosha")

    return {
        "present": present,
        "mars_house": mars_house,
        "cancelled": len(cancel_reasons) > 0,
        "cancel_reasons": cancel_reasons,
    }


def get_score_label(score: float, labels: List[Tuple[int, str]]) -> str:
    """Return a descriptive label based on score thresholds."""
    for th, lab in labels:
        if score >= th:
            return lab
    return "Unknown"


# ═══════════════════════════════════════════════════════════════════════════
# SCORE LABEL HELPER (Simple version)
# ═══════════════════════════════════════════════════════════════════════════

def score_to_label(score: int, domain: str = "general") -> str:
    """Convert a 0–100 score to a human-readable label."""
    if score >= 80:
        return f"Excellent {domain} Indications"
    if score >= 65:
        return f"Good {domain} Indications"
    if score >= 50:
        return f"Moderate {domain} Indications"
    if score >= 35:
        return f"Challenging {domain} Indications — Effort Required"
    return f"Difficult {domain} Indications — Remedies Recommended"


# ═══════════════════════════════════════════════════════════════════════════
# KOOTA ANALYSIS HELPERS (Matching)
# ═══════════════════════════════════════════════════════════════════════════

BHAKUT_SEVERE_OFFSETS_6_8: Set[int] = {5, 7}
BHAKUT_SEVERE_OFFSETS_2_12: Set[int] = {1, 11}
BHAKUT_MODERATE_OFFSETS_5_9: Set[int] = {4, 8}

NADI_MAP: Dict[int, str] = {
    1: "Aadi", 2: "Madhya", 3: "Antya", 4: "Aadi", 5: "Madhya", 6: "Antya",
    7: "Aadi", 8: "Madhya", 9: "Antya", 10: "Aadi", 11: "Madhya", 12: "Antya",
    13: "Aadi", 14: "Madhya", 15: "Antya", 16: "Aadi", 17: "Madhya", 18: "Antya",
    19: "Aadi", 20: "Madhya", 21: "Antya", 22: "Aadi", 23: "Madhya", 24: "Antya",
    25: "Aadi", 26: "Madhya", 27: "Antya",
}

TARA_AUSPICIOUS: Set[int] = {1, 2, 4, 6, 8, 9}
TARA_INAUSPICIOUS: Set[int] = {3, 5, 7}


def analyze_bhakut(rashi_a: str, rashi_b: str) -> Dict[str, Any]:
    """Analyze Moon-sign relationship (Bhakut)."""
    idx_a = SIGN_INDEX.get(rashi_a)
    idx_b = SIGN_INDEX.get(rashi_b)

    if idx_a is None or idx_b is None:
        return {
            "offset": None,
            "dosh_type": None,
            "score": 10.0,
            "reason": "Insufficient data",
            "rashi_a": rashi_a,
            "rashi_b": rashi_b,
            "is_cancelled": False
        }

    offset = (idx_b - idx_a) % 12
    rev_offset = (idx_a - idx_b) % 12

    dosh_type = None
    if offset in BHAKUT_SEVERE_OFFSETS_6_8 or rev_offset in BHAKUT_SEVERE_OFFSETS_6_8:
        dosh_type = "6-8 (Shatashtak)"
    elif offset in BHAKUT_SEVERE_OFFSETS_2_12 or rev_offset in BHAKUT_SEVERE_OFFSETS_2_12:
        dosh_type = "2-12 (Dwi-Dwadash)"
    elif offset in BHAKUT_MODERATE_OFFSETS_5_9 or rev_offset in BHAKUT_MODERATE_OFFSETS_5_9:
        dosh_type = "5-9 (Navamansh Pancham)"

    # Friendship check (exception)
    from app.core.reports.matching.config import are_lords_friends
    lord_a = SIGN_LORDS.get(rashi_a, "")
    lord_b = SIGN_LORDS.get(rashi_b, "")
    is_cancelled = are_lords_friends(lord_a, lord_b) if lord_a and lord_b else False

    score = 10.0
    if dosh_type == "6-8 (Shatashtak)":
        score = 4.0 if is_cancelled else 0.0
    elif dosh_type == "2-12 (Dwi-Dwadash)":
        score = 6.0 if is_cancelled else 3.0
    elif dosh_type == "5-9 (Navamansh Pancham)":
        score = 8.0 if is_cancelled else 7.0

    return {
        "offset": offset,
        "dosh_type": dosh_type,
        "is_cancelled": is_cancelled,
        "score": score,
        "rashi_a": rashi_a,
        "rashi_b": rashi_b,
    }


def analyze_nadi(nak_idx_a: int, nak_idx_b: int, rashi_a: str = "", rashi_b: str = "", 
                 nak_name_a: str = "", nak_name_b: str = "") -> Dict[str, Any]:
    """Analyze Nadi compatibility."""
    nadi_a = NADI_MAP.get(nak_idx_a, "Unknown")
    nadi_b = NADI_MAP.get(nak_idx_b, "Unknown")

    if nadi_a == "Unknown" or nadi_b == "Unknown":
        return {
            "nadi_a": nadi_a,
            "nadi_b": nadi_b,
            "dosh_present": False,
            "cancelled": False,
            "exceptions": [],
            "score": 12.0,
            "reason": "Insufficient data"
        }

    dosh_present = (nadi_a == nadi_b)
    exceptions = []

    if dosh_present:
        if nak_name_a and nak_name_a == nak_name_b:
            exceptions.append("Same_nakshatra")
        if rashi_a and rashi_a == rashi_b:
            exceptions.append("Same_rashi")
        
        # Check nakshatra lord
        _LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
        lord_a = _LORDS[(nak_idx_a - 1) % 9]
        lord_b = _LORDS[(nak_idx_b - 1) % 9]
        if lord_a == lord_b and not exceptions:
            exceptions.append("Same_nakshatra_lord")

    cancelled = len(exceptions) > 0
    
    # Scoring logic from layer_emotional
    score = 12.0
    if dosh_present:
        if cancelled:
            score = 4.0
        else:
            score = 2.0

    return {
        "nadi_a": nadi_a,
        "nadi_b": nadi_b,
        "dosh_present": dosh_present,
        "cancelled": cancelled,
        "exceptions": exceptions,
        "score": score
    }
