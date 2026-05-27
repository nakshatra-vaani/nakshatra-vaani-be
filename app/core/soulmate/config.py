"""
soulmate/config.py
------------------
Central constants for the Soul Partner Discovery pipeline.

All element matrices, planet weights, orbital periods, directional maps,
age-heuristic rules, and scoring parameters live here so every stage module
draws from a single source of truth.

Classical sources: BPHS, Jaimini Sutras, Phaladeepika, Saravali,
Jataka Parijata, Brihat Jataka.
"""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from app.core.reports._constants import (
    ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT, SIGN_QUALITY, SIGN_LORDS,
    PLANET_OWN_SIGNS, NATURAL_MALEFICS, NATURAL_BENEFICS,
    EXALT_SIGN as PLANET_EXALTATION,
    DEBIL_SIGN as PLANET_DEBILITATION,
    KENDRA as KENDRA_HOUSES,
    TRIKONA as TRINE_HOUSES,
    DUSTHANA as DUSTHANA_HOUSES,
)

ELEMENT_SIGNS: Dict[str, List[str]] = {
    "Fire":  ["Aries", "Leo", "Sagittarius"],
    "Earth": ["Taurus", "Virgo", "Capricorn"],
    "Air":   ["Gemini", "Libra", "Aquarius"],
    "Water": ["Cancer", "Scorpio", "Pisces"],
}

# ═══════════════════════════════════════════════════════════════════════════════
# Element Compatibility Matrix  (Tattva Siddhi)
# ═══════════════════════════════════════════════════════════════════════════════
# 1.0 = excellent harmony, 0.0 = conflicting

ELEMENT_COMPAT: Dict[str, Dict[str, float]] = {
    "Fire":  {"Fire": 0.80, "Earth": 0.40, "Air": 1.00, "Water": 0.20},
    "Earth": {"Fire": 0.40, "Earth": 0.80, "Air": 0.30, "Water": 1.00},
    "Air":   {"Fire": 1.00, "Earth": 0.30, "Air": 0.80, "Water": 0.50},
    "Water": {"Fire": 0.20, "Earth": 1.00, "Air": 0.50, "Water": 0.80},
}

# ═══════════════════════════════════════════════════════════════════════════════
# Relationship DNA — Planet Need Weights
# ═══════════════════════════════════════════════════════════════════════════════
# How much each planet's condition in the USER'S chart influences what they
# NEED in a partner.  Weak planet → high weight (the user needs the partner to
# compensate).  Strong planet → lower weight (less dependency).

DNA_PLANET_NEED_THRESHOLD: Dict[str, Tuple[float, float]] = {
    # (weak_threshold, strong_threshold) — below weak → need_weight = high
    "Moon":    (40.0, 70.0),
    "Venus":   (40.0, 70.0),
    "Mars":    (40.0, 70.0),
    "Saturn":  (40.0, 70.0),
    "Jupiter": (40.0, 70.0),
    "Mercury": (40.0, 70.0),
    "Sun":     (40.0, 70.0),
}

# Weight assigned when planet is weak / strong / neutral in user chart
DNA_NEED_WEIGHT_WEAK   = 0.90
DNA_NEED_WEIGHT_NEUTRAL = 0.60
DNA_NEED_WEIGHT_STRONG  = 0.40

# ═══════════════════════════════════════════════════════════════════════════════
# Blueprint — Scoring Dimension Weights  (total = 1.0)
# ═══════════════════════════════════════════════════════════════════════════════

BLUEPRINT_WEIGHTS: Dict[str, float] = {
    "moon_compat":       0.20,   # emotional compatibility
    "venus_mars_chem":   0.15,   # romantic chemistry
    "saturn_stability":  0.15,   # commitment
    "jupiter_dharma":    0.10,   # spiritual alignment
    "d9_cross":          0.12,   # navamsa cross-support
    "rahu_ketu_karma":   0.10,   # karmic destiny
    "mercury_comm":      0.08,   # communication
    "lagna_compat":      0.10,   # general ascendant harmony
}

# ═══════════════════════════════════════════════════════════════════════════════
# Ephemeris Search Parameters
# ═══════════════════════════════════════════════════════════════════════════════

