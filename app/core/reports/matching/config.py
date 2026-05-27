"""
matching/config.py
------------------
Static reference data and configuration for the Kundali Matching engine.

All Vedic reference tables — Nadi groupings, Bhakut dosh rules, Gana mapping,
sign element/quality, friendship data, layer weights, and scoring thresholds —
are centralised here so that every layer module draws from a single source of truth.

Classical sources: BPHS (Brihat Parashara Hora Shastra), Muhurta Chintamani,
Jaimini Sutras, Phaladeepika, Saravali, Jataka Parijata.
"""

from __future__ import annotations
from typing import Dict, List, Set

# ═══════════════════════════════════════════════════════════════════════════════
# Sign / Zodiac / Dignity Reference (Imported from core constants)
# ═══════════════════════════════════════════════════════════════════════════════

from app.core.reports._constants import (
    ZODIAC_SIGNS, SIGN_INDEX, SIGN_LORDS, SIGN_ELEMENT, SIGN_QUALITY,
    PLANET_OWN_SIGNS, EXALT_SIGN as PLANET_EXALTATION, DEBIL_SIGN as PLANET_DEBILITATION,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA as KENDRA_HOUSES,
    TRIKONA as TRINE_HOUSES,
    DUSTHANA as DUSTHANA_HOUSES,
    UPACHAYA as UPACHAYA_HOUSES,
)

# ═══════════════════════════════════════════════════════════════════════════════
# Nadi Mapping  (Brihat Parashara / Muhurta Chintamani)
# ═══════════════════════════════════════════════════════════════════════════════
# 27 nakshatras cycle through 3 nadis: Aadi → Madhya → Antya (repeating 9×)
# Nakshatra indices are 1-based as stored in the DB.

NADI_MAP: Dict[int, str] = {}
_NADI_CYCLE = ["Aadi", "Madhya", "Antya"]
for _i in range(1, 28):
    NADI_MAP[_i] = _NADI_CYCLE[(_i - 1) % 3]

# Grouped for quick look-up
NADI_GROUPS: Dict[str, List[int]] = {
    "Aadi":   [i for i in range(1, 28) if NADI_MAP[i] == "Aadi"],    # 1,4,7,10,...
    "Madhya": [i for i in range(1, 28) if NADI_MAP[i] == "Madhya"],  # 2,5,8,11,...
    "Antya":  [i for i in range(1, 28) if NADI_MAP[i] == "Antya"],   # 3,6,9,12,...
}

# ═══════════════════════════════════════════════════════════════════════════════
# Gana Mapping  (BPHS — Deva / Manushya / Rakshasa)
# ═══════════════════════════════════════════════════════════════════════════════

NAKSHATRA_GANA: Dict[int, str] = {
    1: "Deva",     2: "Manushya",  3: "Rakshasa",
    4: "Manushya", 5: "Deva",      6: "Manushya",
    7: "Deva",     8: "Deva",      9: "Rakshasa",
    10: "Rakshasa",11: "Manushya", 12: "Manushya",
    13: "Deva",    14: "Rakshasa", 15: "Deva",
    16: "Rakshasa",17: "Deva",     18: "Rakshasa",
    19: "Rakshasa",20: "Manushya", 21: "Manushya",
    22: "Deva",    23: "Rakshasa", 24: "Rakshasa",
    25: "Manushya",26: "Manushya", 27: "Deva",
}

# ═══════════════════════════════════════════════════════════════════════════════
# Yoni (Sexual / Primal Nature) Mapping — BPHS
# ═══════════════════════════════════════════════════════════════════════════════
# Each nakshatra has a yoni animal + gender (M/F). Same yoni = best intimacy.
# Hostile yonis = worst.

