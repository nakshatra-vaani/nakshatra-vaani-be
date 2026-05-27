"""Wealth Report — Vedic wealth & financial analysis using D1 + D2 Hora.

Evaluates 10 modules scoring 0-100:
  1.  2nd House & Lord (accumulated wealth)          — max 15
  2.  11th House & Lord (gains & income)             — max 15
  3.  Jupiter Analysis (natural wealth significator)  — max 10
  4.  Venus Analysis (luxury, comfort, vehicles)      — max 10
  5.  5th & 9th Lord Analysis (fortune, punya)        — max 10
  6.  Lagna Lord & Lagna (self-earned)                — max 10
  7.  Dhana Yoga Detection                            — max 10
  8.  D2 Hora Chart Validation                        — max 10
  9.  Saturn & 10th House (career wealth)             — max 5
  10. Dasha Wealth Periods                            — max 5

Higher score = BETTER financial prospects.

Additional outputs:
  - Dhana Yoga detection with aspect-based yogas
  - Chandra-Mangal Yoga, Kubera Yoga, Daridra Yoga
  - Functional benefic/malefic classification per Lagna
  - Planetary aspect (drishti) analysis on wealth houses
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.reports._constants import (
    SIGN_LORDS, ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT,
    EXALT_SIGN, DEBIL_SIGN, WEALTH_HOUSES,
    NATURAL_MALEFICS, NATURAL_BENEFICS, COMBUST_ORBS,
    KENDRA, TRIKONA, DUSTHANA, MARAKA,
    safe_get, get_planet_house, get_planets_in_house,
    get_sign_of_house, get_house_lord, get_houses_owned,
    is_planet_strong, is_planet_weak, is_combust, is_retrograde,
    count_malefics_in_house, count_benefics_in_house,
    classify_functional_nature, is_functional_benefic, is_functional_malefic,
    planets_aspecting_house, malefics_aspecting_house, benefics_aspecting_house,
    planet_aspects_house, are_conjunct,
    has_gajakesari_yoga, has_viparita_raja_yoga,
    score_to_label,
)

safe_get = safe_get
get_planet_house = get_planet_house
get_planets_in_house = get_planets_in_house
get_sign_of_house = get_sign_of_house
get_house_lord = get_house_lord
is_planet_strong = is_planet_strong
is_planet_weak = is_planet_weak

# ---------------------------------------------------------------------------
# Module 1 — 2nd House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_2nd_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8  # neutral
    notes: List[str] = []
    occ = get_planets_in_house(2, planets, houses)
    lord = get_house_lord(2, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    # Benefics in 2nd add score
    for p in occ:
        if p in NATURAL_BENEFICS:
            score += 2
            notes.append(f"{p} (supportive planet) in 2nd house — helps build wealth")
        elif p in NATURAL_MALEFICS:
            score -= 1
            notes.append(f"{p} (tough planet) in 2nd house — may cause expenses or obstacles")

    # Lord placement
    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 3
            notes.append(f"2nd lord {lord} is strong — strong earning capacity")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"2nd lord {lord} is weak — challenges in savings")
        if lord_h in KENDRA | TRIKONA:
            score += 1
            notes.append(f"2nd lord in H{lord_h} (strong/fortunate house) — good placement")
        elif lord_h in DUSTHANA:
            score -= 1
            notes.append(f"2nd lord in H{lord_h} (difficult house) — wealth may be spent on disputes or illness")

    # --- Aspect analysis on 2nd house ---
    ben_asp = benefics_aspecting_house(2, planets, houses)
    mal_asp = malefics_aspecting_house(2, planets, houses)
    if ben_asp:
        score += min(2, len(ben_asp))
        notes.append(f"Supportive planet influence on 2nd house ({', '.join(ben_asp)}) — helps build wealth")
    if mal_asp:
        score -= 1
        notes.append(f"Tough planet influence on 2nd house ({', '.join(mal_asp)}) — may drain wealth")

    return {"name": "2nd House & Lord", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 2 — 11th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_11th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(11, planets, houses)
    lord = get_house_lord(11, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    for p in occ:
        if p in NATURAL_BENEFICS:
            score += 2
            notes.append(f"{p} (supportive planet) in 11th house — good for gains and income")
        elif p in NATURAL_MALEFICS:
            # Malefics in 11th are actually GOOD for gains (upachaya house)
            score += 1
            notes.append(f"{p} in 11th house (growth house) — drives gains through effort")

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 3
            notes.append(f"11th lord {lord} strong — steady income flow")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"11th lord {lord} weak — inconsistent income")
        if lord_h in {1, 2, 5, 9, 10}:
            score += 1
            notes.append(f"11th lord in H{lord_h} — excellent wealth linkage")
        elif lord_h in DUSTHANA:
            score -= 1
            notes.append(f"11th lord in difficult house H{lord_h}")

    # --- Aspect analysis on 11th house ---
    ben_asp = benefics_aspecting_house(11, planets, houses)
    if ben_asp:
        score += min(2, len(ben_asp))
        notes.append(f"Supportive planet influence on 11th house ({', '.join(ben_asp)}) — boosts gains")

    return {"name": "11th House & Lord", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 3 — Jupiter Analysis (max 10)
# ---------------------------------------------------------------------------

def _mod_jupiter(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    jh = get_planet_house("Jupiter", planets, houses)

    if is_planet_strong("Jupiter", planets, houses, strengths):
        score += 3
        notes.append("Jupiter strong — naturally brings financial blessings")
    elif is_planet_weak("Jupiter", planets, houses, strengths):
        score -= 2
        notes.append("Jupiter weak — financial blessings reduced")

    if jh in WEALTH_HOUSES:
        score += 2
        notes.append(f"Jupiter in H{jh} (wealth house) — financial blessings amplified")
    elif jh in KENDRA:
        score += 1
        notes.append(f"Jupiter in strong house H{jh} — supports overall prosperity")
    elif jh in DUSTHANA:
        score -= 1
        notes.append(f"Jupiter in difficult house H{jh} — wealth may come with difficulty")

    return {"name": "Jupiter Analysis", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 4 — Venus Analysis (max 10)
# ---------------------------------------------------------------------------

def _mod_venus(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    vh = get_planet_house("Venus", planets, houses)

    if is_planet_strong("Venus", planets, houses, strengths):
        score += 3
        notes.append("Venus strong — brings luxury, comfort, and material enjoyment")
    elif is_planet_weak("Venus", planets, houses, strengths):
        score -= 2
        notes.append("Venus weak — less material comfort")

    if vh in {2, 4, 7, 11}:
        score += 2
        notes.append(f"Venus in H{vh} — excellent for possessions and vehicles")
    elif vh in DUSTHANA:
        score -= 1
        notes.append(f"Venus in difficult house H{vh} — may overspend on luxuries")

    # Combust Venus
    if is_combust("Venus", planets):
        score -= 1
        notes.append("Venus too close to Sun (combust) — material comforts reduced")

    return {"name": "Venus Analysis", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 5 — 5th & 9th Lord Analysis (fortune, punya) (max 10)
# ---------------------------------------------------------------------------

def _mod_fortune(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []

    for h in (5, 9):
        lord = get_house_lord(h, houses)
        if not lord:
            continue
        lord_h = get_planet_house(lord, planets, houses)
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"{h}th lord {lord} is strong — fortune amplified")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 1
            notes.append(f"{h}th lord {lord} is weak — luck is limited")

        if lord_h in {1, 2, 4, 5, 9, 10, 11}:
            score += 1
            notes.append(f"{h}th lord in H{lord_h} — good for wealth through fortune")

    return {"name": "Fortune Lords (5th/9th)", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 6 — Lagna Lord & Lagna (max 10)
# ---------------------------------------------------------------------------

def _mod_lagna(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    lord = get_house_lord(1, houses)
    if not lord:
        return {"name": "Lagna & Lord", "score": score, "max": 10, "notes": notes}

    lord_h = get_planet_house(lord, planets, houses)

    if is_planet_strong(lord, planets, houses, strengths):
        score += 3
        notes.append(f"Lagna lord {lord} strong — self-effort brings wealth")
    elif is_planet_weak(lord, planets, houses, strengths):
        score -= 2
        notes.append(f"Lagna lord {lord} weak — less ability to accumulate")

    if lord_h in {2, 5, 9, 11}:
        score += 2
        notes.append(f"Lagna lord in H{lord_h} (wealth house) — self-earned prosperity")
    elif lord_h in DUSTHANA:
        score -= 1
        notes.append(f"Lagna lord in difficult house H{lord_h}")

    return {"name": "Lagna & Lord", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 7 — Dhana Yoga Detection (max 10)
# ---------------------------------------------------------------------------

def _mod_dhana_yogas(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 2  # base
    notes: List[str] = []
    yogas: List[Dict] = []

    l2 = get_house_lord(2, houses)
    l5 = get_house_lord(5, houses)
    l9 = get_house_lord(9, houses)
    l11 = get_house_lord(11, houses)
    l1 = get_house_lord(1, houses)

    def _are_conjunct_local(p1: str, p2: str) -> bool:
        return are_conjunct(p1, p2, planets, houses)

    # 2-11 lord connection
    if l2 and l11 and l2 != l11 and _are_conjunct_local(l2, l11):
        score += 2
        yogas.append({"name": "Dhana Yoga (2-11)", "desc": f"2nd lord ({l2}) conjunct 11th lord ({l11})"})
        notes.append(f"Dhana Yoga: {l2}(2nd) — {l11}(11th) connection")

    # 5-9 lord connection (Lakshmi variant)
    if l5 and l9 and l5 != l9 and _are_conjunct_local(l5, l9):
        score += 2
        yogas.append({"name": "Dhana Yoga (5-9)", "desc": f"5th lord ({l5}) conjunct 9th lord ({l9})"})
        notes.append(f"Dhana Yoga: {l5}(5th) — {l9}(9th) fortune connection")

    # Jupiter in 2/5/11 strong
    jh = get_planet_house("Jupiter", planets, houses)
    if jh in {2, 5, 11} and is_planet_strong("Jupiter", planets, houses, strengths):
        score += 2
        yogas.append({"name": "Dhana Yoga (Jupiter)", "desc": f"Jupiter strong in H{jh}"})
        notes.append(f"Jupiter in wealth house H{jh} — natural Dhana enabler")

    # Venus + Mercury in 2 or 11
    vh = get_planet_house("Venus", planets, houses)
    mh = get_planet_house("Mercury", planets, houses)
    if vh in {2, 11} and mh in {2, 11}:
        score += 2
        yogas.append({"name": "Dhana Yoga (Venus-Mercury)", "desc": "Both in wealth houses"})
        notes.append("Venus & Mercury in 2/11 — commercial prosperity")

    # Chandra-Mangal Yoga (Moon-Mars conjunction) — wealth through enterprise
    moon_h = get_planet_house("Moon", planets, houses)
    mars_h = get_planet_house("Mars", planets, houses)
    if moon_h == mars_h:
        score += 2
        yogas.append({"name": "Chandra-Mangal Yoga", "desc": f"Moon-Mars conjunction in H{moon_h}"})
        notes.append("Chandra-Mangal Yoga — wealth through enterprise and courage")

    # Kubera Yoga — Jupiter aspects 11th house + strong 2nd lord
    jup_aspects_11 = planet_aspects_house("Jupiter", 11, planets, houses)
    if jup_aspects_11 and l2 and is_planet_strong(l2, planets, houses, strengths):
        score += 2
        yogas.append({"name": "Kubera Yoga", "desc": "Jupiter aspects H11, 2nd lord strong"})
        notes.append("Kubera Yoga — potential for great wealth")

    # Daridra Yoga (poverty) — 11th lord in dusthana
    if l11:
        l11_h = get_planet_house(l11, planets, houses)
        if l11_h in DUSTHANA:
            score -= 2
            yogas.append({"name": "Daridra Yoga", "desc": f"11th lord {l11} in difficult house H{l11_h}"})
            notes.append(f"Daridra Yoga (Poverty indicator) — 11th lord {l11} in H{l11_h} — obstacles to income")

    # Lagna lord in 2/11
    if l1:
        l1h = get_planet_house(l1, planets, houses)
        if l1h in {2, 11}:
            score += 1
            yogas.append({"name": "Dhana Yoga (Lagna Lord)", "desc": f"Lagna lord in H{l1h}"})
            notes.append(f"Lagna lord {l1} in H{l1h} — self-earned wealth")

    # Lakshmi Yoga (Venus strong + 9th lord exalted)
    if l9 and is_planet_strong("Venus", planets, houses, strengths):
        p9 = planets.get(l9, {})
        s9 = p9.get("sign") or p9.get("rashi") or ""
        if s9 == EXALT_SIGN.get(l9, ""):
            score += 2
            yogas.append({"name": "Lakshmi Yoga", "desc": f"Venus strong, 9th lord {l9} exalted"})
            notes.append("Lakshmi Yoga — great wealth and grace")

    return {
        "name": "Dhana Yoga Detection",
        "score": max(0, min(10, score)),
        "max": 10,
        "notes": notes,
        "yogas": yogas,
    }

# ---------------------------------------------------------------------------
# Module 8 — D2 Hora Chart Validation (max 10)
# ---------------------------------------------------------------------------

def _mod_d2_validation(natal: Dict, d2: Dict) -> Dict:
    score = 5
    notes: List[str] = []

    if not d2 or not d2.get("planets"):
        notes.append("D2 Hora chart not available — skipping validation")
        return {"name": "D2 Hora Validation", "score": score, "max": 10, "notes": notes}

    d2p = d2["planets"]
    # In Hora chart, Sun's Hora (Leo) = income by effort; Moon's Hora (Cancer) = inheritance/comfort
    # Strong planets in Sun's Hora = good for self-earning
    # Check wealth karaka placements in D2
    for karaka in ("Jupiter", "Venus", "Mercury"):
        pk = d2p.get(karaka, {})
        psign = pk.get("sign") or pk.get("rashi") or ""
        if psign in ("Cancer", "Leo"):
            score += 1
            notes.append(f"{karaka} in {psign} Hora — good for wealth in divisional chart")
        else:
            notes.append(f"{karaka} in {psign} Hora")

    # Lagna lord of D1 status in D2
    natal_houses = natal.get("houses", {})
    d1_lagna_lord = get_house_lord(1, natal_houses)
    if d1_lagna_lord:
        lk = d2p.get(d1_lagna_lord, {})
        ls = lk.get("sign") or lk.get("rashi") or ""
        if ls in ("Cancer", "Leo"):
            score += 2
            notes.append(f"D1 Lagna lord {d1_lagna_lord} in {ls} Hora — supports wealth acquisition")

    return {"name": "D2 Hora Validation", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 9 — Saturn & 10th House (career wealth) (max 5)
# ---------------------------------------------------------------------------

def _mod_career_wealth(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    l10 = get_house_lord(10, houses)
    if l10:
        if is_planet_strong(l10, planets, houses, strengths):
            score += 1
            notes.append(f"10th lord {l10} strong — career supports wealth")
        if get_planet_house(l10, planets, houses) in {2, 11}:
            score += 1
            notes.append(f"10th lord in wealth house — career directly linked to gains")

    # Saturn (karaka for profession)
    if is_planet_strong("Saturn", planets, houses, strengths):
        score += 1
        notes.append("Saturn strong — persistence and long-term gains")

    return {"name": "Career Wealth (10th/Saturn)", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 10 — Dasha Wealth Periods (max 5)
# ---------------------------------------------------------------------------

def _mod_dasha_wealth_periods(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    """Static assessment of which planet dashas are wealth-relevant."""
    score = 3
    notes: List[str] = []
    wealth_lords = set()

    for h in (2, 5, 9, 11):
        lord = get_house_lord(h, houses)
        if lord:
            wealth_lords.add(lord)

    strong_wealth_lords = [w for w in wealth_lords if is_planet_strong(w, planets, houses, strengths)]
    if len(strong_wealth_lords) >= 3:
        score += 2
        notes.append(f"Multiple strong wealth lords ({', '.join(strong_wealth_lords)}) — wealth periods will be prosperous")
    elif len(strong_wealth_lords) >= 1:
        score += 1
        notes.append(f"Wealth lords strong: {', '.join(strong_wealth_lords)}")

    weak_wealth_lords = [w for w in wealth_lords if is_planet_weak(w, planets, houses, strengths)]
    if len(weak_wealth_lords) >= 2:
        score -= 1
        notes.append(f"Weak wealth lords: {', '.join(weak_wealth_lords)}")

    return {
        "name": "Dasha Wealth Periods",
        "score": max(0, min(5, score)),
        "max": 5,
        "notes": notes,
        "wealth_lords": list(wealth_lords),
        "strong_wealth_lords": strong_wealth_lords,
    }

# ---------------------------------------------------------------------------
# Narrative builder
# ---------------------------------------------------------------------------

def _build_narrative(total: int, modules: List[Dict], yogas: List[Dict]) -> str:
    lines: List[str] = []
    if total >= 80:
        lines.append("This chart indicates strong financial potential with favourable planetary combinations for wealth accumulation.")
    elif total >= 65:
        lines.append("Good wealth potential is indicated. Planetary placements support steady financial growth.")
    elif total >= 50:
        lines.append("Moderate wealth indicators are present. Effort and timing will be important for financial success.")
    elif total >= 35:
        lines.append("Below-average wealth indicators suggest challenges in accumulation. Remedies may help improve financial outlook.")
    else:
        lines.append("Significant challenges to wealth accumulation are indicated. Focused remedial measures are recommended.")

    # Top strengths
    sorted_mods = sorted(modules, key=lambda m: m["score"] / max(m["max"], 1), reverse=True)
    for m in sorted_mods[:2]:
        if m["notes"]:
            lines.append(f"• {m['name']}: {m['notes'][0]}")

    # Yogas
    if yogas:
        lines.append(f"Wealth yogas detected: {', '.join(y['name'] for y in yogas)}.")

    # Weakest areas
    weak = sorted_mods[-2:]
    for m in weak:
        ratio = m["score"] / max(m["max"], 1)
        if ratio < 0.4 and m["notes"]:
            lines.append(f"Attention needed: {m['name']} — {m['notes'][-1]}")

    return " ".join(lines)

# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_wealth_report(
    natal: Dict[str, Any],
    d2: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive Vedic wealth report.

    Parameters
    ----------
    natal : dict
        D1 chart document (must have "planets", "houses"; optionally "strengths").
    d2 : dict, optional
        D2 Hora chart.

    Returns
    -------
    dict with score, label, modules, dhana_yogas, narrative, llm_context.
    """
    planets = natal.get("planets", {})
    houses = natal.get("houses", {})
    strengths = natal.get("strengths", {})
    if not strengths:
        try:
            from app.core.analysis.strength_calculator import calc_strength
            strengths = calc_strength(planets, houses)
        except Exception:
            strengths = {}

    modules = [
        _mod_2nd_house(planets, houses, strengths),
        _mod_11th_house(planets, houses, strengths),
        _mod_jupiter(planets, houses, strengths),
        _mod_venus(planets, houses, strengths),
        _mod_fortune(planets, houses, strengths),
        _mod_lagna(planets, houses, strengths),
        _mod_dhana_yogas(planets, houses, strengths),
        _mod_d2_validation(natal, d2 or {}),
        _mod_career_wealth(planets, houses, strengths),
        _mod_dasha_wealth_periods(planets, houses, strengths),
    ]

    total = sum(m["score"] for m in modules)
    total_max = sum(m["max"] for m in modules)  # 100

    if total >= 80:
        label = "Excellent Wealth Potential"
    elif total >= 65:
        label = "Good Wealth Potential"
    elif total >= 50:
        label = "Moderate Wealth Potential"
    elif total >= 35:
        label = "Below Average Wealth Potential"
    else:
        label = "Challenging Financial Outlook"

    # Extract dhana yogas from module 7
    dhana_yogas = []
    for m in modules:
        if "yogas" in m:
            dhana_yogas.extend(m["yogas"])

    narrative = _build_narrative(total, modules, dhana_yogas)

    return {
        "report_type": "wealth",
        "score": total,
        "max_score": total_max,
        "label": label,
        "modules": modules,
        "dhana_yogas": dhana_yogas,
        "narrative": narrative,
        "d_charts_used": {
            "D2": bool(d2 and d2.get("planets")),
        },
        "llm_context": {
            "score": total,
            "label": label,
            "top_modules": sorted(modules, key=lambda m: m["score"] / max(m["max"], 1))[:3],
            "dhana_yogas": [y["name"] for y in dhana_yogas],
        },
    }
