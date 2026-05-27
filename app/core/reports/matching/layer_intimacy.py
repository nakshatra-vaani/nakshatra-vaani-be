"""
matching/layer_intimacy.py
--------------------------
Layer (Priority 7) — Physical & Sexual Compatibility  (100 pts internal)

Evaluates 8th house (intimacy/transformation), Mars-Venus physical chemistry,
12th house (bed pleasures), Yoni Koota (sexual archetype), Moon-Mars desire,
Scorpio axis analysis, and Venus-Mars element compatibility.

Weight in final score: 6% (Priority 7)

Classical basis: BPHS H8 as Randhra (hidden desires), H12 as Vyaya (bed pleasures),
Yoni Koota from Muhurta Chintamani, Saravali on Mars-Venus conjunction.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT, SIGN_INDEX, ZODIAC_SIGNS,
    SIGN_LORDS, FRIENDSHIPS,
    NAKSHATRA_YONI, YONI_ENEMIES,
    LAYER_MAX_SCORE,
)
from .synastry import (
    find_aspect_between, has_conjunction,
    get_overlay_house, get_strength,
    lord_of_house,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active

MAX_SCORE = LAYER_MAX_SCORE  # 100


# ── Yoni Koota full compatibility matrix (14 animal types) ──
# As per Muhurta Chintamani / Jyotish Shastra standard.
# Categories: Same=4, Friendly=3, Neutral=2, Enemy=1, Sworn-Enemy=0
_YONI_ANIMALS = [
    "Horse", "Elephant", "Sheep", "Serpent", "Dog", "Cat",
    "Rat", "Cow", "Buffalo", "Tiger", "Hare", "Monkey",
    "Lion", "Mongoose",
]

_YONI_COMPAT = {
    ("Horse", "Horse"): 4, ("Horse", "Elephant"): 2, ("Horse", "Sheep"): 2,
    ("Horse", "Serpent"): 3, ("Horse", "Dog"): 2, ("Horse", "Cat"): 2,
    ("Horse", "Rat"): 2, ("Horse", "Cow"): 1, ("Horse", "Buffalo"): 0,
    ("Horse", "Tiger"): 1, ("Horse", "Hare"): 2, ("Horse", "Monkey"): 3,
    ("Horse", "Lion"): 1, ("Horse", "Mongoose"): 2,

    ("Elephant", "Elephant"): 4, ("Elephant", "Sheep"): 3, ("Elephant", "Serpent"): 3,
    ("Elephant", "Dog"): 2, ("Elephant", "Cat"): 2, ("Elephant", "Rat"): 2,
    ("Elephant", "Cow"): 2, ("Elephant", "Buffalo"): 3, ("Elephant", "Tiger"): 1,
    ("Elephant", "Hare"): 2, ("Elephant", "Monkey"): 2, ("Elephant", "Lion"): 0,
    ("Elephant", "Mongoose"): 2,

    ("Sheep", "Sheep"): 4, ("Sheep", "Serpent"): 2, ("Sheep", "Dog"): 1,
    ("Sheep", "Cat"): 2, ("Sheep", "Rat"): 1, ("Sheep", "Cow"): 3,
    ("Sheep", "Buffalo"): 2, ("Sheep", "Tiger"): 1, ("Sheep", "Hare"): 2,
    ("Sheep", "Monkey"): 0, ("Sheep", "Lion"): 1, ("Sheep", "Mongoose"): 2,

    ("Serpent", "Serpent"): 4, ("Serpent", "Dog"): 2, ("Serpent", "Cat"): 1,
    ("Serpent", "Rat"): 1, ("Serpent", "Cow"): 1, ("Serpent", "Buffalo"): 2,
    ("Serpent", "Tiger"): 2, ("Serpent", "Hare"): 2, ("Serpent", "Monkey"): 2,
    ("Serpent", "Lion"): 2, ("Serpent", "Mongoose"): 0,

    ("Dog", "Dog"): 4, ("Dog", "Cat"): 2, ("Dog", "Rat"): 1,
    ("Dog", "Cow"): 2, ("Dog", "Buffalo"): 2, ("Dog", "Tiger"): 1,
    ("Dog", "Hare"): 0, ("Dog", "Monkey"): 2, ("Dog", "Lion"): 2,
    ("Dog", "Mongoose"): 2,

    ("Cat", "Cat"): 4, ("Cat", "Rat"): 0, ("Cat", "Cow"): 2,
    ("Cat", "Buffalo"): 2, ("Cat", "Tiger"): 2, ("Cat", "Hare"): 2,
    ("Cat", "Monkey"): 2, ("Cat", "Lion"): 2, ("Cat", "Mongoose"): 2,

    ("Rat", "Rat"): 4, ("Rat", "Cow"): 2, ("Rat", "Buffalo"): 2,
    ("Rat", "Tiger"): 2, ("Rat", "Hare"): 2, ("Rat", "Monkey"): 2,
    ("Rat", "Lion"): 2, ("Rat", "Mongoose"): 2,

    ("Cow", "Cow"): 4, ("Cow", "Buffalo"): 3, ("Cow", "Tiger"): 0,
    ("Cow", "Hare"): 2, ("Cow", "Monkey"): 2, ("Cow", "Lion"): 1,
    ("Cow", "Mongoose"): 2,

    ("Buffalo", "Buffalo"): 4, ("Buffalo", "Tiger"): 1,
    ("Buffalo", "Hare"): 2, ("Buffalo", "Monkey"): 2,
    ("Buffalo", "Lion"): 1, ("Buffalo", "Mongoose"): 2,

    ("Tiger", "Tiger"): 4, ("Tiger", "Hare"): 1,
    ("Tiger", "Monkey"): 2, ("Tiger", "Lion"): 3, ("Tiger", "Mongoose"): 2,

    ("Hare", "Hare"): 4, ("Hare", "Monkey"): 2, ("Hare", "Lion"): 2,
    ("Hare", "Mongoose"): 2,

    ("Monkey", "Monkey"): 4, ("Monkey", "Lion"): 2, ("Monkey", "Mongoose"): 2,
    ("Lion", "Lion"): 4, ("Lion", "Mongoose"): 2,
    ("Mongoose", "Mongoose"): 4,
}


def _get_yoni_compat(y1: str, y2: str) -> int:
    """Return Yoni compatibility score (0-4), handling key order symmetry."""
    key = (y1, y2)
    if key in _YONI_COMPAT:
        return _YONI_COMPAT[key]
    key_rev = (y2, y1)
    if key_rev in _YONI_COMPAT:
        return _YONI_COMPAT[key_rev]

    # Fallback: check YONI_ENEMIES from config (Set[frozenset])
    if frozenset({y1, y2}) in YONI_ENEMIES:
        return 0
    return 2  # neutral default


def _get_nakshatra_yoni(nak_index) -> str:
    """Look up yoni animal from nakshatra index (1-27)."""
    if not nak_index:
        return ""
    try:
        idx = int(nak_index)
    except (TypeError, ValueError):
        return ""
    entry = NAKSHATRA_YONI.get(idx)
    if isinstance(entry, dict):
        return entry.get("animal", "")
    return ""


def score_intimacy(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Dict[str, Any],
    d9_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score physical & intimate compatibility (max 100 pts).

    Factors:
      1. 8th House Cross-Analysis           (22 pts)
      2. Mars-Venus Physical Chemistry      (18 pts)
      3. 12th House Synastry                (15 pts)
      4. Yoni Koota Compatibility           (18 pts) [EXPANDED]
      5. Moon-Mars Cross-Contact            (12 pts)
      6. Scorpio Axis Analysis               (8 pts) [SEPARATED]
      7. Venus-Mars Element Compatibility    (7 pts) [NEW]
    """
    factors: List[Dict[str, Any]] = []
    total = 0.0

    planets_a = natal_a.get("planets", {})
    planets_b = natal_b.get("planets", {})
    houses_a = natal_a.get("houses", {})
    houses_b = natal_b.get("houses", {})
    overlay_ab = synastry.get("overlay_a_in_b", {})
    overlay_ba = synastry.get("overlay_b_in_a", {})
    graha_asp = synastry.get("graha_aspects", [])
    conjunctions = synastry.get("conjunctions", [])

    # ── Factor 1: 8th house cross-analysis (22 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    h8_lord_a = lord_of_house(8, natal_a)
    h8_lord_b = lord_of_house(8, natal_b)

    if h8_lord_a:
        h8a_in_b = get_overlay_house(h8_lord_a, overlay_ab)
        if h8a_in_b:
            if h8a_in_b in {7, 8, 12}:
                f1_score += 5.5
                f1_details.append(f"A's H8L {h8_lord_a} in B's H{h8a_in_b} — deep intimate connection")
            elif h8a_in_b in {1, 5}:
                f1_score += 4.0
                f1_details.append(f"A's H8L {h8_lord_a} in B's H{h8a_in_b} — transformative attraction")
            elif h8a_in_b in DUSTHANA_HOUSES - {8}:
                f1_score += 1.0
                f1_details.append(f"A's H8L in B's H{h8a_in_b} — challenge in intimacy")
            else:
                f1_score += 2.5
                f1_details.append(f"A's H8L in B's H{h8a_in_b}")

    if h8_lord_b:
        h8b_in_a = get_overlay_house(h8_lord_b, overlay_ba)
        if h8b_in_a:
            if h8b_in_a in {7, 8, 12}:
                f1_score += 5.5
                f1_details.append(f"B's H8L {h8_lord_b} in A's H{h8b_in_a} — deep intimate connection")
            elif h8b_in_a in {1, 5}:
                f1_score += 4.0
                f1_details.append(f"B's H8L {h8_lord_b} in A's H{h8b_in_a} — transformative attraction")
            elif h8b_in_a in DUSTHANA_HOUSES - {8}:
                f1_score += 1.0
                f1_details.append(f"B's H8L in A's H{h8b_in_a} — challenge in intimacy")
            else:
                f1_score += 2.5
                f1_details.append(f"B's H8L in A's H{h8b_in_a}")

    # Cross-H8 lord aspect or conjunction
    if h8_lord_a and h8_lord_b:
        h8_conj = has_conjunction(h8_lord_a, h8_lord_b, conjunctions)
        h8_asp = find_aspect_between(h8_lord_a, h8_lord_b, graha_asp)
        if h8_conj:
            f1_score += 4.0
            f1_details.append("H8 lords conjunct — intense mutual transformation")
        elif h8_asp and h8_asp.get("is_mutual"):
            f1_score += 3.0
            f1_details.append("H8 lords in mutual aspect — deep shared intimacy")
        elif h8_asp:
            f1_score += 1.5
            f1_details.append("H8 lords in one-way aspect")

    # Planets in partner's H8
    h8_count_a_in_b = 0
    for p in ["Venus", "Mars", "Moon"]:
        ph = get_overlay_house(p, overlay_ab)
        if ph == 8:
            h8_count_a_in_b += 1
    if h8_count_a_in_b >= 2:
        f1_score += 3.0
        f1_details.append(f"Multiple A planets in B's H8 ({h8_count_a_in_b})")
    elif h8_count_a_in_b == 1:
        f1_score += 1.5

    f1_score = min(22.0, f1_score)
    total += f1_score
    if not f1_details:
        f1_details.append("Limited H8 cross-data")
    factors.append({"name": "8th House Cross-Analysis", "max": 22.0, "score": f1_score,
                     "detail": "; ".join(f1_details)})

    # ── Factor 2: Mars-Venus physical chemistry (18 pts) ──
    f2_score = 0.0
    f2_details: List[str] = []

    # A's Mars → B's Venus
    mars_ven_asp = find_aspect_between("Mars", "Venus", graha_asp)
    mars_ven_conj = has_conjunction("Mars", "Venus", conjunctions)

    if mars_ven_conj:
        f2_score += 9.0
        f2_details.append("Mars-Venus conjunction — powerful physical magnetism")
    elif mars_ven_asp and mars_ven_asp.get("is_mutual"):
        f2_score += 7.0
        f2_details.append("Mars-Venus mutual aspect — strong attraction")
    elif mars_ven_asp:
        f2_score += 4.0
        f2_details.append("Mars-Venus one-way aspect — physical draw")

    # Mars in partner's Venus-ruled house or vice versa
    mars_a_in_b = get_overlay_house("Mars", overlay_ab)
    ven_b_houses = []
    for hk, hd in houses_b.items():
        if isinstance(hd, dict) and hd.get("lord") == "Venus":
            try:
                ven_b_houses.append(int(hk[1:]))
            except (ValueError, IndexError):
                pass
    if mars_a_in_b and mars_a_in_b in ven_b_houses:
        f2_score += 3.0
        f2_details.append(f"A's Mars in B's Venus-ruled H{mars_a_in_b}")

    mars_b_in_a = get_overlay_house("Mars", overlay_ba)
    ven_a_houses = []
    for hk, hd in houses_a.items():
        if isinstance(hd, dict) and hd.get("lord") == "Venus":
            try:
                ven_a_houses.append(int(hk[1:]))
            except (ValueError, IndexError):
                pass
    if mars_b_in_a and mars_b_in_a in ven_a_houses:
        f2_score += 3.0
        f2_details.append(f"B's Mars in A's Venus-ruled H{mars_b_in_a}")

    # Venus in partner's Mars-ruled house
    ven_a_in_b = get_overlay_house("Venus", overlay_ab)
    mars_b_houses = []
    for hk, hd in houses_b.items():
        if isinstance(hd, dict) and hd.get("lord") == "Mars":
            try:
                mars_b_houses.append(int(hk[1:]))
            except (ValueError, IndexError):
                pass
    if ven_a_in_b and ven_a_in_b in mars_b_houses:
        f2_score += 2.5
        f2_details.append(f"A's Venus in B's Mars-ruled H{ven_a_in_b}")

    # B's Venus in A's Mars-ruled house (symmetric check)
    ven_b_in_a = get_overlay_house("Venus", overlay_ba)
    mars_a_houses_f2 = []
    for hk, hd in houses_a.items():
        if isinstance(hd, dict) and hd.get("lord") == "Mars":
            try:
                mars_a_houses_f2.append(int(hk[1:]))
            except (ValueError, IndexError):
                pass
    if ven_b_in_a and ven_b_in_a in mars_a_houses_f2:
        f2_score += 2.5
        f2_details.append(f"B's Venus in A's Mars-ruled H{ven_b_in_a}")

    # Mars/Venus dignity awareness (NBR / vargottama boosts chemistry)
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        mars_dig = get_resolved_dignity("Mars", natal_ref)
        ven_dig = get_resolved_dignity("Venus", natal_ref)
        if mars_dig and mars_dig.get("is_nbr"):
            f2_score += 1.0
            f2_details.append(f"{tag}'s Mars NBRY — physical energy redeemed")
        if ven_dig and ven_dig.get("is_nbr"):
            f2_score += 1.0
            f2_details.append(f"{tag}'s Venus NBRY — romantic magnetism restored")
        # Yoga amplification / Moolatrikona on Mars/Venus
        if mars_dig and mars_dig.get("is_yoga_amplified"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Mars yoga-amplified — heightened physical vitality")
        if ven_dig and ven_dig.get("is_yoga_amplified"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Venus yoga-amplified — enhanced sensual appeal")
        if mars_dig and mars_dig.get("is_moolatrikona"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Mars moolatrikona — peak warrior energy")
        if ven_dig and ven_dig.get("is_moolatrikona"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Venus moolatrikona — refined sensuality")
        # Vargottama / Chesta Bala / Pushkara on Mars and Venus
        if mars_dig and mars_dig.get("is_vargottama"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Mars vargottama — deep physical consistency")
        if ven_dig and ven_dig.get("is_vargottama"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Venus vargottama — reliable romantic warmth")
        if mars_dig and mars_dig.get("has_chesta_bala"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Mars chesta bala — retrograde physical vigor")
        if ven_dig and ven_dig.get("has_chesta_bala"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Venus chesta bala — retrograde romantic depth")
        if mars_dig and mars_dig.get("is_pushkara"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Mars Pushkara — blessed physical energy")
        if ven_dig and ven_dig.get("is_pushkara"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Venus Pushkara — blessed romantic quality")
        # MKS / Gandanta / Graha Yuddha on Mars and Venus
        if is_afflicted_active("mks_Mars", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Mars in MKS (H7) — physical energy misdirected")
        if is_afflicted_active("mks_Venus", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Venus in MKS (H6) — sensual energy diminished")
        if is_afflicted_active("gandanta_Mars", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Mars at gandanta — physical vitality unstable")
        if is_afflicted_active("gandanta_Venus", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Venus at gandanta — romantic energy unstable")
        if is_afflicted_active("graha_yuddha_Mars", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Mars loses graha yuddha — physical drive weakened")
        if is_afflicted_active("graha_yuddha_Venus", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Venus loses graha yuddha — romantic pull diminished")

    f2_score = min(18.0, f2_score)
    total += f2_score
    if not f2_details:
        f2_details.append("Mars-Venus interaction limited")
    factors.append({"name": "Mars-Venus Physical Chemistry", "max": 18.0, "score": f2_score,
                     "detail": "; ".join(f2_details)})

    # ── Factor 3: 12th house synastry (15 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    h12_lord_a = lord_of_house(12, natal_a)
    h12_lord_b = lord_of_house(12, natal_b)

    # Planet overlays into H12
    for p in ["Venus", "Moon", "Mars"]:
        pa_in_b = get_overlay_house(p, overlay_ab)
        pb_in_a = get_overlay_house(p, overlay_ba)
        if pa_in_b == 12:
            f3_score += 2.5
            f3_details.append(f"A's {p} in B's H12 — hidden attraction/bed pleasures")
        if pb_in_a == 12:
            f3_score += 2.5
            f3_details.append(f"B's {p} in A's H12 — hidden attraction/bed pleasures")

    # H12 lord cross-placement
    if h12_lord_a:
        h12a_in_b = get_overlay_house(h12_lord_a, overlay_ab)
        if h12a_in_b and h12a_in_b in {7, 8, 12}:
            f3_score += 2.0
            f3_details.append(f"A's H12L {h12_lord_a} in B's H{h12a_in_b} — intimacy deepened")

    if h12_lord_b:
        h12b_in_a = get_overlay_house(h12_lord_b, overlay_ba)
        if h12b_in_a and h12b_in_a in {7, 8, 12}:
            f3_score += 2.0
            f3_details.append(f"B's H12L {h12_lord_b} in A's H{h12b_in_a} — intimacy deepened")

    # H12 lord conjunction / aspect
    if h12_lord_a and h12_lord_b:
        h12_conj = has_conjunction(h12_lord_a, h12_lord_b, conjunctions)
        if h12_conj:
            f3_score += 2.0
            f3_details.append("H12 lords conjunct — hidden bond")

    f3_score = min(15.0, f3_score)
    total += f3_score
    if not f3_details:
        f3_details.append("Limited H12 cross-data")
    factors.append({"name": "12th House Compatibility Analysis (Bed Pleasures)", "max": 15.0, "score": f3_score,
                     "detail": "; ".join(f3_details)})

    # ── Factor 4: Yoni Koota compatibility (18 pts) [EXPANDED] ──
    f4_score = 0.0
    f4_details: List[str] = []

    moon_a = planets_a.get("Moon", {})
    moon_b = planets_b.get("Moon", {})
    nak_idx_a = moon_a.get("nakshatra_index") if isinstance(moon_a, dict) else None
    nak_idx_b = moon_b.get("nakshatra_index") if isinstance(moon_b, dict) else None

    yoni_a = _get_nakshatra_yoni(nak_idx_a)
    yoni_b = _get_nakshatra_yoni(nak_idx_b)

    if yoni_a and yoni_b:
        compat_val = _get_yoni_compat(yoni_a, yoni_b)
        # Scale: 0→0, 1→4.5, 2→9, 3→13.5, 4→18
        f4_score = compat_val * 4.5
        compat_labels = {4: "Excellent", 3: "Good", 2: "Average", 1: "Difficult", 0: "Sworn Enemies"}
        label = compat_labels.get(compat_val, "N/A")
        f4_details.append(f"Yoni Koota: {yoni_a} ↔ {yoni_b} = {label} ({compat_val}/4)")
        if compat_val == 0:
            f4_details.append("⚠ Sworn enemy yonis — strong physical incompatibility")
        elif compat_val == 4:
            f4_details.append("Same yoni — instinctive sexual understanding")
    else:
        f4_score = 4.5  # Low baseline when data absent
        f4_details.append("Moon nakshatra data unavailable for Yoni Koota")

    f4_score = min(18.0, f4_score)
    total += f4_score
    factors.append({"name": "Yoni Koota Compatibility", "max": 18.0, "score": f4_score,
                     "detail": "; ".join(f4_details)})

    # ── Factor 5: Moon-Mars cross-contact (12 pts) ──
    f5_score = 0.0
    f5_details: List[str] = []

    # Moon-Mars aspects
    moon_mars_asp = find_aspect_between("Moon", "Mars", graha_asp)
    moon_mars_conj = has_conjunction("Moon", "Mars", conjunctions)

    if moon_mars_conj:
        f5_score += 6.0
        f5_details.append("Moon-Mars conjunction — strong emotional-physical magnetism")
    elif moon_mars_asp and moon_mars_asp.get("is_mutual"):
        f5_score += 4.5
        f5_details.append("Moon-Mars mutual aspect — deep romantic chemistry")
    elif moon_mars_asp:
        f5_score += 2.5
        f5_details.append("Moon-Mars one-way aspect — one partner drawn to the other")

    # Moon in partner's Mars sign
    moon_a_in_b = get_overlay_house("Moon", overlay_ab)
    if moon_a_in_b and moon_a_in_b in mars_b_houses:
        f5_score += 3.0
        f5_details.append(f"A's Moon in B's Mars-ruled H{moon_a_in_b} — nurturing meets passion")

    moon_b_in_a = get_overlay_house("Moon", overlay_ba)
    mars_a_houses = []
    for hk, hd in houses_a.items():
        if isinstance(hd, dict) and hd.get("lord") == "Mars":
            try:
                mars_a_houses.append(int(hk[1:]))
            except (ValueError, IndexError):
                pass
    if moon_b_in_a and moon_b_in_a in mars_a_houses:
        f5_score += 3.0
        f5_details.append(f"B's Moon in A's Mars-ruled H{moon_b_in_a} — nurturing meets passion")

    # Mars in partner's H4 (Moon's natural sign of comfort)
    if mars_a_in_b == 4:
        f5_score += 2.0
        f5_details.append("A's Mars in B's H4 — drives domestic passion")
    if mars_b_in_a == 4:
        f5_score += 2.0
        f5_details.append("B's Mars in A's H4 — drives domestic passion")

    f5_score = min(12.0, f5_score)
    total += f5_score
    if not f5_details:
        f5_details.append("Moon-Mars cross-contact limited")
    factors.append({"name": "Moon-Mars Cross-Contact", "max": 12.0, "score": f5_score,
                     "detail": "; ".join(f5_details)})

    # ── Factor 6: Scorpio axis analysis (8 pts) [SEPARATED] ──
    f6_score = 0.0
    f6_details: List[str] = []

    scorpio_idx = SIGN_INDEX.get("Scorpio")

    def _has_planet_in_sign(chart_planets, sign_name):
        for p, pd in chart_planets.items():
            if isinstance(pd, dict) and pd.get("rashi") == sign_name:
                return True, p
        return False, ""

    has_scorp_a, s_planet_a = _has_planet_in_sign(planets_a, "Scorpio")
    has_scorp_b, s_planet_b = _has_planet_in_sign(planets_b, "Scorpio")

    if has_scorp_a and has_scorp_b:
        f6_score += 4.0
        f6_details.append(f"Both have Scorpio placements ({s_planet_a}, {s_planet_b}) — intense shared depth")
    elif has_scorp_a or has_scorp_b:
        f6_score += 2.0
        p = s_planet_a or s_planet_b
        who = "A" if has_scorp_a else "B"
        f6_details.append(f"{who}'s {p} in Scorpio — draws toward transformative intimacy")

    # H8 sign = Scorpio for either person
    h8_sign_a = (houses_a.get("H8") or {}).get("sign", "")
    h8_sign_b = (houses_b.get("H8") or {}).get("sign", "")
    if h8_sign_a == "Scorpio":
        f6_score += 2.0
        f6_details.append("A's H8 is Scorpio — natural intensity in intimacy")
    if h8_sign_b == "Scorpio":
        f6_score += 2.0
        f6_details.append("B's H8 is Scorpio — natural intensity in intimacy")

    # Taurus-Scorpio axis (2/8) connection
    h2_sign_a = (houses_a.get("H2") or {}).get("sign", "")
    h2_sign_b = (houses_b.get("H2") or {}).get("sign", "")
    if (h8_sign_a == "Scorpio" and h2_sign_b == "Taurus") or \
       (h8_sign_b == "Scorpio" and h2_sign_a == "Taurus"):
        f6_score += 1.5
        f6_details.append("Taurus-Scorpio axis aligned between charts")

    f6_score = min(8.0, f6_score)
    total += f6_score
    if not f6_details:
        f6_details.append("No strong Scorpio axis involvement")
    factors.append({"name": "Scorpio Axis Analysis", "max": 8.0, "score": f6_score,
                     "detail": "; ".join(f6_details)})

    # ── Factor 7: Venus-Mars element compatibility (7 pts) [NEW] ──
    f7_score = 0.0
    f7_details: List[str] = []

    venus_a = planets_a.get("Venus", {})
    mars_a_data = planets_a.get("Mars", {})
    venus_b = planets_b.get("Venus", {})
    mars_b_data = planets_b.get("Mars", {})

    v_sign_a = venus_a.get("rashi", "") if isinstance(venus_a, dict) else ""
    m_sign_a = mars_a_data.get("rashi", "") if isinstance(mars_a_data, dict) else ""
    v_sign_b = venus_b.get("rashi", "") if isinstance(venus_b, dict) else ""
    m_sign_b = mars_b_data.get("rashi", "") if isinstance(mars_b_data, dict) else ""

    # A's Venus element vs B's Mars element
    v_elem_a = SIGN_ELEMENT.get(v_sign_a, "")
    m_elem_b = SIGN_ELEMENT.get(m_sign_b, "")
    if v_elem_a and m_elem_b:
        ec1 = ELEMENT_COMPAT.get(v_elem_a, {}).get(m_elem_b, 0.5)
        f7_score += round(ec1 * 3.5, 2)
        if ec1 >= 0.8:
            f7_details.append(f"A's Venus ({v_elem_a}) ↔ B's Mars ({m_elem_b}) — elemental harmony")
        elif ec1 <= 0.3:
            f7_details.append(f"A's Venus ({v_elem_a}) ↔ B's Mars ({m_elem_b}) — elemental friction")

    # B's Venus element vs A's Mars element
    v_elem_b = SIGN_ELEMENT.get(v_sign_b, "")
    m_elem_a = SIGN_ELEMENT.get(m_sign_a, "")
    if v_elem_b and m_elem_a:
        ec2 = ELEMENT_COMPAT.get(v_elem_b, {}).get(m_elem_a, 0.5)
        f7_score += round(ec2 * 3.5, 2)
        if ec2 >= 0.8:
            f7_details.append(f"B's Venus ({v_elem_b}) ↔ A's Mars ({m_elem_a}) — elemental harmony")
        elif ec2 <= 0.3:
            f7_details.append(f"B's Venus ({v_elem_b}) ↔ A's Mars ({m_elem_a}) — elemental friction")

    f7_score = min(7.0, round(f7_score, 2))
    total += f7_score
    if not f7_details:
        f7_details.append("Venus-Mars element data incomplete")
    factors.append({"name": "Venus-Mars Element Compatibility", "max": 7.0, "score": f7_score,
                     "detail": "; ".join(f7_details)})

    # ── Clamp & return ──
    total = min(MAX_SCORE, round(total, 2))

    summary_parts = []
    if f2_score >= 14:
        summary_parts.append("strong Mars-Venus physical chemistry")
    if f4_score >= 14:
        summary_parts.append("favorable Yoni Koota indicates sexual harmony")
    if f1_score >= 16:
        summary_parts.append("8th house cross-analysis shows deep transformative bond")
    if total >= 75:
        summary_parts.append("excellent physical and intimate compatibility")
    elif total < 35:
        summary_parts.append("physical compatibility may need conscious attention")

    return {
        "layer": "Physical & Intimate Compatibility",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate physical compatibility indicators",
    }
