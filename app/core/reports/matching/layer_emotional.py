"""
matching/layer_emotional.py
---------------------------
Layer (Priority 3) — Emotional & Mental Compatibility  (100 pts internal)

Assesses the Moon-centric emotional bond between two charts, including
mental wavelength, communication style, emotional security, temperament
(Gana), nakshatra harmony (Tara Koota), and dominance/attraction (Vasya).

Weight in final score: 18% (Priority 3)

Classical basis: Tattva Siddhi (element harmony), Tara/Dina Koota,
Gana Koota, Vasya Koota (BPHS Gun Milan), Chandra Bala, BPHS graha drishti.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .config import (
    SIGN_ELEMENT, SIGN_INDEX, SIGN_LORDS,
    ELEMENT_COMPAT, NADI_MAP, FRIENDSHIPS,
    NATURAL_BENEFICS, NATURAL_MALEFICS,
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    NAKSHATRA_GANA, VASYA_MAP,
    TARA_AUSPICIOUS, TARA_INAUSPICIOUS,
    BHAKUT_SEVERE_OFFSETS_6_8, BHAKUT_SEVERE_OFFSETS_2_12,
    BHAKUT_MODERATE_OFFSETS_5_9, are_lords_friends,
    LAYER_MAX_SCORE,
)
from .synastry import (
    find_aspect_between, has_conjunction,
    get_overlay_house, get_strength,
    count_benefics_in_house, count_malefics_in_house,
    lord_of_house, house_of_lord,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active
from app.core.reports._constants import analyze_nadi, analyze_bhakut

MAX_SCORE = LAYER_MAX_SCORE  # 100


# ─── Gana compatibility matrix ───────────────────────────────────────
_GANA_COMPAT = {
    ("Deva", "Deva"):         1.0,
    ("Deva", "Manushya"):     0.65,
    ("Deva", "Rakshasa"):     0.1,
    ("Manushya", "Deva"):     0.65,
    ("Manushya", "Manushya"): 1.0,
    ("Manushya", "Rakshasa"): 0.4,
    ("Rakshasa", "Deva"):     0.1,
    ("Rakshasa", "Manushya"): 0.4,
    ("Rakshasa", "Rakshasa"): 1.0,
}


def score_emotional(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    synastry: Dict[str, Any],
) -> Dict[str, Any]:
    """Score emotional and mental compatibility (max 100 pts).

    Factors:
      1.  Moon sign element harmony              (12 pts)
      2.  Moon-Moon cross-aspect/conjunction      (12 pts)
      3.  Gana Koota (temperament match)          (12 pts)
      4.  Tara Koota (nakshatra distance)         (10 pts)
      5.  Nadi Koota (health/progeny compat)      (12 pts)  ← NEW
      6.  Bhakut Koota (Moon-sign relationship)   (10 pts)  ← NEW
      7.  4th house lord cross-placement          (10 pts)
      8.  Mercury communication compatibility     (8 pts)
      9.  Moon nakshatra lord compatibility        (6 pts)
      10. Moon strength balance                    (4 pts)
      11. Vasya Koota (dominance/attraction)       (4 pts)
    """
    factors: List[Dict[str, Any]] = []
    total = 0.0

    planets_a = natal_a.get("planets", {})
    planets_b = natal_b.get("planets", {})
    moon_a = planets_a.get("Moon", {})
    moon_b = planets_b.get("Moon", {})

    overlay_ab = synastry.get("overlay_a_in_b", {})
    overlay_ba = synastry.get("overlay_b_in_a", {})
    graha_asp = synastry.get("graha_aspects", [])
    rashi_asp = synastry.get("rashi_aspects", [])
    conjunctions = synastry.get("conjunctions", [])

    # ── Factor 1: Moon sign element harmony (12 pts) ──
    elem_a = SIGN_ELEMENT.get(moon_a.get("rashi", ""), "")
    elem_b = SIGN_ELEMENT.get(moon_b.get("rashi", ""), "")
    if elem_a and elem_b:
        compat = ELEMENT_COMPAT.get(elem_a, {}).get(elem_b, 0.5)
        f1_score = round(compat * 12.0, 2)
        f1_detail = f"{moon_a.get('rashi', '?')} ({elem_a}) ↔ {moon_b.get('rashi', '?')} ({elem_b}) = {compat:.1f}"
    else:
        f1_score = 0.0
        f1_detail = "Moon sign data unavailable for element comparison"
    total += f1_score
    factors.append({"name": "Moon Element Harmony", "max": 12.0, "score": f1_score, "detail": f1_detail})

    # ── Factor 2: Moon-Moon cross-aspect or conjunction (12 pts) ──
    f2_score = 0.0
    moon_conj = has_conjunction("Moon", "Moon", conjunctions)
    moon_asp = find_aspect_between("Moon", "Moon", graha_asp)

    if moon_conj:
        tight = moon_conj.get("tight", False)
        orb = moon_conj.get("orb", 10)
        if tight and orb <= 2:
            f2_score = 12.0
        elif tight:
            f2_score = 10.0
        else:
            f2_score = 8.0
        f2_detail = f"Moon-Moon conjunction (orb {orb}°)"
    elif moon_asp:
        mutual = moon_asp.get("is_mutual", False)
        if mutual:
            f2_score = 10.0
            f2_detail = f"Moon-Moon MUTUAL aspect ({moon_asp.get('aspect_type', '?')})"
        else:
            f2_score = 6.0
            f2_detail = f"Moon-Moon aspect ({moon_asp.get('aspect_type', '?')})"
    else:
        # Check rashi drishti for Moon-Moon
        moon_rashi = any(
            r.get("planet_a") == "Moon" and r.get("planet_b") == "Moon"
            for r in rashi_asp
        )
        if moon_rashi:
            f2_score = 4.0
            f2_detail = "Moon-Moon rashi drishti (sign-level connection)"
        else:
            if elem_a and elem_b and elem_a == elem_b:
                f2_score = 3.0
                f2_detail = "No Moon-Moon aspect, but same element provides base resonance"
            else:
                f2_score = 2.0  # Floor: Moons still influence emotional landscape
                f2_detail = "No Moon-Moon connection — floor applied"
    total += f2_score
    factors.append({"name": "Moon-Moon Connection", "max": 12.0, "score": f2_score, "detail": f2_detail})

    # ── Factor 3: Gana Koota - temperament match (12 pts) ──
    f3_score = 0.0
    f3_detail = ""
    nak_idx_a = moon_a.get("nakshatra_index")
    nak_idx_b = moon_b.get("nakshatra_index")

    if nak_idx_a and nak_idx_b:
        gana_a = NAKSHATRA_GANA.get(int(nak_idx_a), "")
        gana_b = NAKSHATRA_GANA.get(int(nak_idx_b), "")
        if gana_a and gana_b:
            gc = _GANA_COMPAT.get((gana_a, gana_b), 0.5)
            f3_score = round(gc * 12.0, 2)
            if gc >= 1.0:
                f3_detail = f"Same Gana ({gana_a}) — excellent temperament match"
            elif gc >= 0.6:
                f3_detail = f"Compatible Ganas ({gana_a} ↔ {gana_b}) — good temperament harmony"
            elif gc >= 0.3:
                f3_detail = f"Fair Gana match ({gana_a} ↔ {gana_b}) — some adjustment needed"
            else:
                f3_detail = f"Difficult Gana ({gana_a} ↔ {gana_b}) — temperament friction"
        else:
            f3_detail = "Gana data not determined from nakshatra"
    else:
        f3_detail = "Nakshatra index unavailable for Gana Koota"

    total += f3_score
    factors.append({"name": "Gana Koota (Temperament)", "max": 12.0, "score": f3_score, "detail": f3_detail})

    # ── Factor 4: Tara Koota - nakshatra distance (10 pts) ──
    f4_score = 0.0
    f4_detail = ""

    if nak_idx_a and nak_idx_b:
        nak_a = int(nak_idx_a)
        nak_b = int(nak_idx_b)

        dist_ab = ((nak_b - nak_a) % 27) + 1
        dist_ba = ((nak_a - nak_b) % 27) + 1
        tara_ab = ((dist_ab - 1) % 9) + 1
        tara_ba = ((dist_ba - 1) % 9) + 1

        tara_names = {
            1: "Janma", 2: "Sampat", 3: "Vipat", 4: "Kshema",
            5: "Pratyari", 6: "Sadhana", 7: "Vadha", 8: "Mitra", 9: "Parama Mitra",
        }

        ab_good = tara_ab in TARA_AUSPICIOUS
        ba_good = tara_ba in TARA_AUSPICIOUS

        if ab_good and ba_good:
            f4_score = 10.0
            f4_detail = (f"Both Tara auspicious: A→B = {tara_names.get(tara_ab, '?')} ({tara_ab}), "
                         f"B→A = {tara_names.get(tara_ba, '?')} ({tara_ba})")
        elif ab_good or ba_good:
            f4_score = 6.0
            good_dir = "A→B" if ab_good else "B→A"
            bad_dir = "B→A" if ab_good else "A→B"
            f4_detail = (f"Partial: {good_dir} auspicious, {bad_dir} inauspicious "
                         f"(A→B={tara_names.get(tara_ab, '?')}, B→A={tara_names.get(tara_ba, '?')})")
        else:
            f4_score = 1.0
            f4_detail = (f"Both inauspicious: A→B={tara_names.get(tara_ab, '?')}, "
                         f"B→A={tara_names.get(tara_ba, '?')} — mental friction likely")
    else:
        f4_detail = "Nakshatra index unavailable for Tara Koota"

    total += f4_score
    factors.append({"name": "Tara Koota (Nakshatra Harmony)", "max": 10.0, "score": f4_score, "detail": f4_detail})

    # ── Factor 5: Nadi Koota — health/progeny compatibility (12 pts) ──
    # Centralized analysis in _constants.py
    nadi_res = analyze_nadi(
        moon_a.get("nakshatra_index", 0),
        moon_b.get("nakshatra_index", 0),
        rashi_a=moon_a.get("rashi", ""),
        rashi_b=moon_b.get("rashi", ""),
        nak_name_a=moon_a.get("nakshatra", ""),
        nak_name_b=moon_b.get("nakshatra", ""),
    )
    f5_score = nadi_res["score"]
    if not nadi_res["dosh_present"]:
        f5_detail = f"Different Nadi ({nadi_res['nadi_a']} ↔ {nadi_res['nadi_b']}) — full Nadi Koota points"
    elif nadi_res["cancelled"]:
        f5_detail = f"Same Nadi ({nadi_res['nadi_a']}) but {', '.join(nadi_res['exceptions'])} — partial cancellation"
    else:
        f5_detail = f"Same Nadi ({nadi_res['nadi_a']}) — Nadi Dosha active (floor applied)"

    total += f5_score
    factors.append({"name": "Nadi Koota (Health/Children)", "max": 12.0, "score": f5_score, "detail": f5_detail})

    # ── Factor 6: Bhakut Koota — Moon-sign relationship (10 pts) ──
    # Centralized analysis in _constants.py
    bhakut_res = analyze_bhakut(moon_a.get("rashi", ""), moon_b.get("rashi", ""))
    f6_score = bhakut_res["score"]
    if bhakut_res["dosh_type"] is None:
        f6_detail = f"No Bhakut Dosha ({bhakut_res['rashi_a']} → {bhakut_res['rashi_b']}) — auspicious Moon-sign relationship"
    elif bhakut_res["is_cancelled"]:
        f6_detail = f"{bhakut_res['dosh_type']} BUT lords are friends — Dosha partially cancelled"
    else:
        f6_detail = f"{bhakut_res['dosh_type']} relationship — Bhakut Dosha active"

    total += f6_score
    factors.append({"name": "Bhakut Koota (Moon-Sign Harmony)", "max": 10.0, "score": f6_score, "detail": f6_detail})

    # ── Factor 7: 4th house lord cross-placement (10 pts) ──
    f7_score = 0.0
    f7_details: List[str] = []

    h4_lord_a = lord_of_house(4, natal_a)
    h4_lord_b = lord_of_house(4, natal_b)

    if h4_lord_a:
        h4a_in_b = get_overlay_house(h4_lord_a, overlay_ab)
        if h4a_in_b:
            if h4a_in_b in {1, 4, 7}:
                f7_score += 5.0
                f7_details.append(f"A's H4 lord {h4_lord_a} in B's H{h4a_in_b} (kendra)")
            elif h4a_in_b in TRINE_HOUSES:
                f7_score += 4.0
                f7_details.append(f"A's H4 lord {h4_lord_a} in B's H{h4a_in_b} (trine)")
            elif h4a_in_b not in DUSTHANA_HOUSES:
                f7_score += 2.5
                f7_details.append(f"A's H4 lord {h4_lord_a} in B's H{h4a_in_b} (neutral)")
            else:
                f7_details.append(f"A's H4 lord {h4_lord_a} in B's H{h4a_in_b} (dusthana)")

    if h4_lord_b:
        h4b_in_a = get_overlay_house(h4_lord_b, overlay_ba)
        if h4b_in_a:
            if h4b_in_a in {1, 4, 7}:
                f7_score += 5.0
                f7_details.append(f"B's H4 lord {h4_lord_b} in A's H{h4b_in_a} (kendra)")
            elif h4b_in_a in TRINE_HOUSES:
                f7_score += 4.0
                f7_details.append(f"B's H4 lord {h4_lord_b} in A's H{h4b_in_a} (trine)")
            elif h4b_in_a not in DUSTHANA_HOUSES:
                f7_score += 2.5
                f7_details.append(f"B's H4 lord {h4_lord_b} in A's H{h4b_in_a} (neutral)")
            else:
                f7_details.append(f"B's H4 lord {h4_lord_b} in A's H{h4b_in_a} (dusthana)")

    f7_score = max(0.0, min(10.0, f7_score))
    total += f7_score
    factors.append({
        "name": "4th House Lord Cross-Placement",
        "max": 10.0, "score": f7_score,
        "detail": "; ".join(f7_details) if f7_details else "Insufficient data",
    })

    # ── Factor 8: Mercury compatibility (8 pts) ──
    f8_score = 0.0
    f8_details: List[str] = []

    merc_a_in_b = get_overlay_house("Mercury", overlay_ab)
    merc_b_in_a = get_overlay_house("Mercury", overlay_ba)

    if merc_a_in_b:
        if merc_a_in_b in {1, 3, 5, 7, 9, 11}:
            f8_score += 2.5
            f8_details.append(f"A's Mercury in B's H{merc_a_in_b} (good communication)")
        elif merc_a_in_b not in DUSTHANA_HOUSES:
            f8_score += 1.0
            f8_details.append(f"A's Mercury in B's H{merc_a_in_b} (neutral)")
        else:
            f8_details.append(f"A's Mercury in B's H{merc_a_in_b} (dusthana — friction)")

    if merc_b_in_a:
        if merc_b_in_a in {1, 3, 5, 7, 9, 11}:
            f8_score += 2.5
            f8_details.append(f"B's Mercury in A's H{merc_b_in_a} (good communication)")
        elif merc_b_in_a not in DUSTHANA_HOUSES:
            f8_score += 1.0
            f8_details.append(f"B's Mercury in A's H{merc_b_in_a} (neutral)")
        else:
            f8_details.append(f"B's Mercury in A's H{merc_b_in_a} (dusthana — friction)")

    merc_conj = has_conjunction("Mercury", "Mercury", conjunctions)
    merc_asp = find_aspect_between("Mercury", "Mercury", graha_asp)
    if merc_conj:
        f8_score += 3.0
        f8_details.append(f"Mercury-Mercury conjunction (orb {merc_conj.get('orb', '?')}°)")
    elif merc_asp:
        f8_score += 2.0
        f8_details.append("Mercury-Mercury aspect — intellectual resonance")

    f8_score = min(8.0, f8_score)
    total += f8_score
    factors.append({
        "name": "Mercury Communication Compatibility",
        "max": 8.0, "score": f8_score,
        "detail": "; ".join(f8_details) if f8_details else "No Mercury cross-placement data",
    })

    # ── Factor 9: Moon nakshatra lord compatibility (6 pts) ──
    f9_score = 0.0
    nak_lord_a = moon_a.get("nakshatra_lord", "")
    nak_lord_b = moon_b.get("nakshatra_lord", "")

    _LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
    if not nak_lord_a and nak_idx_a:
        nak_lord_a = _LORDS[(int(nak_idx_a) - 1) % 9]
    if not nak_lord_b and nak_idx_b:
        nak_lord_b = _LORDS[(int(nak_idx_b) - 1) % 9]

    if nak_lord_a and nak_lord_b:
        if nak_lord_a == nak_lord_b:
            f9_score = 6.0
            f9_detail = f"Same nakshatra lord ({nak_lord_a}) — deep mental resonance"
        elif nak_lord_b in FRIENDSHIPS.get(nak_lord_a, {}).get("friends", []):
            f9_score = 4.5
            f9_detail = f"Friendly nakshatra lords ({nak_lord_a} & {nak_lord_b})"
        elif nak_lord_b in FRIENDSHIPS.get(nak_lord_a, {}).get("neutral", []):
            f9_score = 3.0
            f9_detail = f"Neutral nakshatra lords ({nak_lord_a} & {nak_lord_b})"
        else:
            f9_score = 0.5
            f9_detail = f"Enemy nakshatra lords ({nak_lord_a} & {nak_lord_b})"
    else:
        f9_detail = "Nakshatra lord data unavailable"

    total += f9_score
    factors.append({"name": "Moon Nakshatra Lord Compatibility", "max": 6.0, "score": f9_score, "detail": f9_detail})

    # ── Factor 10: Moon strength balance (4 pts) ──
    moon_str_a = get_strength("Moon", natal_a)
    moon_str_b = get_strength("Moon", natal_b)

    # Apply dignity-aware floor: if Moon has NBRY, ensure minimum strength
    for tag, natal_ref in [("A", natal_a), ("B", natal_b)]:
        m_dig = get_resolved_dignity("Moon", natal_ref)
        if m_dig and m_dig.get("is_nbr"):
            if tag == "A" and moon_str_a < 40:
                moon_str_a = max(moon_str_a, 45)  # NBRY floor
            elif tag == "B" and moon_str_b < 40:
                moon_str_b = max(moon_str_b, 45)  # NBRY floor
        # Yoga amplification / Moolatrikona boost Moon strength floor
        if m_dig and m_dig.get("is_yoga_amplified"):
            if tag == "A":
                moon_str_a = max(moon_str_a, 55)
            else:
                moon_str_b = max(moon_str_b, 55)
        if m_dig and m_dig.get("is_moolatrikona"):
            if tag == "A":
                moon_str_a = max(moon_str_a, 50)
            else:
                moon_str_b = max(moon_str_b, 50)
        # MKS / Gandanta penalty on Moon
        if is_afflicted_active("mks_Moon", natal_ref):
            if tag == "A":
                moon_str_a = max(0, moon_str_a - 10)
            else:
                moon_str_b = max(0, moon_str_b - 10)
        if is_afflicted_active("gandanta_Moon", natal_ref):
            if tag == "A":
                moon_str_a = max(0, moon_str_a - 8)
            else:
                moon_str_b = max(0, moon_str_b - 8)
        # Kemadruma Yoga — isolated Moon severely weakens emotional bonding
        if is_afflicted_active("kemadruma", natal_ref):
            _kem_pen = round(12 * aff_mult("kemadruma", natal_ref))
            if tag == "A":
                moon_str_a = max(0, moon_str_a - _kem_pen)
            else:
                moon_str_b = max(0, moon_str_b - _kem_pen)
        # Vish Yoga (Moon-Saturn) — emotional heaviness & pessimism
        if is_afflicted_active("vish_yoga", natal_ref):
            _vish_pen = round(8 * aff_mult("vish_yoga", natal_ref))
            if tag == "A":
                moon_str_a = max(0, moon_str_a - _vish_pen)
            else:
                moon_str_b = max(0, moon_str_b - _vish_pen)
        # Shakata Yoga (Moon-Jupiter 6/8) — emotional instability
        if is_afflicted_active("shakata_yoga", natal_ref):
            _shk_pen = round(6 * aff_mult("shakata_yoga", natal_ref))
            if tag == "A":
                moon_str_a = max(0, moon_str_a - _shk_pen)
            else:
                moon_str_b = max(0, moon_str_b - _shk_pen)
        # Chesta Bala for Moon — retrograde vigor boosts emotional resilience
        if m_dig and m_dig.get("has_chesta_bala"):
            if tag == "A":
                moon_str_a += 5
            else:
                moon_str_b += 5
        # Pushkara Navamsa — auspicious emotional quality
        if m_dig and m_dig.get("is_pushkara"):
            if tag == "A":
                moon_str_a += 5
            else:
                moon_str_b += 5

    diff = abs(moon_str_a - moon_str_b)
    avg = (moon_str_a + moon_str_b) / 2.0

    if avg >= 60 and diff <= 15:
        f10_score = 4.0
        f10_detail = f"Both Moons strong & balanced (avg {avg:.0f}, diff {diff:.0f})"
    elif avg >= 60 and diff <= 25:
        f10_score = 3.5
        f10_detail = f"Both Moons strong (avg {avg:.0f}, diff {diff:.0f})"
    elif avg >= 50 and diff <= 30:
        f10_score = 2.5
        f10_detail = f"Adequate Moon balance (avg {avg:.0f}, diff {diff:.0f})"
    elif avg >= 40:
        f10_score = 2.0
        f10_detail = f"Moderate Moon strength (avg {avg:.0f}, diff {diff:.0f})"
    elif avg >= 25:
        f10_score = 1.0
        f10_detail = f"Weak Moon pair (avg {avg:.0f})"
    else:
        f10_score = 0.0
        f10_detail = f"Very weak Moons (avg {avg:.0f}) — emotional bond strained"

    total += f10_score
    factors.append({"name": "Moon Strength Balance", "max": 4.0, "score": f10_score, "detail": f10_detail})

    # ── Factor 11: Vasya Koota (4 pts) ──
    f11_score = 0.0
    f11_detail = ""
    vasya_rashi_a = moon_a.get("rashi", "")
    vasya_rashi_b = moon_b.get("rashi", "")

    if vasya_rashi_a and vasya_rashi_b:
        a_vasya_b = vasya_rashi_b in VASYA_MAP.get(vasya_rashi_a, [])
        b_vasya_a = vasya_rashi_a in VASYA_MAP.get(vasya_rashi_b, [])

        if a_vasya_b and b_vasya_a:
            f11_score = 4.0
            f11_detail = f"Mutual Vasya ({vasya_rashi_a} ↔ {vasya_rashi_b}) — strong mutual attraction"
        elif a_vasya_b:
            f11_score = 2.5
            f11_detail = f"A's {vasya_rashi_a} has Vasya over B's {vasya_rashi_b}"
        elif b_vasya_a:
            f11_score = 2.5
            f11_detail = f"B's {vasya_rashi_b} has Vasya over A's {vasya_rashi_a}"
        elif vasya_rashi_a == vasya_rashi_b:
            f11_score = 3.0
            f11_detail = f"Same Moon sign ({vasya_rashi_a}) — inherent understanding"
        else:
            f11_score = 0.5
            f11_detail = f"No Vasya relationship ({vasya_rashi_a} ↔ {vasya_rashi_b})"
    else:
        f11_detail = "Moon sign data unavailable for Vasya check"

    total += f11_score
    factors.append({"name": "Vasya Koota (Attraction/Dominance)", "max": 4.0, "score": f11_score, "detail": f11_detail})

    # ── Cross-chart Jupiter on partner's Moon (BPHS ch. 25: Guru grace) ──
    # Jupiter aspecting or conjunct partner's Moon = emotional upliftment
    jup_moon_bonus = 0.0
    jup_moon_details: List[str] = []
    jup_moon_conj_ab = has_conjunction("Jupiter", "Moon", conjunctions)
    jup_moon_asp_ab = find_aspect_between("Jupiter", "Moon", graha_asp)
    if jup_moon_conj_ab:
        jup_moon_bonus += 3.0
        jup_moon_details.append("A's Jupiter conjunct B's Moon — emotional wisdom & protection")
    elif jup_moon_asp_ab:
        _jm_str = jup_moon_asp_ab.get("strength", 0.5)
        jup_moon_bonus += round(2.0 * _jm_str, 2)
        jup_moon_details.append(f"Jupiter-Moon cross-aspect (str {_jm_str:.1f}) — mutual emotional uplift")
    total += jup_moon_bonus

    # ── Clamp & return ──
    total = max(0.0, min(MAX_SCORE, round(total, 2)))

    summary_parts = []
    if f1_score >= 10:
        summary_parts.append("strong elemental harmony between Moons")
    if f2_score >= 8:
        summary_parts.append("powerful Moon-Moon connection enhances emotional bonding")
    if f3_score >= 10:
        summary_parts.append("excellent temperament compatibility (Gana)")
    if f4_score >= 7:
        summary_parts.append("auspicious nakshatra harmony (Tara)")
    if f5_score >= 8:
        summary_parts.append("healthy Nadi compatibility")
    elif f5_score == 0:
        summary_parts.append("Nadi Dosha present — health/progeny caution")
    if f6_score >= 8:
        summary_parts.append("favourable Moon-sign relationship (Bhakut)")
    elif f6_score <= 3:
        summary_parts.append("Bhakut Dosha detected — relationship stress possible")
    if total >= 75:
        summary_parts.append("exceptional emotional compatibility")
    elif total < 40:
        summary_parts.append("emotional compatibility needs conscious cultivation")

    return {
        "layer": "Emotional & Mental Compatibility",
        "max_score": MAX_SCORE,
        "score": total,
        "factors": factors,
        "summary": ". ".join(summary_parts).capitalize() if summary_parts else "Moderate emotional compatibility",
    }
