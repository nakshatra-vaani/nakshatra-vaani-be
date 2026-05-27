"""
matching/layer_romantic.py
--------------------------
Layer (Priority 5) — Attraction & Romantic Chemistry  (100 pts internal)

Evaluates the Venus/Mars chemistry, 5th house (romance) dynamics, and
personality-level attraction between two charts.

Weight in final score: 10% (Priority 5)

Classical basis: Shukra-Mangala Yoga, Putra/Prema Bhava (H5), Kalatra lord
synastry, Lagna lord mutual placement, Venus affliction.
Sources: BPHS, Phaladeepika, Saravali.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .config import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    SIGN_ELEMENT, ELEMENT_COMPAT, FRIENDSHIPS,
    PLANET_OWN_SIGNS, PLANET_EXALTATION, PLANET_DEBILITATION,
    LAYER_MAX_SCORE,
)
from .synastry import (
    find_aspect_between, has_conjunction,
    get_overlay_house, get_strength,
    lord_of_house, house_of_lord,
    count_benefics_in_house,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active

MAX_SCORE = LAYER_MAX_SCORE  # 100


def score_romantic(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score attraction and romantic chemistry (max 100 pts).

    Factors:
      1. Venus-Mars cross-aspects              (25 pts)
      2. 7th lord in partner's chart            (20 pts)
      3. 5th house lord exchange                (15 pts)
      4. Venus dignity in partner context       (15 pts)
      5. Ascendant lord compatibility           (10 pts)
      6. Venus condition & affliction check      (10 pts) [NEW]
      7. Rahu-Venus obsessive attraction         (5 pts)  [NEW]
    """
    factors: List[Dict[str, Any]] = []
    total = 0.0

    planets_a = natal_a.get("planets", {})
    planets_b = natal_b.get("planets", {})
    overlay_ab = synastry.get("overlay_a_in_b", {})
    overlay_ba = synastry.get("overlay_b_in_a", {})
    graha_asp = synastry.get("graha_aspects", [])
    conjunctions = synastry.get("conjunctions", [])

    # ── Factor 1: Venus-Mars cross-aspects (25 pts) ──
    f1_score = 0.0
    f1_details: List[str] = []

    vm_conj = has_conjunction("Venus", "Mars", conjunctions)
    mv_conj = has_conjunction("Mars", "Venus", conjunctions)
    vm_asp = find_aspect_between("Venus", "Mars", graha_asp)
    mv_asp = find_aspect_between("Mars", "Venus", graha_asp)

    conj = vm_conj or mv_conj
    asp = vm_asp or mv_asp

    if conj:
        orb = conj.get("orb", 10)
        tight = conj.get("tight", False)
        if tight and orb <= 2:
            f1_score += 14.0
        elif tight:
            f1_score += 11.0
        else:
            f1_score += 8.0
        f1_details.append(f"Venus-Mars conjunction (orb {orb}°) — magnetic physical attraction")

    if asp and not conj:
        mutual = asp.get("is_mutual", False)
        f1_score += 10.0 if mutual else 6.0
        f1_details.append(f"Venus-Mars aspect ({asp.get('aspect_type', '?')})")
        if mutual:
            f1_details.append("MUTUAL — intense chemistry")

    # Venus-Venus conjunction (romantic resonance)
    vv_conj = has_conjunction("Venus", "Venus", conjunctions)
    if vv_conj:
        f1_score += 4.0
        f1_details.append(f"Venus-Venus conjunction (orb {vv_conj.get('orb', '?')}°) — romantic resonance")

    # Mars in partner's H5 or H7
    mars_a_in_b = get_overlay_house("Mars", overlay_ab)
    mars_b_in_a = get_overlay_house("Mars", overlay_ba)
    if mars_a_in_b in {5, 7}:
        f1_score += 2.0
        f1_details.append(f"A's Mars in B's H{mars_a_in_b} — passionate energy")
    if mars_b_in_a in {5, 7}:
        f1_score += 2.0
        f1_details.append(f"B's Mars in A's H{mars_b_in_a} — passionate energy")

    # Venus in partner's H1 or H7 — direct attraction
    ven_a_in_b = get_overlay_house("Venus", overlay_ab)
    ven_b_in_a = get_overlay_house("Venus", overlay_ba)
    if ven_a_in_b in {1, 7}:
        f1_score += 2.0
        f1_details.append(f"A's Venus in B's H{ven_a_in_b} — strong personal attraction")
    if ven_b_in_a in {1, 7}:
        f1_score += 2.0
        f1_details.append(f"B's Venus in A's H{ven_b_in_a} — strong personal attraction")

    f1_score = min(25.0, f1_score)
    if not f1_details:
        f1_score = 8.0  # Neutral baseline (32% of max) — no contact ≠ repulsion
        f1_details.append("No significant Venus-Mars cross-contact — neutral baseline applied")
    total += f1_score
    factors.append({"name": "Venus-Mars Chemistry", "max": 25.0, "score": f1_score, "detail": "; ".join(f1_details)})

    # ── Factor 2: 7th lord in partner's chart (20 pts) ──
    f2_score = 0.0
    f2_details: List[str] = []

    h7_lord_a = lord_of_house(7, natal_a)
    h7_lord_b = lord_of_house(7, natal_b)

    if h7_lord_a:
        h7a_in_b = get_overlay_house(h7_lord_a, overlay_ab)
        if h7a_in_b:
            if h7a_in_b in {1, 7}:
                f2_score += 10.0
                f2_details.append(f"A's H7 lord {h7_lord_a} in B's H{h7a_in_b} — direct partner axis")
            elif h7a_in_b in KENDRA_HOUSES | TRINE_HOUSES:
                f2_score += 7.0
                f2_details.append(f"A's H7 lord {h7_lord_a} in B's H{h7a_in_b} (kendra/trine)")
            elif h7a_in_b not in DUSTHANA_HOUSES:
                f2_score += 4.0
                f2_details.append(f"A's H7 lord {h7_lord_a} in B's H{h7a_in_b}")
            else:
                f2_details.append(f"A's H7 lord {h7_lord_a} in B's H{h7a_in_b} (dusthana — tension)")

    if h7_lord_b:
        h7b_in_a = get_overlay_house(h7_lord_b, overlay_ba)
        if h7b_in_a:
            if h7b_in_a in {1, 7}:
                f2_score += 10.0
                f2_details.append(f"B's H7 lord {h7_lord_b} in A's H{h7b_in_a} — direct partner axis")
            elif h7b_in_a in KENDRA_HOUSES | TRINE_HOUSES:
                f2_score += 7.0
                f2_details.append(f"B's H7 lord {h7_lord_b} in A's H{h7b_in_a} (kendra/trine)")
            elif h7b_in_a not in DUSTHANA_HOUSES:
                f2_score += 4.0
                f2_details.append(f"B's H7 lord {h7_lord_b} in A's H{h7b_in_a}")
            else:
                f2_details.append(f"B's H7 lord {h7_lord_b} in A's H{h7b_in_a} (dusthana — tension)")

    f2_score = min(20.0, f2_score)
    total += f2_score
    factors.append({
        "name": "7th Lord Cross-Placement",
        "max": 20.0, "score": f2_score,
        "detail": "; ".join(f2_details) if f2_details else "7th lord data unavailable",
    })

    # ── Factor 3: 5th house lord exchange (15 pts) ──
    f3_score = 0.0
    f3_details: List[str] = []

    h5_lord_a = lord_of_house(5, natal_a)
    h5_lord_b = lord_of_house(5, natal_b)

    if h5_lord_a:
        h5a_in_b = get_overlay_house(h5_lord_a, overlay_ab)
        if h5a_in_b:
            if h5a_in_b in {1, 5, 7, 9}:
                f3_score += 7.5
                f3_details.append(f"A's H5 lord {h5_lord_a} in B's H{h5a_in_b} (romance boost)")
            elif h5a_in_b not in DUSTHANA_HOUSES:
                f3_score += 4.0
                f3_details.append(f"A's H5 lord {h5_lord_a} in B's H{h5a_in_b}")
            else:
                f3_details.append(f"A's H5 lord in B's H{h5a_in_b} (dusthana)")

    if h5_lord_b:
        h5b_in_a = get_overlay_house(h5_lord_b, overlay_ba)
        if h5b_in_a:
            if h5b_in_a in {1, 5, 7, 9}:
                f3_score += 7.5
                f3_details.append(f"B's H5 lord {h5_lord_b} in A's H{h5b_in_a} (romance boost)")
            elif h5b_in_a not in DUSTHANA_HOUSES:
                f3_score += 4.0
                f3_details.append(f"B's H5 lord {h5_lord_b} in A's H{h5b_in_a}")
            else:
                f3_details.append(f"B's H5 lord in A's H{h5b_in_a} (dusthana)")

    f3_score = min(15.0, f3_score)
    total += f3_score
    factors.append({
        "name": "5th House Romance Exchange",
        "max": 15.0, "score": f3_score,
        "detail": "; ".join(f3_details) if f3_details else "No 5th lord cross-placement",
    })

    # ── Factor 4: Venus dignity in partner sign context (15 pts) ──
    f4_score = 0.0
    f4_details: List[str] = []

    ven_a_info = overlay_ab.get("Venus", {})
    ven_b_info = overlay_ba.get("Venus", {})

    for label, ven_info in [("A's Venus in B", ven_a_info), ("B's Venus in A", ven_b_info)]:
        # Use effective dignity (NBR-aware) from resolved overlay
        dig = ven_info.get("effective_dignity", ven_info.get("dignity_in_partner", "neutral"))
        h = ven_info.get("house_in_partner", 0)
        is_nbr = ven_info.get("is_nbr", False)
        is_vargottama = ven_info.get("is_vargottama", False)

        if dig in ("exalted", "own"):
            f4_score += 7.5
            f4_details.append(f"{label}: {dig} in H{h} — strong attraction")
        elif dig == "friend":
            f4_score += 5.5
            f4_details.append(f"{label}: friendly sign H{h}")
        elif dig == "neutral":
            f4_score += 3.0
            f4_details.append(f"{label}: neutral H{h}")
        elif dig == "debilitated":
            if is_nbr:
                f4_score += 4.5  # NBR cancels debilitation — better than neutral
                f4_details.append(f"{label}: debilitated but NBRY active in H{h} — Venus power restored")
            else:
                f4_score += 1.5  # Floor: even debilitated Venus provides some attraction
                f4_details.append(f"{label}: debilitated in H{h} — muted attraction")
        else:
            f4_score += 1.5
            f4_details.append(f"{label}: {dig} H{h}")

        # Vargottama Venus bonus (same sign in D1 and D9)
        if is_vargottama:
            f4_score += 1.0
            f4_details.append(f"{label}: vargottama — Venus gains extra firmness")

    f4_score = min(15.0, f4_score)
    total += f4_score
    factors.append({
        "name": "Venus Dignity in Partner",
        "max": 15.0, "score": f4_score,
        "detail": "; ".join(f4_details) if f4_details else "Venus data unavailable",
    })

    # ── Factor 5: Ascendant lord compatibility (10 pts) ──
    f5_score = 0.0
    f5_detail = ""
    lagna_lord_a = lord_of_house(1, natal_a)
    lagna_lord_b = lord_of_house(1, natal_b)

    if lagna_lord_a and lagna_lord_b:
        if lagna_lord_a == lagna_lord_b:
            f5_score = 10.0
            f5_detail = f"Same lagna lord ({lagna_lord_a}) — personality alignment"
        elif lagna_lord_b in FRIENDSHIPS.get(lagna_lord_a, {}).get("friends", []):
            f5_score = 7.5
            f5_detail = f"Lagna lords are friends ({lagna_lord_a} & {lagna_lord_b})"
        elif lagna_lord_b in FRIENDSHIPS.get(lagna_lord_a, {}).get("neutral", []):
            f5_score = 4.0
            f5_detail = f"Lagna lords neutral ({lagna_lord_a} & {lagna_lord_b})"
        elif lagna_lord_b in FRIENDSHIPS.get(lagna_lord_a, {}).get("enemies", []):
            f5_score = 1.0
            f5_detail = f"Lagna lords are enemies ({lagna_lord_a} & {lagna_lord_b})"
        else:
            f5_score = 4.0
            f5_detail = f"Lagna lords ({lagna_lord_a} & {lagna_lord_b})"

        # Bonus for mutual aspect or conjunction
        ll_asp = find_aspect_between(lagna_lord_a, lagna_lord_b, graha_asp)
        ll_conj = has_conjunction(lagna_lord_a, lagna_lord_b, conjunctions)
        if ll_conj:
            f5_score = min(10.0, f5_score + 2.0)
            f5_detail += " + conjunction"
        elif ll_asp and ll_asp.get("is_mutual"):
            f5_score = min(10.0, f5_score + 1.5)
            f5_detail += " + mutual aspect"

        # Lagna element compatibility
        lagna_sign_a = (natal_a.get("houses", {}).get("H1", {}) or {}).get("sign", "")
        lagna_sign_b = (natal_b.get("houses", {}).get("H1", {}) or {}).get("sign", "")
        if lagna_sign_a and lagna_sign_b:
            la_elem = SIGN_ELEMENT.get(lagna_sign_a, "")
            lb_elem = SIGN_ELEMENT.get(lagna_sign_b, "")
            if la_elem and lb_elem:
                ec = ELEMENT_COMPAT.get(la_elem, {}).get(lb_elem, 0.5)
                if ec >= 0.8:
                    f5_score = min(10.0, f5_score + 1.0)
                    f5_detail += f" | lagna elements harmonious ({la_elem}-{lb_elem})"
    else:
        f5_detail = "Lagna lord data unavailable"

    total += f5_score
    factors.append({"name": "Ascendant Lord Compatibility", "max": 10.0, "score": f5_score, "detail": f5_detail})

    # ── Factor 6: Venus condition & affliction (10 pts) ── [NEW]
    f6_score = 5.0  # Neutral baseline — Venus afflictions subtract, good dignity adds
    f6_details: List[str] = []

    for label, pdata in [("A", planets_a), ("B", planets_b)]:
        ven = pdata.get("Venus", {})
        if not isinstance(ven, dict):
            continue

        ven_rashi = ven.get("rashi", "")

        # Check dignity (with Neech Bhanga awareness)
        _natal_ref = natal_a if label == "A" else natal_b
        _ven_resolved = get_resolved_dignity("Venus", _natal_ref)

        if PLANET_EXALTATION.get("Venus") == ven_rashi:
            f6_score += 2.5  # Exalted Venus strongly enhances romance
            f6_details.append(f"{label}'s Venus exalted ({ven_rashi})")
        elif ven_rashi in PLANET_OWN_SIGNS.get("Venus", []):
            f6_score += 1.5  # Own-sign Venus is reliably warm
            f6_details.append(f"{label}'s Venus in own sign ({ven_rashi})")
        elif PLANET_DEBILITATION.get("Venus") == ven_rashi:
            if _ven_resolved and _ven_resolved.get("is_nbr"):
                f6_score += 0.5  # NBRY reverses penalty into mild positive
                nbr_str = _ven_resolved.get("nbr_strength", 1)
                f6_details.append(f"{label}'s Venus debilitated ({ven_rashi}) — NBRY (str {nbr_str}) cancels penalty")
            else:
                f6_score -= 1.5
                f6_details.append(f"{label}'s Venus debilitated ({ven_rashi})")

        # Vargottama bonus (natal Venus same sign in D1 and D9)
        if _ven_resolved and _ven_resolved.get("is_vargottama"):
            f6_score += 0.5
            f6_details.append(f"{label}'s Venus vargottama — strengthened love expression")

        # Yoga amplification (Malavya yoga etc.) — Venus in kendra in own/exalted
        if _ven_resolved and _ven_resolved.get("is_yoga_amplified"):
            f6_score += 1.0
            _ynames = ", ".join(_ven_resolved.get("yoga_names", []))
            f6_details.append(f"{label}'s Venus yoga-amplified ({_ynames}) — exceptional romantic grace")
        # Moolatrikona (Venus in Libra 0°-15°) — near-exaltation romantic warmth
        if _ven_resolved and _ven_resolved.get("is_moolatrikona"):
            f6_score += 0.5
            f6_details.append(f"{label}'s Venus moolatrikona — refined love expression")
        # Chesta Bala — retrograde Venus has max positional vigor (unconventional strength)
        if _ven_resolved and _ven_resolved.get("has_chesta_bala"):
            f6_score += 0.5
            f6_details.append(f"{label}'s Venus has chesta bala — retrograde romantic vigor")
        # Pushkara Navamsa — auspicious degree enhances Venus quality
        if _ven_resolved and _ven_resolved.get("is_pushkara"):
            f6_score += 0.5
            f6_details.append(f"{label}'s Venus in Pushkara — blessed romantic quality")
        # MKS / Gandanta / Graha Yuddha penalties on Venus
        if is_afflicted_active("mks_Venus", _natal_ref):
            f6_score -= round(1.0 * aff_mult("mks_Venus", _natal_ref), 2)
            f6_details.append(f"{label}'s Venus in MKS house — romance negatively affected")
        if is_afflicted_active("gandanta_Venus", _natal_ref):
            f6_score -= round(0.5 * aff_mult("gandanta_Venus", _natal_ref), 2)
            f6_details.append(f"{label}'s Venus at gandanta — love instability")
        if is_afflicted_active("graha_yuddha_Venus", _natal_ref):
            f6_score -= round(1.0 * aff_mult("graha_yuddha_Venus", _natal_ref), 2)
            f6_details.append(f"{label}'s Venus loses graha yuddha — romantic energy weakened")

        # Retrograde Venus — unconventional / delayed love
        if ven.get("retro"):
            f6_score -= 0.5
            f6_details.append(f"{label}'s Venus retrograde — unconventional love expression")

        # Combust Venus (close to Sun) — mitigated if Venus retro/own-sign/Jupiter-aspected
        sun = pdata.get("Sun", {})
        if isinstance(sun, dict) and "longitude" in sun and "longitude" in ven:
            diff = abs(float(ven["longitude"]) - float(sun["longitude"]))
            if diff > 180:
                diff = 360 - diff
            if diff < 8:
                # Check for combustion mitigation via affliction resolver
                _comb_mult = 1.0
                try:
                    from app.core.analysis.affliction_resolver import resolve_combustion
                    _comb_res = resolve_combustion("Venus", _natal_ref)
                    _comb_mult = _comb_res.get("multiplier", 1.0)
                except Exception:
                    pass
                f6_score -= round(1.0 * _comb_mult, 2)
                f6_details.append(f"{label}'s Venus too close to Sun (within {diff:.1f}°)" +
                                  (f" — mitigated ({_comb_res.get('reasons', [])})" if _comb_mult < 1.0 else ""))

        # Saturn-Venus conjunction in natal (cold restriction on love)
        sat = pdata.get("Saturn", {})
        if isinstance(sat, dict) and isinstance(ven, dict):
            if ven.get("house") == sat.get("house") and ven.get("house") is not None:
                f6_score -= 0.5
                f6_details.append(f"{label}'s Venus closely aligned with Saturn natally — restrained romance")

    f6_score = max(0.0, min(10.0, round(f6_score, 2)))
    total += f6_score
    if not f6_details:
        f6_details.append("Venus condition nominal in both charts")
    factors.append({
        "name": "Venus Condition & Negative Effects",
        "max": 10.0, "score": f6_score,
        "detail": "; ".join(f6_details),
    })

    # ── Factor 7: Rahu-Venus obsessive attraction (5 pts) ── [NEW]
    f7_score = 0.0
    f7_details: List[str] = []

    rv_conj = has_conjunction("Rahu", "Venus", conjunctions)
    vr_conj = has_conjunction("Venus", "Rahu", conjunctions)
    rahu_ven = rv_conj or vr_conj

    if rahu_ven:
        tight = rahu_ven.get("tight", False)
        if tight:
            f7_score = 5.0
            f7_details.append(f"Tight Rahu-Venus close alignment (orb {rahu_ven.get('orb', '?')}°) — intense destiny-related attraction")
        else:
            f7_score = 3.0
            f7_details.append(f"Rahu-Venus close alignment (orb {rahu_ven.get('orb', '?')}°) — magnetic pull with obsessive undertone")

    # Rahu in partner's H7 — karmic attraction to the partner archetype
    rahu_a_in_b = get_overlay_house("Rahu", overlay_ab)
    rahu_b_in_a = get_overlay_house("Rahu", overlay_ba)
    if rahu_a_in_b == 7:
        f7_score += 1.5
        f7_details.append("A's Rahu in B's H7 — obsessive attraction to partner")
    if rahu_b_in_a == 7:
        f7_score += 1.5
        f7_details.append("B's Rahu in A's H7 — obsessive attraction to partner")

    f7_score = min(5.0, f7_score)
    total += f7_score
    if not f7_details:
        f7_details.append("No Rahu-Venus destiny-related attraction signature")
    factors.append({
        "name": "Rahu-Venus Destiny-Related Attraction",
        "max": 5.0, "score": f7_score,
        "detail": "; ".join(f7_details),
    })

    # ── Whole-chart affliction adjustments ──
    for _tag, _natal_ref in [("A", natal_a), ("B", natal_b)]:
        if is_afflicted_active("kala_sarpa", _natal_ref):
            total -= round(1.5 * aff_mult("kala_sarpa", _natal_ref), 2)

    # ── Clamp & return ──
    total = max(0.0, min(MAX_SCORE, round(total, 2)))

    summary_parts = []
    if f1_score >= 18:
        summary_parts.append("powerful Venus-Mars chemistry fuels strong attraction")
    if f2_score >= 14:
        summary_parts.append("7th lord alignment indicates natural romantic compatibility")
    if f4_score >= 10:
        summary_parts.append("Venus dignity enhances romantic quality")
    if total >= 75:
        summary_parts.append("excellent romantic chemistry")
    elif total < 40:
        summary_parts.append("romantic spark may need cultivation")

    return {
        "layer": "Attraction & Romantic Chemistry",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate romantic chemistry",
    }