NAKSHATRA_YONI: Dict[int, Dict[str, str]] = {
    1:  {"animal": "Horse",    "gender": "M"},
    2:  {"animal": "Elephant", "gender": "M"},
    3:  {"animal": "Sheep",    "gender": "F"},   # Classical: Mesha-yoni (Sheep)
    4:  {"animal": "Serpent",  "gender": "M"},
    5:  {"animal": "Serpent",  "gender": "F"},
    6:  {"animal": "Dog",      "gender": "F"},
    7:  {"animal": "Cat",      "gender": "F"},
    8:  {"animal": "Sheep",    "gender": "M"},   # Classical: Mesha-yoni (Sheep)
    9:  {"animal": "Cat",      "gender": "M"},
    10: {"animal": "Rat",      "gender": "M"},
    11: {"animal": "Rat",      "gender": "F"},
    12: {"animal": "Cow",      "gender": "M"},
    13: {"animal": "Buffalo",  "gender": "F"},
    14: {"animal": "Tiger",    "gender": "F"},
    15: {"animal": "Buffalo",  "gender": "M"},
    16: {"animal": "Tiger",    "gender": "M"},
    17: {"animal": "Hare",     "gender": "F"},   # Classical: Shasha-yoni (Hare)
    18: {"animal": "Hare",     "gender": "M"},   # Classical: Shasha-yoni (Hare)
    19: {"animal": "Dog",      "gender": "M"},
    20: {"animal": "Monkey",   "gender": "M"},
    21: {"animal": "Mongoose", "gender": "M"},
    22: {"animal": "Monkey",   "gender": "F"},
    23: {"animal": "Lion",     "gender": "F"},
    24: {"animal": "Horse",    "gender": "F"},
    25: {"animal": "Lion",     "gender": "M"},
    26: {"animal": "Cow",      "gender": "F"},
    27: {"animal": "Elephant", "gender": "F"},
}

# Hostile yoni pairs — these animals are natural enemies
YONI_ENEMIES: Set[frozenset] = {
    frozenset({"Horse", "Buffalo"}),
    frozenset({"Elephant", "Lion"}),
    frozenset({"Sheep", "Monkey"}),     # Mesha-yoni enemies
    frozenset({"Serpent", "Mongoose"}),
    frozenset({"Dog", "Hare"}),         # Shasha-yoni enemies
    frozenset({"Cat", "Rat"}),
    frozenset({"Cow", "Tiger"}),
}

# ═══════════════════════════════════════════════════════════════════════════════
# Friendship Data  (loaded from JSON at import time for cross-chart analysis)
# ═══════════════════════════════════════════════════════════════════════════════
import json, pathlib

_DATA_DIR = pathlib.Path(__file__).resolve().parent.parent.parent.parent / "data"

def _load_json(name: str) -> dict:
    fp = _DATA_DIR / name
    if fp.exists():
        with open(fp, encoding="utf-8") as f:
            return json.load(f)
    return {}

FRIENDSHIPS: Dict[str, Dict[str, List[str]]] = _load_json("friendships.json")


# ═══════════════════════════════════════════════════════════════════════════════
# Vasya (Dominance / Attraction) Koota — BPHS, Muhurta Chintamani
# ═══════════════════════════════════════════════════════════════════════════════
# Each Moon sign has vasya (obedient/attracted) signs.  If B's Moon sign is
# vasya to A, then A has a natural charm/dominance over B, and vice versa.
# Mutual vasya = best.  Classical 2 pts out of 36 Gun Milan.

VASYA_MAP: Dict[str, List[str]] = {
    "Aries":       ["Leo", "Scorpio"],
    "Taurus":      ["Cancer", "Libra"],
    "Gemini":      ["Virgo"],
    "Cancer":      ["Scorpio", "Sagittarius"],
    "Leo":         ["Libra"],
    "Virgo":       ["Pisces", "Gemini"],
    "Libra":       ["Virgo", "Capricorn"],
    "Scorpio":     ["Cancer"],
    "Sagittarius": ["Pisces"],
    "Capricorn":   ["Aries", "Aquarius"],
    "Aquarius":    ["Aries"],
    "Pisces":      ["Capricorn"],
}