# Hierarchical scan grid
EPHE_COARSE_STEP_DAYS   = 30     # Pass 1: monthly for slow planets
EPHE_FINE_STEP_DAYS     = 1      # Pass 2: daily for medium planets
EPHE_ULTRA_STEP_HOURS   = 2      # Pass 3: 2-hourly for Moon + Ascendant

# Score thresholds for hierarchical pruning
EPHE_PASS1_THRESHOLD    = 0.15   # slow planet score → keep more eras (was 0.25)
EPHE_PASS2_THRESHOLD    = 0.30   # + medium planet → wider net (was 0.40)
EPHE_PASS3_THRESHOLD    = 0.45   # + Moon/Asc → final candidates (was 0.50)

# Window expansion around each surviving coarse sample
EPHE_COARSE_EXPAND_DAYS = 45     # search ±45 days around coarse hit

# Default age range (years ± from user DOB)
DEFAULT_AGE_RANGE: Tuple[int, int] = (-8, 8)

# Maximum DOB windows to return
MAX_DOB_WINDOWS = 40

# Slow planets (long orbital periods — sampled monthly)
SLOW_PLANETS: List[str] = ["Jupiter", "Saturn", "Rahu", "Ketu"]

# Medium planets (sampled daily)
MEDIUM_PLANETS: List[str] = ["Venus", "Mars", "Mercury", "Sun"]

# Fast (sampled 2-hourly)
FAST_PLANETS: List[str] = ["Moon"]

# Approximate sidereal orbital periods in years (for context only)
ORBITAL_PERIODS: Dict[str, float] = {
    "Saturn":  29.46,
    "Jupiter": 11.86,
    "Rahu":     18.61,   # mean node cycle
    "Ketu":     18.61,
    "Mars":      1.88,
    "Venus":     0.615,  # synodic
    "Mercury":   0.24,   # synodic
    "Sun":       1.0,
    "Moon":      0.0748,  # ~27.3 days
}

# ═══════════════════════════════════════════════════════════════════════════════
# Timing Filter — Marriage Activation Dashas
# ═══════════════════════════════════════════════════════════════════════════════

# Planets whose mahadasha or antardasha activates marriage potential
MARRIAGE_ACTIVATOR_PLANETS: Set[str] = {
    "Venus", "Jupiter", "Moon", "Rahu",
}

# Houses whose lord's dasha activates marriage
MARRIAGE_ACTIVATOR_HOUSES: Set[int] = {7, 2, 11, 5}

# ═══════════════════════════════════════════════════════════════════════════════
# Geographic Engine — Classical Direction Assignments
# ═══════════════════════════════════════════════════════════════════════════════
# BPHS / Vastu Shastra: Element → Cardinal Direction

ELEMENT_DIRECTION: Dict[str, str] = {
    "Fire":  "East",
    "Earth": "South",
    "Air":   "West",
    "Water": "North",
}

# Planet → Direction  (BPHS Ch. 3)
PLANET_DIRECTION: Dict[str, str] = {
    "Sun":     "East",
    "Moon":    "Northwest",
    "Mars":    "South",
    "Mercury": "North",
    "Jupiter": "Northeast",
    "Venus":   "Southeast",
    "Saturn":  "West",
    "Rahu":    "Southwest",
    "Ketu":    "Northeast",
}

# Sign → Direction  (combining element + sign characteristics)
SIGN_DIRECTION: Dict[str, str] = {
    "Aries":       "East",       "Taurus":      "South",
    "Gemini":      "West",       "Cancer":       "North",
    "Leo":         "East",       "Virgo":        "South",
    "Libra":       "West",       "Scorpio":      "North",
    "Sagittarius": "East",       "Capricorn":    "South",
    "Aquarius":    "West",       "Pisces":       "North",
}

# ═══════════════════════════════════════════════════════════════════════════════
# Age Difference Heuristics
# ═══════════════════════════════════════════════════════════════════════════════

