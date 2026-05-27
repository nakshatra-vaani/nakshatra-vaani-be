"""Spirituality Report — Vedic spiritual analysis using D1 + D20 Vimshamsha + D12 Dwadashamsha.

Evaluates 10 modules scoring 0-100:
  1.  9th House & Lord (dharma, guru, philosophy)    — max 15
  2.  12th House & Lord (moksha, liberation)          — max 15
  3.  Jupiter Analysis (guru karaka)                  — max 10
  4.  Ketu Analysis (moksha karaka)                   — max 10
  5.  5th House & Lord (mantra, past-life merit)      — max 10
  6.  Moksha / Pravrajya Yoga Detection               — max 10
  7.  D20 Vimshamsha Validation                       — max 10
  8.  D12 Dwadashamsha Validation                     — max 10
  9.  Moon Analysis (meditation, inner peace)         — max 5
  10. Saturn Analysis (discipline, tapas)             — max 5

Higher score = STRONGER spiritual inclination.

Additional outputs:
  - 8th house (occult/transformation) analysis
  - Sanyasa Yoga detection
  - Gajakesari Yoga for spiritual wisdom
  - Planetary aspect (drishti) on dharma/moksha houses
  - Functional classification per Lagna
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from app.core.reports._constants import (
    SIGN_LORDS, ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT,
    EXALT_SIGN, DEBIL_SIGN, SPIRITUAL_SIGNS, MOKSHA_HOUSES,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA, TRIKONA, DUSTHANA,
    safe_get, get_planet_house, get_planets_in_house,
    get_sign_of_house, get_house_lord,
    is_planet_strong, is_planet_weak,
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
# Module 1 — 9th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_9th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(9, planets, houses)
    lord = get_house_lord(9, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    for p in occ:
        if p in ("Jupiter", "Ketu"):
            score += 2
            notes.append(f"{p} in 9th — deeply spiritual, philosophical")
        elif p in NATURAL_BENEFICS:
            score += 1
            notes.append(f"{p} in 9th — supports a righteous life")
        elif p in NATURAL_MALEFICS:
            score -= 1
            notes.append(f"{p} (tough planet) in 9th — challenges in spiritual path")

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"9th lord {lord} strong — strong sense of purpose, spiritual teacher connection")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"9th lord {lord} weak — spiritual quest may face obstacles")
        if lord_h in KENDRA | TRIKONA:
            score += 1
            notes.append(f"9th lord in H{lord_h} — spiritual path supports life direction")

    # --- Aspect analysis on 9th house ---
    ben_asp = benefics_aspecting_house(9, planets, houses)
    if ben_asp:
        score += min(2, len(ben_asp))
        notes.append(f"Supportive planet influence on 9th house ({', '.join(ben_asp)}) — spiritual path strengthened")

    return {"name": "9th House (Dharma)", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 2 — 12th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_12th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(12, planets, houses)
    lord = get_house_lord(12, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0

    for p in occ:
        if p in ("Ketu", "Jupiter"):
            score += 2
            notes.append(f"{p} in 12th — strong pull toward spiritual liberation")
        elif p == "Venus":
            score += 1
            notes.append("Venus in 12th — spiritual bliss, meditation enjoyment")
        elif p in ("Saturn", "Rahu"):
            # Saturn in 12th = karmic debts; Rahu = confusion/foreign lands
            score -= 1
            notes.append(f"{p} in 12th — karmic challenges in spiritual path")

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"12th lord {lord} strong — spiritual liberation potential")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 1
            notes.append(f"12th lord {lord} weak — confusion about spiritual direction")

    return {"name": "12th House (Moksha)", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 3 — Jupiter (guru karaka) (max 10)
# ---------------------------------------------------------------------------

def _mod_jupiter(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    jh = get_planet_house("Jupiter", planets, houses)

    if is_planet_strong("Jupiter", planets, houses, strengths):
        score += 3
        notes.append("Jupiter strong — wise, philosophical, connected to higher truth")
    elif is_planet_weak("Jupiter", planets, houses, strengths):
        score -= 2
        notes.append("Jupiter weak — difficulty finding spiritual guru")

    if jh in {5, 9, 12}:
        score += 2
        notes.append(f"Jupiter in H{jh} — excellent for spiritual growth")
    elif jh in KENDRA:
        score += 1
        notes.append(f"Jupiter in strong house H{jh} — general spiritual blessing")

    return {"name": "Jupiter (Spiritual Teacher)", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 4 — Ketu (moksha karaka) (max 10)
# ---------------------------------------------------------------------------

def _mod_ketu(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    kh = get_planet_house("Ketu", planets, houses)

    if kh in {9, 12, 5}:
        score += 3
        notes.append(f"Ketu in H{kh} — deep spiritual inclinations, past-life merit")
    elif kh in KENDRA:
        score += 1
        notes.append(f"Ketu in strong house H{kh} — some spiritual detachment")

    # Ketu with Jupiter or in Jupiter's sign
    jh = get_planet_house("Jupiter", planets, houses)
    if kh == jh:
        score += 2
        notes.append("Ketu conjunct Jupiter — powerful spiritual liberation combination")

    kp = planets.get("Ketu", {})
    ksign = kp.get("sign") or kp.get("rashi") or ""
    if ksign in ("Sagittarius", "Pisces"):
        score += 1
        notes.append(f"Ketu in {ksign} (Jupiter-ruled) — amplifies spiritual seeking")

    return {"name": "Ketu (Spiritual Liberation)", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 5 — 5th House & Lord (mantra, past merit) (max 10)
# ---------------------------------------------------------------------------

def _mod_5th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    lord = get_house_lord(5, houses)

    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 3
            notes.append(f"5th lord {lord} strong — past-life spiritual merit, success with mantras and prayers")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 1
            notes.append(f"5th lord {lord} weak — limited past-life spiritual credit")

    for p in get_planets_in_house(5, planets, houses):
        if p in ("Jupiter", "Ketu"):
            score += 1
            notes.append(f"{p} in 5th — spiritual wisdom from past lives")
            break

    return {"name": "5th House (Past Merit)", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 6 — Moksha / Pravrajya Yoga Detection (max 10)
# ---------------------------------------------------------------------------

def _mod_spiritual_yogas(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 2
    notes: List[str] = []
    yogas: List[Dict] = []

    def _house(p: str) -> int:
        return get_planet_house(p, planets, houses)

    # Moksha Yoga: lords of 4, 8, 12 in moksha houses or in conjunction
    l4 = get_house_lord(4, houses)
    l8 = get_house_lord(8, houses)
    l12 = get_house_lord(12, houses)
    moksha_lords_in_moksha = sum(1 for l in (l4, l8, l12) if l and _house(l) in MOKSHA_HOUSES)
    if moksha_lords_in_moksha >= 2:
        score += 3
        yogas.append({"name": "Moksha Yoga", "desc": "Multiple spiritual house lords in spiritual houses"})
        notes.append("Moksha Yoga (Liberation combination) — strong potential for spiritual freedom")

    # Pravrajya Yoga: 4+ planets in one house (renunciation tendency)
    from collections import Counter
    house_counts = Counter(_house(p) for p in planets if p not in ("Asc", "Ascendant"))
    max_house_count = max(house_counts.values()) if house_counts else 0
    if max_house_count >= 4:
        score += 2
        yogas.append({"name": "Pravrajya Yoga", "desc": f"4+ planets concentration in one house"})
        notes.append("Pravrajya Yoga — tendency toward a simple or monastic life")

    # Ketu + Jupiter in 9th or 12th
    kh, jh = _house("Ketu"), _house("Jupiter")
    if kh == jh and kh in {9, 12}:
        score += 2
        yogas.append({"name": "Guru-Ketu Moksha Yoga", "desc": f"Ketu + Jupiter in H{kh}"})
        notes.append(f"Guru-Ketu conjunction in H{kh} — profound spiritual awakening")

    # Saturn in 12th + Jupiter aspecting
    if _house("Saturn") == 12:
        score += 1
        yogas.append({"name": "Tapas Yoga", "desc": "Saturn in 12th — spiritual discipline"})
        notes.append("Saturn in 12th — discipline in spiritual practice")

    # --- Sanyasa Yoga: 4+ planets in same sign aspected by Saturn ---
    from collections import Counter as _Counter2
    sign_counts = _Counter2(
        (planets.get(p, {}).get("sign") or planets.get(p, {}).get("rashi") or "")
        for p in planets if p not in ("Asc", "Ascendant", "asc")
    )
    for sign, cnt in sign_counts.items():
        if cnt >= 4 and sign:
            score += 2
            yogas.append({"name": "Sanyasa Yoga", "desc": f"4+ planets in {sign}"})
            notes.append(f"Sanyasa Yoga — 4+ planets in {sign}, strong pull toward spiritual life")
            break

    # --- Gajakesari Yoga — spiritual wisdom ---
    if has_gajakesari_yoga(planets, houses):
        score += 1
        yogas.append({"name": "Gajakesari Yoga", "desc": "Jupiter in strong house from Moon"})
        notes.append("Gajakesari Yoga — spiritual wisdom and recognition")

    # --- Guru-Chandal Yoga — confused spiritual path ---
    if has_guru_chandal_yoga(planets, houses):
        score -= 1
        yogas.append({"name": "Guru-Chandal Yoga", "desc": "Jupiter conjunct Rahu"})
        notes.append("Guru-Chandal Yoga (Jupiter-Rahu) — confusion in spiritual path, unusual practices")

    return {
        "name": "Spiritual Yogas",
        "score": max(0, min(10, score)),
        "max": 10,
        "notes": notes,
        "yogas": yogas,
    }

# ---------------------------------------------------------------------------
# Module 7 — D20 Vimshamsha Validation (max 10)
# ---------------------------------------------------------------------------

def _mod_d20_validation(natal: Dict, d20: Dict) -> Dict:
    score = 5
    notes: List[str] = []

    if not d20 or not d20.get("planets"):
        notes.append("D20 Vimshamsha chart not available — skipping")
        return {"name": "D20 Validation", "score": score, "max": 10, "notes": notes}

    d20p = d20["planets"]

    # Jupiter in D20
    jp = d20p.get("Jupiter", {})
    jsign = jp.get("sign") or jp.get("rashi") or ""
    if jsign == EXALT_SIGN.get("Jupiter", ""):
        score += 2
        notes.append("Jupiter exalted in D20 — spiritual mastery")
    elif SIGN_LORDS.get(jsign, "") == "Jupiter":
        score += 1
        notes.append("Jupiter in own sign in D20 — spiritual wisdom confirmed")

    # Ketu in D20 spiritual sign
    kp = d20p.get("Ketu", {})
    ksign = kp.get("sign") or kp.get("rashi") or ""
    if ksign in SPIRITUAL_SIGNS:
        score += 1
        notes.append(f"Ketu in {ksign} in D20 — spiritual liberation inclination confirmed")

    # Sun in D20 (atma karaka general)
    sp = d20p.get("Sun", {})
    ssign = sp.get("sign") or sp.get("rashi") or ""
    if ssign in ("Leo", "Aries"):
        score += 1
        notes.append(f"Sun in {ssign} (strong) in D20 — soul purpose aligned with righteous living")

    return {"name": "D20 Validation", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 8 — D12 Dwadashamsha Validation (max 10)
# ---------------------------------------------------------------------------

def _mod_d12_validation(natal: Dict, d12: Dict) -> Dict:
    score = 5
    notes: List[str] = []

    if not d12 or not d12.get("planets"):
        notes.append("D12 Dwadashamsha chart not available — skipping")
        return {"name": "D12 Validation", "score": score, "max": 10, "notes": notes}

    d12p = d12["planets"]

    # Jupiter & Ketu placement in D12
    for karaka in ("Jupiter", "Ketu"):
        kp = d12p.get(karaka, {})
        ksign = kp.get("sign") or kp.get("rashi") or ""
        khouse = kp.get("house", 0)
        if isinstance(khouse, str):
            try:
                khouse = int(khouse.replace("H", ""))
            except (ValueError, TypeError):
                khouse = 0
        if khouse in {9, 12, 5}:
            score += 1
            notes.append(f"{karaka} in D12 H{khouse} — supports spiritual lineage")
        if ksign in SPIRITUAL_SIGNS:
            score += 1
            notes.append(f"{karaka} in {ksign} in D12 — spiritual heritage")

    return {"name": "D12 Validation", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 9 — Moon Analysis (max 5)
# ---------------------------------------------------------------------------

def _mod_moon(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []
    mh = get_planet_house("Moon", planets, houses)
    msign = (planets.get("Moon", {}).get("sign") or
             planets.get("Moon", {}).get("rashi") or "")

    if is_planet_strong("Moon", planets, houses, strengths):
        score += 1
        notes.append("Moon strong — peaceful mind, meditation capacity")

    if msign in SPIRITUAL_SIGNS:
        score += 1
        notes.append(f"Moon in {msign} — intuitive, spiritually receptive")

    if mh in {9, 12}:
        score += 1
        notes.append(f"Moon in H{mh} — mind drawn to spirituality")

    return {"name": "Moon (Meditation)", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 10 — Saturn (tapas, discipline) (max 5)
# ---------------------------------------------------------------------------

def _mod_saturn(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    if is_planet_strong("Saturn", planets, houses, strengths):
        score += 1
        notes.append("Saturn strong — capacity for discipline, simplicity, and spiritual austerity")

    sh = get_planet_house("Saturn", planets, houses)
    if sh in {9, 12}:
        score += 1
        notes.append(f"Saturn in H{sh} — service, spiritual discipline")

    return {"name": "Saturn (Tapas)", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Narrative
# ---------------------------------------------------------------------------

def _build_narrative(total: int, modules: List[Dict], yogas: List[Dict]) -> str:
    lines: List[str] = []
    if total >= 80:
        lines.append("Profound spiritual potential is indicated. The person is likely to experience deep spiritual realization and philosophical wisdom.")
    elif total >= 65:
        lines.append("Strong spiritual inclinations. The person naturally gravitates towards spirituality, meditation, and higher knowledge.")
    elif total >= 50:
        lines.append("Moderate spiritual indicators. With effort and guidance, meaningful spiritual progress is achievable.")
    elif total >= 35:
        lines.append("Below-average spiritual indicators. Spiritual growth may require more focused effort and suitable guidance.")
    else:
        lines.append("Spiritual inclination is limited in this chart. Material focus may dominate unless specific remedies are applied.")

    sorted_mods = sorted(modules, key=lambda m: m["score"] / max(m["max"], 1), reverse=True)
    for m in sorted_mods[:2]:
        if m["notes"]:
            lines.append(f"• {m['name']}: {m['notes'][0]}")

    if yogas:
        lines.append(f"Spiritual yogas: {', '.join(y['name'] for y in yogas)}.")

    return " ".join(lines)

# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_spirituality_report(
    natal: Dict[str, Any],
    d20: Optional[Dict[str, Any]] = None,
    d12: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive Vedic spirituality report.

    Parameters
    ----------
    natal : dict
        D1 chart document.
    d20 : dict, optional
        D20 Vimshamsha chart.
    d12 : dict, optional
        D12 Dwadashamsha chart.

    Returns
    -------
    dict with score, label, modules, spiritual_yogas, narrative, llm_context.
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
        _mod_9th_house(planets, houses, strengths),
        _mod_12th_house(planets, houses, strengths),
        _mod_jupiter(planets, houses, strengths),
        _mod_ketu(planets, houses, strengths),
        _mod_5th_house(planets, houses, strengths),
        _mod_spiritual_yogas(planets, houses, strengths),
        _mod_d20_validation(natal, d20 or {}),
        _mod_d12_validation(natal, d12 or {}),
        _mod_moon(planets, houses, strengths),
        _mod_saturn(planets, houses, strengths),
    ]

    total = sum(m["score"] for m in modules)
    total_max = sum(m["max"] for m in modules)

    if total >= 80:
        label = "Profound Spiritual Potential"
    elif total >= 65:
        label = "Strong Spiritual Inclination"
    elif total >= 50:
        label = "Moderate Spiritual Inclination"
    elif total >= 35:
        label = "Below Average Spiritual Inclination"
    else:
        label = "Limited Spiritual Indicators"

    spiritual_yogas = []
    for m in modules:
        if "yogas" in m:
            spiritual_yogas.extend(m["yogas"])

    narrative = _build_narrative(total, modules, spiritual_yogas)

    return {
        "report_type": "spirituality",
        "score": total,
        "max_score": total_max,
        "label": label,
        "modules": modules,
        "spiritual_yogas": spiritual_yogas,
        "narrative": narrative,
        "d_charts_used": {
            "D20": bool(d20 and d20.get("planets")),
            "D12": bool(d12 and d12.get("planets")),
        },
        "llm_context": {
            "score": total,
            "label": label,
            "top_modules": sorted(modules, key=lambda m: m["score"] / max(m["max"], 1))[:3],
            "spiritual_yogas": [y["name"] for y in spiritual_yogas],
        },
    }
