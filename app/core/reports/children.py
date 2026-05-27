"""Children Report — Vedic children/progeny analysis using D1 + D7 Saptamsha.

Evaluates 10 modules scoring 0-100:
  1.  5th House & Lord (primary progeny house)       — max 15
  2.  Jupiter Analysis (putra karaka)                 — max 15
  3.  9th House & Lord (second child, fortune)        — max 10
  4.  Moon Analysis (nurturing, fertility)            — max 10
  5.  Venus/Mars Fertility (reproductive capacity)    — max 5
  6.  Malefic Afflictions to 5th                      — max 10
  7.  D7 Saptamsha Validation                         — max 15
  8.  Timing Indicators (when children likely)        — max 5
  9.  Gender Indicators (classical rules)             — max 5
  10. Putra Yogas Detection                           — max 10

Higher score = BETTER prospects for children.

Additional outputs:
  - Beeja/Kshetra Sphuta (fertility index)
  - Putra Dosha detection
  - Planetary aspect (drishti) on 5th house
  - Functional classification per Lagna
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from app.core.reports._constants import (
    SIGN_LORDS, ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT,
    EXALT_SIGN, DEBIL_SIGN, FERTILE_SIGNS, BARREN_SIGNS,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA, TRIKONA, DUSTHANA,
    safe_get, get_planet_house, get_planets_in_house,
    get_sign_of_house, get_house_lord, get_houses_owned,
    is_planet_strong, is_planet_weak, is_combust,
    count_malefics_in_house, count_benefics_in_house,
    classify_functional_nature, is_functional_benefic, is_functional_malefic,
    planets_aspecting_house, malefics_aspecting_house, benefics_aspecting_house,
    planet_aspects_house, are_conjunct,
    has_guru_chandal_yoga, score_to_label,
)

get_planet_house = get_planet_house
get_planets_in_house = get_planets_in_house
get_sign_of_house = get_sign_of_house
get_house_lord = get_house_lord
is_planet_strong = is_planet_strong
is_planet_weak = is_planet_weak

# ---------------------------------------------------------------------------
# Module 1 — 5th House & Lord (max 15)
# ---------------------------------------------------------------------------

def _mod_5th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    occ = get_planets_in_house(5, planets, houses)
    lord = get_house_lord(5, houses)
    lord_h = get_planet_house(lord, planets, houses) if lord else 0
    sign5 = get_sign_of_house(5, houses)

    # Fertile sign on 5th cusp
    if sign5 in FERTILE_SIGNS:
        score += 2
        notes.append(f"5th house in {sign5} (fertile sign) — supports having children")
    elif sign5 in BARREN_SIGNS:
        score -= 1
        notes.append(f"5th house in {sign5} (barren sign) — some delays possible")

    # Benefics in 5th
    for p in occ:
        if p in NATURAL_BENEFICS:
            score += 1
            notes.append(f"{p} in 5th — good for children")
        elif p in NATURAL_MALEFICS:
            score -= 1
            notes.append(f"{p} (tough planet) in 5th — may cause delays or difficulty")

    # Lord placement
    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 2
            notes.append(f"5th lord {lord} is strong — supports having children")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"5th lord {lord} is weak — challenges related to children")
        if lord_h in KENDRA | TRIKONA:
            score += 1
            notes.append(f"5th lord in H{lord_h} (strong/fortunate house) — good for children")
        elif lord_h in DUSTHANA:
            score -= 1
            notes.append(f"5th lord in difficult house H{lord_h} — health issues to children possible")

    # --- Aspect analysis on 5th house ---
    ben_asp = benefics_aspecting_house(5, planets, houses)
    mal_asp = malefics_aspecting_house(5, planets, houses)
    if ben_asp:
        score += min(2, len(ben_asp))
        notes.append(f"Supportive planet influence on 5th house ({', '.join(ben_asp)}) — children prospects boosted")
    if mal_asp:
        score -= min(2, len(mal_asp))
        notes.append(f"Tough planet influence on 5th house ({', '.join(mal_asp)}) — challenges for children")

    return {"name": "5th House & Lord", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 2 — Jupiter Analysis (putra karaka) (max 15)
# ---------------------------------------------------------------------------

def _mod_jupiter(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8
    notes: List[str] = []
    jh = get_planet_house("Jupiter", planets, houses)

    if is_planet_strong("Jupiter", planets, houses, strengths):
        score += 3
        notes.append("Jupiter (planet of children) strong — blesses children")
    elif is_planet_weak("Jupiter", planets, houses, strengths):
        score -= 3
        notes.append("Jupiter weak — challenges in children matters")

    if jh == 5:
        score += 3
        notes.append("Jupiter in 5th — best placement for children")
    elif jh in KENDRA:
        score += 2
        notes.append(f"Jupiter in strong house H{jh} — good general blessing")
    elif jh in TRIKONA:
        score += 2
        notes.append(f"Jupiter in fortunate house H{jh} — favourable for children")
    elif jh in DUSTHANA:
        score -= 2
        notes.append(f"Jupiter in difficult house H{jh} — blessings for children reduced")

    # Jupiter aspecting 5th
    if jh in {1, 9, 11}:
        score += 1
        notes.append(f"Jupiter aspects 5th from H{jh}")

    return {"name": "Jupiter (Putra Karaka)", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 3 — 9th House & Lord (max 10)
# ---------------------------------------------------------------------------

def _mod_9th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    lord = get_house_lord(9, houses)
    if lord:
        if is_planet_strong(lord, planets, houses, strengths):
            score += 3
            notes.append(f"9th lord {lord} strong — second child / fortune for children")
        elif is_planet_weak(lord, planets, houses, strengths):
            score -= 2
            notes.append(f"9th lord {lord} weak — may affect later children")

    # Benefics in 9th
    for p in get_planets_in_house(9, planets, houses):
        if p in NATURAL_BENEFICS:
            score += 1
            notes.append(f"{p} in 9th — good for children's fortune")

    return {"name": "9th House & Lord", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 4 — Moon Analysis (max 10)
# ---------------------------------------------------------------------------

def _mod_moon(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 5
    notes: List[str] = []
    mh = get_planet_house("Moon", planets, houses)
    msign = (planets.get("Moon", {}).get("sign") or
             planets.get("Moon", {}).get("rashi") or "")

    if is_planet_strong("Moon", planets, houses, strengths):
        score += 3
        notes.append("Moon strong — emotional readiness, nurturing ability")
    elif is_planet_weak("Moon", planets, houses, strengths):
        score -= 2
        notes.append("Moon weak — emotional challenges in parenting")

    if msign in FERTILE_SIGNS:
        score += 1
        notes.append(f"Moon in {msign} (fertile sign)")
    if mh == 5:
        score += 1
        notes.append("Moon in 5th — strong maternal/paternal instinct")

    return {"name": "Moon Analysis", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 5 — Venus/Mars Fertility (max 5)
# ---------------------------------------------------------------------------

def _mod_fertility(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    # Venus (reproductive capacity)
    if is_planet_strong("Venus", planets, houses, strengths):
        score += 1
        notes.append("Venus strong — physical fertility supported")
    # Mars (physical vitality)
    if is_planet_strong("Mars", planets, houses, strengths):
        score += 1
        notes.append("Mars strong — physical vitality for parenthood")

    return {"name": "Venus/Mars Fertility", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 6 — Malefic Afflictions to 5th (max 10)
# ---------------------------------------------------------------------------

def _mod_afflictions_5th(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 8  # high base; loses for afflictions
    notes: List[str] = []
    occ = get_planets_in_house(5, planets, houses)

    # Saturn in 5th
    if "Saturn" in occ:
        score -= 2
        notes.append("Saturn in 5th — delays in children, discipline-oriented parenting")
    # Rahu in 5th
    if "Rahu" in occ:
        score -= 2
        notes.append("Rahu in 5th — unconventional child-related matters")
    # Ketu in 5th
    if "Ketu" in occ:
        score -= 2
        notes.append("Ketu in 5th — may feel detached from children matters, interest in spiritual pursuits")
    # Mars in 5th
    if "Mars" in occ:
        score -= 1
        notes.append("Mars in 5th — potential for complications")

    # 5th lord afflicted (in 6, 8, 12 with malefics)
    lord = get_house_lord(5, houses)
    if lord:
        lord_h = get_planet_house(lord, planets, houses)
        if lord_h in DUSTHANA:
            co_planets = get_planets_in_house(lord_h, planets, houses)
            malefics_there = [p for p in co_planets if p in NATURAL_MALEFICS and p != lord]
            if malefics_there:
                score -= 1
                notes.append(f"5th lord in H{lord_h} with tough planets — children health concern")

    if not notes:
        notes.append("No significant malefic affliction to 5th house")

    # --- Putra Dosha check: 5th lord + Jupiter both weak + malefics in 5th ---
    lord5 = get_house_lord(5, houses)
    jupiter_weak = is_planet_weak("Jupiter", planets, houses, strengths)
    lord5_weak = is_planet_weak(lord5, planets, houses, strengths) if lord5 else False
    mal_count = sum(1 for p in occ if p in NATURAL_MALEFICS)
    if jupiter_weak and lord5_weak and mal_count >= 1:
        score -= 2
        notes.append("Putra Dosha (Children difficulty) — weak Jupiter + weak 5th lord + tough planets in 5th = serious challenges with children")

    # --- Guru-Chandal Yoga impact on 5th ---
    if has_guru_chandal_yoga(planets, houses):
        jup_h = get_planet_house("Jupiter", planets, houses)
        if jup_h == 5:
            score -= 1
            notes.append("Guru-Chandal Yoga (Jupiter-Rahu) in 5th — reduces blessings for children")

    return {"name": "Malefic Afflictions to 5th", "score": max(0, min(10, score)), "max": 10, "notes": notes}

# ---------------------------------------------------------------------------
# Module 7 — D7 Saptamsha Validation (max 15)
# ---------------------------------------------------------------------------

def _mod_d7_validation(natal: Dict, d7: Dict) -> Dict:
    score = 8
    notes: List[str] = []

    if not d7 or not d7.get("planets"):
        notes.append("D7 Saptamsha chart not available — skipping validation")
        return {"name": "D7 Saptamsha Validation", "score": score, "max": 15, "notes": notes}

    d7p = d7["planets"]
    d7h = d7.get("houses", {})

    # Jupiter in D7
    jp = d7p.get("Jupiter", {})
    jsign = jp.get("sign") or jp.get("rashi") or ""
    jhouse = jp.get("house", 0)
    if isinstance(jhouse, str):
        try:
            jhouse = int(jhouse.replace("H", ""))
        except (ValueError, TypeError):
            jhouse = 0

    if jsign == EXALT_SIGN.get("Jupiter", ""):
        score += 3
        notes.append("Jupiter exalted in D7 — excellent for progeny blessings")
    elif SIGN_LORDS.get(jsign, "") == "Jupiter":
        score += 2
        notes.append("Jupiter in own sign in D7 — strong progeny potential")

    if jhouse in {1, 5, 9}:
        score += 2
        notes.append(f"Jupiter in D7 H{jhouse} (fortunate house) — good for children")

    # Lagna lord of D7
    d7_lagna_sign = (d7h.get("H1", {}).get("sign") or
                     d7h.get("H1", {}).get("rashi") or "")
    d7_lagna_lord = SIGN_LORDS.get(d7_lagna_sign, "")
    if d7_lagna_lord:
        llp = d7p.get(d7_lagna_lord, {})
        ll_house = llp.get("house", 0)
        if isinstance(ll_house, str):
            try:
                ll_house = int(ll_house.replace("H", ""))
            except (ValueError, TypeError):
                ll_house = 0
        if ll_house in {1, 4, 5, 7, 9, 10}:
            score += 1
            notes.append(f"D7 lagna lord in H{ll_house} — supports children")

    return {"name": "D7 Saptamsha Validation", "score": max(0, min(15, score)), "max": 15, "notes": notes}

# ---------------------------------------------------------------------------
# Module 8 — Timing Indicators (max 5)
# ---------------------------------------------------------------------------

def _mod_timing(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    # 5th lord strong = timely children
    lord5 = get_house_lord(5, houses)
    if lord5 and is_planet_strong(lord5, planets, houses, strengths):
        score += 1
        notes.append(f"5th lord {lord5} strong — children likely during its dasha/transit")

    # Jupiter strong = timely
    if is_planet_strong("Jupiter", planets, houses, strengths):
        score += 1
        notes.append("Jupiter strong — Jupiter dasha/transit favours children")

    if not notes:
        notes.append("Timing depends on transit of Jupiter and 5th lord dasha activation")

    return {"name": "Timing Indicators", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 9 — Gender Indicators (max 5) (classical, broad tendency)
# ---------------------------------------------------------------------------

def _mod_gender_indicators(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []

    sign5 = get_sign_of_house(5, houses)
    # Odd signs (Aries, Gemini, Leo, Libra, Sagittarius, Aquarius) = male tendency
    # Even signs = female tendency (classical BPHS rule)
    idx = ZODIAC_SIGNS.index(sign5) if sign5 in ZODIAC_SIGNS else 0
    if idx % 2 == 0:  # odd sign (0-indexed → Aries=0 → odd sign index → +1 = 1 odd)
        notes.append(f"5th house in {sign5} (odd sign) — male tendency per classical rules")
        score += 1
    else:
        notes.append(f"5th house in {sign5} (even sign) — female tendency per classical rules")
        score += 1

    # Jupiter / Sun strong = male tendency; Venus / Moon strong = female tendency
    male_strong = sum(1 for p in ("Jupiter", "Sun") if is_planet_strong(p, planets, houses, strengths))
    female_strong = sum(1 for p in ("Venus", "Moon") if is_planet_strong(p, planets, houses, strengths))
    if male_strong > female_strong:
        notes.append("Stronger male significators (Jupiter/Sun)")
        score += 1
    elif female_strong > male_strong:
        notes.append("Stronger female significators (Venus/Moon)")
        score += 1

    return {"name": "Gender Indicators", "score": max(0, min(5, score)), "max": 5, "notes": notes}

# ---------------------------------------------------------------------------
# Module 10 — Putra Yogas (max 10)
# ---------------------------------------------------------------------------

def _mod_putra_yogas(planets: Dict, houses: Dict, strengths: Dict) -> Dict:
    score = 3
    notes: List[str] = []
    yogas: List[Dict] = []

    lord5 = get_house_lord(5, houses)
    lord1 = get_house_lord(1, houses)
    lord7 = get_house_lord(7, houses)

    def _conj(p1: str, p2: str) -> bool:
        return get_planet_house(p1, planets, houses) == get_planet_house(p2, planets, houses)

    # Putra Yoga 1: 5th lord in kendra/trikona strong
    if lord5:
        l5h = get_planet_house(lord5, planets, houses)
        if l5h in KENDRA | TRIKONA and is_planet_strong(lord5, planets, houses, strengths):
            score += 2
            yogas.append({"name": "Putra Yoga (5th lord strong in KT)", "desc": f"5th lord {lord5} strong in H{l5h}"})
            notes.append(f"Putra Yoga (Children blessing): 5th lord {lord5} strong in strong/fortunate house")

    # Putra Yoga 2: Jupiter + 5th lord conjunction
    if lord5 and lord5 != "Jupiter" and _conj("Jupiter", lord5):
        score += 2
        yogas.append({"name": "Putra Yoga (Jupiter-5th lord)", "desc": f"Jupiter conjunct 5th lord {lord5}"})
        notes.append(f"Putra Yoga: Jupiter conjunct 5th lord {lord5}")

    # Putra Yoga 3: 1st lord + 5th lord connection
    if lord1 and lord5 and lord1 != lord5 and _conj(lord1, lord5):
        score += 2
        yogas.append({"name": "Putra Yoga (1-5 link)", "desc": f"Lagna lord {lord1} conjunct 5th lord {lord5}"})
        notes.append(f"Putra Yoga: Lagna lord — 5th lord connection")

    # Santan Yoga: 7th lord + 5th lord connected
    if lord7 and lord5 and lord7 != lord5 and _conj(lord7, lord5):
        score += 2
        yogas.append({"name": "Santan Yoga", "desc": f"7th lord {lord7} conjunct 5th lord {lord5}"})
        notes.append(f"Santan Yoga: 7th lord — 5th lord connection")

    return {
        "name": "Putra Yoga Detection",
        "score": max(0, min(10, score)),
        "max": 10,
        "notes": notes,
        "yogas": yogas,
    }

# ---------------------------------------------------------------------------
# Beeja Sphuta (male fertility) / Kshetra Sphuta (female fertility)
# ---------------------------------------------------------------------------

def _compute_beeja_kshetra_sphuta(planets: Dict) -> Dict[str, Any]:
    """Compute Beeja Sphuta (male) and Kshetra Sphuta (female) fertility indices.

    Beeja Sphuta = Sun longitude + Venus longitude + Jupiter longitude (mod 360)
    Kshetra Sphuta = Moon longitude + Mars longitude + Jupiter longitude (mod 360)

    If the resulting sign is odd = male child tendency, even = female tendency.
    If sign is fertile (Water/Earth) = good fertility; barren (Fire/Air) = lower.
    """
    result: Dict[str, Any] = {}

    sun_lon = planets.get("Sun", {}).get("longitude")
    venus_lon = planets.get("Venus", {}).get("longitude")
    jupiter_lon = planets.get("Jupiter", {}).get("longitude")
    moon_lon = planets.get("Moon", {}).get("longitude")
    mars_lon = planets.get("Mars", {}).get("longitude")

    if sun_lon is not None and venus_lon is not None and jupiter_lon is not None:
        beeja = (sun_lon + venus_lon + jupiter_lon) % 360
        beeja_sign_idx = int(beeja // 30)
        beeja_sign = ZODIAC_SIGNS[beeja_sign_idx] if beeja_sign_idx < 12 else "Aries"
        result["beeja_sphuta"] = {
            "longitude": round(beeja, 2),
            "sign": beeja_sign,
            "fertile": beeja_sign in FERTILE_SIGNS,
            "interpretation": (
                f"Beeja Sphuta in {beeja_sign} "
                f"({'fertile' if beeja_sign in FERTILE_SIGNS else 'barren'} sign) — "
                f"{'good' if beeja_sign in FERTILE_SIGNS else 'reduced'} male fertility potential"
            ),
        }

    if moon_lon is not None and mars_lon is not None and jupiter_lon is not None:
        kshetra = (moon_lon + mars_lon + jupiter_lon) % 360
        kshetra_sign_idx = int(kshetra // 30)
        kshetra_sign = ZODIAC_SIGNS[kshetra_sign_idx] if kshetra_sign_idx < 12 else "Aries"
        result["kshetra_sphuta"] = {
            "longitude": round(kshetra, 2),
            "sign": kshetra_sign,
            "fertile": kshetra_sign in FERTILE_SIGNS,
            "interpretation": (
                f"Kshetra Sphuta in {kshetra_sign} "
                f"({'fertile' if kshetra_sign in FERTILE_SIGNS else 'barren'} sign) — "
                f"{'good' if kshetra_sign in FERTILE_SIGNS else 'reduced'} female fertility potential"
            ),
        }

    return result

# ---------------------------------------------------------------------------
# Narrative
# ---------------------------------------------------------------------------

def _build_narrative(total: int, modules: List[Dict], yogas: List[Dict]) -> str:
    lines: List[str] = []
    if total >= 80:
        lines.append("Excellent indicators for children are present, suggesting blessed and fulfilling experiences.")
    elif total >= 65:
        lines.append("Good indicators for children. The person is likely to have healthy, well-adjusted children.")
    elif total >= 50:
        lines.append("Moderate indicators for children are present. Some delays or challenges may arise but are manageable.")
    elif total >= 35:
        lines.append("Below-average indicators suggest potential challenges in children matters. Remedies may help.")
    else:
        lines.append("Significant challenges in children matters are indicated. Focused remedial measures are recommended.")

    sorted_mods = sorted(modules, key=lambda m: m["score"] / max(m["max"], 1), reverse=True)
    for m in sorted_mods[:2]:
        if m["notes"]:
            lines.append(f"• {m['name']}: {m['notes'][0]}")

    if yogas:
        lines.append(f"Children yogas: {', '.join(y['name'] for y in yogas)}.")

    return " ".join(lines)

# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_children_report(
    natal: Dict[str, Any],
    d7: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive Vedic children/progeny report.

    Parameters
    ----------
    natal : dict
        D1 chart document.
    d7 : dict, optional
        D7 Saptamsha chart.

    Returns
    -------
    dict with score, label, modules, putra_yogas, narrative, llm_context.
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
        _mod_5th_house(planets, houses, strengths),
        _mod_jupiter(planets, houses, strengths),
        _mod_9th_house(planets, houses, strengths),
        _mod_moon(planets, houses, strengths),
        _mod_fertility(planets, houses, strengths),
        _mod_afflictions_5th(planets, houses, strengths),
        _mod_d7_validation(natal, d7 or {}),
        _mod_timing(planets, houses, strengths),
        _mod_gender_indicators(planets, houses, strengths),
        _mod_putra_yogas(planets, houses, strengths),
    ]

    total = sum(m["score"] for m in modules)
    total_max = sum(m["max"] for m in modules)

    if total >= 80:
        label = "Excellent Children Prospects"
    elif total >= 65:
        label = "Good Children Prospects"
    elif total >= 50:
        label = "Moderate Children Prospects"
    elif total >= 35:
        label = "Below Average Children Prospects"
    else:
        label = "Challenging Children Outlook"

    putra_yogas = []
    for m in modules:
        if "yogas" in m:
            putra_yogas.extend(m["yogas"])

    narrative = _build_narrative(total, modules, putra_yogas)

    # --- New: Beeja/Kshetra Sphuta ---
    fertility_sphuta = _compute_beeja_kshetra_sphuta(planets)

    return {
        "report_type": "children",
        "score": total,
        "max_score": total_max,
        "label": label,
        "modules": modules,
        "putra_yogas": putra_yogas,
        "fertility_sphuta": fertility_sphuta,
        "narrative": narrative,
        "d_charts_used": {
            "D7": bool(d7 and d7.get("planets")),
        },
        "llm_context": {
            "score": total,
            "label": label,
            "top_modules": sorted(modules, key=lambda m: m["score"] / max(m["max"], 1))[:3],
            "putra_yogas": [y["name"] for y in putra_yogas],
            "fertility_sphuta": {
                k: v.get("interpretation", "")
                for k, v in fertility_sphuta.items()
            } if fertility_sphuta else {},
        },
    }
