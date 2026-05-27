"""
matching/layer_practical.py
---------------------------
Layer (Priority 4) — Financial & Professional Compatibility  (100 pts internal)

Evaluates career synergy (H10), wealth lord cross-aspects (H2), Jupiter as
wisdom/expansion, H11 gains, Saturn sign alignment, Sun cross-placement
(authority/ego), and H3 communication/effort.

Weight in final score: 13% (Priority 4)

Classical basis: BPHS Artha houses (2, 6, 10), Jupiter as Guru (wisdom
& expansion karaka), Saturn as Shani (karma/career lord), Sun as
Atma (authority/status).
"""

from __future__ import annotations

from typing import Any, Dict, List

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT, SIGN_QUALITY,
    SIGN_LORDS, FRIENDSHIPS,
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


def score_practical(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Dict[str, Any],
    d9_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score financial & professional compatibility (max 100 pts).

    Factors:
      1. 10th House Cross-Analysis (Career)   (22 pts)
      2. Jupiter Cross-Aspects (Prosperity)   (18 pts)
      3. 2nd House Compatibility (Wealth)     (18 pts)
      4. 11th House Synastry (Gains)          (18 pts)
      5. Saturn Sign Compatibility (Work)     (12 pts)
      6. Sun Cross-Placement (Authority)       (7 pts) [NEW]
      7. 3rd House Communication/Effort        (5 pts) [NEW]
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

    # ── Factor 1: 10th house cross-analysis (22 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    h10_lord_a = lord_of_house(10, natal_a)
    h10_lord_b = lord_of_house(10, natal_b)

    if h10_lord_a:
        h10a_in_b = get_overlay_house(h10_lord_a, overlay_ab)
        if h10a_in_b:
            if h10a_in_b in {10, 1}:
                f1_score += 5.5
                f1_details.append(f"A's H10L {h10_lord_a} in B's H{h10a_in_b} — career-identity alignment")
            elif h10a_in_b in {2, 11}:
                f1_score += 5.0
                f1_details.append(f"A's H10L in B's H{h10a_in_b} — career supports wealth")
            elif h10a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f1_score += 4.0
                f1_details.append(f"A's H10L in B's H{h10a_in_b} (supportive)")
            elif h10a_in_b in DUSTHANA_HOUSES:
                f1_score += 1.5  # Floor: dusthana is challenging but not zero
                f1_details.append(f"A's H10L in B's H{h10a_in_b} — career conflict")
            else:
                f1_score += 2.5
                f1_details.append(f"A's H10L in B's H{h10a_in_b}")

    if h10_lord_b:
        h10b_in_a = get_overlay_house(h10_lord_b, overlay_ba)
        if h10b_in_a:
            if h10b_in_a in {10, 1}:
                f1_score += 5.5
                f1_details.append(f"B's H10L {h10_lord_b} in A's H{h10b_in_a} — career-identity alignment")
            elif h10b_in_a in {2, 11}:
                f1_score += 5.0
                f1_details.append(f"B's H10L in A's H{h10b_in_a} — career supports wealth")
            elif h10b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f1_score += 4.0
                f1_details.append(f"B's H10L in A's H{h10b_in_a} (supportive)")
            elif h10b_in_a in DUSTHANA_HOUSES:
                f1_score += 1.5  # Floor: dusthana is challenging but not zero
                f1_details.append(f"B's H10L in A's H{h10b_in_a} — career conflict")
            else:
                f1_score += 2.5
                f1_details.append(f"B's H10L in A's H{h10b_in_a}")

    # H10 lords aspecting each other
    if h10_lord_a and h10_lord_b:
        h10_conj = has_conjunction(h10_lord_a, h10_lord_b, conjunctions)
        h10_asp = find_aspect_between(h10_lord_a, h10_lord_b, graha_asp)
        if h10_conj:
            f1_score += 4.0
            f1_details.append("H10 lords conjunct — shared professional ambitions")
        elif h10_asp and h10_asp.get("is_mutual"):
            f1_score += 3.0
            f1_details.append("H10 lords in mutual aspect — career synergy")
        elif h10_asp:
            f1_score += 1.5
            f1_details.append("H10 lords in one-way aspect")

        # H10 lord friendship
        fr = FRIENDSHIPS.get(h10_lord_a, {})
        if h10_lord_b in fr.get("friends", []):
            f1_score += 2.0
            f1_details.append(f"H10 lords are friends ({h10_lord_a} ↔ {h10_lord_b})")
        elif h10_lord_b in fr.get("enemies", []):
            f1_score -= 1.0
            f1_details.append(f"H10 lords are enemies ({h10_lord_a} ↔ {h10_lord_b})")

    f1_score = max(0.0, min(22.0, f1_score))
    total += f1_score
    if not f1_details:
        f1_details.append("H10 cross-data limited")
    factors.append({"name": "10th House Cross-Analysis (Career)", "max": 22.0, "score": f1_score,
                     "detail": "; ".join(f1_details)})

    # ── Factor 2: Jupiter cross-aspects (18 pts) ──
    f2_score = 0.0
    f2_details: List[str] = []

    # Jupiter overlays
    jup_a_in_b = get_overlay_house("Jupiter", overlay_ab)
    jup_b_in_a = get_overlay_house("Jupiter", overlay_ba)

    if jup_a_in_b:
        if jup_a_in_b in {2, 9, 11}:
            f2_score += 4.5
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} — expands wealth/dharma/gains")
        elif jup_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
            f2_score += 3.5
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} — auspicious placement")
        elif jup_a_in_b in DUSTHANA_HOUSES:
            f2_score += 0.5
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} — growth meets obstacles")
        else:
            f2_score += 2.0
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b}")

    if jup_b_in_a:
        if jup_b_in_a in {2, 9, 11}:
            f2_score += 4.5
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} — expands wealth/dharma/gains")
        elif jup_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
            f2_score += 3.5
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} — auspicious placement")
        elif jup_b_in_a in DUSTHANA_HOUSES:
            f2_score += 0.5
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} — growth meets obstacles")
        else:
            f2_score += 2.0
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a}")

    # Jupiter-Jupiter aspect/conjunction
    jj_conj = has_conjunction("Jupiter", "Jupiter", conjunctions)
    jj_asp = find_aspect_between("Jupiter", "Jupiter", graha_asp)
    if jj_conj:
        f2_score += 4.0
        f2_details.append("Jupiter-Jupiter conjunction — mutual expansion & blessings")
    elif jj_asp and jj_asp.get("is_mutual"):
        f2_score += 3.0
        f2_details.append("Jupiter-Jupiter mutual aspect — shared optimism")
    elif jj_asp:
        f2_score += 1.5
        f2_details.append("Jupiter-Jupiter one-way aspect")

    # Jupiter aspecting partner's H2/H11 lord
    h2_lord_b = lord_of_house(2, natal_b)
    h11_lord_b = lord_of_house(11, natal_b)
    if h2_lord_b:
        jh2_asp = find_aspect_between("Jupiter", h2_lord_b, graha_asp)
        if jh2_asp:
            f2_score += 1.5
            f2_details.append(f"Jupiter aspects B's H2 lord {h2_lord_b} — wealth boost")
    if h11_lord_b:
        jh11_asp = find_aspect_between("Jupiter", h11_lord_b, graha_asp)
        if jh11_asp:
            f2_score += 1.5
            f2_details.append(f"Jupiter aspects B's H11 lord {h11_lord_b} — gains support")

    # Jupiter dignity awareness (NBR / vargottama / protection)
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        jup_dig = get_resolved_dignity("Jupiter", natal_ref)
        if jup_dig:
            if jup_dig.get("is_nbr"):
                f2_score += 1.5
                f2_details.append(f"{tag}'s Jupiter NBRY — wisdom karaka redeemed despite debilitation")
            elif jup_dig.get("is_vargottama"):
                f2_score += 1.0
                f2_details.append(f"{tag}'s Jupiter vargottama — extra expansion")
            elif jup_dig.get("is_protected"):
                f2_score += 0.5
                f2_details.append(f"{tag}'s Jupiter benefic-protected")
            # Yoga amplification / Moolatrikona on Jupiter
            if jup_dig.get("is_yoga_amplified"):
                f2_score += 1.0
                _yn = ", ".join(jup_dig.get("yoga_names", []))
                f2_details.append(f"{tag}'s Jupiter yoga-amplified ({_yn}) — prosperity boosted")
            if jup_dig.get("is_moolatrikona"):
                f2_score += 0.5
                f2_details.append(f"{tag}'s Jupiter moolatrikona — strong dharmic wealth")
        # MKS / Gandanta / Graha Yuddha on Jupiter
        if is_afflicted_active("mks_Jupiter", natal_ref):
            f2_score -= 1.0
            f2_details.append(f"{tag}'s Jupiter in MKS (H3) — wisdom karaka weakened")
        if is_afflicted_active("gandanta_Jupiter", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Jupiter at gandanta — prosperity unstable")
        if is_afflicted_active("graha_yuddha_Jupiter", natal_ref):
            f2_score -= 1.0
            f2_details.append(f"{tag}'s Jupiter loses graha yuddha — dharmic guidance diminished")

    f2_score = min(18.0, f2_score)
    if not f2_details:
        f2_score = max(f2_score, 9.0)  # Neutral baseline (50% of max)
        f2_details.append("Jupiter cross-chart involvement limited — neutral baseline")
    total += f2_score
    factors.append({"name": "Jupiter Cross-Influences (Prosperity)", "max": 18.0, "score": f2_score,
                     "detail": "; ".join(f2_details)})

    # ── Factor 3: 2nd house compatibility (18 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    h2_lord_a = lord_of_house(2, natal_a)
    h2_lord_b_var = lord_of_house(2, natal_b)

    if h2_lord_a:
        h2a_in_b = get_overlay_house(h2_lord_a, overlay_ab)
        if h2a_in_b:
            if h2a_in_b in {2, 11, 9}:
                f3_score += 4.5
                f3_details.append(f"A's H2L {h2_lord_a} in B's H{h2a_in_b} — wealth synergy")
            elif h2a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 3.5
                f3_details.append(f"A's H2L in B's H{h2a_in_b} (auspicious)")
            elif h2a_in_b in DUSTHANA_HOUSES:
                f3_score += 0.5
                f3_details.append(f"A's H2L in B's H{h2a_in_b} — financial stress")
            else:
                f3_score += 2.0
                f3_details.append(f"A's H2L in B's H{h2a_in_b}")

    if h2_lord_b_var:
        h2b_in_a = get_overlay_house(h2_lord_b_var, overlay_ba)
        if h2b_in_a:
            if h2b_in_a in {2, 11, 9}:
                f3_score += 4.5
                f3_details.append(f"B's H2L {h2_lord_b_var} in A's H{h2b_in_a} — wealth synergy")
            elif h2b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 3.5
                f3_details.append(f"B's H2L in A's H{h2b_in_a} (auspicious)")
            elif h2b_in_a in DUSTHANA_HOUSES:
                f3_score += 0.5
                f3_details.append(f"B's H2L in A's H{h2b_in_a} — financial stress")
            else:
                f3_score += 2.0
                f3_details.append(f"B's H2L in A's H{h2b_in_a}")

    # H2 lord cross-aspects
    if h2_lord_a and h2_lord_b_var:
        h2_conj = has_conjunction(h2_lord_a, h2_lord_b_var, conjunctions)
        h2_asp = find_aspect_between(h2_lord_a, h2_lord_b_var, graha_asp)
        if h2_conj:
            f3_score += 3.0
            f3_details.append("H2 lords conjunct — aligned financial values")
        elif h2_asp:
            f3_score += 1.5
            f3_details.append("H2 lords in aspect — financial awareness")

    # Venus (wealth karaka) in partner's H2
    ven_a_in_b = get_overlay_house("Venus", overlay_ab)
    ven_b_in_a = get_overlay_house("Venus", overlay_ba)
    if ven_a_in_b == 2:
        f3_score += 2.5
        f3_details.append("A's Venus in B's H2 — increases partner's wealth")
    if ven_b_in_a == 2:
        f3_score += 2.5
        f3_details.append("B's Venus in A's H2 — increases partner's wealth")

    # H2 element compatibility
    h2_sign_a = (houses_a.get("H2") or {}).get("sign", "")
    h2_sign_b = (houses_b.get("H2") or {}).get("sign", "")
    h2_el_a = SIGN_ELEMENT.get(h2_sign_a, "")
    h2_el_b = SIGN_ELEMENT.get(h2_sign_b, "")
    if h2_el_a and h2_el_b:
        ec = ELEMENT_COMPAT.get(h2_el_a, {}).get(h2_el_b, 0.5)
        if ec >= 0.8:
            f3_score += 2.0
            f3_details.append(f"H2 elements harmonious ({h2_el_a}-{h2_el_b})")
        elif ec <= 0.3:
            f3_score -= 1.0
            f3_details.append(f"H2 elements clash ({h2_el_a}-{h2_el_b})")

    f3_score = max(0.0, min(18.0, f3_score))
    if not f3_details:
        f3_score = max(f3_score, 9.0)  # Neutral baseline (50% of max)
        f3_details.append("H2 wealth data limited — neutral baseline")
    total += f3_score
    factors.append({"name": "2nd House Compatibility (Wealth)", "max": 18.0, "score": f3_score,
                     "detail": "; ".join(f3_details)})

    # ── Factor 4: 11th house synastry (18 pts) ──
    f4_score = 0.0
    f4_details: List[str] = []

    h11_lord_a = lord_of_house(11, natal_a)
    h11_lord_b_var = lord_of_house(11, natal_b)

    if h11_lord_a:
        h11a_in_b = get_overlay_house(h11_lord_a, overlay_ab)
        if h11a_in_b:
            if h11a_in_b in {11, 2, 9}:
                f4_score += 4.5
                f4_details.append(f"A's H11L {h11_lord_a} in B's H{h11a_in_b} — mutual gains")
            elif h11a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 3.5
                f4_details.append(f"A's H11L in B's H{h11a_in_b} (supportive)")
            elif h11a_in_b in DUSTHANA_HOUSES:
                f4_score += 0.5
                f4_details.append(f"A's H11L in B's H{h11a_in_b} — gains obstructed")
            else:
                f4_score += 2.0
                f4_details.append(f"A's H11L in B's H{h11a_in_b}")

    if h11_lord_b_var:
        h11b_in_a = get_overlay_house(h11_lord_b_var, overlay_ba)
        if h11b_in_a:
            if h11b_in_a in {11, 2, 9}:
                f4_score += 4.5
                f4_details.append(f"B's H11L {h11_lord_b_var} in A's H{h11b_in_a} — mutual gains")
            elif h11b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 3.5
                f4_details.append(f"B's H11L in A's H{h11b_in_a} (supportive)")
            elif h11b_in_a in DUSTHANA_HOUSES:
                f4_score += 0.5
                f4_details.append(f"B's H11L in A's H{h11b_in_a} — gains obstructed")
            else:
                f4_score += 2.0
                f4_details.append(f"B's H11L in A's H{h11b_in_a}")

    # H11 lord cross-aspects
    if h11_lord_a and h11_lord_b_var:
        h11_conj = has_conjunction(h11_lord_a, h11_lord_b_var, conjunctions)
        h11_asp = find_aspect_between(h11_lord_a, h11_lord_b_var, graha_asp)
        if h11_conj:
            f11_bonus = 3.0
            f4_score += f11_bonus
            f4_details.append("H11 lords conjunct — shared aspirations & social network")
        elif h11_asp:
            f4_score += 1.5
            f4_details.append("H11 lords in aspect")

    # Benefics in partner's H11
    for p in NATURAL_BENEFICS:
        pa_in_b = get_overlay_house(p, overlay_ab)
        if pa_in_b == 11:
            f4_score += 1.5
            f4_details.append(f"A's {p} in B's H11 — boosts gains")
            break  # cap at one benefic bonus

    for p in NATURAL_BENEFICS:
        pb_in_a = get_overlay_house(p, overlay_ba)
        if pb_in_a == 11:
            f4_score += 1.5
            f4_details.append(f"B's {p} in A's H11 — boosts gains")
            break

    f4_score = min(18.0, f4_score)
    if not f4_details:
        f4_score = max(f4_score, 9.0)  # Neutral baseline (50% of max)
        f4_details.append("H11 gains data limited — neutral baseline")
    total += f4_score
    factors.append({"name": "11th House Compatibility Analysis (Gains)", "max": 18.0, "score": f4_score,
                     "detail": "; ".join(f4_details)})

    # ── Factor 5: Saturn sign compatibility (12 pts) ──
    f5_score = 0.0
    f5_details: List[str] = []

    sat_a = planets_a.get("Saturn", {})
    sat_b = planets_b.get("Saturn", {})
    sat_sign_a = sat_a.get("rashi", "") if isinstance(sat_a, dict) else ""
    sat_sign_b = sat_b.get("rashi", "") if isinstance(sat_b, dict) else ""

    if sat_sign_a and sat_sign_b:
        if sat_sign_a == sat_sign_b:
            f5_score = 12.0
            f5_details.append(f"Same Saturn sign ({sat_sign_a}) — identical work/discipline approach")
        else:
            sel_a = SIGN_ELEMENT.get(sat_sign_a, "")
            sel_b = SIGN_ELEMENT.get(sat_sign_b, "")
            if sel_a and sel_b:
                ec = ELEMENT_COMPAT.get(sel_a, {}).get(sel_b, 0.5)
                f5_score = round(ec * 8.0, 2)
                f5_details.append(f"Saturn signs: {sat_sign_a} ({sel_a}) ↔ {sat_sign_b} ({sel_b})")

            # Sign quality bonus (Cardinal/Fixed/Dual)
            sq_a = SIGN_QUALITY.get(sat_sign_a, "")
            sq_b = SIGN_QUALITY.get(sat_sign_b, "")
            if sq_a and sq_b:
                if sq_a == sq_b:
                    f5_score = min(12.0, f5_score + 3.0)
                    f5_details.append(f"Same Saturn quality ({sq_a})")
                elif {sq_a, sq_b} == {"Fixed", "Dual"}:
                    f5_score = min(12.0, f5_score + 1.0)
                    f5_details.append("Saturn: Fixed + Dual — persistence meets adaptability")
    else:
        f5_score = 6.0  # Neutral baseline (50% of max)
        f5_details.append("Saturn sign data incomplete — neutral baseline")

    total += f5_score
    factors.append({"name": "Saturn Sign Compatibility (Work Ethic)", "max": 12.0, "score": f5_score,
                     "detail": "; ".join(f5_details)})

    # ── Factor 6: Sun cross-placement (7 pts) [NEW] ──
    f6_score = 0.0
    f6_details: List[str] = []

    sun_a_in_b = get_overlay_house("Sun", overlay_ab)
    sun_b_in_a = get_overlay_house("Sun", overlay_ba)

    if sun_a_in_b:
        if sun_a_in_b in {10, 1}:
            f6_score += 3.5
            f6_details.append(f"A's Sun in B's H{sun_a_in_b} — respects authority/identity")
        elif sun_a_in_b in {7, 5, 9}:
            f6_score += 2.5
            f6_details.append(f"A's Sun in B's H{sun_a_in_b} — partnership recognition")
        elif sun_a_in_b in DUSTHANA_HOUSES:
            f6_score += 0.0
            f6_details.append(f"A's Sun in B's H{sun_a_in_b} — ego friction in daily life")
        else:
            f6_score += 1.5
            f6_details.append(f"A's Sun in B's H{sun_a_in_b}")

    if sun_b_in_a:
        if sun_b_in_a in {10, 1}:
            f6_score += 3.5
            f6_details.append(f"B's Sun in A's H{sun_b_in_a} — respects authority/identity")
        elif sun_b_in_a in {7, 5, 9}:
            f6_score += 2.5
            f6_details.append(f"B's Sun in A's H{sun_b_in_a} — partnership recognition")
        elif sun_b_in_a in DUSTHANA_HOUSES:
            f6_score += 0.0
            f6_details.append(f"B's Sun in A's H{sun_b_in_a} — ego friction in daily life")
        else:
            f6_score += 1.5
            f6_details.append(f"B's Sun in A's H{sun_b_in_a}")

    f6_score = min(7.0, f6_score)
    total += f6_score
    if not f6_details:
        f6_details.append("Sun cross-data limited")
    factors.append({"name": "Sun Cross-Placement (Authority/Status)", "max": 7.0, "score": f6_score,
                     "detail": "; ".join(f6_details)})

    # ── Factor 7: 3rd house communication & effort (5 pts) [NEW] ──
    f7_score = 0.0
    f7_details: List[str] = []

    h3_lord_a = lord_of_house(3, natal_a)
    h3_lord_b = lord_of_house(3, natal_b)

    if h3_lord_a:
        h3a_in_b = get_overlay_house(h3_lord_a, overlay_ab)
        if h3a_in_b:
            if h3a_in_b in {3, 7, 1}:
                f7_score += 2.5
                f7_details.append(f"A's H3L {h3_lord_a} in B's H{h3a_in_b} — aligned effort/communication")
            elif h3a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f7_score += 1.5
                f7_details.append(f"A's H3L in B's H{h3a_in_b} (supportive)")
            else:
                f7_score += 0.5

    if h3_lord_b:
        h3b_in_a = get_overlay_house(h3_lord_b, overlay_ba)
        if h3b_in_a:
            if h3b_in_a in {3, 7, 1}:
                f7_score += 2.5
                f7_details.append(f"B's H3L {h3_lord_b} in A's H{h3b_in_a} — aligned effort/communication")
            elif h3b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f7_score += 1.5
                f7_details.append(f"B's H3L in A's H{h3b_in_a} (supportive)")
            else:
                f7_score += 0.5

    f7_score = min(5.0, f7_score)
    total += f7_score
    if not f7_details:
        f7_details.append("H3 communication data limited")
    factors.append({"name": "3rd House Communication & Effort", "max": 5.0, "score": f7_score,
                     "detail": "; ".join(f7_details)})

    # ── Whole-chart affliction adjustments ──
    for _tag, _natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("sun_saturn", _natal_ref):
            total -= round(1.5 * aff_mult("sun_saturn", _natal_ref), 2)

    # ── Varna Koota (traditional Gun Milan — social/professional compat) ──
    # Varna hierarchy: Brahmin(4) > Kshatriya(3) > Vaishya(2) > Shudra(1)
    # Equal or groom >= bride → +3; groom < bride → −1 (used as adjustment)
    _VARNA_MAP = {
        "Aries": 3, "Taurus": 2, "Gemini": 2, "Cancer": 4,
        "Leo": 3, "Virgo": 2, "Libra": 2, "Scorpio": 4,
        "Sagittarius": 3, "Capricorn": 2, "Aquarius": 2, "Pisces": 4,
    }
    planets_a_v = natal_a.get("planets", {})
    planets_b_v = natal_b.get("planets", {})
    moon_a_rashi = (planets_a_v.get("Moon") or {}).get("rashi", "")
    moon_b_rashi = (planets_b_v.get("Moon") or {}).get("rashi", "")
    va = _VARNA_MAP.get(moon_a_rashi, 0)
    vb = _VARNA_MAP.get(moon_b_rashi, 0)
    varna_bonus = 0.0
    if va and vb:
        if va == vb:
            varna_bonus = 3.0
        elif va >= vb:
            varna_bonus = 2.0
        else:
            varna_bonus = -1.0
    total += varna_bonus

    # ── Clamp & return ──
    total = min(MAX_SCORE, round(total, 2))

    summary_parts = []
    if f1_score >= 16:
        summary_parts.append("strong career synergy through H10 alignment")
    if f2_score >= 14:
        summary_parts.append("Jupiter cross-aspects bring mutual prosperity")
    if f3_score >= 14:
        summary_parts.append("wealth compatibility is well-supported")
    if total >= 75:
        summary_parts.append("excellent financial and professional alignment")
    elif total < 35:
        summary_parts.append("practical/financial goals may diverge — requires compromise")

    return {
        "layer": "Financial & Professional Compatibility",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate practical compatibility",
    }
