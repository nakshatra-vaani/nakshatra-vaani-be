"""
astrology_constants.py
----------------------
Centralized astrology constants for the analysis engine.
"""

from typing import Dict, List, Set, Tuple

# 1. Sign Metadata
SIGN_NAMES = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

SIGN_LORDS: Dict[str, str] = {
    "Aries": "Mars",       "Taurus": "Venus",    "Gemini": "Mercury",
    "Cancer": "Moon",      "Leo": "Sun",          "Virgo": "Mercury",
    "Libra": "Venus",      "Scorpio": "Mars",     "Sagittarius": "Jupiter",
    "Capricorn": "Saturn", "Aquarius": "Saturn",  "Pisces": "Jupiter",
}

# 2. Planet Metadata
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]

PLANET_OWN_SIGNS: Dict[str, Set[str]] = {
    "Sun":     {"Leo"},
    "Moon":    {"Cancer"},
    "Mars":    {"Aries", "Scorpio"},
    "Mercury": {"Gemini", "Virgo"},
    "Jupiter": {"Sagittarius", "Pisces"},
    "Venus":   {"Taurus", "Libra"},
    "Saturn":  {"Capricorn", "Aquarius"},
    "Rahu":    {"Aquarius"},
    "Ketu":    {"Scorpio"},
}

PLANET_EXALTATION: Dict[str, str] = {
    "Sun": "Aries", "Moon": "Taurus", "Mars": "Capricorn",
    "Mercury": "Virgo", "Jupiter": "Cancer", "Venus": "Pisces",
    "Saturn": "Libra", "Rahu": "Taurus", "Ketu": "Scorpio"
}

PLANET_DEBILITATION: Dict[str, str] = {
    "Sun": "Libra", "Moon": "Scorpio", "Mars": "Cancer",
    "Mercury": "Pisces", "Jupiter": "Capricorn", "Venus": "Virgo",
    "Saturn": "Aries", "Rahu": "Scorpio", "Ketu": "Taurus"
}

# Exact exaltation/debilitation degrees (BPHS Ch. 3)
PLANET_EXALT_DEGREES: Dict[str, float] = {
    "Sun":     10.0,   # Aries 10°
    "Moon":    33.0,   # Taurus 3°
    "Mars":   298.0,   # Capricorn 28°
    "Mercury": 165.0,  # Virgo 15°
    "Jupiter":  95.0,  # Cancer 5°
    "Venus":   357.0,  # Pisces 27°
    "Saturn":  200.0,  # Libra 20°
}

PLANET_DEBIL_DEGREES: Dict[str, float] = {
    "Sun":    190.0,   # Libra 10°
    "Moon":   213.0,   # Scorpio 3°
    "Mars":   118.0,   # Cancer 28°
    "Mercury": 345.0,  # Pisces 15°
    "Jupiter": 275.0,  # Capricorn 5°
    "Venus":   177.0,  # Virgo 27°
    "Saturn":   20.0,  # Aries 20°
}

NATURAL_BENEFICS = frozenset({"Jupiter", "Venus", "Mercury", "Moon"})
NATURAL_MALEFICS = frozenset({"Sun", "Mars", "Saturn", "Rahu", "Ketu"})

# 3. House Groupings
KENDRA_HOUSES   = frozenset({1, 4, 7, 10})
TRINE_HOUSES    = frozenset({1, 5, 9})
DUSTHANA_HOUSES = frozenset({6, 8, 12})
UPACHAYA_HOUSES = frozenset({3, 6, 10, 11})
MARAKA_HOUSES   = frozenset({2, 7})

# 4. Special Strengths
DIG_BALA_HOUSES: Dict[str, int] = {
    "Jupiter": 1,   "Mercury": 1,
    "Sun":    10,   "Mars":   10,
    "Moon":    4,   "Venus":   4,
    "Saturn":  7,
}

# Moolatrikona ranges (Sign, Start, End)
MOOLATRIKONA_RANGES: Dict[str, Tuple[str, float, float]] = {
    "Sun":     ("Leo",         0.0,  20.0),
    "Moon":    ("Taurus",      4.0,  20.0),
    "Mars":    ("Aries",       0.0,  12.0),
    "Mercury": ("Virgo",      16.0,  20.0),
    "Jupiter": ("Sagittarius",  0.0,  10.0),
    "Venus":   ("Libra",       0.0,  15.0),
    "Saturn":  ("Aquarius",     0.0,  20.0),
}

