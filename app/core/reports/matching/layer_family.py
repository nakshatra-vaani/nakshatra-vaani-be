"""
matching/layer_family.py
------------------------
Layer (Priority 6) — Family & Progeny Compatibility  (100 pts internal)

Evaluates 5th house cross-analysis (children/creativity), Jupiter as
Putra-Karaka, 2nd house family synastry, 4th house domestic harmony,
9th house dharma/lineage, Moon-Venus nurturing bond, and Nadi Koota
(informational, since deal-breaker is in filters).

Weight in final score: 8% (Priority 6)

Classical basis: BPHS Putra Bhava (H5), H2 as Kutumba (family),
H4 as Sukha (domestic happiness), H9 as Dharma/Lineage,
Nadi Koota from Ashta-Koota system, Jupiter as Putra-Karaka.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT,
    SIGN_LORDS, FRIENDSHIPS,
    NADI_MAP,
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


def _get_nadi(nak_index) -> str:
    """Return nadi type (Aadi/Madhya/Antya) for a nakshatra index (1-27)."""
    if not nak_index:
        return ""
    try:
        idx = int(nak_index)
    except (TypeError, ValueError):
        return ""
    return NADI_MAP.get(idx, "")


def score_family(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Dict[str, Any],
    d9_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score family & progeny compatibility (max 100 pts).

    Factors:
      1. 5th House Cross-Analysis (Children)   (25 pts)
      2. Jupiter Putra-Karaka Mutual           (18 pts)
      3. 2nd House Family Synastry             (15 pts)
      4. 4th House Domestic Harmony            (18 pts)
      5. 9th House Dharma & Lineage            (10 pts)
      6. Moon-Venus Nurturing Bond              (8 pts) [NEW]
      7. Nadi Koota (Informational)             (6 pts) [NEW]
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

    # ── Factor 1: 5th house cross-analysis (25 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    h5_lord_a = lord_of_house(5, natal_a)
    h5_lord_b = lord_of_house(5, natal_b)

    if h5_lord_a:
        h5a_in_b = get_overlay_house(h5_lord_a, overlay_ab)
        if h5a_in_b:
            if h5a_in_b in {5, 9, 1}:
                f5a_pts = 6.0
                f1_details.append(f"A's H5L {h5_lord_a} in B's H{h5a_in_b} — children/creativity axis")
            elif h5a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f5a_pts = 4.5
                f1_details.append(f"A's H5L in B's H{h5a_in_b} (auspicious)")
            elif h5a_in_b in DUSTHANA_HOUSES:
                f5a_pts = 0.5
                f1_details.append(f"A's H5L in B's H{h5a_in_b} — challenges in progeny area")
            else:
                f5a_pts = 2.5
                f1_details.append(f"A's H5L in B's H{h5a_in_b}")
            f1_score += f5a_pts

    if h5_lord_b:
        h5b_in_a = get_overlay_house(h5_lord_b, overlay_ba)
        if h5b_in_a:
            if h5b_in_a in {5, 9, 1}:
                f5b_pts = 6.0
                f1_details.append(f"B's H5L {h5_lord_b} in A's H{h5b_in_a} — children/creativity axis")
            elif h5b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f5b_pts = 4.5
                f1_details.append(f"B's H5L in A's H{h5b_in_a} (auspicious)")
            elif h5b_in_a in DUSTHANA_HOUSES:
                f5b_pts = 0.5
                f1_details.append(f"B's H5L in A's H{h5b_in_a} — challenges in progeny area")
            else:
                f5b_pts = 2.5
                f1_details.append(f"B's H5L in A's H{h5b_in_a}")
            f1_score += f5b_pts

    # H5 lord cross-aspects
    if h5_lord_a and h5_lord_b:
        h5_conj = has_conjunction(h5_lord_a, h5_lord_b, conjunctions)
        h5_asp = find_aspect_between(h5_lord_a, h5_lord_b, graha_asp)
        if h5_conj:
            f1_score += 5.0
            f1_details.append("H5 lords conjunct — strong progeny connection")
        elif h5_asp and h5_asp.get("is_mutual"):
            f1_score += 3.5
            f1_details.append("H5 lords in mutual aspect — creative synergy")
        elif h5_asp:
            f1_score += 2.0
            f1_details.append("H5 lords in one-way aspect")

    # Jupiter in partner's H5
    jup_a_in_b = get_overlay_house("Jupiter", overlay_ab)
    jup_b_in_a = get_overlay_house("Jupiter", overlay_ba)
    if jup_a_in_b == 5:
        f1_score += 3.0
        f1_details.append("A's Jupiter in B's H5 — blesses children/creativity")
    if jup_b_in_a == 5:
        f1_score += 3.0
        f1_details.append("B's Jupiter in A's H5 — blesses children/creativity")

    # H5 element compatibility
    h5_sign_a = (houses_a.get("H5") or {}).get("sign", "")
    h5_sign_b = (houses_b.get("H5") or {}).get("sign", "")
    h5_el_a = SIGN_ELEMENT.get(h5_sign_a, "")
    h5_el_b = SIGN_ELEMENT.get(h5_sign_b, "")
    if h5_el_a and h5_el_b:
        ec = ELEMENT_COMPAT.get(h5_el_a, {}).get(h5_el_b, 0.5)
        if ec >= 0.8:
            f1_score += 2.0
            f1_details.append(f"H5 elements harmonious ({h5_el_a}-{h5_el_b})")
        elif ec <= 0.3:
            f1_score -= 1.0
            f1_details.append(f"H5 elements clash ({h5_el_a}-{h5_el_b})")

    f1_score = max(0.0, min(25.0, f1_score))
    total += f1_score
    if not f1_details:
        f1_details.append("H5 cross-data limited")
    factors.append({"name": "5th House Cross-Analysis (Children/Creativity)", "max": 25.0,
                     "score": f1_score, "detail": "; ".join(f1_details)})

    # ── Factor 2: Jupiter Putra-Karaka mutual (18 pts) ──
    f2_score = 0.0
    f2_details: List[str] = []

    # Jupiter overlays
    if jup_a_in_b:
        if jup_a_in_b in {5, 9, 1}:
            f2_score += 4.5
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} — auspicious for family")
        elif jup_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
            f2_score += 3.0
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} (supportive)")
        elif jup_a_in_b in DUSTHANA_HOUSES:
            f2_score += 0.5
            f2_details.append(f"A's Jupiter in B's H{jup_a_in_b} — expansion meets obstacles")
        else:
            f2_score += 2.0

    if jup_b_in_a:
        if jup_b_in_a in {5, 9, 1}:
            f2_score += 4.5
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} — auspicious for family")
        elif jup_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
            f2_score += 3.0
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} (supportive)")
        elif jup_b_in_a in DUSTHANA_HOUSES:
            f2_score += 0.5
            f2_details.append(f"B's Jupiter in A's H{jup_b_in_a} — expansion meets obstacles")
        else:
            f2_score += 2.0

    # Jupiter-Jupiter cross-chart
    jj_conj = has_conjunction("Jupiter", "Jupiter", conjunctions)
    jj_asp = find_aspect_between("Jupiter", "Jupiter", graha_asp)
    if jj_conj:
        f2_score += 4.0
        f2_details.append("Jupiter-Jupiter conjunction — doubled blessings for family")
    elif jj_asp and jj_asp.get("is_mutual"):
        f2_score += 3.0
        f2_details.append("Jupiter-Jupiter mutual aspect — shared values & faith")
    elif jj_asp:
        f2_score += 1.5
        f2_details.append("Jupiter-Jupiter one-way aspect")

    # Jupiter strength comparison (with dignity awareness)
    jup_str_a = get_strength("Jupiter", natal_a)
    jup_str_b = get_strength("Jupiter", natal_b)

    # Apply dignity-aware floor for Jupiter NBRY
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        jup_dig = get_resolved_dignity("Jupiter", natal_ref)
        if jup_dig:
            if jup_dig.get("is_nbr"):
                f2_score += 1.5
                f2_details.append(f"{tag}'s Jupiter NBRY — Putra-karaka redeemed despite debilitation")
                # Also boost effective strength for comparison
                if tag == "A" and jup_str_a < 40:
                    jup_str_a = max(jup_str_a, 50)
                elif tag == "B" and jup_str_b < 40:
                    jup_str_b = max(jup_str_b, 50)
            elif jup_dig.get("is_vargottama"):
                f2_score += 1.0
                f2_details.append(f"{tag}'s Jupiter vargottama — family blessings amplified")
            # Yoga amplification / Moolatrikona on Jupiter
            if jup_dig.get("is_yoga_amplified"):
                f2_score += 1.0
                _yn = ", ".join(jup_dig.get("yoga_names", []))
                f2_details.append(f"{tag}'s Jupiter yoga-amplified ({_yn}) — family karaka exceptional")
            if jup_dig.get("is_moolatrikona"):
                f2_score += 0.5
                f2_details.append(f"{tag}'s Jupiter moolatrikona — strong putra blessings")
        # MKS / Gandanta / Graha Yuddha on Jupiter
        if is_afflicted_active("mks_Jupiter", natal_ref):
            f2_score -= 1.0
            f2_details.append(f"{tag}'s Jupiter in MKS (H3) — Putra-karaka weakened")
        if is_afflicted_active("gandanta_Jupiter", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Jupiter at gandanta — family blessings destabilised")
        if is_afflicted_active("graha_yuddha_Jupiter", natal_ref):
            f2_score -= 0.5
            f2_details.append(f"{tag}'s Jupiter loses graha yuddha — family guidance weakened")
        # is_protected: Jupiter receiving benefic aspects mitigates challenges
        if jup_dig and jup_dig.get("is_protected"):
            f2_score += 0.5
            f2_details.append(f"{tag}'s Jupiter benefic-protected — family blessings shielded")

    if jup_str_a >= 60 and jup_str_b >= 60:
        f2_score += 2.0
        f2_details.append(f"Both Jupiters strong ({jup_str_a:.0f}, {jup_str_b:.0f})")
    elif jup_str_a < 30 and jup_str_b < 30:
        f2_score -= 1.0
        f2_details.append("Both Jupiters weak — family blessings may be muted")

    f2_score = max(0.0, min(18.0, f2_score))
    total += f2_score
    if not f2_details:
        f2_details.append("Jupiter cross-data limited")
    factors.append({"name": "Jupiter Children-Indicator Mutual", "max": 18.0, "score": f2_score,
                     "detail": "; ".join(f2_details)})

    # ── Factor 3: 2nd house family synastry (15 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    h2_lord_a = lord_of_house(2, natal_a)
    h2_lord_b = lord_of_house(2, natal_b)

    if h2_lord_a:
        h2a_in_b = get_overlay_house(h2_lord_a, overlay_ab)
        if h2a_in_b:
            if h2a_in_b in {2, 4, 5}:
                f3_score += 3.5
                f3_details.append(f"A's H2L {h2_lord_a} in B's H{h2a_in_b} — family values align")
            elif h2a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 2.5
                f3_details.append(f"A's H2L in B's H{h2a_in_b}")
            elif h2a_in_b in DUSTHANA_HOUSES:
                f3_score += 0.0
                f3_details.append(f"A's H2L in B's H{h2a_in_b} — family tension")
            else:
                f3_score += 1.5

    if h2_lord_b:
        h2b_in_a = get_overlay_house(h2_lord_b, overlay_ba)
        if h2b_in_a:
            if h2b_in_a in {2, 4, 5}:
                f3_score += 3.5
                f3_details.append(f"B's H2L {h2_lord_b} in A's H{h2b_in_a} — family values align")
            elif h2b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 2.5
                f3_details.append(f"B's H2L in A's H{h2b_in_a}")
            elif h2b_in_a in DUSTHANA_HOUSES:
                f3_score += 0.0
                f3_details.append(f"B's H2L in A's H{h2b_in_a} — family tension")
            else:
                f3_score += 1.5

    # H2-H4 axis (family + domestic)
    if h2_lord_a and h2_lord_b:
        h2_asp = find_aspect_between(h2_lord_a, h2_lord_b, graha_asp)
        if h2_asp:
            f3_score += 2.0
            f3_details.append("H2 lords in cross-aspect — family awareness")

    # Moon in partner's H2 (emotional family connection)
    moon_a_in_b = get_overlay_house("Moon", overlay_ab)
    moon_b_in_a = get_overlay_house("Moon", overlay_ba)
    if moon_a_in_b == 2:
        f3_score += 2.0
        f3_details.append("A's Moon in B's H2 — emotional bond with B's family")
    if moon_b_in_a == 2:
        f3_score += 2.0
        f3_details.append("B's Moon in A's H2 — emotional bond with A's family")

    # Venus in partner's H2 (love for family)
    ven_a_in_b = get_overlay_house("Venus", overlay_ab)
    ven_b_in_a = get_overlay_house("Venus", overlay_ba)
    if ven_a_in_b == 2:
        f3_score += 1.5
        f3_details.append("A's Venus in B's H2 — affection for B's family")
    if ven_b_in_a == 2:
        f3_score += 1.5
        f3_details.append("B's Venus in A's H2 — affection for A's family")

    f3_score = min(15.0, f3_score)
    total += f3_score
    if not f3_details:
        f3_details.append("H2 family data limited")
    factors.append({"name": "2nd House Family Compatibility Analysis", "max": 15.0, "score": f3_score,
                     "detail": "; ".join(f3_details)})

    # ── Factor 4: 4th house domestic harmony (18 pts) ──
    f4_score = 0.0
    f4_details: List[str] = []

    h4_lord_a = lord_of_house(4, natal_a)
    h4_lord_b = lord_of_house(4, natal_b)

    if h4_lord_a:
        h4a_in_b = get_overlay_house(h4_lord_a, overlay_ab)
        if h4a_in_b:
            if h4a_in_b in {4, 1, 7}:
                f4_score += 4.5
                f4_details.append(f"A's H4L {h4_lord_a} in B's H{h4a_in_b} — domestic anchor")
            elif h4a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 3.0
                f4_details.append(f"A's H4L in B's H{h4a_in_b} (supportive)")
            elif h4a_in_b in DUSTHANA_HOUSES:
                f4_score += 0.5
                f4_details.append(f"A's H4L in B's H{h4a_in_b} — domestic stress")
            else:
                f4_score += 2.0
                f4_details.append(f"A's H4L in B's H{h4a_in_b}")

    if h4_lord_b:
        h4b_in_a = get_overlay_house(h4_lord_b, overlay_ba)
        if h4b_in_a:
            if h4b_in_a in {4, 1, 7}:
                f4_score += 4.5
                f4_details.append(f"B's H4L {h4_lord_b} in A's H{h4b_in_a} — domestic anchor")
            elif h4b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f4_score += 3.0
                f4_details.append(f"B's H4L in A's H{h4b_in_a} (supportive)")
            elif h4b_in_a in DUSTHANA_HOUSES:
                f4_score += 0.5
                f4_details.append(f"B's H4L in A's H{h4b_in_a} — domestic stress")
            else:
                f4_score += 2.0
                f4_details.append(f"B's H4L in A's H{h4b_in_a}")

    # H4 lord cross-aspects
    if h4_lord_a and h4_lord_b:
        h4_conj = has_conjunction(h4_lord_a, h4_lord_b, conjunctions)
        h4_asp = find_aspect_between(h4_lord_a, h4_lord_b, graha_asp)
        if h4_conj:
            f4_score += 3.5
            f4_details.append("H4 lords conjunct — shared domestic vision")
        elif h4_asp and h4_asp.get("is_mutual"):
            f4_score += 2.5
            f4_details.append("H4 lords in mutual aspect — home harmony")
        elif h4_asp:
            f4_score += 1.5

    # Moon in partner's H4
    if moon_a_in_b == 4:
        f4_score += 2.5
        f4_details.append("A's Moon in B's H4 — emotional comfort at partner's home")
    if moon_b_in_a == 4:
        f4_score += 2.5
        f4_details.append("B's Moon in A's H4 — emotional comfort at partner's home")

    # H4 element compatibility
    h4_sign_a = (houses_a.get("H4") or {}).get("sign", "")
    h4_sign_b = (houses_b.get("H4") or {}).get("sign", "")
    h4_el_a = SIGN_ELEMENT.get(h4_sign_a, "")
    h4_el_b = SIGN_ELEMENT.get(h4_sign_b, "")
    if h4_el_a and h4_el_b:
        ec = ELEMENT_COMPAT.get(h4_el_a, {}).get(h4_el_b, 0.5)
        if ec >= 0.8:
            f4_score += 2.0
            f4_details.append(f"H4 elements harmonious ({h4_el_a}-{h4_el_b})")
        elif ec <= 0.3:
            f4_score -= 1.0
            f4_details.append(f"H4 elements clash ({h4_el_a}-{h4_el_b})")

    f4_score = max(0.0, min(18.0, f4_score))
    total += f4_score
    if not f4_details:
        f4_details.append("H4 domestic data limited")
    factors.append({"name": "4th House Domestic Harmony", "max": 18.0, "score": f4_score,
                     "detail": "; ".join(f4_details)})

    # ── Factor 5: 9th house dharma & lineage (10 pts) ──
    f5_score = 0.0
    f5_details: List[str] = []

    h9_lord_a = lord_of_house(9, natal_a)
    h9_lord_b = lord_of_house(9, natal_b)

    if h9_lord_a:
        h9a_in_b = get_overlay_house(h9_lord_a, overlay_ab)
        if h9a_in_b:
            if h9a_in_b in {9, 1, 5}:
                f5_score += 2.5
                f5_details.append(f"A's H9L {h9_lord_a} in B's H{h9a_in_b} — dharma aligned")
            elif h9a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f5_score += 2.0
                f5_details.append(f"A's H9L in B's H{h9a_in_b}")
            else:
                f5_score += 1.0

    if h9_lord_b:
        h9b_in_a = get_overlay_house(h9_lord_b, overlay_ba)
        if h9b_in_a:
            if h9b_in_a in {9, 1, 5}:
                f5_score += 2.5
                f5_details.append(f"B's H9L {h9_lord_b} in A's H{h9b_in_a} — dharma aligned")
            elif h9b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f5_score += 2.0
                f5_details.append(f"B's H9L in A's H{h9b_in_a}")
            else:
                f5_score += 1.0

    # H9 lord friendship
    if h9_lord_a and h9_lord_b:
        fr = FRIENDSHIPS.get(h9_lord_a, {})
        if h9_lord_b in fr.get("friends", []):
            f5_score += 2.0
            f5_details.append(f"H9 lords friendly ({h9_lord_a} ↔ {h9_lord_b})")
        elif h9_lord_b in fr.get("enemies", []):
            f5_score -= 1.0
            f5_details.append(f"H9 lords enemies ({h9_lord_a} ↔ {h9_lord_b})")

    # Jupiter in H9 cross-chart (strongest dharma blessing)
    if jup_a_in_b == 9:
        f5_score += 1.5
        f5_details.append("A's Jupiter in B's H9 — dharmic blessing")
    if jup_b_in_a == 9:
        f5_score += 1.5
        f5_details.append("B's Jupiter in A's H9 — dharmic blessing")

    f5_score = max(0.0, min(10.0, f5_score))
    total += f5_score
    if not f5_details:
        f5_details.append("H9 dharma data limited")
    factors.append({"name": "9th House Spiritual Purpose & Lineage", "max": 10.0, "score": f5_score,
                     "detail": "; ".join(f5_details)})

    # ── Factor 6: Moon-Venus nurturing bond (8 pts) [NEW] ──
    f6_score = 0.0
    f6_details: List[str] = []

    # Moon-Venus aspects in synastry
    mv_conj = has_conjunction("Moon", "Venus", conjunctions)
    mv_asp = find_aspect_between("Moon", "Venus", graha_asp)

    if mv_conj:
        f6_score += 4.0
        f6_details.append("Moon-Venus conjunction — deep nurturing love bond")
    elif mv_asp and mv_asp.get("is_mutual"):
        f6_score += 3.0
        f6_details.append("Moon-Venus mutual aspect — emotional warmth flows both ways")
    elif mv_asp:
        f6_score += 1.5
        f6_details.append("Moon-Venus aspect — one-way nurturing")

    # Moon in partner's Venus-ruled house (Taurus / Libra)
    if moon_a_in_b:
        venus_ruled_b = [h for h, d in houses_b.items() if isinstance(d, dict) and d.get("lord") == "Venus"]
        for hr in venus_ruled_b:
            try:
                h_num = int(hr[1:])
                if moon_a_in_b == h_num:
                    f6_score += 2.0
                    f6_details.append(f"A's Moon in B's Venus-ruled H{h_num} — feels loved & comforted")
                    break
            except (ValueError, IndexError):
                pass

    if moon_b_in_a:
        venus_ruled_a = [h for h, d in houses_a.items() if isinstance(d, dict) and d.get("lord") == "Venus"]
        for hr in venus_ruled_a:
            try:
                h_num = int(hr[1:])
                if moon_b_in_a == h_num:
                    f6_score += 2.0
                    f6_details.append(f"B's Moon in A's Venus-ruled H{h_num} — feels loved & comforted")
                    break
            except (ValueError, IndexError):
                pass

    # Venus in partner's H4 (love in the home)
    if ven_a_in_b == 4:
        f6_score += 1.0
        f6_details.append("A's Venus in B's H4 — love beautifies the home")
    if ven_b_in_a == 4:
        f6_score += 1.0
        f6_details.append("B's Venus in A's H4 — love beautifies the home")

    f6_score = min(8.0, f6_score)
    total += f6_score
    if not f6_details:
        f6_details.append("No Moon-Venus cross-chart connection found — nurturing warmth must be consciously cultivated")
    factors.append({"name": "Moon-Venus Nurturing Bond", "max": 8.0, "score": f6_score,
                     "detail": "; ".join(f6_details)})

    # ── Factor 7: Nadi Koota — informational (6 pts) [NEW] ──
    # NOTE: Nadi Dosh is already checked as a deal-breaker filter AND
    #       scored in the Emotional layer (F5).  To avoid triple-counting,
    #       this factor now gives a moderate baseline to all pairs.  Only
    #       truly different nadis get full marks; same-nadi pairs get a
    #       neutral 3/6 instead of the old 0/6 double-penalty.
    f7_score = 3.0  # Neutral baseline (avoids double-penalising same-nadi)
    f7_details: List[str] = []

    moon_a = planets_a.get("Moon", {})
    moon_b = planets_b.get("Moon", {})
    nak_idx_a = moon_a.get("nakshatra_index") if isinstance(moon_a, dict) else None
    nak_idx_b = moon_b.get("nakshatra_index") if isinstance(moon_b, dict) else None

    nadi_a = _get_nadi(nak_idx_a)
    nadi_b = _get_nadi(nak_idx_b)

    if nadi_a and nadi_b:
        if nadi_a != nadi_b:
            f7_score = 6.0
            f7_details.append(f"Nadi Koota: different nadis ({nadi_a} ↔ {nadi_b}) — no dosha, full compatibility")
        else:
            f7_score = 3.0  # Neutral (dosha already penalised in Emotional layer)
            f7_details.append(f"Nadi Koota: same nadi ({nadi_a}) — informational (dosha checked in filters)")
    else:
        f7_details.append("Nakshatra data unavailable for Nadi Koota")

    total += f7_score
    factors.append({"name": "Nadi Koota (Informational)", "max": 6.0, "score": f7_score,
                     "detail": "; ".join(f7_details)})

    # ── Whole-chart affliction adjustments ──
    for _tag, _natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("kemadruma", _natal_ref):
            total -= round(1.5 * aff_mult("kemadruma", _natal_ref), 2)

    # ── Clamp & return ──
    total = min(MAX_SCORE, round(total, 2))

    summary_parts = []
    if f1_score >= 20:
        summary_parts.append("strong 5th house alignment supports children & creativity")
    if f2_score >= 14:
        summary_parts.append("Jupiter mutuality brings family blessings")
    if f4_score >= 14:
        summary_parts.append("domestic harmony well-supported by H4 analysis")
    if total >= 75:
        summary_parts.append("excellent family & children compatibility")
    elif total < 35:
        summary_parts.append("family compatibility may require patience and understanding")

    return {
        "layer": "Family & Children Compatibility",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate family compatibility",
    }