# DK planet → typical age skew (positive = older partner, negative = younger)
DK_AGE_SKEW: Dict[str, float] = {
    "Sun":     +3.0,   # authority figure spouse
    "Moon":    -1.0,   # nurturing, similar age
    "Mars":    +1.0,   # active, slightly older
    "Mercury": +0.0,   # communicative, same age
    "Jupiter": +4.0,   # mature, wisdom-oriented
    "Venus":  -2.0,    # beauty/youth oriented
    "Saturn":  +5.0,   # disciplined, older
}

# 7th lord planet → supplementary age skew
SEVENTH_LORD_AGE_SKEW: Dict[str, float] = {
    "Sun":     +2.0,   "Moon":   -1.0,   "Mars":    +1.0,
    "Mercury":  0.0,   "Jupiter": +3.0,  "Venus":   -1.5,
    "Saturn":  +4.0,
}

# ═══════════════════════════════════════════════════════════════════════════════
# Synastry Simulator — Config
# ═══════════════════════════════════════════════════════════════════════════════

# Representative birth times (hours UTC) for ascendant sampling
# Ascendant changes sign roughly every 2 hours; 3-hour spacing covers 8 of
# 12 signs per date, and adjacent dates catch the rest.  Over the full
# multi-date scan this reaches all 12 lagnas with 3x fewer evaluations.
REPRESENTATIVE_TIMES: List[int] = [0, 3, 6, 9, 12, 15, 18, 21]

# Combined score blending
# Matching (7-layer Vedic engine) must dominate — it reflects real chart
# compatibility. Blueprint score is only a population prior ("do planets
# in this DOB range satisfy the constraint list?") and should not inflate
# a chart that the matching engine already rejects.
SIM_MATCHING_WEIGHT  = 0.90   # weight for 7-layer matching score
SIM_BLUEPRINT_WEIGHT = 0.10   # weight for blueprint alignment (prior only)

# If the 7-layer engine's percentage falls below this threshold the window
# is tagged "Rejected"-class and gets a penalty multiplier applied.
SIM_MIN_MATCHING_THRESHOLD = 50.0  # percent — below this → apply penalty
SIM_REJECTED_PENALTY       = 0.80  # multiply combined by this if rejected

# Maximum simulations per API call (5 dates × 8 times × 3 geos ≈ 120 sims per window)
MAX_SIMULATIONS = 15000

# Top N results to keep — more candidates = better chance of finding the perfect soulmate
TOP_N_RESULTS = 25

# ── Stage 4.5: Match Refinement ──────────────────────────────────────────────
# After synastry simulation (Stage 4), the refiner takes the top candidates,
# analyses per-factor weaknesses, and searches nearby dates/hours/geos to fix
# weak spots while preserving strong layers.  Universal — works for any chart.

REFINE_ENABLED          = True    # master toggle
REFINE_TOP_N            = 5       # number of top matches to refine
REFINE_DATE_RANGE_DAYS  = 30      # ±30 days from each candidate's date (legacy, now uses full range)
REFINE_DATE_STEP_COARSE = 2       # coarse scan: every N days (legacy)
REFINE_DATE_STEP_FINE   = 1       # fine scan: every N days (legacy)
REFINE_MAX_EVALS        = 15000   # hard evaluation budget across all candidates
REFINE_MIN_IMPROVEMENT  = 0.5     # minimum matching-% gain to accept refinement
REFINE_WEAK_LAYER_PCT   = 60.0    # layer % below this → "weak"
REFINE_WEAK_FACTOR_PCT  = 0.50    # factor scoring below 50% of max → "weak"
REFINE_PRESERVE_STRONG  = 0.85    # strong layers must stay ≥85% of original