# 5. Strength Thresholds
WEAK_THRESHOLD      = 40
VERY_WEAK_THRESHOLD = 25

# 6. Natural Friendships (BPHS Ch. 3)
PLANET_FRIENDS: Dict[str, Set[str]] = {
    "Sun":     {"Moon", "Mars", "Jupiter"},
    "Moon":    {"Sun", "Mercury"},
    "Mars":    {"Sun", "Moon", "Jupiter"},
    "Mercury": {"Sun", "Venus"},
    "Jupiter": {"Sun", "Moon", "Mars"},
    "Venus":   {"Mercury", "Saturn"},
    "Saturn":  {"Mercury", "Venus"},
    "Rahu":    {"Venus", "Saturn"},
    "Ketu":    {"Mars", "Jupiter"},
}

PLANET_ENEMIES: Dict[str, Set[str]] = {
    "Sun":     {"Venus", "Saturn"},
    "Moon":    {"Rahu", "Ketu"},
    "Mars":    {"Mercury", "Rahu"},
    "Mercury": {"Moon", "Rahu", "Ketu"},
    "Jupiter": {"Mercury", "Venus", "Rahu", "Ketu"},
    "Venus":   {"Sun", "Moon", "Rahu", "Ketu"},
    "Saturn":  {"Sun", "Moon", "Mars", "Rahu", "Ketu"},
    "Rahu":    {"Sun", "Moon", "Mars"},
    "Ketu":    {"Venus", "Saturn", "Mercury"},
}

# 7. Vimshottari Mahadasha (BPHS Ch. 46)
VIMSHOTTARI_DURATIONS: Dict[str, float] = {
    "Ketu": 7.0, "Venus": 20.0, "Sun": 6.0, "Moon": 10.0,
    "Mars": 7.0, "Rahu": 18.0, "Jupiter": 16.0, "Saturn": 19.0, "Mercury": 17.0,
}

VIMSHOTTARI_SEQUENCE: List[str] = [
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"
]

# 8. Dignity Lords (Helper maps for NBRY)
PLANET_DEBIL_SIGN_LORDS: Dict[str, str] = {
    p: SIGN_LORDS.get(PLANET_DEBILITATION.get(p, ""), "")
    for p in PLANET_DEBILITATION if PLANET_DEBILITATION.get(p)
}

PLANET_EXALT_SIGN_LORDS: Dict[str, str] = {
    p: SIGN_LORDS.get(PLANET_EXALTATION.get(p, ""), "")
    for p in PLANET_EXALTATION if PLANET_EXALTATION.get(p)
}

# 9. Panchanga Metadata
NAKSHATRA_NAMES = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira",
    "Ardra", "Punarvasu", "Pushya", "Ashlesha", "Magha",
    "Purva Phalguni", "Uttara Phalguni", "Hasta", "Chitra", "Swati",
    "Vishakha", "Anuradha", "Jyeshtha", "Mula", "Purva Ashadha",
    "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
]

TITHI_NAMES = [
    "Shukla Pratipada", "Shukla Dwitiya", "Shukla Tritiya",
    "Shukla Chaturthi", "Shukla Panchami", "Shukla Shashthi",
    "Shukla Saptami", "Shukla Ashtami", "Shukla Navami",
    "Shukla Dashami", "Shukla Ekadashi", "Shukla Dwadashi",
    "Shukla Trayodashi", "Shukla Chaturdashi", "Purnima",
    "Krishna Pratipada", "Krishna Dwitiya", "Krishna Tritiya",
    "Krishna Chaturthi", "Krishna Panchami", "Krishna Shashthi",
    "Krishna Saptami", "Krishna Ashtami", "Krishna Navami",
    "Krishna Dashami", "Krishna Ekadashi", "Krishna Dwadashi",
    "Krishna Trayodashi", "Krishna Chaturdashi", "Amavasya",
]

YOGA_NAMES = [
    "Vishkambha", "Priti", "Ayushman", "Saubhagya", "Shobhana",
    "Atiganda", "Sukarma", "Dhriti", "Shula", "Ganda",
    "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra",
    "Siddhi", "Vyatipata", "Variyan", "Parigha", "Shiva",
    "Siddha", "Sadhya", "Shubha", "Shukla", "Brahma",
    "Indra", "Vaidhriti",
]

VARA_NAMES = [
    "Sunday", "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday",
]

VARA_LORDS = [
    "Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn",
]
