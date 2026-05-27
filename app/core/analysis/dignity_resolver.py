"""
dignity_resolver.py
-------------------
Centralised Vedic dignity evaluation engine — the "astrologer brain".

Instead of treating debilitation as a raw -25 penalty, this module evaluates
every classical cancellation yoga, benefic protection, directional strength,
vargottama status, parivartana (mutual exchange), retrograde-debilitation
reversal, and combustion mitigation **before** arriving at an effective
strength modifier.

Classical sources:
  · BPHS (Brihat Parashara Hora Shastra) Ch. 3, 10, 28, 34
  · Jataka Parijata Ch. 7
  · Phaladeepika (Mantreswara) Ch. 2, 7
  · Saravali (Kalyana Varma) Ch. 5
  · B.V. Raman — *How to Judge a Horoscope*

Public API:
  resolve_planet_dignity(planet, natal, d9=None)  → DignityResult dict
  enrich_natal_with_dignity(natal, d9=None)       → mutates natal["dignity_resolved"]
  check_neech_bhanga_comprehensive(planet, natal, d9=None) → dict
  check_benefic_protection(planet, natal)   → dict
  check_parivartana(planet, natal)          → dict
  check_vargottama(planet, natal, d9)       → dict
  check_retro_debil_reversal(planet, natal) → dict
  check_dig_bala(planet, natal)             → dict
  check_combustion_mitigation(planet, natal)→ dict
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Set

from app.core.analysis.astrology_constants import (
    SIGN_LORDS, PLANET_OWN_SIGNS, PLANET_EXALTATION, PLANET_DEBILITATION,
    NATURAL_BENEFICS, NATURAL_MALEFICS, KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    PLANET_EXALT_DEGREES, PLANET_DEBIL_DEGREES, DIG_BALA_HOUSES,
    PLANET_FRIENDS, PLANET_ENEMIES,
    PLANET_DEBIL_SIGN_LORDS as NEECHA_SIGN_LORD,
    PLANET_EXALT_SIGN_LORDS as EXALT_SIGN_LORD
)
from app.core.analysis.astrology_helpers import (
    get_planet_data as _get_planet,
    get_house_no as _get_house_no,
    house_from as _house_from,
    get_planet_rashi as _planet_rashi,
    receives_aspect as _receives_aspect_from,
    is_conjunct as _is_conjunct,
    is_aspected_or_conjunct as _is_aspected_or_conjunct,
    get_strength as _planet_strength
)

logger = logging.getLogger(__name__)


# Temporary friendship house distances (BPHS Ch. 3 — Panchadhadi Maitri).
# Planets in houses 2,3,4,10,11,12 from another planet are temporary friends;
# houses 1,5,6,7,8,9 are temporary enemies.
_TEMP_FRIEND_OFFSETS = {2, 3, 4, 10, 11, 12}
_TEMP_ENEMY_OFFSETS  = {1, 5, 6, 7, 8, 9}





def _compute_compound_friendship(planet: str, sign_lord: str, natal: dict) -> str:
    """Panchadhadi Maitri — combine natural + temporary friendship.

    BPHS Ch. 3:  Vedic astrology uses compound (5-fold) relationship:
      natural_friend + temp_friend   → Adhimitra  (great friend)
      natural_friend + temp_enemy    → Sama       (neutral)
      neutral        + temp_friend   → Mitra      (friend)
      neutral        + temp_enemy    → Shatru     (enemy)
      natural_enemy  + temp_friend   → Sama       (neutral)
      natural_enemy  + temp_enemy    → Adhishatru (great enemy)

    Returns one of: 'great_friend','friend','neutral','enemy','great_enemy'
    """
    # --- natural relationship ---
    if planet in PLANET_FRIENDS.get(sign_lord, set()):
        natural = "friend"
    elif planet in PLANET_ENEMIES.get(sign_lord, set()):
        natural = "enemy"
    else:
        natural = "neutral"

    # --- temporary relationship (based on house distance) ---
    lord_h = _get_house_no(sign_lord, natal)
    planet_h = _get_house_no(planet, natal)
    if lord_h is None or planet_h is None:
        # Can't compute temp — fall back to natural only
        return {"friend": "friend", "enemy": "enemy"}.get(natural, "neutral")

    offset = _house_from(lord_h, planet_h)  # 1-based
    temp = "friend" if offset in _TEMP_FRIEND_OFFSETS else "enemy"

    # --- compound (5-fold) mapping ---
    _COMPOUND = {
        ("friend", "friend"): "great_friend",
        ("friend", "enemy"):  "neutral",
        ("neutral", "friend"): "friend",
        ("neutral", "enemy"):  "enemy",
        ("enemy",  "friend"): "neutral",
        ("enemy",  "enemy"):  "great_enemy",
    }
    return _COMPOUND.get((natural, temp), "neutral")


def _exalt_debil_degree_factor(planet: str, natal: dict) -> float:
    """Linear gradient based on exact exalt/debil degree proximity (BPHS Ch. 3).

    Returns a factor 0.0–1.0 where 1.0 = at exact pinnacle degree,
    0.0 = at sign boundary (30° away).
    """
    pd = _get_planet(planet, natal)
    lon = float(pd.get("longitude", 0) or 0)
    if pd.get("is_exalted"):
        peak = PLANET_EXALT_DEGREES.get(planet)
    elif pd.get("is_debilitated"):
        peak = PLANET_DEBIL_DEGREES.get(planet)
    else:
        return 1.0  # not exalted/debilitated — full base applies

    if peak is None:
        return 1.0

    diff = abs(lon - peak)
    if diff > 180:
        diff = 360 - diff
    # Max distance within a sign is 30° — clamp
    diff = min(diff, 30.0)
    return max(0.0, 1.0 - diff / 30.0)


def _raw_dignity(planet: str, natal: dict) -> str:
    """Return raw dignity: exalted/debilitated/own/friend/enemy/neutral."""
    pd = _get_planet(planet, natal)
    if pd.get("is_exalted"):
        return "exalted"
    if pd.get("is_debilitated"):
        return "debilitated"
    rashi = pd.get("rashi", "")
    if rashi in PLANET_OWN_SIGNS.get(planet, []):
        return "own"
    lord = SIGN_LORDS.get(rashi, "")
    if lord and lord != planet:
        # Use compound (Panchadhadi) friendship for more accurate dignity
        compound = _compute_compound_friendship(planet, lord, natal)
        if compound in ("great_friend", "friend"):
            return "friend"
        if compound in ("great_enemy", "enemy"):
            return "enemy"
    return "neutral"




# ═══════════════════════════════════════════════════════════════════════════════
# 1. Neech Bhanga Raja Yoga — comprehensive 11-condition check
# ═══════════════════════════════════════════════════════════════════════════════

def check_neech_bhanga_comprehensive(
    planet: str,
    natal: dict,
    d9: Optional[dict] = None,
) -> Dict[str, Any]:
    """Unified Neechabhanga Raja Yoga check — 11 classical conditions.

    Merges yoga_detector (5 cond.), loyalty._nbr (6 cond.), and adds 2 new from
    Jataka Parijata / Phaladeepika.

    Conditions (any ONE cancels debilitation):
      1.  Dispositor (neecha-sign lord) in kendra from Lagna
      2.  Dispositor in kendra from Moon
      3.  Exaltation-sign lord in kendra from Lagna
      4.  Exaltation-sign lord in kendra from Moon
      5.  Debilitated planet itself in kendra from Lagna
      6.  Debilitated planet itself in kendra from Moon
      7.  Debilitated planet conjunct its dispositor        (Saravali)
      8.  Debilitated planet aspected by its dispositor     (Saravali)
      9.  Debilitated planet aspected by exaltation lord    (BPHS)
     10.  Dispositor itself exalted or in own sign           (Jataka Parijata 7.1)
     11.  Debilitated planet in navamsa of its exalt sign    (Phaladeepika)

    Returns:
      {cancelled: bool, strength: 0-3, reasons: list, planet: str}
      strength: 0=not debilitated/not cancelled, 1=weakly cancelled (1 reason),
                2=moderately cancelled (2-3), 3=strongly cancelled (4+)
    """
    pd = _get_planet(planet, natal)
    if not pd.get("is_debilitated"):
        return {"cancelled": False, "strength": 0, "reasons": [], "planet": planet,
                "is_debilitated": False}

    dispositor = NEECHA_SIGN_LORD.get(planet, "")
    exalt_lord = EXALT_SIGN_LORD.get(planet, "")
    moon_h     = _get_house_no("Moon", natal)
    planet_h   = _get_house_no(planet, natal)
    reasons: List[str] = []

    # --- Conditions 1-4: dispositor / exalt lord in kendra from Lagna / Moon ---
    for lord, tag in [(dispositor, "dispositor"), (exalt_lord, "exalt_lord")]:
        if not lord:
            continue
        lord_h = _get_house_no(lord, natal)
        if lord_h is None:
            continue
        # From Lagna (H1 = house 1)
        if lord_h in KENDRA_HOUSES:
            reasons.append(f"{tag}_{lord}_kendra_from_lagna")
        # From Moon — skip tautological self-reference (Moon is always in
        # kendra from itself, so checking "Moon in kendra from Moon" is
        # meaningless and inflates NBR count).
        if lord != "Moon" and moon_h and _house_from(moon_h, lord_h) in KENDRA_HOUSES:
            reasons.append(f"{tag}_{lord}_kendra_from_moon")

    # --- Conditions 5-6: debilitated planet in kendra from Lagna / Moon ---
    if planet_h and planet_h in KENDRA_HOUSES:
        reasons.append(f"{planet}_in_kendra_from_lagna")
    # Skip self-reference: Moon debilitated "in kendra from Moon" is tautological
    if planet != "Moon" and moon_h and planet_h and _house_from(moon_h, planet_h) in KENDRA_HOUSES:
        reasons.append(f"{planet}_in_kendra_from_moon")

    # --- Condition 7: conjunct dispositor ---
    if dispositor and _is_conjunct(planet, dispositor, natal):
        reasons.append(f"{planet}_conjunct_dispositor_{dispositor}")

    # --- Condition 8: aspected by dispositor ---
    if dispositor and _receives_aspect_from(planet, dispositor, natal):
        reasons.append(f"{planet}_aspected_by_dispositor_{dispositor}")

    # --- Condition 9: aspected by exaltation lord ---
    if exalt_lord and exalt_lord != dispositor:
        if _receives_aspect_from(planet, exalt_lord, natal):
            reasons.append(f"{planet}_aspected_by_exalt_lord_{exalt_lord}")

    # --- Condition 10: dispositor exalted or in own sign (Jataka Parijata 7.1) ---
    if dispositor:
        disp_data = _get_planet(dispositor, natal)
        disp_rashi = disp_data.get("rashi", "")
        if disp_data.get("is_exalted"):
            reasons.append(f"dispositor_{dispositor}_is_exalted")
        elif disp_rashi in PLANET_OWN_SIGNS.get(dispositor, []):
            reasons.append(f"dispositor_{dispositor}_in_own_sign")

    # --- Condition 11: D9 navamsa of exaltation sign (Phaladeepika) ---
    if d9:
        d9_planets = (d9.get("planets") or {})
        d9_rashi = (d9_planets.get(planet) or {}).get("rashi", "")
        exalt_sign = PLANET_EXALTATION.get(planet, "")
        if d9_rashi and exalt_sign and d9_rashi == exalt_sign:
            reasons.append(f"{planet}_d9_in_exaltation_sign_{exalt_sign}")

    n = len(reasons)
    if n >= 4:
        strength = 3
    elif n >= 2:
        strength = 2
    elif n >= 1:
        strength = 1
    else:
        strength = 0

    return {
        "cancelled": n > 0,
        "strength": strength,
        "reasons": reasons,
        "planet": planet,
        "is_debilitated": True,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 2. Benefic protection — Jupiter/Venus/benefic aspect on weakened planet
# ═══════════════════════════════════════════════════════════════════════════════

def check_benefic_protection(planet: str, natal: dict) -> Dict[str, Any]:
    """Check if a planet receives benefic protection that mitigates weakness.

    BPHS Ch. 28: benefic aspects improve a planet's functional results.
    Jupiter's aspect (5th, 7th, 9th drishti) is the strongest purifier.

    Returns: {protected: bool, modifier: float, reasons: list}
    modifier: 0 to +12 strength points to ADD (offsets debilitation penalty)
    """
    reasons: List[str] = []
    modifier = 0.0

    # Jupiter aspect / conjunction — strongest protection
    if planet != "Jupiter" and _is_aspected_or_conjunct(planet, "Jupiter", natal):
        jup_str = _planet_strength("Jupiter", natal)
        if jup_str >= 60:
            modifier += 10
            reasons.append("Jupiter_strong_aspect_or_conjunction")
        else:
            modifier += 6
            reasons.append("Jupiter_aspect_or_conjunction")

    # Venus aspect on marriage-relevant planets (Moon, Mars, 7th lord relevant)
    if planet != "Venus" and planet in ("Moon", "Mars", "Sun", "Mercury"):
        if _is_aspected_or_conjunct(planet, "Venus", natal):
            modifier += 4
            reasons.append(f"Venus_aspect_on_{planet}")

    # Any natural benefic conjunct (excluding self)
    for benefic in ("Jupiter", "Venus", "Mercury", "Moon"):
        if benefic == planet:
            continue
        if _is_conjunct(planet, benefic, natal):
            # Only add if not already counted (Jupiter conj already counted above)
            tag = f"{benefic}_conjunct"
            if not any(benefic in r for r in reasons):
                modifier += 3
                reasons.append(tag)
                break  # only count one additional benefic conjunction

    # Strong dispositor (dispositor exalted/own)
    rashi = _planet_rashi(planet, natal)
    disp = SIGN_LORDS.get(rashi, "")
    if disp and disp != planet:
        disp_data = _get_planet(disp, natal)
        disp_rashi = disp_data.get("rashi", "")
        if disp_data.get("is_exalted"):
            modifier += 6
            reasons.append(f"dispositor_{disp}_exalted")
        elif disp_rashi in PLANET_OWN_SIGNS.get(disp, []):
            modifier += 4
            reasons.append(f"dispositor_{disp}_in_own_sign")
        elif _planet_strength(disp, natal) >= 65:
            modifier += 3
            reasons.append(f"dispositor_{disp}_strong")

    # Cap total modifier
    modifier = min(12.0, modifier)

    return {
        "protected": len(reasons) > 0,
        "modifier": modifier,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 3. Parivartana Yoga (mutual exchange)
# ═══════════════════════════════════════════════════════════════════════════════

def check_parivartana(planet: str, natal: dict) -> Dict[str, Any]:
    """Check if a planet participates in Parivartana Yoga (mutual sign exchange).

    Parivartana = Planet A is in a sign ruled by Planet B, AND Planet B is in
    a sign ruled by Planet A. Each planet effectively functions in its own sign
    despite being physically elsewhere.

    BPHS Ch. 28: exchange bestows strength equal to own-sign placement.
    If the exchange partner is strong → full mitigation of weakness.

    Returns: {exchange: bool, partner: str, modifier: float, reasons: list}
    """
    pd = _get_planet(planet, natal)
    rashi = pd.get("rashi", "")
    if not rashi:
        return {"exchange": False, "partner": "", "modifier": 0.0, "reasons": []}

    sign_lord = SIGN_LORDS.get(rashi, "")
    if not sign_lord or sign_lord == planet:
        # Already in own sign — no exchange needed
        return {"exchange": False, "partner": "", "modifier": 0.0, "reasons": []}

    # Check if the sign lord is in one of planet's own signs
    partner_rashi = _planet_rashi(sign_lord, natal)
    planet_owns = PLANET_OWN_SIGNS.get(planet, [])

    if partner_rashi and partner_rashi in planet_owns:
        # Mutual exchange confirmed!
        partner_str = _planet_strength(sign_lord, natal)
        partner_data = _get_planet(sign_lord, natal)

        if partner_data.get("is_exalted") or partner_str >= 70:
            mod = 12.0
            reasons = [f"parivartana_{planet}_{sign_lord}_strong_partner"]
        elif partner_str >= 50:
            mod = 8.0
            reasons = [f"parivartana_{planet}_{sign_lord}_average_partner"]
        else:
            mod = 5.0
            reasons = [f"parivartana_{planet}_{sign_lord}_weak_partner"]

        # Determine if it's a Maha (kendra/trine), Khala (dusthana), or Dainya yoga
        planet_h = _get_house_no(planet, natal)
        partner_h = _get_house_no(sign_lord, natal)
        if planet_h in DUSTHANA_HOUSES or partner_h in DUSTHANA_HOUSES:
            # Dainya Parivartana — exchange involving dusthana is less beneficial
            mod = max(2.0, mod * 0.5)
            reasons.append("dainya_parivartana_dusthana_involved")
        elif planet_h in (KENDRA_HOUSES | TRINE_HOUSES) and partner_h in (KENDRA_HOUSES | TRINE_HOUSES):
            # Maha Parivartana — best type
            mod = min(15.0, mod + 3.0)
            reasons.append("maha_parivartana_kendra_trine")

        return {"exchange": True, "partner": sign_lord, "modifier": mod, "reasons": reasons}

    return {"exchange": False, "partner": "", "modifier": 0.0, "reasons": []}


# ═══════════════════════════════════════════════════════════════════════════════
# 4. Vargottama (same sign in D1 and D9)
# ═══════════════════════════════════════════════════════════════════════════════

def check_vargottama(
    planet: str,
    natal: dict,
    d9: Optional[dict] = None,
) -> Dict[str, Any]:
    """Check Vargottama status (planet in same rashi in D1 and D9).

    Vargottama doubles a planet's effective strength as it occupies the same
    sign in both the birth chart and navamsa (BPHS Ch. 3).

    Special cases:
      - Vargottama AND exalted → exceptionally strong (+10)
      - Vargottama AND debilitated → still negative but less so (+4, not +8)
      - Vargottama AND own sign → very strong (+8)
      - Vargottama neutral → good boost (+6)

    Returns: {vargottama: bool, modifier: float, reasons: list}
    """
    if not d9:
        return {"vargottama": False, "modifier": 0.0, "reasons": []}

    d1_rashi = _planet_rashi(planet, natal)
    d9_rashi = ((d9.get("planets") or {}).get(planet) or {}).get("rashi", "")

    if not d1_rashi or not d9_rashi or d1_rashi != d9_rashi:
        return {"vargottama": False, "modifier": 0.0, "reasons": []}

    # Vargottama confirmed — modifier depends on base dignity
    pd = _get_planet(planet, natal)
    if pd.get("is_exalted"):
        modifier = 10.0
        reasons = [f"{planet}_vargottama_exalted"]
    elif pd.get("is_debilitated"):
        modifier = 4.0  # Still helps but doesn't fully cancel debilitation
        reasons = [f"{planet}_vargottama_debilitated"]
    elif d1_rashi in PLANET_OWN_SIGNS.get(planet, []):
        modifier = 8.0
        reasons = [f"{planet}_vargottama_own_sign"]
    else:
        modifier = 6.0
        reasons = [f"{planet}_vargottama_neutral"]

    return {"vargottama": True, "modifier": modifier, "reasons": reasons}


# ═══════════════════════════════════════════════════════════════════════════════
# 5. Retrograde + Debilitated reversal
# ═══════════════════════════════════════════════════════════════════════════════

def check_retro_debil_reversal(planet: str, natal: dict) -> Dict[str, Any]:
    """Retrograde planet in debilitation acts as if exalted (BV Raman interpretation).

    Classical reasoning: a retrograde planet reverses its motion → symbolically
    reverses its dignity. A debilitated retrograde planet gains effective
    strength comparable to exaltation.

    This is one of the most powerful cancellation rules in practice.
    Applied conservatively here: +18 modifier (not full +25 → +25 = +50 swing).

    Returns: {reversed: bool, modifier: float, reasons: list}
    """
    pd = _get_planet(planet, natal)
    if not pd.get("is_debilitated") or not pd.get("retro"):
        return {"reversed": False, "modifier": 0.0, "reasons": []}

    return {
        "reversed": True,
        "modifier": 18.0,
        "reasons": [f"{planet}_retrograde_debilitated_reversal"],
    }


def check_retro_chesta_bala(planet: str, natal: dict) -> Dict[str, Any]:
    """Chesta Bala — ANY retrograde planet gains motional strength (BPHS Ch. 27).

    BPHS explicitly states that retrograde planets possess Chesta Bala (motional
    strength) close to their maximum because they are nearest to Earth and
    appear brightest. This applies universally, not just to debilitated planets.

    - Retrograde + exalted   → +5 (already strong, small bonus)
    - Retrograde + own sign  → +6
    - Retrograde + friend    → +8
    - Retrograde + neutral   → +10 (maximal Chesta Bala compensation)
    - Retrograde + enemy     → +10
    - Retrograde + debilitated → handled by check_retro_debil_reversal instead

    Luminaries (Sun, Moon) and nodes (Rahu, Ketu) are excluded — they don't
    go retrograde astronomically (Rahu/Ketu are always retrograde by convention,
    which is different from true Chesta Bala).

    Returns: {has_chesta_bala: bool, modifier: float, reasons: list}
    """
    _EXCLUDES = {"Sun", "Moon", "Rahu", "Ketu"}
    if planet in _EXCLUDES:
        return {"has_chesta_bala": False, "modifier": 0.0, "reasons": []}

    pd = _get_planet(planet, natal)
    if not pd.get("retro"):
        return {"has_chesta_bala": False, "modifier": 0.0, "reasons": []}

    # Debilitated retro is handled by check_retro_debil_reversal — skip here
    if pd.get("is_debilitated"):
        return {"has_chesta_bala": False, "modifier": 0.0, "reasons": []}

    raw = _raw_dignity(planet, natal)
    _CHESTA_MOD = {
        "exalted": 5.0,
        "own":     6.0,
        "friend":  8.0,
        "neutral": 10.0,
        "enemy":   10.0,
    }
    mod = _CHESTA_MOD.get(raw, 8.0)
    return {
        "has_chesta_bala": True,
        "modifier": mod,
        "reasons": [f"{planet}_retrograde_chesta_bala_{raw}"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Dig Bala (directional strength)
# ═══════════════════════════════════════════════════════════════════════════════

def check_dig_bala(planet: str, natal: dict) -> Dict[str, Any]:
    """Classical Dig Bala: planet in its optimal house gains directional strength.

    BPHS Ch. 3: Jupiter/Mercury strong in H1, Sun/Mars in H10, Moon/Venus in H4,
    Saturn in H7.

    Returns: {dig_bala: float, reasons: list}
    """
    optimal_h = DIG_BALA_HOUSES.get(planet)
    if optimal_h is None:
        return {"dig_bala": 0.0, "reasons": []}

    planet_h = _get_house_no(planet, natal)
    if planet_h is None:
        return {"dig_bala": 0.0, "reasons": []}

    if planet_h == optimal_h:
        return {
            "dig_bala": 8.0,
            "reasons": [f"{planet}_dig_bala_H{optimal_h}"],
        }

    # Opposite house gets -4 (weakest directional strength)
    opposite_h = ((optimal_h - 1 + 6) % 12) + 1
    if planet_h == opposite_h:
        return {
            "dig_bala": -4.0,
            "reasons": [f"{planet}_weak_dig_bala_H{planet_h}"],
        }

    return {"dig_bala": 0.0, "reasons": []}


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Combustion mitigation
# ═══════════════════════════════════════════════════════════════════════════════

def check_combustion_mitigation(planet: str, natal: dict) -> Dict[str, Any]:
    """Mitigate combustion penalty based on dignity and benefic aspects.

    Rules:
      - Combust but in own sign → severity × 0.50 (own-sign planets resist)
      - Combust but exalted   → severity × 0.25 (exaltation nearly cancels)
      - Combust + Jupiter aspect → severity × 0.60
      - Combust + retrograde  → severity × 0.70 (retro fights Sun's influence)

    Returns: {original_severity: float, mitigated_severity: float, multiplier: float, reasons: list}
    """
    pd = _get_planet(planet, natal)
    severity = float(pd.get("combust_severity", 0.0))
    is_combust = severity > 0 or pd.get("is_combust", pd.get("combust", False))

    if not is_combust:
        return {"original_severity": 0.0, "mitigated_severity": 0.0,
                "multiplier": 1.0, "reasons": []}

    if severity <= 0:
        severity = 0.5  # fallback for old data without severity

    multiplier = 1.0
    reasons: List[str] = []
    rashi = pd.get("rashi", "")

    # Exalted → strong resistance
    if pd.get("is_exalted"):
        multiplier *= 0.25
        reasons.append(f"{planet}_combust_but_exalted")
    # Own sign → moderate resistance
    elif rashi in PLANET_OWN_SIGNS.get(planet, []):
        multiplier *= 0.50
        reasons.append(f"{planet}_combust_but_own_sign")

    # Planet in Sun's own sign (Leo) — "guest of the combustor" (Jataka Parijata Ch.2)
    # The combustor hosts the planet → reduced harm.  Stacks multiplicatively.
    if rashi == "Leo" and rashi not in PLANET_OWN_SIGNS.get(planet, []):
        multiplier *= 0.50
        reasons.append(f"{planet}_combust_in_Suns_own_sign")

    # Natural friend of Sun — Mars/Moon/Jupiter (BPHS friendship table)
    # Friends tolerate the Sun's heat better.
    _SUN_FRIENDS = {"Moon", "Mars", "Jupiter"}
    if planet in _SUN_FRIENDS and not pd.get("is_exalted"):
        multiplier *= 0.80
        reasons.append(f"{planet}_natural_friend_of_Sun")

    # Jupiter aspect mitigates
    if planet != "Jupiter" and _is_aspected_or_conjunct(planet, "Jupiter", natal):
        multiplier *= 0.60
        reasons.append(f"Jupiter_mitigates_{planet}_combustion")

    # Retrograde combust — partially resists
    if pd.get("retro"):
        multiplier *= 0.70
        reasons.append(f"{planet}_combust_retrograde_resistance")

    mitigated = severity * multiplier

    return {
        "original_severity": severity,
        "mitigated_severity": mitigated,
        "multiplier": round(multiplier, 3),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 8. Yoga Amplification — planets participating in classical yogas get boosted
# ═══════════════════════════════════════════════════════════════════════════════

# Moolatrikona ranges (longitude within sign, in degrees) — BPHS Ch. 3
# Format: planet → (sign, start_deg, end_deg)   (0° = sign start, 30° = sign end)
_MOOLATRIKONA: Dict[str, tuple] = {
    "Sun":     ("Leo",         0,  20),
    "Moon":    ("Taurus",      4,  20),
    "Mars":    ("Aries",       0,  12),
    "Mercury": ("Virgo",      16,  20),
    "Jupiter": ("Sagittarius",  0,  10),
    "Venus":   ("Libra",       0,  15),
    "Saturn":  ("Aquarius",     0,  20),
}


def check_moolatrikona(planet: str, natal: dict) -> Dict[str, Any]:
    """Check if a planet is in its Moolatrikona portion — stronger than own sign.

    BPHS Ch. 3, Jataka Parijata Ch. 2:
    Moolatrikona is a specific degree range within one of the planet's own signs
    where it functions at near-exaltation level.  It sits between own-sign and
    exaltation in the dignity hierarchy: exalted > moolatrikona > own > friend.

    Returns: {is_moolatrikona: bool, modifier: float, reasons: list}
    modifier: +3 extra on top of own-sign dignity (since own=+15, MT becomes ~+18)
    """
    mt_info = _MOOLATRIKONA.get(planet)
    if not mt_info:
        return {"is_moolatrikona": False, "modifier": 0.0, "reasons": []}

    pd = _get_planet(planet, natal)
    rashi = pd.get("rashi", "")
    mt_sign, mt_start, mt_end = mt_info

    if rashi != mt_sign:
        return {"is_moolatrikona": False, "modifier": 0.0, "reasons": []}

    # Check longitude is within the moolatrikona degree range
    lon = float(pd.get("longitude", 0) or 0)
    # Degree within sign = lon % 30
    deg_in_sign = lon % 30.0

    if mt_start <= deg_in_sign <= mt_end:
        return {
            "is_moolatrikona": True,
            "modifier": 3.0,
            "reasons": [f"{planet}_moolatrikona_in_{mt_sign}_{deg_in_sign:.1f}deg"],
        }

    return {"is_moolatrikona": False, "modifier": 0.0, "reasons": []}


def check_yoga_amplification(planet: str, natal: dict) -> Dict[str, Any]:
    """Check if a planet participates in classical yogas that amplify its strength.

    A real astrologer knows: a planet forming a major yoga is NOT just an average
    planet in that sign.  Yoga participation amplifies the planet's effective
    strength — it's functioning at a higher level due to the structural support
    of the yoga configuration.

    Yogas checked (from BPHS Ch. 36, Brihat Jataka Ch. 13, Saravali Ch. 25):

    1. **Gajakesari Yoga** — Jupiter in kendra (1/4/7/10) from Moon.
       · Jupiter AND Moon BOTH get amplified.
       · Moon becomes "elephant-strong" — emotional fortitude enhanced.
       · Jupiter's wisdom is channelled through the Moon's mind.
       [Saravali Ch. 25: "The native is renowned, wise, and prosperous"]

    2. **Pancha Mahapurusha Yogas** — planet in kendra in own/exalted sign:
       · Hamsa (Jupiter)  — righteous wisdom amplified
       · Malavya (Venus)  — romantic grace amplified
       · Ruchaka (Mars)   — warrior courage amplified
       · Bhadra (Mercury) — intellect amplified
       · Sasa (Saturn)    — discipline amplified
       [Brihat Jataka Ch. 13: "These five yogas produce great persons"]

    3. **Budhaditya Yoga** — Sun + Mercury in same sign/house.
       · Both Sun and Mercury get intellect boost.
       [BPHS Ch. 36: "Sun-Mercury conjunction sharpens intellect and dharma"]

    Returns: {amplified: bool, modifier: float, yogas: list[str], reasons: list[str]}
    """
    reasons: List[str] = []
    yogas_found: List[str] = []
    modifier = 0.0

    pd = _get_planet(planet, natal)
    planet_h = _get_house_no(planet, natal)
    rashi = pd.get("rashi", "")

    if planet_h is None:
        return {"amplified": False, "modifier": 0.0, "yogas": [], "reasons": []}

    # ── 1. Gajakesari Yoga ─────────────────────────────────────────────
    # Jupiter in kendra from Moon → amplifies BOTH Jupiter AND Moon
    if planet in ("Moon", "Jupiter"):
        moon_h = _get_house_no("Moon", natal)
        jup_h  = _get_house_no("Jupiter", natal)
        if moon_h is not None and jup_h is not None:
            # house_from gives 1-based count from moon to jupiter
            dist = _house_from(moon_h, jup_h)
            if dist in KENDRA_HOUSES:
                yogas_found.append("Gajakesari")
                if planet == "Moon":
                    # Moon gets amplified — "elephant-strong" emotional fortitude
                    # Stronger boost if Jupiter itself is strong
                    jup_str = _planet_strength("Jupiter", natal)
                    jup_data = _get_planet("Jupiter", natal)
                    if jup_data.get("is_exalted") or jup_str >= 65:
                        modifier += 8.0
                        reasons.append("Moon_Gajakesari_with_strong_Jupiter")
                    else:
                        modifier += 5.0
                        reasons.append("Moon_Gajakesari_yoga")
                else:
                    # Jupiter gets amplified by Moon connection
                    modifier += 4.0
                    reasons.append("Jupiter_Gajakesari_yoga")

    # ── 2. Pancha Mahapurusha Yogas ────────────────────────────────────
    # Planet in kendra in own or exalted sign
    _PMP_PLANETS = {"Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
    _PMP_NAMES = {
        "Mars": "Ruchaka", "Mercury": "Bhadra", "Jupiter": "Hamsa",
        "Venus": "Malavya", "Saturn": "Sasa",
    }
    if planet in _PMP_PLANETS and planet_h in KENDRA_HOUSES:
        if pd.get("is_exalted") or rashi in PLANET_OWN_SIGNS.get(planet, []):
            yoga_name = _PMP_NAMES[planet]
            yogas_found.append(yoga_name)
            # Exalted in kendra → strongest amplification
            if pd.get("is_exalted"):
                modifier += 6.0
                reasons.append(f"{planet}_{yoga_name}_yoga_exalted_kendra")
            else:
                modifier += 4.0
                reasons.append(f"{planet}_{yoga_name}_yoga_own_sign_kendra")

    # ── 3. Budhaditya Yoga ─────────────────────────────────────────────
    # Sun + Mercury in same house → both get intellect/dharma boost
    if planet in ("Sun", "Mercury"):
        other = "Mercury" if planet == "Sun" else "Sun"
        if _is_conjunct(planet, other, natal):
            yogas_found.append("Budhaditya")
            modifier += 3.0
            reasons.append(f"{planet}_Budhaditya_yoga")

    # ── 4. Chandra-Mangal Yoga ─────────────────────────────────────────
    # Moon + Mars conjunction → wealth-generating yoga (Saravali Ch. 25)
    # Both Moon and Mars benefit from this combination.
    if planet in ("Moon", "Mars"):
        if _is_conjunct("Moon", "Mars", natal):
            yogas_found.append("ChandraMangal")
            modifier += 4.0
            reasons.append(f"{planet}_ChandraMangal_yoga")

    # ── 5. Adhi Yoga ──────────────────────────────────────────────────
    # Jupiter/Venus/Mercury in houses 6, 7, or 8 from Moon (BPHS Ch. 36)
    # Creates a strong protective and auspicious combination.
    # Only beneficiaries: the planets forming the yoga.
    if planet in ("Jupiter", "Venus", "Mercury"):
        moon_h = _get_house_no("Moon", natal)
        if moon_h is not None:
            _adhi_planets_present = []
            for adhi_p in ("Jupiter", "Venus", "Mercury"):
                ap_h = _get_house_no(adhi_p, natal)
                if ap_h is not None:
                    dist_from_moon = _house_from(moon_h, ap_h)
                    if dist_from_moon in (6, 7, 8):
                        _adhi_planets_present.append(adhi_p)
            # Adhi Yoga requires at least 2 of the 3 benefics in H6/7/8 from Moon
            if len(_adhi_planets_present) >= 2 and planet in _adhi_planets_present:
                yogas_found.append("Adhi")
                modifier += 5.0
                reasons.append(f"{planet}_Adhi_yoga")

    # ── 6. Raja Yoga (general) ─────────────────────────────────────────
    # Kendra lord + Trikona lord conjunction or mutual aspect (BPHS Ch. 41)
    # If this planet is a kendra lord conjunct a trikona lord (or vice versa).
    if planet_h is not None:
        _ALL_SCORABLE = {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
        planet_own_signs = set(PLANET_OWN_SIGNS.get(planet, []))
        # Houses this planet lords
        planet_lordships = set()
        for sn, sl in SIGN_LORDS.items():
            if sl == planet:
                for hnum in range(1, 13):
                    # Whole-sign: sign at house cusp
                    hdata = (natal.get("houses") or {}).get(f"H{hnum}") or {}
                    if hdata.get("sign") == sn or hdata.get("rashi") == sn:
                        planet_lordships.add(hnum)
        is_kendra_lord = bool(planet_lordships & KENDRA_HOUSES)
        is_trikona_lord = bool(planet_lordships & TRINE_HOUSES)
        # Check if any conjunct planet has the complementary lordship
        for other_p in _ALL_SCORABLE:
            if other_p == planet:
                continue
            if not _is_conjunct(planet, other_p, natal):
                continue
            other_lordships = set()
            for sn, sl in SIGN_LORDS.items():
                if sl == other_p:
                    for hnum in range(1, 13):
                        hdata = (natal.get("houses") or {}).get(f"H{hnum}") or {}
                        if hdata.get("sign") == sn or hdata.get("rashi") == sn:
                            other_lordships.add(hnum)
            other_kendra = bool(other_lordships & KENDRA_HOUSES)
            other_trikona = bool(other_lordships & TRINE_HOUSES)
            if (is_kendra_lord and other_trikona) or (is_trikona_lord and other_kendra):
                yogas_found.append("RajaYoga")
                modifier += 5.0
                reasons.append(f"{planet}_RajaYoga_with_{other_p}")
                break  # count only once

    # Cap total yoga amplification (avoid runaway in rare multi-yoga charts)
    modifier = min(15.0, modifier)

    return {
        "amplified": len(yogas_found) > 0,
        "modifier": modifier,
        "yogas": yogas_found,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# B4. Pushkara Navamsa / Bhaga — auspicious D9 degrees
# ═══════════════════════════════════════════════════════════════════════════════

# Pushkara Navamsas per sign (navamsa positions 1-9 within each sign).
# BPHS / Jataka Parijata: certain navamsa positions are exceptionally
# auspicious — planets placed there gain fortitude comparable to vargottama.
# Map: rashi → set of navamsa indices (1-based) that are pushkara
_PUSHKARA_NAVAMSA: Dict[str, Set[int]] = {
    "Aries":       {7, 9},
    "Taurus":      {2, 4},
    "Gemini":      {6, 8},
    "Cancer":      {1, 3},
    "Leo":         {5, 7},
    "Virgo":       {2, 4},
    "Libra":       {7, 9},
    "Scorpio":     {2, 4},
    "Sagittarius": {6, 8},
    "Capricorn":   {1, 3},
    "Aquarius":    {5, 7},
    "Pisces":      {2, 4},
}


def check_pushkara_navamsa(
    planet: str, natal: dict, d9: Optional[dict] = None
) -> Dict[str, Any]:
    """Check if a planet occupies a Pushkara Navamsa — auspicious D9 division.

    BPHS Ch. 3, Jataka Parijata Ch. 2:
    Pushkara Navamsa positions confer nourishment and protection to a planet,
    similar to how rain nourishes crops. A planet in Pushkara Navamsa gains
    +4 effective strength.

    Returns: {is_pushkara: bool, modifier: float, reasons: list}
    """
    pd = _get_planet(planet, natal)
    rashi = pd.get("rashi", "")
    lon = float(pd.get("longitude", 0) or 0)
    if not rashi or rashi not in _PUSHKARA_NAVAMSA:
        return {"is_pushkara": False, "modifier": 0.0, "reasons": []}

    # Navamsa index within the sign: each navamsa spans 3°20' = 3.333°
    deg_in_sign = lon % 30.0
    nav_idx = int(deg_in_sign / 3.333) + 1
    nav_idx = min(nav_idx, 9)  # clamp

    if nav_idx in _PUSHKARA_NAVAMSA[rashi]:
        return {
            "is_pushkara": True,
            "modifier": 4.0,
            "reasons": [f"{planet}_Pushkara_Navamsa_{rashi}_nav{nav_idx}"],
        }
    return {"is_pushkara": False, "modifier": 0.0, "reasons": []}


# ═══════════════════════════════════════════════════════════════════════════════
# C. D9 Synergy & Lagna Lord Weight
# ═══════════════════════════════════════════════════════════════════════════════

def check_d9_strength_synergy(
    planet: str, natal: dict, d9: Optional[dict] = None
) -> Dict[str, Any]:
    """Evaluate planet's D9 (navamsa) placement for dignity reinforcement.

    Classical rule (BPHS Ch. 3, Phaladeepika Ch. 3):
    A planet exalted in D9 even if weak in D1 gains partial redemption.
    A planet debilitated in D9 even if strong in D1 loses some lustre.

    Also checks: Lagna lord gets +5 blanket weight as Lagna lord is the
    controller of the entire chart (BPHS Ch. 34).

    Returns: {d9_modifier: float, is_lagna_lord: bool, reasons: list}
    """
    modifier = 0.0
    reasons: List[str] = []

    # --- D9 dignity ---
    if d9:
        d9_planets = d9.get("planets") or {}
        d9_pd = d9_planets.get(planet) or {}
        d9_rashi = d9_pd.get("rashi", "")
        if d9_pd.get("is_exalted"):
            modifier += 5.0
            reasons.append(f"{planet}_exalted_in_D9")
        elif d9_pd.get("is_debilitated"):
            modifier -= 4.0
            reasons.append(f"{planet}_debilitated_in_D9")
        elif d9_rashi in PLANET_OWN_SIGNS.get(planet, []):
            modifier += 3.0
            reasons.append(f"{planet}_own_sign_in_D9")

    # --- Lagna lord weight ---
    # Identify Lagna lord from H1 sign
    h1_data = (natal.get("houses") or {}).get("H1") or {}
    h1_sign = h1_data.get("sign") or h1_data.get("rashi") or ""
    lagna_lord = SIGN_LORDS.get(h1_sign, "")
    is_lagna_lord = (planet == lagna_lord) and bool(lagna_lord)
    if is_lagna_lord:
        modifier += 5.0
        reasons.append(f"{planet}_is_Lagna_lord")

    return {
        "d9_modifier": round(modifier, 1),
        "is_lagna_lord": is_lagna_lord,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Master resolver — combines all checks into a single DignityResult
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_planet_dignity(
    planet: str,
    natal: dict,
    d9: Optional[dict] = None,
) -> Dict[str, Any]:
    """Master dignity resolver — the "astrologer brain" for a single planet.

    Evaluates all classical cancellation and dignity modification rules and
    returns a comprehensive DignityResult:

    {
      "planet":             str,
      "raw_dignity":        "exalted"|"debilitated"|"own"|"friend"|"enemy"|"neutral",
      "effective_dignity":  str  (after cancellations),
      "strength_modifier":  float (replaces raw ±25 in strength_calculator),
      "is_nbr":             bool (Neech Bhanga Raja Yoga applies),
      "nbr_strength":       int  (0-3 how many NBR conditions met),
      "is_vargottama":      bool,
      "is_exchange":        bool (Parivartana Yoga),
      "has_dig_bala":       bool,
      "is_protected":       bool (benefic protection),
      "is_retro_reversed":  bool (retrograde+debilitated reversal),
      "cancellations":      list[str] (all matched rule citations),
      "details": {
        "nbr": {...}, "protection": {...}, "parivartana": {...},
        "vargottama": {...}, "retro_reversal": {...},
        "dig_bala": {...}, "combustion": {...},
      }
    }
    """
    raw_dig = _raw_dignity(planet, natal)

    # Run all checks
    nbr_result      = check_neech_bhanga_comprehensive(planet, natal, d9)
    protect_result  = check_benefic_protection(planet, natal)
    pari_result     = check_parivartana(planet, natal)
    vargo_result    = check_vargottama(planet, natal, d9)
    retro_result    = check_retro_debil_reversal(planet, natal)
    chesta_result   = check_retro_chesta_bala(planet, natal)
    dig_result      = check_dig_bala(planet, natal)
    combust_result  = check_combustion_mitigation(planet, natal)
    yoga_result     = check_yoga_amplification(planet, natal)
    mt_result       = check_moolatrikona(planet, natal)
    pushkara_result = check_pushkara_navamsa(planet, natal, d9)
    d9_result       = check_d9_strength_synergy(planet, natal, d9)

    # --- Build the strength modifier ---
    # Start from the raw dignity score that strength_calculator currently applies,
    # A1: Apply exaltation/debilitation degree gradient (BPHS exact-degree rule).
    deg_factor = _exalt_debil_degree_factor(planet, natal)
    if raw_dig == "exalted":
        base_mod = 25.0 * deg_factor
    elif raw_dig == "debilitated":
        base_mod = -25.0 * deg_factor
    elif raw_dig == "own":
        base_mod = 15.0
    elif raw_dig == "friend":
        base_mod = 10.0
    elif raw_dig == "enemy":
        base_mod = -10.0
    else:
        base_mod = 0.0

    # A3: Compound friendship fine-tuning
    # Great-friend gets +3, great-enemy gets -3 atop the base
    rashi_for_cf = _planet_rashi(planet, natal)
    lord_for_cf = SIGN_LORDS.get(rashi_for_cf, "")
    if lord_for_cf and lord_for_cf != planet and raw_dig in ("friend", "enemy", "neutral"):
        compound = _compute_compound_friendship(planet, lord_for_cf, natal)
        if compound == "great_friend":
            base_mod += 3.0
        elif compound == "great_enemy":
            base_mod -= 3.0

    effective = raw_dig
    all_cancellations: List[str] = []

    # Apply NBR if debilitated
    if raw_dig == "debilitated" and nbr_result.get("cancelled"):
        nbr_s = nbr_result["strength"]  # 1-3
        # NBR converts -25 towards positive:
        #   strength 3 (4+ conditions): -25 → +5  (fully reversed, slight positive)
        #   strength 2 (2-3 conditions): -25 → -3  (mostly cancelled)
        #   strength 1 (1 condition):    -25 → -8  (partially cancelled)
        if nbr_s >= 3:
            base_mod = 5.0
            effective = "nbr_strong"
        elif nbr_s >= 2:
            base_mod = -3.0
            effective = "nbr_moderate"
        else:
            base_mod = -8.0
            effective = "nbr_weak"
        all_cancellations.extend(nbr_result["reasons"])

    # Apply retrograde+debilitated reversal (stacks with NBR partially)
    if retro_result.get("reversed"):
        if raw_dig == "debilitated":
            # If NBR already applied, retro adds more positive; if not, retro alone
            base_mod += retro_result["modifier"]
            base_mod = min(25.0, base_mod)  # can't exceed exaltation
            if base_mod > 0:
                effective = "retro_reversed_strong"
            all_cancellations.extend(retro_result["reasons"])

    # Parivartana (mutual exchange)
    if pari_result.get("exchange"):
        if raw_dig in ("debilitated", "enemy"):
            base_mod += pari_result["modifier"]
            base_mod = min(20.0, base_mod)
            effective = "exchange_mitigated"
        else:
            # Even non-debilitated planets benefit from exchange
            base_mod += min(pari_result["modifier"], 8.0)
        all_cancellations.extend(pari_result["reasons"])

    # Benefic protection (only if planet is weak — debilitated/enemy/combust)
    if raw_dig in ("debilitated", "enemy") and protect_result.get("protected"):
        # Protection adds to modifier, but cap the total boost
        prot_bonus = protect_result["modifier"]
        if raw_dig == "debilitated" and not nbr_result.get("cancelled"):
            # No NBR, but has benefic protection → partial mitigation
            base_mod += prot_bonus
            base_mod = min(0.0, base_mod)  # Still negative, but less severe
            if base_mod > -10.0:
                effective = "protected_weak"
        else:
            # NBR already applied; protection stacks mildly
            base_mod += min(prot_bonus * 0.5, 5.0)
        all_cancellations.extend(protect_result["reasons"])

    # Vargottama bonus (applies in all dignities)
    if vargo_result.get("vargottama"):
        base_mod += vargo_result["modifier"]
        all_cancellations.extend(vargo_result["reasons"])

    # Dig Bala
    dig_bala_v = dig_result.get("dig_bala", 0.0)
    if dig_bala_v != 0:
        base_mod += dig_bala_v
        all_cancellations.extend(dig_result["reasons"])

    # Combustion mitigation — adjusts effective combustion, not base_mod directly
    # (combustion is applied separately in strength_calculator; we provide adjusted severity)

    # A2: Chesta Bala — retrograde non-debilitated planets gain motional strength
    if chesta_result.get("has_chesta_bala"):
        base_mod += chesta_result["modifier"]
        all_cancellations.extend(chesta_result["reasons"])

    # Yoga Amplification — Gajakesari, Pancha Mahapurusha, Budhaditya,
    #   Chandra-Mangal, Adhi, Raja Yoga etc.
    if yoga_result.get("amplified"):
        base_mod += yoga_result["modifier"]
        all_cancellations.extend(yoga_result["reasons"])

    # Moolatrikona bonus (on top of own-sign, only if not debilitated/exalted)
    if mt_result.get("is_moolatrikona") and raw_dig == "own":
        base_mod += mt_result["modifier"]
        all_cancellations.extend(mt_result["reasons"])

    # B4: Pushkara Navamsa — auspicious D9 placement bonus
    if pushkara_result.get("is_pushkara"):
        base_mod += pushkara_result["modifier"]
        all_cancellations.extend(pushkara_result["reasons"])

    # C: D9 dignity synergy & Lagna lord weight
    d9_mod = d9_result.get("d9_modifier", 0.0)
    if d9_mod != 0:
        base_mod += d9_mod
        all_cancellations.extend(d9_result["reasons"])

    # Clamp final modifier
    base_mod = max(-25.0, min(45.0, base_mod))  # raised cap for yoga-amplified planets

    return {
        "planet": planet,
        "raw_dignity": raw_dig,
        "effective_dignity": effective,
        "strength_modifier": round(base_mod, 1),
        "is_nbr": nbr_result.get("cancelled", False),
        "nbr_strength": nbr_result.get("strength", 0),
        "is_vargottama": vargo_result.get("vargottama", False),
        "is_exchange": pari_result.get("exchange", False),
        "has_dig_bala": dig_bala_v > 0,
        "is_protected": protect_result.get("protected", False),
        "is_retro_reversed": retro_result.get("reversed", False),
        "has_chesta_bala": chesta_result.get("has_chesta_bala", False),
        "is_yoga_amplified": yoga_result.get("amplified", False),
        "yoga_names": yoga_result.get("yogas", []),
        "is_moolatrikona": mt_result.get("is_moolatrikona", False),
        "is_pushkara": pushkara_result.get("is_pushkara", False),
        "is_lagna_lord": d9_result.get("is_lagna_lord", False),
        "deg_factor": round(deg_factor, 3),
        "compound_friendship": compound if (lord_for_cf and lord_for_cf != planet and raw_dig in ("friend", "enemy", "neutral")) else None,
        "cancellations": all_cancellations,
        "details": {
            "nbr": nbr_result,
            "protection": protect_result,
            "parivartana": pari_result,
            "vargottama": vargo_result,
            "retro_reversal": retro_result,
            "chesta_bala": chesta_result,
            "dig_bala": dig_result,
            "combustion": combust_result,
            "yoga_amplification": yoga_result,
            "moolatrikona": mt_result,
            "pushkara_navamsa": pushkara_result,
            "d9_synergy": d9_result,
        },
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Batch enrichment — call once per chart, cached on natal dict
# ═══════════════════════════════════════════════════════════════════════════════

_ALL_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]

def enrich_natal_with_dignity(natal: dict, d9: Optional[dict] = None) -> None:
    """Resolve dignity for every planet and cache in natal['dignity_resolved'].

    Called once per chart by service layers before scoring. All downstream
    consumers can then fetch resolved dignity without recomputing:

        natal["dignity_resolved"]["Venus"]["is_nbr"]  → True/False
    """
    if natal.get("dignity_resolved"):
        return  # Already enriched — skip

    result: Dict[str, Dict[str, Any]] = {}
    for planet in _ALL_PLANETS:
        if planet in (natal.get("planets") or {}):
            result[planet] = resolve_planet_dignity(planet, natal, d9)
    natal["dignity_resolved"] = result


def get_resolved_dignity(planet: str, natal: dict) -> Dict[str, Any]:
    """Convenience accessor: get the resolved dignity for a planet.

    Returns empty dict if enrichment hasn't been run yet.
    """
    return (natal.get("dignity_resolved") or {}).get(planet, {})