# Tunability classification for every factor across the 7 matching layers.
# Keys: (layer_key, factor_name) → tunability tag.
# "hour"       = depends on ASC / houses (birth-time lever)
# "date"       = depends on Moon / fast planets (birth-date lever)
# "fixed"      = depends on slow planets (Saturn,Jupiter,Rahu) — immune
# "mixed_hour" = partially hour-tunable (primary lever = ASC)
# "mixed_date" = partially date-tunable (primary lever = fast planet)
# "mixed"      = both levers contribute roughly equally
FACTOR_TUNABILITY: Dict[Tuple[str, str], str] = {
    # ── Stability (25%) ──
    ("stability", "7th House Lord Mutual Analysis"): "mixed_hour",
    ("stability", "Saturn Cross-Influences (Commitment)"): "mixed_hour",
    ("stability", "Marriage Chart Lagna Lord Compatibility"): "hour",
    ("stability", "Marriage Chart 7th Lord Mutual Placement"): "hour",
    ("stability", "Spouse Indicator Compatibility Analysis"): "mixed_hour",
    ("stability", "Marriage Image Point Compatibility"): "hour",
    ("stability", "Combined Divorce Vulnerability"): "mixed",
    ("stability", "Saturn-Saturn Cross-Compatibility"): "fixed",
    # ── Emotional (18%) ──
    ("emotional", "Moon Element Harmony"): "date",
    ("emotional", "Moon-Moon Connection"): "date",
    ("emotional", "Gana Koota (Temperament)"): "date",
    ("emotional", "Tara Koota (Nakshatra Harmony)"): "date",
    ("emotional", "Nadi Koota (Health/Children)"): "date",
    ("emotional", "Bhakut Koota (Moon-Sign Harmony)"): "date",
    ("emotional", "4th House Lord Cross-Placement"): "mixed_hour",
    ("emotional", "Mercury Communication Compatibility"): "mixed",
    ("emotional", "Moon Nakshatra Lord Compatibility"): "date",
    ("emotional", "Moon Strength Balance"): "date",
    ("emotional", "Vasya Koota (Attraction/Dominance)"): "date",
    # ── Karma (20%) ──
    ("karma", "Rahu-Ketu Axis Overlay"): "mixed_hour",
    ("karma", "Soul Indicator Planet Compatibility"): "mixed_hour",
    ("karma", "Spouse-Soul Indicator Cross-Link"): "mixed_hour",
    ("karma", "Ketu Close Alignments (Past-Life Threads)"): "mixed_date",
    ("karma", "Vimshottari Planetary Period Alignment"): "date",
    ("karma", "Marriage Chart Nodal Alignment"): "mixed_hour",
    ("karma", "Rahu-Rahu Close Alignment"): "fixed",
    # ── Practical (13%) ──
    ("practical", "10th House Cross-Analysis (Career)"): "mixed_hour",
    ("practical", "Jupiter Cross-Influences (Prosperity)"): "mixed_hour",
    ("practical", "2nd House Compatibility (Wealth)"): "mixed",
    ("practical", "11th House Compatibility Analysis (Gains)"): "mixed",
    ("practical", "Saturn Sign Compatibility (Work)"): "fixed",
    ("practical", "Sun Cross-Placement (Authority)"): "mixed_date",
    ("practical", "3rd House Communication & Effort"): "mixed_hour",
    # ── Romantic (10%) ──
    ("romantic", "Venus-Mars Chemistry"): "mixed",
    ("romantic", "7th Lord Cross-Placement"): "hour",
    ("romantic", "5th House Romance Exchange"): "hour",
    ("romantic", "Venus Dignity in Partner"): "date",
    ("romantic", "Ascendant Lord Compatibility"): "hour",
    ("romantic", "Venus Condition & Negative Effects"): "date",
    ("romantic", "Rahu-Venus Destiny-Related Attraction"): "mixed",
    # ── Family (8%) ──
    ("family", "5th House Cross-Analysis (Children)"): "mixed_hour",
    ("family", "Jupiter Children-Indicator Mutual"): "mixed_hour",
    ("family", "2nd House Family Compatibility Analysis"): "mixed",
    ("family", "4th House Domestic Harmony"): "mixed",
    ("family", "9th House Spiritual Purpose & Lineage"): "mixed_hour",
    ("family", "Moon-Venus Nurturing Bond"): "mixed_date",
    ("family", "Nadi Koota (Informational)"): "date",
    # ── Intimacy (6%) ──
    ("intimacy", "8th House Cross-Analysis"): "mixed",
    ("intimacy", "Mars-Venus Physical Chemistry"): "mixed",
    ("intimacy", "12th House Compatibility Analysis"): "mixed",
    ("intimacy", "Yoni Koota Compatibility"): "date",
    ("intimacy", "Moon-Mars Cross-Contact"): "mixed",
    ("intimacy", "Scorpio Axis Analysis"): "mixed",
    ("intimacy", "Venus-Mars Element Compatibility"): "date",
}