# ═══════════════════════════════════════════════════════════════════════════════
# Tara Koota (Dina Koota) — Nakshatra distance compatibility
# ═══════════════════════════════════════════════════════════════════════════════
# Count nakshatra distance from bride to groom (male is reference).
# (distance mod 9) → tara group.  Groups 1,2,4,6,8 are auspicious.
# Groups 3,5,7 are inauspicious.  3 pts out of 36 Gun Milan.

TARA_AUSPICIOUS: Set[int] = {1, 2, 4, 6, 8, 9}  # Janma, Sampat, Kshema, Sadhana, Mitra, Parama Mitra
TARA_INAUSPICIOUS: Set[int] = {3, 5, 7}          # Vipat, Pratyari, Vadha

# ═══════════════════════════════════════════════════════════════════════════════
# Element Compatibility Matrix  (Tattva Siddhi — Vedic Alchemy)
# ═══════════════════════════════════════════════════════════════════════════════
# 1.0 = excellent harmony, 0.5 = neutral, 0.0 = conflicting
ELEMENT_COMPAT: Dict[str, Dict[str, float]] = {
    "Fire":  {"Fire": 0.8, "Earth": 0.4, "Air": 1.0, "Water": 0.2},
    "Earth": {"Fire": 0.4, "Earth": 0.8, "Air": 0.3, "Water": 1.0},
    "Air":   {"Fire": 1.0, "Earth": 0.3, "Air": 0.8, "Water": 0.5},
    "Water": {"Fire": 0.2, "Earth": 1.0, "Air": 0.5, "Water": 0.8},
}

# ═══════════════════════════════════════════════════════════════════════════════
# Layer Configuration — Priority-Based Weighted System
# ═══════════════════════════════════════════════════════════════════════════════
# Each layer scores out of 100 internally.  The final match score (0–100) is
# the weighted average of all layer scores, where weights are determined by
# Vedic priority ranking.
#
# Priority rationale (BPHS / Jaimini / classical texts):
#   P1 Stability  — marriage longevity is THE primary concern in Vivaha Shastra
#   P2 Karma      — karmic bond (Rahu-Ketu/AK-DK) determines if union is fated
#   P3 Emotional  — Moon/Manas compatibility = daily harmony
#   P4 Practical  — Dhana/Karma bhava alignment = shared material life
#   P5 Romantic   — Venus/Mars chemistry = keeps love alive
#   P6 Family     — Putra/Kutumba = family continuation & in-law harmony
#   P7 Intimacy   — Randhra/Vyaya bhava = sustains physical bond

LAYER_MAX_SCORE = 100  # Every layer scores out of 100

LAYER_PRIORITIES: Dict[str, int] = {
    "stability":  1,
    "karma":      2,
    "emotional":  3,
    "practical":  4,
    "romantic":   5,
    "family":     6,
    "intimacy":   7,
}

# Weights derived from priority — higher priority = more weight in final score
LAYER_WEIGHTS: Dict[str, int] = {
    "stability":  25,   # P1 — H7/Saturn/D9/Upapada long-term marriage
    "karma":      20,   # P2 — Rahu-Ketu/AK-DK/Dasha karmic destiny
    "emotional":  18,   # P3 — Moon/Gana/Tara/Vasya mental bond
    "practical":  13,   # P4 — H10/Jupiter/H2/H11 material alignment
    "romantic":   10,   # P5 — Venus/Mars/H5 chemistry & attraction
    "family":      8,   # P6 — H5/H2/H4 children & family harmony
    "intimacy":    6,   # P7 — H8/H12/Yoni/Mars-Venus physical compat
}

assert sum(LAYER_WEIGHTS.values()) == 100, "Layer weights must sum to 100"

# ═══════════════════════════════════════════════════════════════════════════════
# Verdict Thresholds
# ═══════════════════════════════════════════════════════════════════════════════

VERDICT_THRESHOLDS = [
    (80, "Excellent Match — Highly Recommended"),
    (65, "Good Match — Favourable"),
    (50, "Average Match — Effort Required"),
    (35, "Challenging Match — Significant Obstacles"),
    (0,  "Not Recommended — Major Incompatibilities"),
]

