"""Education Report — Vedic education & learning analysis using D1 + D24 Chaturvimshamsha.

Evaluates 10 modules scoring 0-100:
  1.  4th House & Lord (formal education)             — max 15
  2.  5th House & Lord (intelligence, learning)       — max 15
  3.  Mercury Analysis (intellect, speech)            — max 10
  4.  Jupiter Analysis (wisdom, higher education)     — max 10
  5.  2nd House & Lord (speech, primary education)    — max 5
  6.  9th House & Lord (higher learning, guru)        — max 10
  7.  D24 Chaturvimshamsha Validation                 — max 15
  8.  Saraswati & Vidya Yoga Detection                — max 10
  9.  Moon Analysis (mind, memory)                    — max 5
  10. Academic Timing Indicators                      — max 5

Higher score = BETTER educational prospects.

Additional outputs:
  - Guru-Chandal Yoga detection (impaired wisdom)
  - Kemadruma Yoga impact on concentration
  - Planetary aspect (drishti) on education houses (4th, 5th)
  - Functional classification per Lagna
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from app.core.reports._constants import (
    SIGN_LORDS, ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT,
    EXALT_SIGN, DEBIL_SIGN, INTELLECTUAL_SIGNS,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA, TRIKONA, DUSTHANA,
    safe_get, get_planet_house, get_planets_in_house,
    get_sign_of_house, get_house_lord,
    is_planet_strong, is_planet_weak, is_combust,
    count_malefics_in_house, count_benefics_in_house,
    classify_functional_nature,
    planets_aspecting_house, malefics_aspecting_house, benefics_aspecting_house,
    planet_aspects_house, are_conjunct,
    has_kemadruma_yoga, has_gajakesari_yoga, has_guru_chandal_yoga,
    score_to_label,
)

get_planet_house = get_planet_house
get_planets_in_house = get_planets_in_house
get_sign_of_house = get_sign_of_house
get_house_lord = get_house_lord
is_planet_strong = is_planet_strong
is_planet_weak = is_planet_weak

# ---------------------------------------------------------------------------
# Module 1 — 4th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_4th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(4, planets, houses)
    lord = get_house_lord(4, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    for p in occ:
        if p in NATURAL_BENEFICS:
            score += 1
            notes.append(f"{p} in 4th — supports formal education")
        elif p in NATURAL_MALEFICS:
            score -= 1
            notes.append(f"{p} (tough planet) in 4th — disruption in education")

    # Mercury or Jupiter in 4th is especially good
    if "Mercury" in occ:
        score += 1
        notes.append("Mercury in 4th — analytical mind, skilled in learning")
    if "Jupiter" in occ:
        score += 1
        notes.append("Jupiter in 4th — wisdom, higher learning, advanced degrees")

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"4th lord {lord} strong — strong educational foundation")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"4th lord {lord} weak — challenges completing education")
        if lord_h in KENDRA | TRIKONA:
            score += 1
            notes.append(f"4th lord in H{lord_h} (strong/fortunate house) — educational achievement")
        elif lord_h in DUSTHANA:
            score -= 1
            notes.append(f"4th lord in difficult house H{lord_h} — interruptions in studies")

    # --- Aspect analysis on 4th house ---
    ben_asp = benefics_aspecting_house(4, planets, houses)
    mal_asp = malefics_aspecting_house(4, planets, houses)
    if ben_asp:
        score += min(2, len(ben_asp))
        notes.append(f"Supportive planet influence on 4th house ({', '.join(ben_asp)}) — education supported")
    if mal_asp:
        score -= 1
        notes.append(f"Tough planet influence on 4th house ({', '.join(mal_asp)}) — educational disruptions")

    return {"name": "4th House & Lord", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 2 — 5th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_5th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(5, planets, houses)
    lord = get_house_lord(5, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    for p in occ:
        if p in NATURAL_BENEFICS:
            score += 1
            notes.append(f"{p} in 5th — intelligence, creative thinking")
        elif p in NATURAL_MALEFICS:
            score -= 1
            notes.append(f"{p} in 5th — may cause concentration issues")

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"5th lord {lord} strong — sharp intellect, success in exams")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"5th lord {lord} weak — difficulty in retaining knowledge")
        if lord_h in {1, 4, 9, 10}:
            score += 1
            notes.append(f"5th lord in H{lord_h} — supports academic success")

    sign5 = get_sign_of_house(5, houses)
    if sign5 in INTELLECTUAL_SIGNS:
        score += 1
        notes.append(f"5th house in {sign5} — intellectual orientation")

    return {"name": "5th House & Lord", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 3 — Mercury Analysis (max 10)
# ---------------------------------------------------------------------------

def _mod_mercury(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    mh = get_planet_house("Mercury", planets, houses)

    if is_planet_strong("Mercury", planets, houses, strengths):
        score += 3
        notes.append("Mercury strong — excellent analytical and communication skills")
    elif is_planet_weak("Mercury", planets, houses, strengths):
        score -= 2
        notes.append("Mercury weak — learning difficulties, poor memory")

    if mh in {1, 4, 5, 9, 10}:
        score += 2
        notes.append(f"Mercury in H{mh} — supports academic pursuits")
    elif mh in DUSTHANA:
        score -= 1
        notes.append(f"Mercury in difficult house H{mh}")

    # Combust Mercury
    if is_combust("Mercury", planets):
        score -= 1
        notes.append("Mercury too close to Sun (combust) — intellect may be overshadowed")

    return {"name": "Mercury Analysis", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 4 — Jupiter Analysis (max 10)
# ---------------------------------------------------------------------------

def _mod_jupiter(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    jh = get_planet_house("Jupiter", planets, houses)

    if is_planet_strong("Jupiter", planets, houses, strengths):
        score += 3
        notes.append("Jupiter strong — wisdom, higher knowledge, and teacher's support")
    elif is_planet_weak("Jupiter", planets, houses, strengths):
        score -= 2
        notes.append("Jupiter weak — reduced wisdom, difficulties with teachers")

    if jh in {4, 5, 9}:
        score += 2
        notes.append(f"Jupiter in H{jh} — excellent for advanced education")
    elif jh in KENDRA:
        score += 1
        notes.append(f"Jupiter in strong house H{jh} — supports learning")

    return {"name": "Jupiter Analysis", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 5 — 2nd House & Lord (speech, primary education) (max 5)
# ---------------------------------------------------------------------------

def _mod_2nd_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []
    lord = get_house_lord(2, houses)
    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 1
            notes.append(f"2nd lord {lord} strong — good speech, early education")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 1
            notes.append(f"2nd lord {lord} weak — speech issues, early education disruption")

    for p in get_planets_in_house(2, planets, houses):
        if p in ("Mercury", "Jupiter"):
            score += 1
            notes.append(f"{p} in 2nd — articulate speech and learning")
            break

    return {"name": "2nd House (Speech/Primary)", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 6 — 9th House & Lord (higher learning, guru) (max 10)
# ---------------------------------------------------------------------------

def _mod_9th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    lord = get_house_lord(9, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 3
            notes.append(f"9th lord {lord} strong — higher education, foreign studies, teacher's support")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"9th lord {lord} weak — difficulties in higher education")
        if lord_h in {1, 4, 5, 10}:
            score += 1
            notes.append(f"9th lord in H{lord_h} — academic distinction")

    # Jupiter in 9th
    if get_planet_house("Jupiter", planets, houses) == 9:
        score += 1
        notes.append("Jupiter in 9th — philosophical wisdom, research and advanced study aptitude")

    return {"name": "9th House (Higher Education)", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 7 — D24 Chaturvimshamsha Validation (max 15)
# ---------------------------------------------------------------------------

def _mod_d24_validation(natal: Dict, d24: Dict) -> Dict:
    score = 8
    notes: List[str] = []

    if not d24 or not d24.get("planets"):
        notes.append("D24 Chaturvimshamsha chart not available — skipping validation")
        return {"name": "D24 Validation", "score": score, "max": 15, "notes": notes}

    d24p = d24["planets"]
    d24h = d24.get("houses", {})

    # Mercury in D24
    mp = d24p.get("Mercury", {})
    msign = mp.get("sign") or mp.get("rashi") or ""
    if msign == EXALT_SIGN.get("Mercury", ""):
        score += 3
        notes.append("Mercury exalted in D24 — exceptional learning ability")
    elif SIGN_LORDS.get(msign, "") == "Mercury":
        score += 2
        notes.append("Mercury in own sign in D24 — strong intellect confirmed")

    # Jupiter in D24
    jp = d24p.get("Jupiter", {})
    jsign = jp.get("sign") or jp.get("rashi") or ""
    if jsign == EXALT_SIGN.get("Jupiter", ""):
        score += 2
        notes.append("Jupiter exalted in D24 — wisdom and higher education confirmed")
    elif SIGN_LORDS.get(jsign, "") == "Jupiter":
        score += 1
        notes.append("Jupiter in own sign in D24 — good for higher studies")

    # D24 lagna lord placement
    d24_lagna_sign = (d24h.get("H1", {}).get("sign") or
                      d24h.get("H1", {}).get("rashi") or "")
    d24_ll = SIGN_LORDS.get(d24_lagna_sign, "")
    if d24_ll:
        llp = d24p.get(d24_ll, {})
        ll_h = llp.get("house", 0)
        if isinstance(ll_h, str):
            try:
                ll_h = int(ll_h.replace("H", ""))
            except (ValueError, TypeError):
                ll_h = 0
        if ll_h in {1, 4, 5, 9, 10}:
            score += 1
            notes.append(f"D24 lagna lord in H{ll_h} — supports educational achievement")

    return {"name": "D24 Validation", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 8 — Saraswati & Vidya Yoga Detection (max 10)
# ---------------------------------------------------------------------------

def _mod_knowledge_yogas(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 2
    notes: List[str] = []
    yogas: List[Dict] = []

    def _house(p: str) -> int:
        return get_planet_house(p, planets, houses)

    # Saraswati Yoga: Jupiter + Venus + Mercury in kendra/trikona
    kt = KENDRA | TRIKONA
    svp = ["Jupiter", "Venus", "Mercury"]
    svp_in_kt = [p for p in svp if _house(p) in kt]
    if len(svp_in_kt) == 3:
        score += 3
        yogas.append({"name": "Saraswati Yoga", "desc": "Jupiter, Venus, Mercury all in strong/fortunate houses"})
        notes.append("Saraswati Yoga — exceptional talent in arts and learning")

    # Budha-Aditya Yoga: Sun + Mercury conjunction
    if _house("Sun") == _house("Mercury"):
        score += 2
        yogas.append({"name": "Budha-Aditya Yoga", "desc": "Sun conjunct Mercury"})
        notes.append("Budha-Aditya Yoga — intelligence and analytical skill")

    # Vidya Yoga: 5th lord + Mercury conjunction/mutual aspect
    l5 = get_house_lord(5, houses)
    if l5 and l5 != "Mercury" and _house(l5) == _house("Mercury"):
        score += 2
        yogas.append({"name": "Vidya Yoga", "desc": f"5th lord {l5} conjunct Mercury"})
        notes.append(f"Vidya Yoga — 5th lord and Mercury connection")

    # Kalaanidhi Yoga: Jupiter in 2nd or 5th aspected by Mercury and Venus
    jh = _house("Jupiter")
    if jh in {2, 5}:
        # Simplified: if Mercury or Venus also in 2/5 or aspects Jupiter
        mh = _house("Mercury")
        vh = _house("Venus")
        if mh in {2, 5} or vh in {2, 5}:
            score += 1
            yogas.append({"name": "Kalaanidhi Yoga", "desc": "Jupiter in 2/5 with Mercury/Venus influence"})
            notes.append("Kalaanidhi Yoga — talent in fine arts and science")

    # --- Guru-Chandal Yoga (Jupiter-Rahu conjunction) — impaired wisdom ---
    if has_guru_chandal_yoga(planets, houses):
        score -= 2
        yogas.append({"name": "Guru-Chandal Yoga", "desc": "Jupiter conjunct Rahu"})
        notes.append("Guru-Chandal Yoga (Jupiter-Rahu) — may lead to poor judgment or unconventional education path")

    # --- Kemadruma Yoga — poor concentration, lack of support ---
    if has_kemadruma_yoga(planets, houses):
        score -= 1
        yogas.append({"name": "Kemadruma Yoga", "desc": "Moon isolated"})
        notes.append("Kemadruma Yoga (Isolated Moon) — poor concentration, less support during studies")

    # --- Gajakesari Yoga — excellent learning capacity ---
    if has_gajakesari_yoga(planets, houses):
        score += 2
        yogas.append({"name": "Gajakesari Yoga", "desc": "Jupiter in strong house from Moon"})
        notes.append("Gajakesari Yoga — excellent memory and scholarly ability")

    return {
        "name": "Knowledge Yogas",
        "score": max(0, min(10, score)),
        "max": 10,
        "notes": notes,
        "yogas": yogas,
    }

# ---------------------------------------------------------------------------
# Module 9 — Moon Analysis (mind, memory) (max 5)
# ---------------------------------------------------------------------------

def _mod_moon(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    if is_planet_strong("Moon", planets, houses, strengths):
        score += 2
        notes.append("Moon strong — good memory, mental clarity")
    elif is_planet_weak("Moon", planets, houses, strengths):
        score -= 1
        notes.append("Moon weak — poor concentration, mental fatigue")

    mh = get_planet_house("Moon", planets, houses)
    if mh in {4, 5}:
        score += 1
        notes.append(f"Moon in H{mh} — natural inclination towards study")

    return {"name": "Moon (Mind/Memory)", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 10 — Academic Timing Indicators (max 5)
# ---------------------------------------------------------------------------

def _mod_academic_timing(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []
    education_lords = set()
    for h in (4, 5, 9):
        lord = get_house_lord(h, houses)
        if lord:
            education_lords.add(lord)

    strong = [l for l in education_lords if is_planet_strong(l, planets, houses, strengths)]
    if len(strong) >= 2:
        score += 2
        notes.append(f"Multiple education lords strong ({', '.join(strong)}) — favourable dasha periods for study")
    elif len(strong) >= 1:
        score += 1
        notes.append(f"Education lord(s) strong: {', '.join(strong)}")

    return {
        "name": "Academic Timing",
        "score": max(0, min(5, score)),
        "max": 5,
        "notes": notes,
        "education_lords": list(education_lords),
    }

# ---------------------------------------------------------------------------
# Narrative
# ---------------------------------------------------------------------------

def _build_narrative(total: int, modules: List[Dict], yogas: List[Dict]) -> str:
    lines: List[str] = []
    if total >= 80:
        lines.append("Exceptional educational potential is indicated. The person is likely to achieve academic excellence and scholarly success.")
    elif total >= 65:
        lines.append("Good educational indicators. Success in formal education with potential for advanced studies.")
    elif total >= 50:
        lines.append("Moderate educational indicators. Effort and discipline will be important for academic success.")
    elif total >= 35:
        lines.append("Below-average educational indicators. Focused effort and remedies may help overcome academic challenges.")
    else:
        lines.append("Significant challenges in educational matters. Alternative learning paths may prove beneficial.")

    sorted_mods = sorted(modules, key=lambda m: m["score"] / max(m["max"], 1), reverse=True)
    for m in sorted_mods[:2]:
        if m["notes"]:
            lines.append(f"• {m['name']}: {m['notes'][0]}")

    if yogas:
        lines.append(f"Knowledge yogas: {', '.join(y['name'] for y in yogas)}.")

    return " ".join(lines)

# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_education_report(
    natal: Dict[str, Any],
    d24: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive Vedic education report.

    Parameters
    ----------
    natal : dict
        D1 chart document.
    d24 : dict, optional
        D24 Chaturvimshamsha chart.

    Returns
    -------
    dict with score, label, modules, knowledge_yogas, narrative, llm_context.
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
        _mod_4th_house(planets, houses, strengths),
        _mod_5th_house(planets, houses, strengths),
        _mod_mercury(planets, houses, strengths),
        _mod_jupiter(planets, houses, strengths),
        _mod_2nd_house(planets, houses, strengths),
        _mod_9th_house(planets, houses, strengths),
        _mod_d24_validation(natal, d24 or {}),
        _mod_knowledge_yogas(planets, houses, strengths),
        _mod_moon(planets, houses, strengths),
        _mod_academic_timing(planets, houses, strengths),
    ]

    total = sum(m["score"] for m in modules)
    total_max = sum(m["max"] for m in modules)

    if total >= 80:
        label = "Excellent Academic Potential"
    elif total >= 65:
        label = "Good Academic Potential"
    elif total >= 50:
        label = "Moderate Academic Potential"
    elif total >= 35:
        label = "Below Average Academic Potential"
    else:
        label = "Challenging Academic Outlook"

    knowledge_yogas = []
    for m in modules:
        if "yogas" in m:
            knowledge_yogas.extend(m["yogas"])

    narrative = _build_narrative(total, modules, knowledge_yogas)

    return {
        "report_type": "education",
        "score": total,
        "max_score": total_max,
        "label": label,
        "modules": modules,
        "knowledge_yogas": knowledge_yogas,
        "narrative": narrative,
        "d_charts_used": {
            "D24": bool(d24 and d24.get("planets")),
        },
        "llm_context": {
            "score": total,
            "label": label,
            "top_modules": sorted(modules, key=lambda m: m["score"] / max(m["max"], 1))[:3],
            "knowledge_yogas": [y["name"] for y in knowledge_yogas],
        },
    }