# Quick lookup: which tunabilities respond to hour vs date levers
HOUR_TUNABLE_TAGS  = {"hour", "mixed_hour", "mixed"}
DATE_TUNABLE_TAGS  = {"date", "mixed_date", "mixed"}
FIXED_TAGS         = {"fixed"}

# ── Lagna Targeting ──────────────────────────────────────────────────────────
# When enabled, the simulator derives ideal partner lagnas from the user's
# chart overlay analysis and selects birth times that produce those lagnas.
LAGNA_TARGETING_ENABLED = True

# Maximum number of ideal lagna signs to target (top N from scoring)
IDEAL_LAGNA_MAX_SIGNS = 4

# Bonus added to combined score when the partner's Vimshottari mahadasha
# lord is compatible with the user's mahadasha lord (0.0-1.0 scale)
DASHA_ALIGNMENT_BONUS = 0.03

# ═══════════════════════════════════════════════════════════════════════════════
# Output Verdicts
# ═══════════════════════════════════════════════════════════════════════════════

PARTNER_VERDICTS = [
    (85, "Exceptionally Compatible Partner Blueprint"),
    (70, "Highly Compatible Partner Blueprint"),
    (55, "Moderately Compatible Partner Blueprint"),
    (40, "Mildly Compatible Partner Blueprint"),
    (0,  "Limited Compatibility Indicators"),
]


def verdict_for_blueprint(score: float) -> str:
    for threshold, label in PARTNER_VERDICTS:
        if score >= threshold:
            return label
    return "Unknown"


# ═══════════════════════════════════════════════════════════════════════════════
# Emotional / Personality Archetypes
# ═══════════════════════════════════════════════════════════════════════════════

MOON_ARCHETYPE: Dict[str, str] = {
    "Fire":  "Passionate & expressive — needs an emotionally open partner",
    "Earth": "Grounded & steady — needs a loyal and dependable partner",
    "Air":   "Intellectual & detached — needs a communicative partner",
    "Water": "Deeply empathetic — needs an emotionally secure partner",
}

VENUS_ARCHETYPE: Dict[str, str] = {
    "Fire":  "Bold romantic — craves excitement and grand gestures",
    "Earth": "Sensual loyalist — values touch, comfort, and consistency",
    "Air":   "Cerebral lover — attracted to wit, conversation, and freedom",
    "Water": "Soul-deep romantic — seeks emotional fusion and devotion",
}

MARS_ARCHETYPE: Dict[str, str] = {
    "Fire":  "High-drive, dominant, physically assertive",
    "Earth": "Steady, enduring, patient drive",
    "Air":   "Strategic, versatile, mentally motivated",
    "Water": "Emotionally charged, intense, subtle",
}

# ═══════════════════════════════════════════════════════════════════════════════
# Utility: sign → element helper
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# Sample Profile Generation
# ═══════════════════════════════════════════════════════════════════════════════

NUM_SAMPLE_PROFILES = 10  # how many random example profiles to emit