def verdict_for_score(score: float) -> str:
    """Return a verdict string based on score thresholds."""
    for threshold, label in VERDICT_THRESHOLDS:
        if score >= threshold:
            return label
    return "Unknown"

# ═══════════════════════════════════════════════════════════════════════════════
# Graha Drishti Aspect Distances  (sign-count, Parashara BPHS)
# ═══════════════════════════════════════════════════════════════════════════════
# Used by the synastry engine for cross-chart aspect detection.

ASPECT_SIGN_DISTANCES: Dict[str, List[int]] = {
    "Sun":     [6],
    "Moon":    [6],
    "Mercury": [6],
    "Venus":   [6],
    "Mars":    [3, 6, 7],
    "Jupiter": [4, 6, 8],
    "Saturn":  [2, 6, 9],
    "Rahu":    [4, 6, 8],
    "Ketu":    [4, 6, 8],
}

# ═══════════════════════════════════════════════════════════════════════════════
# Rashi Drishti Table  (sign-to-sign, always mutual, Parashara)
# ═══════════════════════════════════════════════════════════════════════════════
# Keys and values are 0-based sign indices.
RASHI_DRISHTI_TABLE: Dict[int, List[int]] = {
    0:  [4, 7, 10],    # Aries    → Leo, Scorpio, Aquarius
    3:  [1, 7, 10],    # Cancer   → Taurus, Scorpio, Aquarius
    6:  [1, 4, 10],    # Libra    → Taurus, Leo, Aquarius
    9:  [1, 4, 7],     # Capricorn→ Taurus, Leo, Scorpio
    1:  [3, 6, 9],     # Taurus   → Cancer, Libra, Capricorn
    4:  [0, 6, 9],     # Leo      → Aries, Libra, Capricorn
    7:  [0, 3, 9],     # Scorpio  → Aries, Cancer, Capricorn
    10: [0, 3, 6],     # Aquarius → Aries, Cancer, Libra
    2:  [5, 8, 11],    # Gemini   → Virgo, Sagittarius, Pisces
    5:  [2, 8, 11],    # Virgo    → Gemini, Sagittarius, Pisces
    8:  [2, 5, 11],    # Sagittarius→ Gemini, Virgo, Pisces
    11: [2, 5, 8],     # Pisces   → Gemini, Virgo, Sagittarius
}

# ═══════════════════════════════════════════════════════════════════════════════
# Bhakut Dosh  (Moon-sign incompatibilities per BPHS)
# ═══════════════════════════════════════════════════════════════════════════════
# Encoded as sets of forward offsets (from sign A → sign B, 0-indexed) that
# are considered inauspicious.
# BPHS Ch.21 — three inauspicious Moon-sign relationships:
# 6-8  (Shatashtak)   : offsets {5, 7} — health / longevity harm (worst)
# 2-12 (Dwi-Dwadash)  : offsets {1, 11} — financial loss / separation
# 5-9  (Navamansh Pancham): offsets {4, 8} — children / loyalty issues
# Auspicious (full 7 pts in Gun Milan): 1-1 (0), 3-11 (2,10), 7-7 (6)

BHAKUT_SEVERE_OFFSETS_6_8: Set[int] = {5, 7}
BHAKUT_SEVERE_OFFSETS_2_12: Set[int] = {1, 11}
BHAKUT_MODERATE_OFFSETS_5_9: Set[int] = {4, 8}

def are_lords_friends(lord_a: str, lord_b: str) -> bool:
    """Return True if two sign lords are mutual friends per BPHS friendship table.

    Mutual friendship means A lists B as friend AND B lists A as friend.
    This is the exception rule that cancels Bhakut Dosh.
    """
    if lord_a == lord_b:
        return True   # same lord → always friendly
    friends_a = set(FRIENDSHIPS.get(lord_a, {}).get("friends", []))
    friends_b = set(FRIENDSHIPS.get(lord_b, {}).get("friends", []))
    return lord_b in friends_a and lord_a in friends_b
