"""
matching/layer_stability.py
---------------------------
Layer (Priority 1) — Long-term Marriage Stability  (100 pts internal)

THE highest-priority compatibility layer. Evaluates whether the marriage
can sustain over decades through 7th house synastry, Saturn's role,
D9 (Navamsa) cross-analysis, Darakaraka synastry, Upapada alignment,
Saturn-Saturn compatibility, and combined divorce vulnerability.

Weight in final score: 25% (Priority 1)

Classical basis: BPHS Kalatra Bhava analysis, Jaimini Upapada & Darakaraka,
Navamsa as the marriage chart (Parashara BPHS Ch. 7), Saturn as karaka for
longevity and commitment.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT, SIGN_INDEX, ZODIAC_SIGNS,
    SIGN_LORDS, SIGN_QUALITY, FRIENDSHIPS,
    LAYER_MAX_SCORE,
)
from .synastry import (
    find_aspect_between, has_conjunction,
    get_overlay_house, get_strength, get_house_strength,
    lord_of_house, house_of_lord,
    count_benefics_in_house, count_malefics_in_house,
    overlay_planets_in_houses, cross_chart_aspects,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active
from app.core.analysis.arudha_padas import compute_upapada as _canonical_upapada

MAX_SCORE = LAYER_MAX_SCORE  # 100


def _compute_upapada_house(houses: dict, planets: Optional[dict] = None) -> Optional[int]:
    """Compute Upapada Lagna house number via canonical arudha_padas module."""
    if not planets:
        # Build minimal planets dict from house occupants
        planets = {}
        for hk, hd in houses.items():
            if isinstance(hd, dict):
                sign = hd.get("sign") or hd.get("rashi") or ""
                for pname in (hd.get("planets") or []):
                    planets.setdefault(pname, {})["rashi"] = sign

    result = _canonical_upapada(houses, planets)
    if not result or not result.get("arudha_sign"):
        return None

    # Map arudha sign back to house number
    for hk_num in range(1, 13):
        h_data = houses.get(f"H{hk_num}", {})
        if isinstance(h_data, dict) and (h_data.get("sign") or h_data.get("rashi")) == result.get("arudha_sign"):
            return hk_num

    # Fallback: use sign index + 1
    idx = result.get("arudha_sign_idx")
    return (idx % 12) + 1 if idx is not None else None


def score_stability(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Dict[str, Any],
    d9_b: Dict[str, Any],
    synastry: Dict[str, Any],
    marriage_report_a: Dict[str, Any],
    marriage_report_b: Dict[str, Any],
) -> Dict[str, Any]:
    """Score long-term marriage stability (max 100 pts).

    Factors:
      1. 7th house lord mutual analysis        (18 pts)
      2. Saturn cross-aspects (commitment)     (14 pts)
      3. D9 lagna lord compatibility           (14 pts)
      4. D9 7th lord mutual placement          (14 pts)
      5. Darakaraka synastry                   (12 pts)
      6. Upapada Lagna compatibility           (10 pts)
      7. Combined divorce vulnerability        (10 pts)
      8. Saturn-Saturn cross-compatibility      (8 pts) [NEW]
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

    # ── Factor 1: 7th house lord mutual analysis (18 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    h7_lord_a = lord_of_house(7, natal_a)
    h7_lord_b = lord_of_house(7, natal_b)

    if h7_lord_a:
        h7a_in_b = get_overlay_house(h7_lord_a, overlay_ab)
        if h7a_in_b:
            if h7a_in_b in {1, 7}:
                f1_score += 9.0
                f1_details.append(f"A's H7L {h7_lord_a} in B's H{h7a_in_b} — direct axis match")
            elif h7a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f1_score += 6.5
                f1_details.append(f"A's H7L {h7_lord_a} in B's H{h7a_in_b} (kendra/trine)")
            elif h7a_in_b == 4:
                f1_score += 5.0
                f1_details.append(f"A's H7L {h7_lord_a} in B's H4 (domestic harmony)")
            elif h7a_in_b in DUSTHANA_HOUSES:
                f1_score += 1.5  # Floor: dusthana is stressful but not zero
                f1_details.append(f"A's H7L {h7_lord_a} in B's H{h7a_in_b} (dusthana — stress)")
            else:
                f1_score += 3.0
                f1_details.append(f"A's H7L {h7_lord_a} in B's H{h7a_in_b}")

    if h7_lord_b:
        h7b_in_a = get_overlay_house(h7_lord_b, overlay_ba)
        if h7b_in_a:
            if h7b_in_a in {1, 7}:
                f1_score += 9.0
                f1_details.append(f"B's H7L {h7_lord_b} in A's H{h7b_in_a} — direct axis match")
            elif h7b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f1_score += 6.5
                f1_details.append(f"B's H7L {h7_lord_b} in A's H{h7b_in_a} (kendra/trine)")
            elif h7b_in_a == 4:
                f1_score += 5.0
                f1_details.append(f"B's H7L {h7_lord_b} in A's H4 (domestic harmony)")
            elif h7b_in_a in DUSTHANA_HOUSES:
                f1_score += 1.5  # Floor: dusthana is stressful but not zero
                f1_details.append(f"B's H7L {h7_lord_b} in A's H{h7b_in_a} (dusthana — stress)")
            else:
                f1_score += 3.0
                f1_details.append(f"B's H7L {h7_lord_b} in A's H{h7b_in_a}")

    # H7 lords aspecting each other
    if h7_lord_a and h7_lord_b:
        h7_asp = find_aspect_between(h7_lord_a, h7_lord_b, graha_asp)
        h7_conj = has_conjunction(h7_lord_a, h7_lord_b, conjunctions)
        if h7_conj:
            f1_score += 3.0
            f1_details.append("H7 lords conjunct cross-chart — powerful marriage axis link")
        elif h7_asp and h7_asp.get("is_mutual"):
            f1_score += 2.0
            f1_details.append("H7 lords in mutual cross-chart aspect")
        elif h7_asp:
            f1_score += 1.0
            f1_details.append("H7 lords in one-way cross-chart aspect")

        # H7 lord friendship
        if h7_lord_a == h7_lord_b:
            f1_score += 1.5
            f1_details.append(f"Same H7 lord ({h7_lord_a}) — marriage significator aligned")

    # H7 lord dignity awareness (NBR / vargottama / protection)
    for tag, h7l, natal_ref in [("A", h7_lord_a, natal_a), ("B", h7_lord_b, natal_b)]:
        if h7l:
            h7_dig = get_resolved_dignity(h7l, natal_ref)
            if h7_dig:
                if h7_dig.get("is_nbr"):
                    f1_score += 1.5
                    f1_details.append(f"{tag}'s H7L {h7l} debilitated but NBRY active — marriage lord redeemed")
                elif h7_dig.get("is_vargottama"):
                    f1_score += 1.0
                    f1_details.append(f"{tag}'s H7L {h7l} vargottama — extra marriage lord strength")
                elif h7_dig.get("is_protected"):
                    f1_score += 0.5
                    f1_details.append(f"{tag}'s H7L {h7l} benefic-protected")
                # Yoga amplification / Moolatrikona on H7 lord
                if h7_dig.get("is_yoga_amplified"):
                    f1_score += 1.0
                    _yn = ", ".join(h7_dig.get("yoga_names", []))
                    f1_details.append(f"{tag}'s H7L {h7l} yoga-amplified ({_yn})")
                if h7_dig.get("is_moolatrikona"):
                    f1_score += 0.5
                    f1_details.append(f"{tag}'s H7L {h7l} moolatrikona — extra marriage lord strength")
            # MKS / Gandanta / Graha Yuddha penalties on H7 lord
            if is_afflicted_active(f"mks_{h7l}", natal_ref):
                f1_score -= 1.0
                f1_details.append(f"{tag}'s H7L {h7l} in MKS house — marriage lord weakened")
            if is_afflicted_active(f"gandanta_{h7l}", natal_ref):
                f1_score -= 0.5
                f1_details.append(f"{tag}'s H7L {h7l} at gandanta — destabilises marriage lord")
            if is_afflicted_active(f"graha_yuddha_{h7l}", natal_ref):
                f1_score -= 1.0
                f1_details.append(f"{tag}'s H7L {h7l} loses graha yuddha — marriage energy drained")

    # H7 structural afflictions — Papakartari and malefic occupation
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("papakartari_h7", natal_ref):
            _pk_pen = round(1.5 * aff_mult("papakartari_h7", natal_ref), 2)
            f1_score -= _pk_pen
            f1_details.append(f"{tag}'s H7 hemmed by malefics (Papakartari) — marriage house besieged")
        if is_afflicted_active("malefics_h7", natal_ref):
            _m7_pen = round(1.0 * aff_mult("malefics_h7", natal_ref), 2)
            f1_score -= _m7_pen
            f1_details.append(f"{tag}'s H7 occupied by malefics — direct stress on partnership")

    f1_score = min(18.0, f1_score)
    total += f1_score
    factors.append({
        "name": "7th House Lord Mutual Analysis",
        "max": 18.0, "score": f1_score,
        "detail": "; ".join(f1_details) if f1_details else "Insufficient H7 lord data",
    })

    # ── Factor 2: Saturn cross-aspects (14 pts) ──
    f2_score = 7.0  # Neutral baseline (50% of max); no interaction ≠ bad
    f2_details: List[str] = []

    sat_a_h = get_overlay_house("Saturn", overlay_ab)
    sat_b_h = get_overlay_house("Saturn", overlay_ba)

    if sat_a_h:
        if sat_a_h == 7:
            f2_score += 2.5
            f2_details.append("A's Saturn on B's H7 — commitment (may delay)")
        elif sat_a_h in {1, 10}:
            f2_score += 2.0
            f2_details.append(f"A's Saturn on B's H{sat_a_h} — structure & discipline")
        elif sat_a_h in {4, 5}:
            f2_score -= 2.5
            f2_details.append(f"A's Saturn on B's H{sat_a_h} — emotional restriction")
        elif sat_a_h in DUSTHANA_HOUSES:
            f2_score -= 2.5
            f2_details.append(f"A's Saturn on B's H{sat_a_h} — hardship pressure")
        elif sat_a_h in {9, 11}:
            f2_score += 1.5
            f2_details.append(f"A's Saturn on B's H{sat_a_h} — steady dharmic/gain support")

    if sat_b_h:
        if sat_b_h == 7:
            f2_score += 2.5
            f2_details.append("B's Saturn on A's H7 — commitment (may delay)")
        elif sat_b_h in {1, 10}:
            f2_score += 2.0
            f2_details.append(f"B's Saturn on A's H{sat_b_h} — structure & discipline")
        elif sat_b_h in {4, 5}:
            f2_score -= 2.5
            f2_details.append(f"B's Saturn on A's H{sat_b_h} — emotional restriction")
        elif sat_b_h in DUSTHANA_HOUSES:
            f2_score -= 2.5
            f2_details.append(f"B's Saturn on A's H{sat_b_h} — hardship pressure")
        elif sat_b_h in {9, 11}:
            f2_score += 1.5
            f2_details.append(f"B's Saturn on A's H{sat_b_h} — steady dharmic/gain support")

    # Saturn-Venus aspect: commitment toward love
    sat_ven_asp = find_aspect_between("Saturn", "Venus", graha_asp)
    if sat_ven_asp:
        if sat_ven_asp.get("is_mutual"):
            f2_score += 1.5
            f2_details.append("Saturn-Venus mutual aspect — mature love bond")
        else:
            f2_score += 0.5
            f2_details.append("Saturn-Venus one-way aspect — stability with caution")

    # Saturn aspecting partner's H7 lord — commitment to marriage
    if h7_lord_b:
        sat_h7_asp = find_aspect_between("Saturn", h7_lord_b, graha_asp)
        if sat_h7_asp:
            f2_score += 1.0
            f2_details.append(f"Saturn aspects B's H7 lord {h7_lord_b} — binds commitment")

    f2_score = max(0.0, min(14.0, round(f2_score, 2)))
    if not f2_details:
        f2_details.append("Saturn has limited cross-chart involvement")
    total += f2_score
    factors.append({
        "name": "Saturn Cross-Influences (Commitment)",
        "max": 14.0, "score": f2_score,
        "detail": "; ".join(f2_details),
    })

    # ── Factor 3: D9 lagna lord compatibility (14 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    d9_houses_a = (d9_a or {}).get("houses", {})
    d9_houses_b = (d9_b or {}).get("houses", {})
    d9_planets_a = (d9_a or {}).get("planets", {})
    d9_planets_b = (d9_b or {}).get("planets", {})

    d9_lagna_lord_a = (d9_houses_a.get("H1") or {}).get("lord")
    d9_lagna_lord_b = (d9_houses_b.get("H1") or {}).get("lord")

    if d9_lagna_lord_a and d9_lagna_lord_b:
        if d9_lagna_lord_a == d9_lagna_lord_b:
            f3_score = 14.0
            f3_details.append(f"Same D9 lagna lord ({d9_lagna_lord_a}) — deep post-marriage alignment")
        elif d9_lagna_lord_b in FRIENDSHIPS.get(d9_lagna_lord_a, {}).get("friends", []):
            f3_score = 10.0
            f3_details.append(f"D9 lagna lords friendly ({d9_lagna_lord_a} & {d9_lagna_lord_b})")
        elif d9_lagna_lord_b in FRIENDSHIPS.get(d9_lagna_lord_a, {}).get("neutral", []):
            f3_score = 5.0
            f3_details.append(f"D9 lagna lords neutral ({d9_lagna_lord_a} & {d9_lagna_lord_b})")
        else:
            f3_score = 1.0
            f3_details.append(f"D9 lagna lords enemies ({d9_lagna_lord_a} & {d9_lagna_lord_b})")

        # D9 lagna element compatibility bonus
        d9_sign_a = (d9_houses_a.get("H1") or {}).get("sign", "")
        d9_sign_b = (d9_houses_b.get("H1") or {}).get("sign", "")
        elem_a = SIGN_ELEMENT.get(d9_sign_a, "")
        elem_b = SIGN_ELEMENT.get(d9_sign_b, "")
        if elem_a and elem_b:
            ec = ELEMENT_COMPAT.get(elem_a, {}).get(elem_b, 0.5)
            if ec >= 0.8:
                f3_score = min(14.0, f3_score + 2.0)
                f3_details.append(f"D9 lagna elements harmonious ({elem_a}-{elem_b})")
            elif ec <= 0.3:
                f3_score = max(0.0, f3_score - 1.0)
                f3_details.append(f"D9 lagna elements clash ({elem_a}-{elem_b})")
    else:
        f3_score = 4.0  # Baseline: D9 unavailable doesn't mean zero compatibility
        f3_details.append("D9 data insufficient for lagna lord comparison — baseline applied")

    total += f3_score
    factors.append({"name": "Marriage Chart Lagna Lord Compatibility", "max": 14.0, "score": f3_score,
                     "detail": "; ".join(f3_details)})

    # ── Factor 4: D9 7th lord mutual placement (14 pts) ──
    f4_score = 0.0
    f4_details: List[str] = []

    d9_h7_lord_a = (d9_houses_a.get("H7") or {}).get("lord")
    d9_h7_lord_b = (d9_houses_b.get("H7") or {}).get("lord")

    if d9_h7_lord_a and d9_h7_lord_b and d9_planets_a and d9_planets_b:
        d9_overlay_ab = overlay_planets_in_houses(d9_planets_a, d9_houses_b)
        d9_overlay_ba = overlay_planets_in_houses(d9_planets_b, d9_houses_a)

        h7a_d9_in_b = (d9_overlay_ab.get(d9_h7_lord_a) or {}).get("house_in_partner")
        h7b_d9_in_a = (d9_overlay_ba.get(d9_h7_lord_b) or {}).get("house_in_partner")

        if h7a_d9_in_b:
            if h7a_d9_in_b in {1, 7}:
                f4_score += 7.0
                f4_details.append(f"A's D9 H7L {d9_h7_lord_a} → B's D9 H{h7a_d9_in_b} (axis)")
            elif h7a_d9_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 5.0
                f4_details.append(f"A's D9 H7L {d9_h7_lord_a} → B's D9 H{h7a_d9_in_b}")
            else:
                f4_score += 2.0
                f4_details.append(f"A's D9 H7L in B's D9 H{h7a_d9_in_b}")

        if h7b_d9_in_a:
            if h7b_d9_in_a in {1, 7}:
                f4_score += 7.0
                f4_details.append(f"B's D9 H7L {d9_h7_lord_b} → A's D9 H{h7b_d9_in_a} (axis)")
            elif h7b_d9_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 5.0
                f4_details.append(f"B's D9 H7L {d9_h7_lord_b} → A's D9 H{h7b_d9_in_a}")
            else:
                f4_score += 2.0
                f4_details.append(f"B's D9 H7L in A's D9 H{h7b_d9_in_a}")

        if d9_h7_lord_a == d9_h7_lord_b:
            f4_score += 2.0
            f4_details.append(f"Same D9 H7 lord ({d9_h7_lord_a})")

        # D9 H7 element compatibility
        d9_h7_sign_a = (d9_houses_a.get("H7") or {}).get("sign", "")
        d9_h7_sign_b = (d9_houses_b.get("H7") or {}).get("sign", "")
        d9_h7_elem_a = SIGN_ELEMENT.get(d9_h7_sign_a, "")
        d9_h7_elem_b = SIGN_ELEMENT.get(d9_h7_sign_b, "")
        if d9_h7_elem_a and d9_h7_elem_b:
            h7_ec = ELEMENT_COMPAT.get(d9_h7_elem_a, {}).get(d9_h7_elem_b, 0.5)
            if h7_ec >= 0.8:
                f4_score = min(14.0, f4_score + 1.5)
                f4_details.append(f"D9 H7 elements harmonious ({d9_h7_elem_a}-{d9_h7_elem_b})")
            elif h7_ec <= 0.3:
                f4_score = max(0.0, f4_score - 1.5)
                f4_details.append(f"D9 H7 elements clash ({d9_h7_elem_a}-{d9_h7_elem_b})")
    else:
        f4_score = 4.0  # Baseline when D9 data insufficient
        f4_details.append("D9 7th lord data insufficient — baseline applied")

    f4_score = min(14.0, f4_score)
    total += f4_score
    factors.append({"name": "Marriage Chart 7th Lord Mutual Placement", "max": 14.0, "score": f4_score,
                     "detail": "; ".join(f4_details)})

    # ── Factor 5: Darakaraka synastry (12 pts) ──
    f5_score = 0.0
    f5_details: List[str] = []

    karakas_a = natal_a.get("karakas", {})
    karakas_b = natal_b.get("karakas", {})
    dk_a = karakas_a.get("Darakaraka", {})
    dk_b = karakas_b.get("Darakaraka", {})
    dk_planet_a = dk_a.get("planet") if isinstance(dk_a, dict) else None
    dk_planet_b = dk_b.get("planet") if isinstance(dk_b, dict) else None

    if dk_planet_a:
        dk_a_in_b = get_overlay_house(dk_planet_a, overlay_ab)
        if dk_a_in_b:
            if dk_a_in_b in {1, 7}:
                f5_score += 6.0
                f5_details.append(f"A's DK ({dk_planet_a}) in B's H{dk_a_in_b} — strong spousal match")
            elif dk_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f5_score += 4.0
                f5_details.append(f"A's DK ({dk_planet_a}) in B's H{dk_a_in_b} (auspicious)")
            elif dk_a_in_b not in DUSTHANA_HOUSES:
                f5_score += 2.0
                f5_details.append(f"A's DK in B's H{dk_a_in_b}")
            else:
                f5_score += 1.0  # Floor: DK in dusthana is weak but not zero
                f5_details.append(f"A's DK in B's H{dk_a_in_b} (dusthana)")

    if dk_planet_b:
        dk_b_in_a = get_overlay_house(dk_planet_b, overlay_ba)
        if dk_b_in_a:
            if dk_b_in_a in {1, 7}:
                f5_score += 6.0
                f5_details.append(f"B's DK ({dk_planet_b}) in A's H{dk_b_in_a} — strong spousal match")
            elif dk_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f5_score += 4.0
                f5_details.append(f"B's DK ({dk_planet_b}) in A's H{dk_b_in_a} (auspicious)")
            elif dk_b_in_a not in DUSTHANA_HOUSES:
                f5_score += 2.0
                f5_details.append(f"B's DK in A's H{dk_b_in_a}")
            else:
                f5_score += 1.0  # Floor: DK in dusthana is weak but not zero
                f5_details.append(f"B's DK in A's H{dk_b_in_a} (dusthana)")

    if dk_planet_a and dk_planet_b:
        dk_conj = has_conjunction(dk_planet_a, dk_planet_b, conjunctions)
        if dk_conj:
            f5_score += 2.0
            f5_details.append(f"DK conjunction ({dk_planet_a}—{dk_planet_b})")
        if dk_planet_a == dk_planet_b:
            f5_score += 1.5
            f5_details.append(f"Same Darakaraka ({dk_planet_a})")

    f5_score = min(12.0, f5_score)
    if not f5_details:
        f5_score = max(f5_score, 3.0)  # Baseline when Darakaraka data unavailable
        f5_details.append("Darakaraka data unavailable — baseline applied")
    total += f5_score
    factors.append({"name": "Spouse Indicator Compatibility Analysis", "max": 12.0, "score": f5_score,
                     "detail": "; ".join(f5_details)})

    # ── Factor 6: Upapada Lagna compatibility (10 pts) ──
    f6_score = 0.0
    f6_details: List[str] = []

    ul_a = _compute_upapada_house(houses_a, planets_a)
    ul_b = _compute_upapada_house(houses_b, planets_b)

    if ul_a:
        ul_a_sign = (houses_a.get(f"H{ul_a}") or {}).get("sign", "")
        lagna_b_sign = (houses_b.get("H1") or {}).get("sign", "")
        h7_b_sign = (houses_b.get("H7") or {}).get("sign", "")

        if ul_a_sign and (ul_a_sign == lagna_b_sign or ul_a_sign == h7_b_sign):
            f6_score += 5.0
            f6_details.append(f"A's UL sign ({ul_a_sign}) matches B's lagna/H7")
        elif ul_a_sign:
            ul_elem = SIGN_ELEMENT.get(ul_a_sign, "")
            b_elem = SIGN_ELEMENT.get(lagna_b_sign, "")
            if ul_elem and b_elem:
                ec = ELEMENT_COMPAT.get(ul_elem, {}).get(b_elem, 0.5)
                f6_score += round(ec * 4.0, 2)
                f6_details.append(f"A's UL ({ul_a_sign}) — B's lagna ({lagna_b_sign}): element {ec:.1f}")

    if ul_b:
        ul_b_sign = (houses_b.get(f"H{ul_b}") or {}).get("sign", "")
        lagna_a_sign = (houses_a.get("H1") or {}).get("sign", "")
        h7_a_sign = (houses_a.get("H7") or {}).get("sign", "")

        if ul_b_sign and (ul_b_sign == lagna_a_sign or ul_b_sign == h7_a_sign):
            f6_score += 5.0
            f6_details.append(f"B's UL sign ({ul_b_sign}) matches A's lagna/H7")
        elif ul_b_sign:
            ul_elem = SIGN_ELEMENT.get(ul_b_sign, "")
            a_elem = SIGN_ELEMENT.get(lagna_a_sign, "")
            if ul_elem and a_elem:
                ec = ELEMENT_COMPAT.get(ul_elem, {}).get(a_elem, 0.5)
                f6_score += round(ec * 4.0, 2)
                f6_details.append(f"B's UL ({ul_b_sign}) — A's lagna ({lagna_a_sign}): element {ec:.1f}")

    # UL lord strength check
    if ul_a:
        ul_a_lord = (houses_a.get(f"H{ul_a}") or {}).get("lord")
        if ul_a_lord:
            ul_str = get_strength(ul_a_lord, natal_a)
            if ul_str >= 60:
                f6_score += 1.0
                f6_details.append(f"A's UL lord {ul_a_lord} strong ({ul_str:.0f})")

    if ul_b:
        ul_b_lord = (houses_b.get(f"H{ul_b}") or {}).get("lord")
        if ul_b_lord:
            ul_str = get_strength(ul_b_lord, natal_b)
            if ul_str >= 60:
                f6_score += 1.0
                f6_details.append(f"B's UL lord {ul_b_lord} strong ({ul_str:.0f})")

    f6_score = min(10.0, round(f6_score, 2))
    if not f6_details:
        f6_score = max(f6_score, 3.0)  # Baseline when Upapada data insufficient
        f6_details.append("Upapada data insufficient — baseline applied")
    total += f6_score
    factors.append({"name": "Marriage Image Point Compatibility", "max": 10.0, "score": f6_score,
                     "detail": "; ".join(f6_details)})

    # ── Factor 7: Combined divorce vulnerability (10 pts) ──
    f7_details: List[str] = []

    div_a = float(marriage_report_a.get("divorce_vulnerability", {}).get("index", 0)
                  if isinstance(marriage_report_a.get("divorce_vulnerability"), dict) else 0)
    div_b = float(marriage_report_b.get("divorce_vulnerability", {}).get("index", 0)
                  if isinstance(marriage_report_b.get("divorce_vulnerability"), dict) else 0)

    # When divorce data is absent for BOTH (synthetic charts), use neutral 5/10
    # instead of inflating to 10/10.
    _has_div_data = (div_a > 0 or div_b > 0
                     or marriage_report_a.get("divorce_vulnerability")
                     or marriage_report_b.get("divorce_vulnerability"))
    f7_score = 10.0 if _has_div_data else 5.0

    combined_risk = (div_a + div_b) / 2.0
    if combined_risk >= 7:
        f7_score = 0.0
        f7_details.append(f"High combined divorce risk ({div_a:.0f} + {div_b:.0f})")
    elif combined_risk >= 5:
        f7_score = 2.5
        f7_details.append(f"Moderate-high divorce risk ({div_a:.0f} + {div_b:.0f})")
    elif combined_risk >= 3:
        f7_score = 5.0
        f7_details.append(f"Moderate divorce risk ({div_a:.0f} + {div_b:.0f})")
    elif combined_risk >= 1:
        f7_score = 7.5
        f7_details.append(f"Low divorce risk ({div_a:.0f} + {div_b:.0f})")
    else:
        f7_details.append("Minimal divorce risk indicators")

    # Use marriage report module breakdowns for richer analysis
    for label, mr in [("A", marriage_report_a), ("B", marriage_report_b)]:
        parts = mr.get("parts") or mr.get("modules") or []
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict):
                    pname = (part.get("name") or part.get("module_name") or "").lower()
                    pscore = float(part.get("score", 0))
                    pmax = float(part.get("max_score", 1))
                    pct = pscore / max(pmax, 1) * 100
                    if "7th" in pname or "h7" in pname or "kalatra" in pname:
                        if pct < 40:
                            f7_score = max(0.0, f7_score - 1.5)
                            f7_details.append(f"{label}'s H7 module weak ({pct:.0f}%)")
                    if "navamsa" in pname or "d9" in pname:
                        if pct < 40:
                            f7_score = max(0.0, f7_score - 1.0)
                            f7_details.append(f"{label}'s D9 module weak ({pct:.0f}%)")

    f7_score = max(0.0, min(10.0, round(f7_score, 2)))
    total += f7_score
    factors.append({"name": "Combined Divorce Vulnerability", "max": 10.0, "score": f7_score,
                     "detail": "; ".join(f7_details)})

    # ── Factor 8: Saturn-Saturn cross-compatibility (8 pts) ── [NEW]
    f8_score = 0.0
    f8_details: List[str] = []

    sat_a = planets_a.get("Saturn", {})
    sat_b = planets_b.get("Saturn", {})
    sat_sign_a = sat_a.get("rashi", "") if isinstance(sat_a, dict) else ""
    sat_sign_b = sat_b.get("rashi", "") if isinstance(sat_b, dict) else ""

    # Saturn sign element compatibility
    if sat_sign_a and sat_sign_b:
        if sat_sign_a == sat_sign_b:
            f8_score = 8.0
            f8_details.append(f"Same Saturn sign ({sat_sign_a}) — identical karmic work ethic")
        else:
            selem_a = SIGN_ELEMENT.get(sat_sign_a, "")
            selem_b = SIGN_ELEMENT.get(sat_sign_b, "")
            if selem_a and selem_b:
                ec = ELEMENT_COMPAT.get(selem_a, {}).get(selem_b, 0.5)
                f8_score = round(ec * 6.0, 2)
                f8_details.append(f"Saturn signs: {sat_sign_a} ({selem_a}) ↔ {sat_sign_b} ({selem_b}) = {ec:.1f}")

            # Sign quality compatibility (Cardinal/Fixed/Dual)
            sq_a = SIGN_QUALITY.get(sat_sign_a, "")
            sq_b = SIGN_QUALITY.get(sat_sign_b, "")
            if sq_a and sq_b:
                if sq_a == sq_b:
                    f8_score = min(8.0, f8_score + 1.5)
                    f8_details.append(f"Same Saturn quality ({sq_a}) — shared approach to responsibility")
                elif {sq_a, sq_b} == {"Cardinal", "Fixed"}:
                    f8_score = min(8.0, f8_score + 0.5)
                    f8_details.append("Saturn qualities complement (action + endurance)")

    # Saturn dignity awareness (NBR / vargottama)
    for tag, sat_data, natal_ref in [("A", sat_a, natal_a), ("B", sat_b, natal_b)]:
        sat_dig = get_resolved_dignity("Saturn", natal_ref)
        if sat_dig:
            if sat_dig.get("is_nbr"):
                f8_score = min(8.0, f8_score + 1.0)
                f8_details.append(f"{tag}'s Saturn NBRY — karmic challenges redeemed")
            elif sat_dig.get("is_vargottama"):
                f8_score = min(8.0, f8_score + 0.5)
                f8_details.append(f"{tag}'s Saturn vargottama — steadfast commitment")
            # Yoga amplification / Moolatrikona on Saturn
            if sat_dig.get("is_yoga_amplified"):
                f8_score = min(8.0, f8_score + 0.5)
                f8_details.append(f"{tag}'s Saturn yoga-amplified (Sasa) — disciplined commitment")
            if sat_dig.get("is_moolatrikona"):
                f8_score = min(8.0, f8_score + 0.5)
                f8_details.append(f"{tag}'s Saturn moolatrikona — extra endurance")
        # MKS / Gandanta / Graha Yuddha on Saturn
        if is_afflicted_active("mks_Saturn", natal_ref):
            f8_score = max(0.0, f8_score - 1.0)
            f8_details.append(f"{tag}'s Saturn in MKS (H1) — commitment undermined")
        if is_afflicted_active("gandanta_Saturn", natal_ref):
            f8_score = max(0.0, f8_score - 0.5)
            f8_details.append(f"{tag}'s Saturn at gandanta — endurance unstable")
        if is_afflicted_active("graha_yuddha_Saturn", natal_ref):
            f8_score = max(0.0, f8_score - 1.0)
            f8_details.append(f"{tag}'s Saturn loses graha yuddha — discipline diminished")

    # Saturn-Saturn conjunction/aspect
    ss_conj = has_conjunction("Saturn", "Saturn", conjunctions)
    ss_asp = find_aspect_between("Saturn", "Saturn", graha_asp)
    if ss_conj:
        f8_score = min(8.0, f8_score + 1.5)
        f8_details.append("Saturn-Saturn conjunction — shared karmic timeline")
    elif ss_asp:
        f8_score = min(8.0, f8_score + 1.0)
        f8_details.append("Saturn-Saturn aspect — karmic responsibility link")

    f8_score = min(8.0, f8_score)
    total += f8_score
    if not f8_details:
        f8_details.append("Saturn data unavailable")
    factors.append({"name": "Saturn-Saturn Cross-Compatibility", "max": 8.0, "score": f8_score,
                     "detail": "; ".join(f8_details)})

    # ── Saturn on partner's Moon penalty (Saravali ch. 34) ──
    # Saturn aspecting or conjunct partner's Moon = emotional coldness/restriction
    sat_moon_pen = 0.0
    sat_moon_conj = has_conjunction("Saturn", "Moon", conjunctions)
    sat_moon_asp = find_aspect_between("Saturn", "Moon", graha_asp)
    if sat_moon_conj:
        sat_moon_pen = -3.0
    elif sat_moon_asp:
        _sm_str = sat_moon_asp.get("strength", 0.5)
        sat_moon_pen = round(-2.0 * _sm_str, 2)
    total += sat_moon_pen

    # ── Whole-chart structural afflictions ──
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("kala_sarpa", natal_ref):
            _ks_pen = round(2.0 * aff_mult("kala_sarpa", natal_ref), 2)
            total -= _ks_pen
        if is_afflicted_active("kemadruma", natal_ref):
            _kem_pen = round(1.5 * aff_mult("kemadruma", natal_ref), 2)
            total -= _kem_pen

    # ── Clamp & return ──
    total = min(MAX_SCORE, round(total, 2))

    summary_parts = []
    if f1_score >= 14:
        summary_parts.append("strong 7th house lord connection")
    if f3_score >= 10:
        summary_parts.append("D9 navamsa alignment supports post-marriage harmony")
    if f5_score >= 8:
        summary_parts.append("Darakaraka connection indicates predestined match")
    if f8_score >= 6:
        summary_parts.append("Saturn compatibility ensures shared commitment")
    if total >= 75:
        summary_parts.append("excellent long-term stability prospects")
    elif total < 40:
        summary_parts.append("long-term stability requires conscious effort")

    return {
        "layer": "Long-term Marriage Stability",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate long-term stability prospects",
    }