# City pool keyed by (direction, distance_category)
# Each entry: (city_name, state_or_country, lat, lon)
SAMPLE_CITIES: Dict[str, Dict[str, List[Tuple[str, str, float, float]]]] = {
    "East": {
        "same_city":     [("Kolkata",       "West Bengal",  22.57, 88.36)],
        "same_state":    [("Bhubaneswar",   "Odisha",       20.30, 85.82),
                          ("Ranchi",         "Jharkhand",    23.34, 85.31),
                          ("Cuttack",        "Odisha",       20.46, 85.86)],
        "same_country":  [("Guwahati",      "Assam",        26.14, 91.74),
                          ("Patna",          "Bihar",        25.61, 85.14),
                          ("Siliguri",       "West Bengal",  26.71, 88.43)],
        "foreign":       [("Dhaka",         "Bangladesh",   23.81, 90.41),
                          ("Yangon",         "Myanmar",      16.87, 96.20),
                          ("Bangkok",        "Thailand",     13.76, 100.50),
                          ("Kuala Lumpur",   "Malaysia",      3.14, 101.69),
                          ("Singapore",      "Singapore",     1.35, 103.82)],
    },
    "West": {
        "same_city":     [("Mumbai",        "Maharashtra",  19.08, 72.88)],
        "same_state":    [("Pune",          "Maharashtra",  18.52, 73.86),
                          ("Ahmedabad",     "Gujarat",      23.02, 72.57),
                          ("Rajkot",        "Gujarat",      22.30, 70.80),
                          ("Nashik",        "Maharashtra",  20.00, 73.78)],
        "same_country":  [("Jaipur",        "Rajasthan",    26.91, 75.79),
                          ("Udaipur",        "Rajasthan",    24.59, 73.71),
                          ("Surat",          "Gujarat",      21.17, 72.83)],
        "foreign":       [("Dubai",         "UAE",          25.20, 55.27),
                          ("Muscat",         "Oman",         23.59, 58.38),
                          ("London",         "UK",           51.51, -0.13),
                          ("New York",       "USA",          40.71, -74.01),
                          ("Toronto",        "Canada",       43.65, -79.38)],
    },
    "North": {
        "same_city":     [("Delhi",         "NCR",          28.61, 77.21)],
        "same_state":    [("Chandigarh",    "Punjab",       30.73, 76.78),
                          ("Lucknow",       "Uttar Pradesh",26.85, 80.95),
                          ("Kanpur",        "Uttar Pradesh",26.44, 80.33),
                          ("Agra",          "Uttar Pradesh",27.17, 78.00)],
        "same_country":  [("Dehradun",      "Uttarakhand",  30.32, 78.03),
                          ("Shimla",         "Himachal",     31.10, 77.17),
                          ("Amritsar",       "Punjab",       31.63, 74.87)],
        "foreign":       [("Kathmandu",     "Nepal",        27.72, 85.32),
                          ("Islamabad",      "Pakistan",     33.69, 73.04),
                          ("Tashkent",       "Uzbekistan",   41.30, 69.28),
                          ("Moscow",         "Russia",       55.75, 37.61),
                          ("Berlin",         "Germany",      52.52, 13.41)],
    },
    "South": {
        "same_city":     [("Bengaluru",     "Karnataka",    12.97, 77.59)],
        "same_state":    [("Chennai",       "Tamil Nadu",   13.08, 80.27),
                          ("Hyderabad",     "Telangana",    17.39, 78.49),
                          ("Thiruvananthapuram","Kerala",    8.52, 76.93)],
        "same_country":  [("Kochi",         "Kerala",       9.93,  76.27),
                          ("Mysuru",         "Karnataka",    12.30, 76.66),
                          ("Coimbatore",     "Tamil Nadu",   11.00, 76.96),
                          ("Madurai",        "Tamil Nadu",    9.92, 78.11)],
        "foreign":       [("Colombo",       "Sri Lanka",     6.93, 79.86),
                          ("Sydney",         "Australia",   -33.87, 151.21),
                          ("Melbourne",      "Australia",   -37.81, 144.96),
                          ("Cape Town",      "South Africa",-33.92, 18.42)],
    },
    "Northeast": {
        "same_city":     [("Guwahati",      "Assam",        26.14, 91.74)],
        "same_state":    [("Shillong",      "Meghalaya",    25.57, 91.88),
                          ("Itanagar",      "Arunachal",    27.08, 93.61)],
        "same_country":  [("Dibrugarh",     "Assam",        27.47, 94.91),
                          ("Imphal",         "Manipur",      24.82, 93.95)],
        "foreign":       [("Thimphu",       "Bhutan",       27.47, 89.64),
                          ("Kunming",        "China",        25.04,102.68),
                          ("Tokyo",          "Japan",        35.68,139.69),
                          ("Seoul",          "South Korea",  37.56,126.97)],
    },
    "Northwest": {
        "same_city":     [("Jaipur",        "Rajasthan",    26.91, 75.79)],
        "same_state":    [("Jodhpur",       "Rajasthan",    26.24, 73.02),
                          ("Chandigarh",    "Punjab",       30.73, 76.78)],
        "same_country":  [("Amritsar",      "Punjab",       31.63, 74.87),
                          ("Srinagar",       "J&K",          34.08, 74.80)],
        "foreign":       [("Lahore",        "Pakistan",     31.55, 74.35),
                          ("Kabul",          "Afghanistan",  34.53, 69.17),
                          ("Paris",          "France",       48.85,  2.35),
                          ("Los Angeles",    "USA",          34.05,-118.24)],
    },
    "Southeast": {
        "same_city":     [("Chennai",       "Tamil Nadu",   13.08, 80.27)],
        "same_state":    [("Visakhapatnam", "Andhra Pradesh",17.69, 83.22),
                          ("Pondicherry",   "Puducherry",   11.93, 79.83)],
        "same_country":  [("Bhubaneswar",   "Odisha",       20.30, 85.82),
                          ("Vijayawada",     "Andhra Pradesh",16.51, 80.65)],
        "foreign":       [("Colombo",       "Sri Lanka",     6.93, 79.86),
                          ("Jakarta",        "Indonesia",    -6.21,106.85),
                          ("Manila",         "Philippines",  14.59,120.98),
                          ("Bali",           "Indonesia",    -8.40,115.18)],
    },
    "Southwest": {
        "same_city":     [("Mumbai",        "Maharashtra",  19.08, 72.88)],
        "same_state":    [("Goa",           "Goa",          15.30, 74.08),
                          ("Pune",          "Maharashtra",  18.52, 73.86)],
        "same_country":  [("Mangaluru",     "Karnataka",    12.87, 74.84),
                          ("Kochi",          "Kerala",        9.93, 76.27)],
        "foreign":       [("Muscat",        "Oman",         23.59, 58.38),
                          ("Nairobi",        "Kenya",        -1.29, 36.82),
                          ("São Paulo",      "Brazil",      -23.55,-46.63),
                          ("Buenos Aires",   "Argentina",   -34.60,-58.38)],
    },
}

