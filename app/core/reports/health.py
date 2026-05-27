"""Health Report — Vedic health analysis using D1, D6, D27, D30 charts.

Evaluates 10 modules scoring 0-100:
  1. 6th House & Lord Analysis (disease house)     — max 15
  2. 8th House & Lord Analysis (chronic illness)    — max 10
  3. Lagna & Lagna Lord (constitution/vitality)     — max 15
  4. Moon Analysis (mental health)                  — max 10
  5. Sun Analysis (vitality/prana)                  — max 5
  6. Mars Analysis (physical energy/blood)          — max 5
  7. Saturn Analysis (chronic conditions/bones)     — max 5
  8. D6 Shashthamsha Validation                     — max 10
  9. D27 Bhamsha Validation (strength/stamina)      — max 10
  10. D30 Trimshamsha Validation (misfortune/disease) — max 15

Higher score = BETTER health. Score is inverted from affliction severity.

Additional outputs:
  - Vulnerable body areas based on planetary placements
  - Disease predisposition analysis
  - Health-related yoga detection (including Balarishta, Vrana, Kemadruma)
  - Ayurvedic constitution (Vata/Pitta/Kapha)
  - Maraka (2nd/7th house) analysis for longevity
  - Longevity classification (Alpa/Madhya/Deergha)
  - Planetary aspect (drishti) analysis on health houses
  - Functional benefic/malefic classification per Lagna
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.reports._constants import (
    SIGN_LORDS, ZODIAC_SIGNS, SIGN_INDEX, SIGN_ELEMENT,
    EXALT_SIGN, DEBIL_SIGN, SIGN_BODY_PARTS, PLANET_HEALTH,
    NATURAL_MALEFICS, NATURAL_BENEFICS, ELEMENT_TO_DOSHA, COMBUST_ORBS,
    KENDRA, TRIKONA, DUSTHANA, MARAKA, MOKSHA_HOUSES,
    safe_get, get_planet_house, get_planets_in_house,
    get_sign_of_house, get_house_lord, get_houses_owned,
    is_planet_strong, is_planet_weak, is_combust, is_retrograde,
    count_malefics_in_house, count_benefics_in_house,
    classify_functional_nature, is_functional_benefic, is_functional_malefic,
    planets_aspecting_house, malefics_aspecting_house, benefics_aspecting_house,
    planet_aspects_house, are_conjunct,
    has_kemadruma_yoga, has_gajakesari_yoga, has_viparita_raja_yoga,
    has_guru_chandal_yoga, score_to_label,
)

# Backward-compat helper aliases — delegate to shared module
safe_get = safe_get
get_planet_house = get_planet_house
get_planets_in_house = get_planets_in_house
get_sign_of_house = get_sign_of_house
is_planet_strong = is_planet_strong
is_planet_weak = is_planet_weak
count_malefics_in_house = count_malefics_in_house
count_benefics_in_house = count_benefics_in_house

# ---------------------------------------------------------------------------
# Module scoring functions (each returns dict with score, max, analysis)
# ---------------------------------------------------------------------------

def _mod_6th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 1: 6th House & Lord Analysis (max 15). Higher = healthier."""
    score = 10  # baseline = moderately healthy
    analysis: List[str] = []
    h6_sign = get_sign_of_house(6, houses)
    h6_lord = SIGN_LORDS.get(h6_sign, "")
    h6_lord_house = get_planet_house(h6_lord, planets, houses) if h6_lord else 6
    occupants = get_planets_in_house(6, planets, houses)
    malefics_in_6 = [p for p in occupants if p in NATURAL_MALEFICS]
    benefics_in_6 = [p for p in occupants if p in NATURAL_BENEFICS]

    # Malefics in 6th actually good (Viparita Raja Yoga potential — enemies defeated)
    if malefics_in_6:
        score += min(3, len(malefics_in_6))
        analysis.append(f"Tough planet(s) in house 6 ({', '.join(malefics_in_6)}) — helps fight off health problems")

    # Benefics in 6th weakened (unable to fight disease)
    if benefics_in_6:
        score -= min(3, len(benefics_in_6) * 2)
        analysis.append(f"Gentle planet(s) in house 6 ({', '.join(benefics_in_6)}) — health challenges more likely")

    # --- Aspect analysis (drishti) on 6th house ---
    mal_asp_6 = malefics_aspecting_house(6, planets, houses)
    ben_asp_6 = benefics_aspecting_house(6, planets, houses)
    if mal_asp_6:
        score += min(2, len(mal_asp_6))  # malefic aspects on 6th = destroy enemies
        analysis.append(f"Tough planet influence on house 6 ({', '.join(mal_asp_6)}) — helps fight off health problems")
    if ben_asp_6:
        score -= 1
        analysis.append(f"Gentle planet influence on house 6 ({', '.join(ben_asp_6)}) — positive energy absorbed by illness area")

    # --- Functional classification of 6th lord ---
    lagna_sign = get_sign_of_house(1, houses)
    h6_fn = classify_functional_nature(h6_lord, houses) if h6_lord else ""
    if h6_fn in ("yogakaraka", "trikona_lord"):
        # 6th lord also owns a trikona — mixed results
        analysis.append(f"6th lord {h6_lord} is also {h6_fn} — mixed results, connected to both illness and good fortune")

    # 6th lord placement
    if h6_lord_house in DUSTHANA:
        score += 2  # Viparita — good for health
        analysis.append(f"6th lord {h6_lord} in difficult house H{h6_lord_house} — health issues tend to resolve on their own")
    elif h6_lord_house in KENDRA:
        score -= 3
        analysis.append(f"6th lord {h6_lord} in central house H{h6_lord_house} — health issues more noticeable")
    elif h6_lord_house == 1:
        score -= 4
        analysis.append(f"6th lord {h6_lord} in Lagna — naturally prone to health issues")

    # 6th lord strength
    if is_planet_strong(h6_lord, planets, houses, strengths):
        score -= 2  # Strong 6th lord means strong disease potential
        analysis.append(f"6th lord {h6_lord} is strong — health risks are higher")
    elif is_planet_weak(h6_lord, planets, houses, strengths):
        score += 2
        analysis.append(f"6th lord {h6_lord} is weak — health risks are lower")

    return {"score": max(0, min(15, score)), "max": 15, "module": "6th House & Lord", "analysis": analysis}

