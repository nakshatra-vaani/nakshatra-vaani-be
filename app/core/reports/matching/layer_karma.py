"""
matching/layer_karma.py
-----------------------
Layer (Priority 2) — Karmic & Spiritual Bond  (100 pts internal)

Evaluates Rahu-Ketu axis overlay, Atmakaraka compatibility, Darakaraka-
Atmakaraka cross-link, Ketu conjunctions (past-life threads), Vimshottari
Dasha alignment, D9 nodal alignment, and Rahu-Rahu conjunction (shared
obsession/karmic path).

Weight in final score: 20% (Priority 2)

Classical basis: Jaimini Sutras (AK/DK karakas), BPHS chapters on Rahu-Ketu
as karmic axis, Vimshottari Dasha system from Parashara, Navamsa as the
dharma division reflecting spiritual purpose of the marriage.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT, SIGN_INDEX, ZODIAC_SIGNS,
    SIGN_LORDS, FRIENDSHIPS,
    LAYER_MAX_SCORE,
)
from .synastry import (
    find_aspect_between, has_conjunction,
    get_overlay_house, get_strength,
    lord_of_house,
    overlay_planets_in_houses, cross_chart_aspects,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active

MAX_SCORE = LAYER_MAX_SCORE  # 100


def _extract_ak_dk(natal: dict) -> Tuple[Optional[str], Optional[str]]:
    """Extract Atmakaraka and Darakaraka planet names from chart karakas."""
    karakas = natal.get("karakas", {})
    ak_info = karakas.get("Atmakaraka", {})
    dk_info = karakas.get("Darakaraka", {})
    ak = ak_info.get("planet") if isinstance(ak_info, dict) else None
    dk = dk_info.get("planet") if isinstance(dk_info, dict) else None
    return ak, dk


def _rahu_ketu_signs(planets: dict) -> Tuple[str, str]:
    """Return (rahu_sign, ketu_sign) from chart planets."""
    rahu = planets.get("Rahu", {})
    ketu = planets.get("Ketu", {})
    r_sign = rahu.get("rashi", "") if isinstance(rahu, dict) else ""
    k_sign = ketu.get("rashi", "") if isinstance(ketu, dict) else ""
    return r_sign, k_sign


def score_karma(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Dict[str, Any],
    d9_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score karmic & spiritual bond (max 100 pts).

    Factors:
      1. Rahu-Ketu Axis Overlay            (22 pts)
      2. Atmakaraka Compatibility           (18 pts)
      3. DK-AK Cross-Link                  (18 pts)
      4. Ketu Conjunctions (Past-Life)      (14 pts)
      5. Vimshottari Dasha Alignment        (12 pts)
      6. D9 Nodal Alignment                 (10 pts)
      7. Rahu-Rahu Conjunction               (6 pts) [NEW]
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

    rahu_sign_a, ketu_sign_a = _rahu_ketu_signs(planets_a)
    rahu_sign_b, ketu_sign_b = _rahu_ketu_signs(planets_b)

    ak_a, dk_a = _extract_ak_dk(natal_a)
    ak_b, dk_b = _extract_ak_dk(natal_b)

    # ── Factor 1: Rahu-Ketu axis overlay (22 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    # Rahu in partner's chart
    rahu_a_in_b = get_overlay_house("Rahu", overlay_ab)
    rahu_b_in_a = get_overlay_house("Rahu", overlay_ba)
    ketu_a_in_b = get_overlay_house("Ketu", overlay_ab)
    ketu_b_in_a = get_overlay_house("Ketu", overlay_ba)

    if rahu_a_in_b:
        if rahu_a_in_b in {1, 7}:
            f1_score += 4.0
            f1_details.append(f"A's Rahu in B's H{rahu_a_in_b} — strong karmic pull to partner")
        elif rahu_a_in_b in {5, 9}:
            f1_score += 3.0
            f1_details.append(f"A's Rahu in B's H{rahu_a_in_b} — dharmic/creative karmic link")
        elif rahu_a_in_b in KENDRA_HOUSES:
            f1_score += 2.5
            f1_details.append(f"A's Rahu in B's H{rahu_a_in_b} — karmic presence in life's pillars")
        elif rahu_a_in_b in DUSTHANA_HOUSES:
            f1_score += 0.5
            f1_details.append(f"A's Rahu in B's H{rahu_a_in_b} — karmic challenge area")
        else:
            f1_score += 1.5

    if rahu_b_in_a:
        if rahu_b_in_a in {1, 7}:
            f1_score += 4.0
            f1_details.append(f"B's Rahu in A's H{rahu_b_in_a} — strong karmic pull")
        elif rahu_b_in_a in {5, 9}:
            f1_score += 3.0
            f1_details.append(f"B's Rahu in A's H{rahu_b_in_a} — dharmic/creative karmic link")
        elif rahu_b_in_a in KENDRA_HOUSES:
            f1_score += 2.5
            f1_details.append(f"B's Rahu in A's H{rahu_b_in_a}")
        elif rahu_b_in_a in DUSTHANA_HOUSES:
            f1_score += 0.5
        else:
            f1_score += 1.5

    # Ketu placements
    if ketu_a_in_b:
        if ketu_a_in_b in {1, 7}:
            f1_score += 3.5
            f1_details.append(f"A's Ketu in B's H{ketu_a_in_b} — past-life axis of relationship")
        elif ketu_a_in_b in {5, 12}:
            f1_score += 2.5
            f1_details.append(f"A's Ketu in B's H{ketu_a_in_b} — past-life romantic/spiritual bond")
        elif ketu_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
            f1_score += 2.0
        else:
            f1_score += 1.0

    if ketu_b_in_a:
        if ketu_b_in_a in {1, 7}:
            f1_score += 3.5
            f1_details.append(f"B's Ketu in A's H{ketu_b_in_a} — past-life axis")
        elif ketu_b_in_a in {5, 12}:
            f1_score += 2.5
            f1_details.append(f"B's Ketu in A's H{ketu_b_in_a} — past-life bond")
        elif ketu_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
            f1_score += 2.0
        else:
            f1_score += 1.0

    # Rahu-Ketu axis alignment (same sign axis or swapped)
    if rahu_sign_a and ketu_sign_b and rahu_sign_a == ketu_sign_b:
        f1_score += 2.0
        f1_details.append(f"A's Rahu ({rahu_sign_a}) = B's Ketu — direct nodal axis swap")
    elif ketu_sign_a and rahu_sign_b and ketu_sign_a == rahu_sign_b:
        f1_score += 2.0
        f1_details.append(f"A's Ketu ({ketu_sign_a}) = B's Rahu — direct nodal axis swap")

    f1_score = min(22.0, f1_score)
    total += f1_score
    if not f1_details:
        f1_details.append("Rahu-Ketu data limited")
    factors.append({"name": "Rahu-Ketu Axis Overlay", "max": 22.0, "score": f1_score,
                     "detail": "; ".join(f1_details)})

    # ── Factor 2: Atmakaraka compatibility (18 pts) ──
    f2_score = 0.0
    f2_details: List[str] = []

    if ak_a and ak_b:
        if ak_a == ak_b:
            f2_score = 18.0
            f2_details.append(f"Same Atmakaraka ({ak_a}) — identical soul purpose")
        else:
            # AK friendship
            fr = FRIENDSHIPS.get(ak_a, {})
            if ak_b in fr.get("friends", []):
                f2_score += 10.0
                f2_details.append(f"Atmakarakas friendly ({ak_a} ↔ {ak_b}) — aligned soul paths")
            elif ak_b in fr.get("neutral", []):
                f2_score += 5.0
                f2_details.append(f"Atmakarakas neutral ({ak_a} ↔ {ak_b})")
            else:
                f2_score += 1.0
                f2_details.append(f"Atmakarakas in enmity ({ak_a} ↔ {ak_b}) — soul paths diverge")

            # AK cross-placement
            ak_a_in_b = get_overlay_house(ak_a, overlay_ab)
            ak_b_in_a = get_overlay_house(ak_b, overlay_ba)
            if ak_a_in_b and ak_a_in_b in {1, 5, 7, 9}:
                f2_score += 4.0
                f2_details.append(f"A's AK ({ak_a}) in B's H{ak_a_in_b} — soul resonance")
            elif ak_a_in_b and ak_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f2_score += 2.5
            elif ak_a_in_b:
                f2_score += 1.0

            if ak_b_in_a and ak_b_in_a in {1, 5, 7, 9}:
                f2_score += 4.0
                f2_details.append(f"B's AK ({ak_b}) in A's H{ak_b_in_a} — soul resonance")
            elif ak_b_in_a and ak_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f2_score += 2.5
            elif ak_b_in_a:
                f2_score += 1.0

            # AK-AK aspect/conjunction
            ak_conj = has_conjunction(ak_a, ak_b, conjunctions)
            ak_asp = find_aspect_between(ak_a, ak_b, graha_asp)
            if ak_conj:
                f2_score += 3.0
                f2_details.append("Atmakarakas conjunct — deep soul meeting")
            elif ak_asp and ak_asp.get("is_mutual"):
                f2_score += 2.0
                f2_details.append("Atmakarakas in mutual aspect — soul awareness")
            elif ak_asp:
                f2_score += 1.0

        # AK dignity awareness (NBR / vargottama)
        for tag, ak_planet, natal_ref in [("A", ak_a, natal_a), ("B", ak_b, natal_b)]:
            if ak_planet:
                ak_dig = get_resolved_dignity(ak_planet, natal_ref)
                if ak_dig:
                    if ak_dig.get("is_nbr"):
                        f2_score += 1.5
                        f2_details.append(f"{tag}'s AK {ak_planet} NBRY — soul karaka redeemed")
                    elif ak_dig.get("is_vargottama"):
                        f2_score += 1.0
                        f2_details.append(f"{tag}'s AK {ak_planet} vargottama — soul strength")
                    # Yoga amplification / Moolatrikona on Atmakaraka
                    if ak_dig.get("is_yoga_amplified"):
                        f2_score += 1.0
                        _yn = ", ".join(ak_dig.get("yoga_names", []))
                        f2_details.append(f"{tag}'s AK {ak_planet} yoga-amplified ({_yn}) — soul purpose magnified")
                    if ak_dig.get("is_moolatrikona"):
                        f2_score += 0.5
                        f2_details.append(f"{tag}'s AK {ak_planet} moolatrikona — soul karaka potent")
                    # MKS / Graha Yuddha on Atmakaraka
                    if is_afflicted_active(f"mks_{ak_planet}", natal_ref):
                        f2_score -= 1.0
                        f2_details.append(f"{tag}'s AK {ak_planet} in MKS — soul purpose undermined")
                    if is_afflicted_active(f"graha_yuddha_{ak_planet}", natal_ref):
                        f2_score -= 0.5
                        f2_details.append(f"{tag}'s AK {ak_planet} loses graha yuddha — karmic strength drained")
                    if is_afflicted_active(f"gandanta_{ak_planet}", natal_ref):
                        f2_score -= 0.5
                        f2_details.append(f"{tag}'s AK {ak_planet} at gandanta — soul journey destabilised")
    else:
        f2_score = 9.0  # Neutral baseline: unknown ≠ bad (50% of max)
        f2_details.append("Atmakaraka data unavailable — neutral baseline applied")

    f2_score = min(18.0, f2_score)
    total += f2_score
    factors.append({"name": "Soul Indicator Planet Compatibility", "max": 18.0, "score": f2_score,
                     "detail": "; ".join(f2_details) if f2_details else "AK data limited"})

    # ── Factor 3: DK-AK cross-link (18 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    # A's DK in relation to B's AK (and vice versa)
    if dk_a and ak_b:
        if dk_a == ak_b:
            f3_score += 9.0
            f3_details.append(f"A's DK ({dk_a}) = B's AK — soul-spouse alignment")
        else:
            dk_a_in_b = get_overlay_house(dk_a, overlay_ab)
            ak_b_in_a = get_overlay_house(ak_b, overlay_ba)
            if dk_a_in_b and dk_a_in_b in {1, 7}:
                f3_score += 5.0
                f3_details.append(f"A's DK in B's H{dk_a_in_b} — directed to B's identity/partnership")
            elif dk_a_in_b and dk_a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 3.0

            # DK-AK conjunction
            dk_ak_conj = has_conjunction(dk_a, ak_b, conjunctions)
            if dk_ak_conj:
                f3_score += 3.0
                f3_details.append(f"A's DK ({dk_a}) conjunct B's AK ({ak_b}) — fated meeting")

            # Friendship
            fr = FRIENDSHIPS.get(dk_a, {})
            if ak_b in fr.get("friends", []):
                f3_score += 2.0
                f3_details.append(f"A's DK-B's AK friendly")

    if dk_b and ak_a:
        if dk_b == ak_a:
            f3_score += 9.0
            f3_details.append(f"B's DK ({dk_b}) = A's AK — soul-spouse alignment")
        else:
            dk_b_in_a = get_overlay_house(dk_b, overlay_ba)
            if dk_b_in_a and dk_b_in_a in {1, 7}:
                f3_score += 5.0
                f3_details.append(f"B's DK in A's H{dk_b_in_a} — directed to A's identity")
            elif dk_b_in_a and dk_b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f3_score += 3.0

            dk_ak_conj2 = has_conjunction(dk_b, ak_a, conjunctions)
            if dk_ak_conj2:
                f3_score += 3.0
                f3_details.append(f"B's DK ({dk_b}) conjunct A's AK ({ak_a}) — fated meeting")

            fr2 = FRIENDSHIPS.get(dk_b, {})
            if ak_a in fr2.get("friends", []):
                f3_score += 2.0
                f3_details.append("B's DK-A's AK friendly")

    # Baseline when both DK-AK pairs are missing
    if f3_score == 0.0 and not f3_details:
        f3_score = 9.0  # Neutral baseline: unknown ≠ bad (50% of max)
        f3_details.append("DK-AK data unavailable — neutral baseline applied")

    f3_score = min(18.0, f3_score)
    total += f3_score
    factors.append({"name": "Spouse-Soul Indicator Cross-Link", "max": 18.0, "score": f3_score,
                     "detail": "; ".join(f3_details)})

    # ── Factor 4: Ketu conjunctions — past-life threads (14 pts) ──
    f4_score = 0.0
    f4_details: List[str] = []

    # Ketu conjunctions with personal planets
    personal_planets = ["Sun", "Moon", "Venus", "Mars", "Jupiter", "Mercury"]
    ketu_conj_count = 0

    for pp in personal_planets:
        kc = has_conjunction("Ketu", pp, conjunctions)
        if kc:
            ketu_conj_count += 1
            bonus = 3.0 if pp in ("Sun", "Moon", "Venus") else 2.0
            f4_score += bonus
            f4_details.append(f"Ketu conjunct {pp} — past-life thread in {pp}'s domain")

    # Ketu-Ketu conjunction
    kk_conj = has_conjunction("Ketu", "Ketu", conjunctions)
    if kk_conj:
        f4_score += 3.5
        f4_details.append("Ketu-Ketu conjunction — shared past-life detachment/spiritual karma")

    # Ketu sign compatibility (same sign = shared past-life themes)
    if ketu_sign_a and ketu_sign_b:
        if ketu_sign_a == ketu_sign_b:
            f4_score += 2.0
            f4_details.append(f"Same Ketu sign ({ketu_sign_a}) — similar past-life lessons")
        else:
            k_el_a = SIGN_ELEMENT.get(ketu_sign_a, "")
            k_el_b = SIGN_ELEMENT.get(ketu_sign_b, "")
            if k_el_a and k_el_b:
                ec = ELEMENT_COMPAT.get(k_el_a, {}).get(k_el_b, 0.5)
                if ec >= 0.8:
                    f4_score += 1.0
                    f4_details.append(f"Ketu elements harmonious ({k_el_a}-{k_el_b})")

    f4_score = min(14.0, f4_score)
    if not f4_details:
        f4_score = max(f4_score, 7.0)  # Neutral baseline (50% of max) — Ketu’s imprint is subtle
        f4_details.append("Ketu conjunction data limited — neutral baseline applied")
    total += f4_score
    factors.append({"name": "Ketu Close Alignments (Past-Life Threads)", "max": 14.0, "score": f4_score,
                     "detail": "; ".join(f4_details)})

    # ── Factor 5: Vimshottari Dasha alignment (12 pts) ──
    f5_score = 0.0
    f5_details: List[str] = []

    dasha_a = natal_a.get("vimshottari", {}) or natal_a.get("dasha", {})
    dasha_b = natal_b.get("vimshottari", {}) or natal_b.get("dasha", {})

    md_a = dasha_a.get("current_mahadasha", {}) if isinstance(dasha_a, dict) else {}
    md_b = dasha_b.get("current_mahadasha", {}) if isinstance(dasha_b, dict) else {}
    md_lord_a = md_a.get("lord", "") if isinstance(md_a, dict) else ""
    md_lord_b = md_b.get("lord", "") if isinstance(md_b, dict) else ""

    if md_lord_a and md_lord_b:
        if md_lord_a == md_lord_b:
            f5_score = 12.0
            f5_details.append(f"Same Mahadasha lord ({md_lord_a}) — synchronized karmic timeline")
        else:
            fr = FRIENDSHIPS.get(md_lord_a, {})
            if md_lord_b in fr.get("friends", []):
                f5_score = 9.0
                f5_details.append(f"Mahadasha lords friendly ({md_lord_a} ↔ {md_lord_b})")
            elif md_lord_b in fr.get("neutral", []):
                f5_score = 5.0
                f5_details.append(f"Mahadasha lords neutral ({md_lord_a} ↔ {md_lord_b})")
            else:
                f5_score = 2.0
                f5_details.append(f"Mahadasha lords enemies ({md_lord_a} ↔ {md_lord_b}) — dasha mismatch")

        # Mahadasha lord in partner's houses
        md_a_in_b = get_overlay_house(md_lord_a, overlay_ab)
        if md_a_in_b and md_a_in_b in {1, 7, 5, 9}:
            f5_score = min(12.0, f5_score + 1.5)
            f5_details.append(f"A's Mahadasha lord in B's H{md_a_in_b}")

        # Antardasha temporal overlap — same or friendly antardasha lords
        ad_a = md_a.get("current_antardasha", {}) or {}
        ad_b = md_b.get("current_antardasha", {}) or {}
        ad_lord_a = ad_a.get("lord", "") if isinstance(ad_a, dict) else ""
        ad_lord_b = ad_b.get("lord", "") if isinstance(ad_b, dict) else ""
        if ad_lord_a and ad_lord_b:
            if ad_lord_a == ad_lord_b:
                f5_score = min(12.0, f5_score + 2.0)
                f5_details.append(f"Same Antardasha lord ({ad_lord_a}) — tightly synced karmic window")
            else:
                ad_fr = FRIENDSHIPS.get(ad_lord_a, {})
                if ad_lord_b in ad_fr.get("friends", []):
                    f5_score = min(12.0, f5_score + 1.0)
                    f5_details.append(f"Antardasha lords friendly ({ad_lord_a} ↔ {ad_lord_b})")
    else:
        f5_score = 6.0  # Neutral baseline (50% of max) when dasha data unavailable
        f5_details.append("Mahadasha data unavailable or incomplete — neutral baseline")

    total += f5_score
    factors.append({"name": "Vimshottari Planetary Period Alignment", "max": 12.0, "score": f5_score,
                     "detail": "; ".join(f5_details)})

    # ── Factor 6: D9 nodal alignment (10 pts) ──
    f6_score = 0.0
    f6_details: List[str] = []

    d9_planets_a = (d9_a or {}).get("planets", {})
    d9_planets_b = (d9_b or {}).get("planets", {})
    d9_houses_a = (d9_a or {}).get("houses", {})
    d9_houses_b = (d9_b or {}).get("houses", {})

    d9_rahu_a = d9_planets_a.get("Rahu", {})
    d9_rahu_b = d9_planets_b.get("Rahu", {})
    d9_ketu_a = d9_planets_a.get("Ketu", {})
    d9_ketu_b = d9_planets_b.get("Ketu", {})

    d9_rahu_sign_a = d9_rahu_a.get("rashi", "") if isinstance(d9_rahu_a, dict) else ""
    d9_rahu_sign_b = d9_rahu_b.get("rashi", "") if isinstance(d9_rahu_b, dict) else ""
    d9_ketu_sign_a = d9_ketu_a.get("rashi", "") if isinstance(d9_ketu_a, dict) else ""
    d9_ketu_sign_b = d9_ketu_b.get("rashi", "") if isinstance(d9_ketu_b, dict) else ""

    # Same D9 Rahu sign
    if d9_rahu_sign_a and d9_rahu_sign_b:
        if d9_rahu_sign_a == d9_rahu_sign_b:
            f6_score += 5.0
            f6_details.append(f"Same D9 Rahu sign ({d9_rahu_sign_a}) — married-life karmic purpose aligned")
        elif d9_rahu_sign_a == d9_ketu_sign_b or d9_ketu_sign_a == d9_rahu_sign_b:
            f6_score += 3.5
            f6_details.append("D9 Rahu-Ketu axis swap — complementary karmic purpose in marriage")
        else:
            r_el_a = SIGN_ELEMENT.get(d9_rahu_sign_a, "")
            r_el_b = SIGN_ELEMENT.get(d9_rahu_sign_b, "")
            if r_el_a and r_el_b:
                ec = ELEMENT_COMPAT.get(r_el_a, {}).get(r_el_b, 0.5)
                f6_score += round(ec * 3.0, 2)
                f6_details.append(f"D9 Rahu elements: {r_el_a} ↔ {r_el_b} ({ec:.1f})")

    # D9 nodal overlay
    if d9_planets_a and d9_houses_b:
        d9_overlay_ab = overlay_planets_in_houses(d9_planets_a, d9_houses_b)
        d9_rahu_in_b = (d9_overlay_ab.get("Rahu") or {}).get("house_in_partner")
        if d9_rahu_in_b and d9_rahu_in_b in {1, 7}:
            f6_score += 2.5
            f6_details.append(f"A's D9 Rahu in B's D9 H{d9_rahu_in_b} — marriage-chart karmic pull")
        elif d9_rahu_in_b and d9_rahu_in_b in KENDRA_HOUSES | TRINE_HOUSES:
            f6_score += 1.5

    if d9_planets_b and d9_houses_a:
        d9_overlay_ba = overlay_planets_in_houses(d9_planets_b, d9_houses_a)
        d9_rahu_in_a = (d9_overlay_ba.get("Rahu") or {}).get("house_in_partner")
        if d9_rahu_in_a and d9_rahu_in_a in {1, 7}:
            f6_score += 2.5
            f6_details.append(f"B's D9 Rahu in A's D9 H{d9_rahu_in_a} — marriage-chart karmic pull")
        elif d9_rahu_in_a and d9_rahu_in_a in KENDRA_HOUSES | TRINE_HOUSES:
            f6_score += 1.5

    f6_score = min(10.0, f6_score)
    if not f6_details:
        f6_score = max(f6_score, 5.0)  # Neutral baseline (50% of max)
        f6_details.append("D9 nodal data insufficient — neutral baseline applied")
    total += f6_score
    factors.append({"name": "Marriage Chart Nodal Alignment", "max": 10.0, "score": f6_score,
                     "detail": "; ".join(f6_details)})

    # ── Factor 7: Rahu-Rahu conjunction (6 pts) [NEW] ──
    f7_score = 0.0
    f7_details: List[str] = []

    rr_conj = has_conjunction("Rahu", "Rahu", conjunctions)
    rr_asp = find_aspect_between("Rahu", "Rahu", graha_asp)

    if rr_conj:
        f7_score = 6.0
        f7_details.append("Rahu-Rahu conjunction — shared obsessions & karmic desires")
    elif rr_asp and rr_asp.get("is_mutual"):
        f7_score = 4.0
        f7_details.append("Rahu-Rahu mutual aspect — mutually amplified desires")
    elif rr_asp:
        f7_score = 2.0
        f7_details.append("Rahu-Rahu one-way aspect")
    else:
        # Check element compatibility of Rahu signs
        if rahu_sign_a and rahu_sign_b:
            if rahu_sign_a == rahu_sign_b:
                f7_score = 3.5
                f7_details.append(f"Same Rahu sign ({rahu_sign_a}) — shared desire path")
            else:
                r_el_a = SIGN_ELEMENT.get(rahu_sign_a, "")
                r_el_b = SIGN_ELEMENT.get(rahu_sign_b, "")
                if r_el_a and r_el_b:
                    ec = ELEMENT_COMPAT.get(r_el_a, {}).get(r_el_b, 0.5)
                    f7_score = round(ec * 4.0, 2)
                    if ec >= 0.8:
                        f7_details.append(f"Rahu elements align ({r_el_a}-{r_el_b})")
                    elif ec <= 0.3:
                        f7_details.append(f"Rahu elements clash ({r_el_a}-{r_el_b})")

    f7_score = min(6.0, f7_score)
    total += f7_score
    if not f7_details:
        f7_details.append("Rahu conjunction data limited")
    factors.append({"name": "Rahu-Rahu Close Alignment", "max": 6.0, "score": f7_score,
                     "detail": "; ".join(f7_details)})

    # ── Whole-chart karmic afflictions ──
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("kala_sarpa", natal_ref):
            _ks_pen = round(3.0 * aff_mult("kala_sarpa", natal_ref), 2)
            total -= _ks_pen

    # ── Clamp & return ──
    total = min(MAX_SCORE, round(total, 2))

    summary_parts = []
    if f1_score >= 16:
        summary_parts.append("strong Rahu-Ketu axis connection indicates a fated bond")
    if f2_score >= 12:
        summary_parts.append("Atmakaraka alignment shows soul-level compatibility")
    if f3_score >= 12:
        summary_parts.append("DK-AK cross-link indicates predestined marriage connection")
    if f4_score >= 10:
        summary_parts.append("Ketu conjunctions reveal past-life threads")
    if total >= 75:
        summary_parts.append("exceptional karmic bond — relationship carries deep spiritual significance")
    elif total < 35:
        summary_parts.append("karmic connections are present but subtle")

    return {
        "layer": "Destiny & Spiritual Bond",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate karmic connection",
    }