# Fallback for unmapped directions — globally diverse so profiles don't
# cluster in a single region when the geographic engine can't determine
# a clear direction.
SAMPLE_CITIES_DEFAULT: Dict[str, List[Tuple[str, str, float, float]]] = {
    "same_city":    [("Delhi",       "NCR",           28.61,  77.21)],
    "same_state":   [("Noida",       "Uttar Pradesh", 28.54,  77.39),
                     ("Gurgaon",     "Haryana",       28.46,  77.03)],
    "same_country": [("Mumbai",      "Maharashtra",   19.08,  72.88),
                     ("Bengaluru",   "Karnataka",     12.97,  77.59),
                     ("Lucknow",     "Uttar Pradesh", 26.85,  80.95),
                     ("Jaipur",      "Rajasthan",     26.91,  75.79)],
    "foreign":      [("Dubai",       "UAE",           25.20,  55.27),
                     ("London",      "UK",            51.51,  -0.13),
                     ("New York",    "USA",           40.71, -74.01),
                     ("Toronto",     "Canada",        43.65, -79.38),
                     ("Singapore",   "Singapore",      1.35, 103.82),
                     ("Sydney",      "Australia",    -33.87, 151.21),
                     ("Tokyo",       "Japan",         35.68, 139.69),
                     ("São Paulo",   "Brazil",       -23.55, -46.63),
                     ("Nairobi",     "Kenya",         -1.29,  36.82),
                     ("Berlin",      "Germany",       52.52,  13.41)],
}

# Common birth-time labels
SAMPLE_TIME_LABELS: List[Tuple[str, str]] = [
    ("06:15", "Early Morning"),
    ("08:30", "Morning"),
    ("10:45", "Late Morning"),
    ("12:00", "Noon"),
    ("14:20", "Afternoon"),
    ("16:40", "Late Afternoon"),
    ("18:55", "Evening"),
    ("20:10", "Night"),
    ("22:30", "Late Night"),
]


def sign_to_element(sign: str) -> str:
    return SIGN_ELEMENT.get(sign, "Fire")


def sign_from_longitude(lng: float) -> str:
    idx = int(lng // 30) % 12
    return ZODIAC_SIGNS[idx]


def element_from_longitude(lng: float) -> str:
    return sign_to_element(sign_from_longitude(lng))