def _mod_8th_house(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 2: 8th House & Lord Analysis (max 10). Higher = better longevity."""
    score = 6
    analysis: List[str] = []
    h8_sign = get_sign_of_house(8, houses)
    h8_lord = SIGN_LORDS.get(h8_sign, "")
    h8_lord_house = get_planet_house(h8_lord, planets, houses) if h8_lord else 8
    occupants = get_planets_in_house(8, planets, houses)

    malefics_in_8 = [p for p in occupants if p in NATURAL_MALEFICS]
    benefics_in_8 = [p for p in occupants if p in NATURAL_BENEFICS]

    if benefics_in_8:
        score += min(2, len(benefics_in_8))
        analysis.append(f"Supportive planet(s) in house 8 ({', '.join(benefics_in_8)}) — helps protect long life")

    if malefics_in_8:
        score -= min(3, len(malefics_in_8) * 2)
        analysis.append(f"Tough planet(s) in house 8 ({', '.join(malefics_in_8)}) — long-term health risks")

    # --- Aspect analysis on H8 ---
    ben_asp_8 = benefics_aspecting_house(8, planets, houses)
    mal_asp_8 = malefics_aspecting_house(8, planets, houses)
    if ben_asp_8:
        score += 1
        analysis.append(f"Supportive planet influence on house 8 ({', '.join(ben_asp_8)}) — helps protect long life")
    if mal_asp_8:
        score -= 1
        analysis.append(f"Tough planet influence on house 8 ({', '.join(mal_asp_8)}) — adds ongoing health pressure")

    if is_planet_strong(h8_lord, planets, houses, strengths):
        score += 2
        analysis.append(f"8th lord {h8_lord} strong — good longevity potential")

    if h8_lord_house in KENDRA or h8_lord_house in TRIKONA:
        score -= 2
        analysis.append(f"8th lord {h8_lord} in H{h8_lord_house} — health disruptions from long-term conditions possible")

    return {"score": max(0, min(10, score)), "max": 10, "module": "8th House & Lord", "analysis": analysis}

def _mod_lagna(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 3: Lagna & Lagna Lord (max 15). Constitution/vitality."""
    score = 8
    analysis: List[str] = []
    lagna_sign = get_sign_of_house(1, houses)
    lagna_lord = SIGN_LORDS.get(lagna_sign, "")
    ll_house = get_planet_house(lagna_lord, planets, houses) if lagna_lord else 1
    occupants_h1 = get_planets_in_house(1, planets, houses)

    # Lagna lord strength
    if is_planet_strong(lagna_lord, planets, houses, strengths):
        score += 4
        analysis.append(f"Lagna lord {lagna_lord} is strong — strong physical body")
    elif is_planet_weak(lagna_lord, planets, houses, strengths):
        score -= 4
        analysis.append(f"Lagna lord {lagna_lord} is weak — weaker physical body")

    # Lagna lord placement
    if ll_house in KENDRA or ll_house in TRIKONA:
        score += 2
        analysis.append(f"Lagna lord in favorable house H{ll_house} — good physical energy")
    elif ll_house in DUSTHANA:
        score -= 3
        analysis.append(f"Lagna lord in difficult house H{ll_house} — health vulnerabilities possible")

    # Benefics aspecting/in Lagna
    benefics_h1 = [p for p in occupants_h1 if p in NATURAL_BENEFICS]
    malefics_h1 = [p for p in occupants_h1 if p in NATURAL_MALEFICS]
    if benefics_h1:
        score += min(2, len(benefics_h1))
        analysis.append(f"Supportive planet(s) in Lagna: {', '.join(benefics_h1)} — supports good health")
    if malefics_h1:
        score -= min(3, len(malefics_h1))
        analysis.append(f"Tough planet(s) in Lagna: {', '.join(malefics_h1)} — adds physical strain")

    # --- Aspect analysis on Lagna ---
    ben_asp_1 = benefics_aspecting_house(1, planets, houses)
    mal_asp_1 = malefics_aspecting_house(1, planets, houses)
    if ben_asp_1:
        score += min(2, len(ben_asp_1))
        analysis.append(f"Supportive planet influence on Lagna ({', '.join(ben_asp_1)}) — boosts physical energy")
    if mal_asp_1:
        score -= min(2, len(mal_asp_1))
        analysis.append(f"Tough planet influence on Lagna ({', '.join(mal_asp_1)}) — adds physical strain")

    # --- Functional nature of Lagna lord ---
    fn = classify_functional_nature(lagna_lord, houses) if lagna_lord else ""
    if fn == "yogakaraka":
        score += 1
        analysis.append(f"Lagna lord {lagna_lord} is a highly beneficial planet — very strong physical energy")

    return {"score": max(0, min(15, score)), "max": 15, "module": "Lagna & Lagna Lord", "analysis": analysis}

def _mod_moon(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 4: Moon Analysis — mental health (max 10)."""
    score = 6
    analysis: List[str] = []
    moon_house = get_planet_house("Moon", planets, houses)

    if is_planet_strong("Moon", planets, houses, strengths):
        score += 3
        analysis.append("Strong Moon — good mental health and emotional stability")
    elif is_planet_weak("Moon", planets, houses, strengths):
        score -= 3
        analysis.append("Weak Moon — may face mental health challenges such as anxiety or low mood")

    # Moon in dusthana
    if moon_house in DUSTHANA:
        score -= 2
        analysis.append(f"Moon in difficult house H{moon_house} — emotional ups and downs likely")

    # Rahu/Ketu conjunction with Moon (Grahan Yoga)
    rahu_house = get_planet_house("Rahu", planets, houses)
    ketu_house = get_planet_house("Ketu", planets, houses)
    if rahu_house == moon_house:
        score -= 2
        analysis.append("Moon-Rahu together (Grahan Yoga / Eclipse combination) — may cause restless mind, fears, or anxiety")
    if ketu_house == moon_house:
        score -= 2
        analysis.append("Moon-Ketu together — may feel emotionally distant or overly sensitive")

    # Kemadruma Yoga (Moon alone — no planets in 2nd/12th from Moon)
    if has_kemadruma_yoga(planets, houses):
        score -= 2
        analysis.append("Kemadruma Yoga (Isolated Moon) — may feel emotionally alone, mood swings possible")

    # Malefic drishti on Moon
    mal_asp_moon_h = malefics_aspecting_house(moon_house, planets, houses)
    # Filter out planets already conjunct Moon
    mal_asp_moon_h = [p for p in mal_asp_moon_h if get_planet_house(p, planets, houses) != moon_house]
    if mal_asp_moon_h:
        score -= 1
        analysis.append(f"Tough planet influence on Moon ({', '.join(mal_asp_moon_h)}) — adds mental stress")

    return {"score": max(0, min(10, score)), "max": 10, "module": "Moon (Mental Health)", "analysis": analysis}

def _mod_sun(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 5: Sun Analysis — vitality/prana (max 5)."""
    score = 3
    analysis: List[str] = []

    if is_planet_strong("Sun", planets, houses, strengths):
        score += 2
        analysis.append("Strong Sun — excellent vitality, strong immune system")
    elif is_planet_weak("Sun", planets, houses, strengths):
        score -= 2
        analysis.append("Weak Sun — low vitality, weakness in bones, eyes, or immune system")

    sun_house = get_planet_house("Sun", planets, houses)
    if sun_house in DUSTHANA:
        score -= 1
        analysis.append(f"Sun in difficult house H{sun_house} — physical energy may be low")

    # Combustion check — planets too close to Sun lose health significations
    for p_name in ["Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        if is_combust(p_name, planets):
            analysis.append(f"{p_name} too close to Sun (combust) — {PLANET_HEALTH.get(p_name, 'health')} related areas may be affected")

    return {"score": max(0, min(5, score)), "max": 5, "module": "Sun (Vitality)", "analysis": analysis}

def _mod_mars(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 6: Mars Analysis — physical energy (max 5)."""
    score = 3
    analysis: List[str] = []

    if is_planet_strong("Mars", planets, houses, strengths):
        score += 2
        analysis.append("Strong Mars — good physical energy, healthy blood flow, and quick recovery from surgery")
    elif is_planet_weak("Mars", planets, houses, strengths):
        score -= 2
        analysis.append("Weak Mars — low energy, possible blood issues, and higher chance of injuries")

    mars_house = get_planet_house("Mars", planets, houses)
    if mars_house in {6, 8}:
        score -= 1
        analysis.append(f"Mars in H{mars_house} — injury/surgery risk")

    return {"score": max(0, min(5, score)), "max": 5, "module": "Mars (Physical Energy)", "analysis": analysis}

def _mod_saturn(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Module 7: Saturn Analysis — chronic conditions (max 5)."""
    score = 3
    analysis: List[str] = []

    if is_planet_strong("Saturn", planets, houses, strengths):
        score += 1
        analysis.append("Strong Saturn — good health habits and ability to handle long-term health issues")
    elif is_planet_weak("Saturn", planets, houses, strengths):
        score -= 2
        analysis.append("Weak Saturn — may face long-term health issues like bone/joint problems or low mood")

    saturn_house = get_planet_house("Saturn", planets, houses)
    if saturn_house in {1, 6, 8}:
        score -= 1
        analysis.append(f"Saturn in H{saturn_house} — long-term health issues more likely")

    return {"score": max(0, min(5, score)), "max": 5, "module": "Saturn (Chronic Conditions)", "analysis": analysis}

def _mod_d6_validation(natal: Dict, d6: Dict) -> Dict[str, Any]:
    """Module 8: D6 Shashthamsha chart validation (max 10)."""
    score = 5
    analysis: List[str] = []

    if not d6 or not d6.get("planets"):
        analysis.append("D6 chart not available — skipping validation")
        return {"score": score, "max": 10, "module": "D6 Shashthamsha", "analysis": analysis}

    d6_planets = d6.get("planets", {})
    d6_houses = d6.get("houses", {})

    # Check Lagna lord of D6
    d6_h1_sign = (d6_houses.get("H1", {}).get("sign") or
                  d6_houses.get("H1", {}).get("rashi") or "Aries")
    d6_lagna_lord = SIGN_LORDS.get(d6_h1_sign, "")

    if d6_lagna_lord:
        d6_ll_house = get_planet_house(d6_lagna_lord, d6_planets, d6_houses)
        if d6_ll_house in KENDRA or d6_ll_house in TRIKONA:
            score += 3
            analysis.append(f"D6 Lagna lord {d6_lagna_lord} in favorable house H{d6_ll_house} — good ability to fight off illness")
        elif d6_ll_house in DUSTHANA:
            score -= 3
            analysis.append(f"D6 Lagna lord {d6_lagna_lord} in difficult house H{d6_ll_house} — more open to illness")

    # Count malefics in D6 Lagna
    d6_h1_malefics = count_malefics_in_house(1, d6_planets, d6_houses)
    if d6_h1_malefics >= 2:
        score -= 2
        analysis.append(f"Multiple malefics in D6 Lagna — health challenges indicated in D6")
    elif d6_h1_malefics == 0:
        score += 2
        analysis.append("No malefics in D6 Lagna — good health indicated in D6")

    return {"score": max(0, min(10, score)), "max": 10, "module": "D6 Shashthamsha", "analysis": analysis}

def _mod_d27_validation(natal: Dict, d27: Dict) -> Dict[str, Any]:
    """Module 9: D27 Bhamsha validation — strength/stamina (max 10)."""
    score = 5
    analysis: List[str] = []

    if not d27 or not d27.get("planets"):
        analysis.append("D27 chart not available — skipping validation")
        return {"score": score, "max": 10, "module": "D27 Bhamsha", "analysis": analysis}

    d27_planets = d27.get("planets", {})
    d27_houses = d27.get("houses", {})

    # Mars in D27 = physical vitality indicator
    mars_house_d27 = get_planet_house("Mars", d27_planets, d27_houses)
    if mars_house_d27 in KENDRA:
        score += 3
        analysis.append(f"Mars in D27 strong house H{mars_house_d27} — excellent physical stamina")
    elif mars_house_d27 in DUSTHANA:
        score -= 2
        analysis.append(f"Mars in D27 difficult house H{mars_house_d27} — lower physical stamina")

    # Benefics in D27 Lagna
    d27_h1_benefics = count_benefics_in_house(1, d27_planets, d27_houses)
    if d27_h1_benefics:
        score += 2
        analysis.append(f"Supportive planet(s) in D27 Lagna — good physical strength")

    return {"score": max(0, min(10, score)), "max": 10, "module": "D27 Bhamsha", "analysis": analysis}

def _mod_d30_validation(natal: Dict, d30: Dict) -> Dict[str, Any]:
    """Module 10: D30 Trimshamsha validation — misfortune/illness (max 15)."""
    score = 8
    analysis: List[str] = []

    if not d30 or not d30.get("planets"):
        analysis.append("D30 chart not available — skipping validation")
        return {"score": score, "max": 15, "module": "D30 Trimshamsha", "analysis": analysis}

    d30_planets = d30.get("planets", {})
    d30_houses = d30.get("houses", {})

    # D30 Lagna lord
    d30_h1_sign = (d30_houses.get("H1", {}).get("sign") or
                   d30_houses.get("H1", {}).get("rashi") or "Aries")
    d30_lagna_lord = SIGN_LORDS.get(d30_h1_sign, "")

    if d30_lagna_lord:
        d30_ll_house = get_planet_house(d30_lagna_lord, d30_planets, d30_houses)
        if d30_ll_house in KENDRA or d30_ll_house in TRIKONA:
            score += 4
            analysis.append(f"D30 Lagna lord {d30_lagna_lord} in favorable house H{d30_ll_house} — problems are reduced")
        elif d30_ll_house in DUSTHANA:
            score -= 4
            analysis.append(f"D30 Lagna lord {d30_lagna_lord} in difficult house H{d30_ll_house} — health issues and setbacks more active")

    # Malefics in D30 H6
    d30_h6_malefics = count_malefics_in_house(6, d30_planets, d30_houses)
    if d30_h6_malefics >= 2:
        score -= 3
        analysis.append("Many tough planets in D30 house 6 — confirms higher risk of illness")
    else:
        score += 2
        analysis.append("D30 house 6 not heavily affected — health issues are manageable")

    return {"score": max(0, min(15, score)), "max": 15, "module": "D30 Trimshamsha", "analysis": analysis}

# ---------------------------------------------------------------------------
# Vulnerable body areas
# ---------------------------------------------------------------------------

def _compute_vulnerable_areas(planets: Dict, houses: Dict, strengths: Dict) -> List[Dict[str, str]]:
    """Identify body areas vulnerable to health issues."""
    areas: List[Dict[str, str]] = []

    # H6 sign = primary disease area
    h6_sign = get_sign_of_house(6, houses)
    areas.append({
        "source": "6th House Sign",
        "sign": h6_sign,
        "body_area": SIGN_BODY_PARTS.get(h6_sign, "Unknown"),
        "reason": "Main house of illness and health challenges",
    })

    # H8 sign = chronic illness area
    h8_sign = get_sign_of_house(8, houses)
    areas.append({
        "source": "8th House Sign",
        "sign": h8_sign,
        "body_area": SIGN_BODY_PARTS.get(h8_sign, "Unknown"),
        "reason": "House of long-term health and lifespan",
    })

    # Weak planets → vulnerable areas based on their sign placement
    for pname in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        if is_planet_weak(pname, planets, houses, strengths):
            p = planets.get(pname, {})
            p_sign = p.get("sign") or p.get("rashi") or ""
            if p_sign:
                areas.append({
                    "source": f"Weak {pname}",
                    "sign": p_sign,
                    "body_area": SIGN_BODY_PARTS.get(p_sign, "Unknown"),
                    "reason": f"{pname} is weak — may affect {PLANET_HEALTH.get(pname, '')}",
                })

    return areas

# ---------------------------------------------------------------------------
# Health yogas
# ---------------------------------------------------------------------------

def _detect_health_yogas(planets: Dict, houses: Dict, strengths: Dict) -> List[Dict[str, Any]]:
    """Detect health-related yogas."""
    yogas: List[Dict[str, Any]] = []

    # Grahan Yoga (Moon-Rahu or Moon-Ketu conjunction)
    moon_h = get_planet_house("Moon", planets, houses)
    rahu_h = get_planet_house("Rahu", planets, houses)
    ketu_h = get_planet_house("Ketu", planets, houses)
    if moon_h == rahu_h:
        yogas.append({"name": "Grahan Yoga (Moon-Rahu)", "type": "negative",
                       "effect": "May cause mental restlessness, fears, or anxiety"})
    if moon_h == ketu_h:
        yogas.append({"name": "Grahan Yoga (Moon-Ketu)", "type": "negative",
                       "effect": "May cause emotional distance or stress-related physical symptoms"})

    # Vish Yoga (Moon-Saturn conjunction)
    saturn_h = get_planet_house("Saturn", planets, houses)
    if moon_h == saturn_h:
        yogas.append({"name": "Vish Yoga (Moon-Saturn)", "type": "negative",
                       "effect": "May cause low mood, emotional heaviness, or digestive problems"})

    # Angarak Yoga (Mars-Rahu conjunction)
    mars_h = get_planet_house("Mars", planets, houses)
    if mars_h == rahu_h:
        yogas.append({"name": "Angarak Yoga (Mars-Rahu)", "type": "negative",
                       "effect": "May cause blood issues, accidents, surgeries, or inflammation"})

    # Balarishta Yoga — Moon weak + malefics in Lagna/H8, child age health risk
    moon_weak = is_planet_weak("Moon", planets, houses, strengths)
    mal_in_1 = count_malefics_in_house(1, planets, houses)
    mal_in_8 = count_malefics_in_house(8, planets, houses)
    if moon_weak and (mal_in_1 >= 2 or mal_in_8 >= 2):
        yogas.append({"name": "Balarishta Yoga", "type": "negative",
                       "effect": "Health concerns possible in early childhood — extra care recommended in the first few years"})

    # Vrana Yoga — Mars in Lagna conjunct/aspected by malefics (wound/surgery yoga)
    if mars_h == 1:
        mal_asp_1 = malefics_aspecting_house(1, planets, houses)
        other_mal_in_1 = [p for p in get_planets_in_house(1, planets, houses)
                          if p in NATURAL_MALEFICS and p != "Mars"]
        if mal_asp_1 or other_mal_in_1:
            yogas.append({"name": "Vrana Yoga", "type": "negative",
                           "effect": "Higher chance of wounds, surgeries, or skin problems"})

    # Bandhana Yoga — Rahu + Saturn in Lagna/H6/H12 — confinement/hospitalization
    if rahu_h == saturn_h and rahu_h in {1, 6, 12}:
        yogas.append({"name": "Bandhana Yoga", "type": "negative",
                       "effect": "Risk of hospital stays or long-term treatment"})

    # Kemadruma Yoga check
    if has_kemadruma_yoga(planets, houses):
        yogas.append({"name": "Kemadruma Yoga", "type": "negative",
                       "effect": "May feel emotionally alone, health may fluctuate, less support during illness"})

    # Guru-Chandal Yoga (Jupiter-Rahu conjunction) — impacts healing
    jup_h = get_planet_house("Jupiter", planets, houses)
    if has_guru_chandal_yoga(planets, houses):
        yogas.append({"name": "Guru-Chandal Yoga", "type": "negative",
                       "effect": "May lead to poor health decisions, wrong diagnosis, or unsuitable treatments"})

    # Strong Lagna Lord + benefics in Lagna = Longevity Yoga
    lagna_sign = get_sign_of_house(1, houses)
    lagna_lord = SIGN_LORDS.get(lagna_sign, "")
    if (is_planet_strong(lagna_lord, planets, houses, strengths) and
            count_benefics_in_house(1, planets, houses) >= 1):
        yogas.append({"name": "Longevity Yoga", "type": "positive",
                       "effect": "Strong body, natural ability to fight illness, potential for long life"})

    # Jupiter in Kendra = good health protection
    if jup_h in KENDRA:
        yogas.append({"name": "Jupiter in Kendra", "type": "positive",
                       "effect": "Strong health protection, quick recovery from illness"})

    # Gajakesari Yoga — Jupiter in Kendra from Moon (mental + physical resilience)
    if has_gajakesari_yoga(planets, houses):
        yogas.append({"name": "Gajakesari Yoga", "type": "positive",
                       "effect": "Strong mind, good immunity, and ability to recover quickly"})

    # Viparita Raja Yoga — 6/8/12 lords in 6/8/12 (overcoming health adversity)
    if has_viparita_raja_yoga(planets, houses):
        yogas.append({"name": "Viparita Raja Yoga", "type": "positive",
                       "effect": "Ability to overcome serious health problems and grow stronger through challenges"})

    return yogas

# ---------------------------------------------------------------------------
# Ayurvedic Dosha analysis
# ---------------------------------------------------------------------------

def _compute_ayurvedic_dosha(planets: Dict, houses: Dict) -> Dict[str, Any]:
    """Determine Ayurvedic constitution (Vata/Pitta/Kapha) from Lagna and Moon signs."""
    dosha_scores: Dict[str, int] = {"Vata": 0, "Pitta": 0, "Kapha": 0}

    # Lagna sign element
    lagna_sign = get_sign_of_house(1, houses)
    lagna_dosha = ELEMENT_TO_DOSHA.get(SIGN_ELEMENT.get(lagna_sign, ""), "")
    if lagna_dosha:
        dosha_scores[lagna_dosha] += 3  # Lagna sign strongest weight

    # Moon sign element
    moon_sign = (planets.get("Moon", {}).get("sign") or
                 planets.get("Moon", {}).get("rashi") or "")
    moon_dosha = ELEMENT_TO_DOSHA.get(SIGN_ELEMENT.get(moon_sign, ""), "")
    if moon_dosha:
        dosha_scores[moon_dosha] += 2  # Moon sign second weight

    # Planets in Lagna contribute their element
    for pname in get_planets_in_house(1, planets, houses):
        p_sign = planets.get(pname, {}).get("sign") or planets.get(pname, {}).get("rashi") or ""
        p_dosha = ELEMENT_TO_DOSHA.get(SIGN_ELEMENT.get(p_sign, ""), "")
        if p_dosha:
            dosha_scores[p_dosha] += 1

    # Sun sign element (Agni relation)
    sun_sign = (planets.get("Sun", {}).get("sign") or
                planets.get("Sun", {}).get("rashi") or "")
    sun_dosha = ELEMENT_TO_DOSHA.get(SIGN_ELEMENT.get(sun_sign, ""), "")
    if sun_dosha:
        dosha_scores[sun_dosha] += 1

    primary = max(dosha_scores, key=dosha_scores.get)  # type: ignore[arg-type]
    total = sum(dosha_scores.values()) or 1

    return {
        "primary_dosha": primary,
        "dosha_scores": dosha_scores,
        "dosha_percentages": {k: round(v / total * 100) for k, v in dosha_scores.items()},
        "description": {
            "Vata": "Air type — may experience nerve issues, joint pain, anxiety, or dry skin",
            "Pitta": "Fire type — may experience inflammation, acidity, liver or skin issues, or quick temper",
            "Kapha": "Earth/Water type — may experience congestion, weight gain, blood sugar issues, or tiredness",
        }.get(primary, ""),
    }

# ---------------------------------------------------------------------------
# Maraka (death-inflicting houses) analysis
# ---------------------------------------------------------------------------

def _compute_maraka_analysis(planets: Dict, houses: Dict, strengths: Dict) -> Dict[str, Any]:
    """Analyze 2nd and 7th houses (Maraka Sthanas) for longevity."""
    analysis: List[str] = []
    risk_level = "low"
    risk_score = 0

    for mh in [2, 7]:
        sign = get_sign_of_house(mh, houses)
        lord = SIGN_LORDS.get(sign, "")
        lord_house = get_planet_house(lord, planets, houses) if lord else mh
        occupants = get_planets_in_house(mh, planets, houses)
        malefics = [p for p in occupants if p in NATURAL_MALEFICS]

        if malefics:
            risk_score += len(malefics)
            analysis.append(f"Tough planet(s) in Maraka H{mh}: {', '.join(malefics)} — may trigger critical health periods")

        if is_planet_strong(lord, planets, houses, strengths):
            risk_score += 1
            analysis.append(f"Maraka lord {lord} (H{mh}) is strong — more active during its planetary periods")

        if lord_house in {1, 6, 8}:
            risk_score += 1
            analysis.append(f"Maraka lord {lord} in H{lord_house} — placement that may affect health")

    if risk_score >= 4:
        risk_level = "high"
    elif risk_score >= 2:
        risk_level = "moderate"

    return {"risk_level": risk_level, "risk_score": risk_score, "analysis": analysis}

# ---------------------------------------------------------------------------
# Longevity classification (Alpa/Madhya/Deergha Ayu)
# ---------------------------------------------------------------------------

def _classify_longevity(
    planets: Dict, houses: Dict, strengths: Dict, total_score: int
) -> Dict[str, Any]:
    """Classical longevity classification based on Lagna/8th lord interaction."""
    lagna_sign = get_sign_of_house(1, houses)
    lagna_lord = SIGN_LORDS.get(lagna_sign, "")
    h8_sign = get_sign_of_house(8, houses)
    h8_lord = SIGN_LORDS.get(h8_sign, "")

    ll_strong = is_planet_strong(lagna_lord, planets, houses, strengths)
    h8l_strong = is_planet_strong(h8_lord, planets, houses, strengths)

    # Classical: both strong = Deergha, one strong = Madhya, both weak = Alpa
    if ll_strong and h8l_strong:
        base = "Deergha Ayu (Long Life)"
    elif ll_strong or h8l_strong:
        base = "Madhya Ayu (Medium Life)"
    else:
        base = "Alpa Ayu (shorter lifespan indicators — remedies recommended)"

    # Adjust by overall health score
    if total_score >= 70:
        classification = "Deergha Ayu (Long Life)"
    elif total_score >= 45:
        classification = "Madhya Ayu (Medium Life)"
    else:
        classification = base  # Trust classical when score is low

    return {
        "classification": classification,
        "lagna_lord_strong": ll_strong,
        "eighth_lord_strong": h8l_strong,
        "classical_basis": base,
    }

# ---------------------------------------------------------------------------
# Narrative generator
# ---------------------------------------------------------------------------

def _build_narrative(total_score: int, modules: List[Dict], vulnerable: List[Dict],
                     yogas: List[Dict]) -> Dict[str, Any]:
    """Build text narrative for LLM context."""
    strengths_list: List[str] = []
    challenges_list: List[str] = []

    for m in modules:
        pct = (m["score"] / m["max"] * 100) if m["max"] else 50
        for a in m.get("analysis", []):
            if pct >= 60:
                strengths_list.append(a)
            else:
                challenges_list.append(a)

    positive_yogas = [y["name"] for y in yogas if y["type"] == "positive"]
    negative_yogas = [y["name"] for y in yogas if y["type"] == "negative"]

    return {
        "strengths": strengths_list[:8],
        "challenges": challenges_list[:8],
        "positive_yogas": positive_yogas,
        "negative_yogas": negative_yogas,
        "top_vulnerable_areas": [v["body_area"] for v in vulnerable[:4]],
    }

# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_health_report(
    natal: Dict[str, Any],
    d6: Optional[Dict[str, Any]] = None,
    d27: Optional[Dict[str, Any]] = None,
    d30: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive Vedic health report.

    Parameters
    ----------
    natal : dict
        D1 chart document (must have "planets", "houses"; optionally "strengths").
    d6 : dict, optional
        D6 Shashthamsha chart.
    d27 : dict, optional
        D27 Bhamsha chart.
    d30 : dict, optional
        D30 Trimshamsha chart.

    Returns
    -------
    dict with score, label, modules, vulnerable_areas, health_yogas, narrative, llm_context.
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

    # Run all modules
    modules = [
        _mod_6th_house(planets, houses, strengths),
        _mod_8th_house(planets, houses, strengths),
        _mod_lagna(planets, houses, strengths),
        _mod_moon(planets, houses, strengths),
        _mod_sun(planets, houses, strengths),
        _mod_mars(planets, houses, strengths),
        _mod_saturn(planets, houses, strengths),
        _mod_d6_validation(natal, d6 or {}),
        _mod_d27_validation(natal, d27 or {}),
        _mod_d30_validation(natal, d30 or {}),
    ]

    total = sum(m["score"] for m in modules)
    total_max = sum(m["max"] for m in modules)  # 100

    # Label
    if total >= 80:
        label = "Excellent Health"
    elif total >= 65:
        label = "Good Health"
    elif total >= 50:
        label = "Moderate Health"
    elif total >= 35:
        label = "Below Average Health"
    else:
        label = "Health Challenges Indicated"

    vulnerable = _compute_vulnerable_areas(planets, houses, strengths)
    health_yogas = _detect_health_yogas(planets, houses, strengths)
    narrative = _build_narrative(total, modules, vulnerable, health_yogas)

    # --- New: Ayurvedic Dosha ---
    ayurvedic_dosha = _compute_ayurvedic_dosha(planets, houses)

    # --- New: Maraka (longevity) analysis ---
    maraka = _compute_maraka_analysis(planets, houses, strengths)

    # --- New: Longevity classification ---
    longevity = _classify_longevity(planets, houses, strengths, total)

    return {
        "report_type": "health",
        "score": total,
        "max_score": total_max,
        "label": label,
        "modules": modules,
        "vulnerable_areas": vulnerable,
        "health_yogas": health_yogas,
        "ayurvedic_dosha": ayurvedic_dosha,
        "maraka_analysis": maraka,
        "longevity": longevity,
        "narrative": narrative,
        "d_charts_used": {
            "D6": bool(d6 and d6.get("planets")),
            "D27": bool(d27 and d27.get("planets")),
            "D30": bool(d30 and d30.get("planets")),
        },
        "llm_context": {
            "score": total,
            "label": label,
            "top_modules": sorted(modules, key=lambda m: m["score"] / max(m["max"], 1))[:3],
            "vulnerable_areas": [v["body_area"] for v in vulnerable[:4]],
            "yogas": [y["name"] for y in health_yogas],
            "ayurvedic_dosha": ayurvedic_dosha.get("primary_dosha", ""),
            "longevity": longevity.get("classification", ""),
        },
    }
