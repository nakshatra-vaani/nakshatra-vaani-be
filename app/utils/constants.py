"""
constants.py
-----------
Centralized constants and static data used across the application.
Eliminates redundancy by defining once and importing everywhere.
"""

# ─────────────────────────────────────────────────────────────────────────────
# ZODIAC SIGNS (used in all chart generators)
# ─────────────────────────────────────────────────────────────────────────────

ZODIAC_SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

# Zodiac sign indices (for reverse lookup)
SIGN_INDICES = {sign: idx for idx, sign in enumerate(ZODIAC_SIGNS)}


# ─────────────────────────────────────────────────────────────────────────────
# DIVISIONAL CHART METADATA
# ─────────────────────────────────────────────────────────────────────────────
# For each divisional chart:
#   - div: Division factor (how many parts each sign is split into)
#   - offsets: Optional list of sign offsets for each division
#   - special_rule: Optional special handling (e.g., D2 Hora rule for odd/even signs)

DIVISIONAL_CHARTS = {
    "D2": {
        "name": "Hora (Wealth)",
        "div": 2,
        "offsets": None,
        "special_rule": "hora_odd_even"  # Special rule: odd/even sign handling
    },
    "D3": {
        "name": "Drekkana (Siblings)",
        "div": 3,
        "offsets": [0, 4, 8]
    },
    "D4": {
        "name": "Chaturthamsha (Property)",
        "div": 4,
        "offsets": [0, 3, 6, 9]
    },
    "D5": {
        "name": "Panchamsha (Children)",
        "div": 5,
        "offsets": None,
        "special_rule": "panchamsha"
    },
    "D6": {
        "name": "Shashthamsha (Health)",
        "div": 6,
        "offsets": None,
        "special_rule": "shashthamsha"
    },
    "D7": {
        "name": "Saptamsha (Marriage)",
        "div": 7,
        "offsets": [0, 1, 2, 3, 4, 5, 6]
    },
    "D8": {
        "name": "Ashtamsha (Longevity)",
        "div": 8,
        "offsets": None,
        "special_rule": "ashtamsha"
    },
    "D9": {
        "name": "Navamsa (Spouse/Dharma)",
        "div": 9,
        "offsets": None
    },
    "D10": {
        "name": "Dashamsha (Career)",
        "div": 10,
        "offsets": None
    },
    "D11": {
        "name": "Ekadashamsha (Gains)",
        "div": 11,
        "offsets": None,
        "special_rule": "ekadashamsha"
    },
    "D12": {
        "name": "Dwadashamsha (Parents)",
        "div": 12,
        "offsets": None
    },
    "D16": {
        "name": "Shodashamsha (Vehicles)",
        "div": 16,
        "offsets": None,
        "special_rule": "shodashamsha"
    },
    "D20": {
        "name": "Vimshamsha (Spirituality)",
        "div": 20,
        "offsets": None,
        "special_rule": "vimshamsha"
    },
    "D24": {
        "name": "Chaturvimshamsha (Education)",
        "div": 24,
        "offsets": None,
        "special_rule": "siddhamsha"
    },
    "D27": {
        "name": "Bhamsha (Strength)",
        "div": 27,
        "offsets": None,
        "special_rule": "bhamsha"
    },
    "D30": {
        "name": "Trimshamsha (Suffering)",
        "div": 30,
        "offsets": None,
        "special_rule": "trimshamsha"
    },
    "D40": {
        "name": "Khavedamsha (Auspiciousness)",
        "div": 40,
        "offsets": None,
        "special_rule": "khavedamsha"
    },
    "D45": {
        "name": "Akshavedamsha (General)",
        "div": 45,
        "offsets": None,
        "special_rule": "akshavedamsha"
    },
    "D60": {
        "name": "Shashtiamsha (Master Chart)",
        "div": 60,
        "offsets": None
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# PLANET CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

PLANETS = [
    "Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn",
    "Rahu", "Ketu"
]

FASTER_PLANETS = ["Moon", "Mercury", "Venus", "Sun"]
SLOWER_PLANETS = ["Mars", "Jupiter", "Saturn"]
SHADOW_PLANETS = ["Rahu", "Ketu"]
BENEFIC_PLANETS = ["Moon", "Mercury", "Jupiter", "Venus"]
MALEFIC_PLANETS = ["Sun", "Mars", "Saturn"]
NEUTRAL_PLANETS = ["Rahu", "Ketu"]


# ─────────────────────────────────────────────────────────────────────────────
# HOUSE CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

HOUSES = ["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9", "H10", "H11", "H12"]
HOUSE_NAMES = [
    "Ascendant", "Wealth", "Siblings", "Home", "Children", "Health",
    "Marriage", "Longevity", "Fortune", "Career", "Gains", "Losses"
]

TRINE_HOUSES = [1, 5, 9]
KENDRA_HOUSES = [1, 4, 7, 10]
UPACHAYA_HOUSES = [3, 6, 10, 11]
MARAKA_HOUSES = [2, 7]
DUSTHANA_HOUSES = [6, 8, 12]


# ─────────────────────────────────────────────────────────────────────────────
# QUALITY CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

CARDINAL_SIGNS = ["Aries", "Cancer", "Libra", "Capricorn"]
FIXED_SIGNS = ["Taurus", "Leo", "Scorpio", "Aquarius"]
MUTABLE_SIGNS = ["Gemini", "Virgo", "Sagittarius", "Pisces"]

FIRE_SIGNS = ["Aries", "Leo", "Sagittarius"]
EARTH_SIGNS = ["Taurus", "Virgo", "Capricorn"]
AIR_SIGNS = ["Gemini", "Libra", "Aquarius"]
WATER_SIGNS = ["Cancer", "Scorpio", "Pisces"]


# ─────────────────────────────────────────────────────────────────────────────
# ASPECT CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

MAJOR_ASPECTS = [0, 60, 90, 120, 180]  # Conjunction, Sextile, Square, Trine, Opposition
ASPECT_NAMES = {
    0: "Conjunction",
    60: "Sextile",
    90: "Square",
    120: "Trine",
    180: "Opposition"
}
ASPECT_TOLERANCE = 8  # degrees
