"""
affliction_resolver.py
----------------------
Centralised Vedic **affliction cancellation** engine — the second layer of
"astrologer brain" (the first being dignity_resolver.py for NBRY).

A real astrologer never treats an affliction in isolation.  When Mars conjuncts
Venus (-5 passion risk), the astrologer immediately checks:
  · Does Saturn aspect Mars?  → discipline controls passion → penalty halved
  · Does Jupiter aspect Venus? → wisdom moderates → penalty halved
  · Both present? → penalty fully cancelled

This module resolves these conditional cancellations for EVERY affliction type
found in the matching, marriage, and loyalty engines:

  1. Mars-Venus conjunction/aspect   → Saturn-on-Mars or Jupiter-on-Venus cancels
  2. Rahu on Venus                   → Jupiter-on-Venus cancels
  3. Rahu on Moon (Graha Yuddha)     → Jupiter-on-Moon cancels
  4. Rahu on Jupiter (Guru Chandal)  → Jupiter strong (own/exalt) cancels
  5. Mars-Rahu conjunction (Angarak) → Jupiter aspect on Mars/Rahu cancels
  6. Malefics in 7th house           → Jupiter aspect on 7th cancels
  7. Papakartari Yoga                → Jupiter/Venus aspect on hemmed house cancels
  8. Combust planets                 → Own/exalt sign, retrograde, or Jupiter aspect mitigates
  9. Ketu on Venus                   → Jupiter aspect on Venus mitigates
 10. Weak planet (str < 40)          → Benefic aspect provides partial protection
 11. Venus in H12 / H12 malefics    → Jupiter aspect mitigates hidden-affair risk

Classical sources:
  · BPHS Ch. 15, 16, 25, 34 — planetary aspects & protection
  · Phaladeepika Ch. 7 — yoga cancellation
  · Saravali Ch. 28, 34 — Rahu/Jupiter interaction
  · Jataka Parijata Ch. 8 — aspect-based cancellation
  · B.V. Raman — aspect-based affliction analysis

Public API:
  resolve_affliction(affliction_type, planet, natal, d9=None)   → AfflictionResult dict
  get_penalty_multiplier(affliction_type, planet, natal)        → float (0.0-1.0)
  check_protective_aspects(planet, natal)                       → dict
  check_house_protection(house_no, natal)                       → dict
  is_guru_chandal_cancelled(natal)                              → bool
  is_angarak_cancelled(natal)                                   → bool
  enrich_natal_with_afflictions(natal, d9=None)                 → mutates natal["afflictions_resolved"]
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from app.core.analysis.astrology_constants import (
    SIGN_LORDS, PLANET_OWN_SIGNS, PLANET_EXALTATION,
    NATURAL_BENEFICS, NATURAL_MALEFICS, KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES
)
from app.core.analysis.astrology_helpers import (
    get_planet_data as _get_planet,
    get_house_no as _get_house,
    get_strength as _get_strength,
    is_conjunct as _is_conjunct,
    receives_aspect as _receives_aspect,
    is_aspected_or_conjunct as _aspect_or_conjunct,
    is_planet_strong as _planet_strong,
    get_house_aspectors as _get_house_aspectors,
    get_planets_in_house_list as _get_planets_in_house
)

logger = logging.getLogger(__name__)



def _planet_in_own_or_exalt(planet: str, natal: dict) -> bool:
    """Planet is in own or exalted sign."""
    pdata = _get_planet(planet, natal)
    rashi = pdata.get("rashi") or ""
    return (
        bool(pdata.get("is_exalted"))
        or rashi in PLANET_OWN_SIGNS.get(planet, set())
    )


def _benefic_aspects_planet(planet: str, natal: dict) -> Dict[str, bool]:
    """Check which natural benefics aspect or conjunct a planet."""
    return {
        b: _aspect_or_conjunct(planet, b, natal)
        for b in ("Jupiter", "Venus", "Mercury", "Moon")
    }


def _benefic_aspects_house(house_no: int, natal: dict) -> Dict[str, bool]:
    """Check which natural benefics aspect the given house."""
    aspectors = _get_house_aspectors(house_no, natal)
    occupants = set(_get_planets_in_house(house_no, natal))
    present = aspectors | occupants  # aspect or occupation counts
    return {
        b: (b in present)
        for b in ("Jupiter", "Venus", "Mercury", "Moon")
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Protective Aspect Checks
# ═══════════════════════════════════════════════════════════════════════════════

def check_protective_aspects(planet: str, natal: dict) -> dict:
    """Evaluate all protective aspects on a planet.

    Returns:
        dict with:
            jupiter_protects: bool  — Jupiter aspects/conjuncts planet
            saturn_disciplines: bool — Saturn aspects/conjuncts planet
            benefic_count: int      — number of benefic aspects
            protectors: list[str]   — names of protecting planets
            protection_strength: str — "strong" / "moderate" / "weak" / "none"
    """
    jup = _aspect_or_conjunct(planet, "Jupiter", natal)
    sat = _aspect_or_conjunct(planet, "Saturn", natal)
    ven = _aspect_or_conjunct(planet, "Venus", natal) if planet != "Venus" else False
    mer = _aspect_or_conjunct(planet, "Mercury", natal) if planet != "Mercury" else False
    moo = _aspect_or_conjunct(planet, "Moon", natal) if planet != "Moon" else False

    protectors = []
    if jup: protectors.append("Jupiter")
    if sat: protectors.append("Saturn")
    if ven: protectors.append("Venus")
    if mer: protectors.append("Mercury")
    if moo: protectors.append("Moon")

    bcount = len(protectors)
    if bcount >= 2 and jup:
        strength = "strong"
    elif jup or (sat and bcount >= 2):
        strength = "moderate"
    elif bcount >= 1:
        strength = "weak"
    else:
        strength = "none"

    return {
        "jupiter_protects": jup,
        "saturn_disciplines": sat,
        "benefic_count": bcount,
        "protectors": protectors,
        "protection_strength": strength,
    }


def check_house_protection(house_no: int, natal: dict) -> dict:
    """Evaluate protective aspects on a house.

    BPHS Ch. 15: Jupiter's full aspect on a house purifies it;
    Venus aspect on 7th grants romantic harmony.

    Returns:
        dict with:
            jupiter_protects: bool
            venus_graces: bool
            benefic_aspects: list[str]
            lord_strong: bool        — house lord is strong
            protection_strength: str — "strong" / "moderate" / "weak" / "none"
    """
    baspects = _benefic_aspects_house(house_no, natal)
    jup = baspects.get("Jupiter", False)
    ven = baspects.get("Venus", False)

    # Check house lord strength
    hk = f"H{house_no}"
    hdata = (natal.get("houses") or {}).get(hk) or {}
    lord = hdata.get("lord") or ""
    lord_strong = _planet_strong(lord, natal) if lord else False

    benefic_list = [b for b, v in baspects.items() if v]
    bcount = len(benefic_list)

    if jup and (ven or lord_strong):
        strength = "strong"
    elif jup or (lord_strong and bcount >= 1):
        strength = "moderate"
    elif bcount >= 1 or lord_strong:
        strength = "weak"
    else:
        strength = "none"

    return {
        "jupiter_protects": jup,
        "venus_graces": ven,
        "benefic_aspects": benefic_list,
        "lord_strong": lord_strong,
        "protection_strength": strength,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Individual Affliction Resolvers
# ═══════════════════════════════════════════════════════════════════════════════


def resolve_mars_venus(natal: dict) -> dict:
    """Mars-Venus conjunction/aspect — passion dominates commitment.

    Cancellation conditions (BPHS Ch. 34, Saravali Ch. 28):
      1. Saturn aspects Mars → discipline controls passion
      2. Jupiter aspects Venus → wisdom moderates desire
      3. Both present → fully cancelled (ethical backbone intact)
      4. Mars in own/exalt sign → already disciplined (Mars is dignified)
      5. Venus in own/exalt sign → romantic values intact despite Mars contact

    Returns:
        dict with:
            afflicted: bool      — Mars-Venus conjunction/aspect exists
            cancelled: bool      — cancellation conditions met
            multiplier: float    — 0.0 (fully cancelled) to 1.0 (no cancellation)
            reasons: list[str]
    """
    conj = _is_conjunct("Mars", "Venus", natal)
    asp  = _receives_aspect("Venus", "Mars", natal) or _receives_aspect("Mars", "Venus", natal)
    afflicted = conj or asp
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0  # accumulate cancellation (1.0 = fully cancelled)

    # Saturn aspects/conjuncts Mars → discipline controls passion [BPHS Ch. 34]
    sat_on_mars = _aspect_or_conjunct("Mars", "Saturn", natal)
    if sat_on_mars:
        reasons.append("Saturn_aspects_Mars_discipline")
        mitigation += 0.50

    # Jupiter aspects/conjuncts Venus → wisdom protects romantic values [BPHS Ch. 16]
    jup_on_venus = _aspect_or_conjunct("Venus", "Jupiter", natal)
    if jup_on_venus:
        reasons.append("Jupiter_aspects_Venus_wisdom")
        mitigation += 0.50

    # Mars in own/exalted sign → dignified Mars is controlled aggression [Saravali]
    if _planet_in_own_or_exalt("Mars", natal):
        reasons.append("Mars_dignified_own_exalt")
        mitigation += 0.25

    # Venus in own/exalted sign → romantic values resilient [Phaladeepika]
    if _planet_in_own_or_exalt("Venus", natal):
        reasons.append("Venus_dignified_own_exalt")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_rahu_on_planet(target: str, natal: dict) -> dict:
    """Rahu afflicting a planet (Venus, Moon, Mars, Jupiter).

    Cancellation conditions:
      · Jupiter aspects target planet → Guru's grace cancels Rahu corruption
        [BPHS Ch. 25: "Jupiter's full drishti purifies any graha"]
      · Target planet in own/exalt sign → strong planet resists Rahu
        [Phaladeepika Ch. 7: "a dignified planet withstands nodal affliction"]
      · Rahu in a benefic sign → Rahu takes on the nature of the sign lord
        [Saravali Ch. 5: Rahu in Jupiter/Venus signs acts as benefic]
      · Special: If target = Jupiter (Guru Chandal), Jupiter own/exalt/strong cancels
        [BPHS Ch. 16: "Jupiter in sva-kshetra cancels Rahu's tamasic influence"]

    Returns:
        dict with: afflicted, cancelled, multiplier (0.0-1.0), reasons
    """
    conj = _is_conjunct(target, "Rahu", natal)
    asp  = _receives_aspect(target, "Rahu", natal)

    # E3: Also check nodal proximity — Rahu within 8° orb afflicts even
    # without strict conjunction/aspect (classical orb for nodes is wider)
    proximity_affliction = False
    if not conj and not asp:
        rahu_lon = float((_get_planet("Rahu", natal).get("longitude") or 0))
        target_lon = float((_get_planet(target, natal).get("longitude") or 0))
        diff = abs(rahu_lon - target_lon)
        if diff > 180:
            diff = 360 - diff
        if diff <= 8.0:
            proximity_affliction = True

    afflicted = conj or asp or proximity_affliction
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Proximity-only affliction is milder — start with 0.30 base mitigation
    if proximity_affliction and not conj and not asp:
        mitigation += 0.30
        reasons.append(f"Rahu_proximity_only_{target}_partial")

    # Jupiter aspects target → Guru's grace [BPHS Ch. 25]
    # (Skip if target IS Jupiter — handled separately via Guru Chandal)
    if target != "Jupiter":
        jup_protects = _aspect_or_conjunct(target, "Jupiter", natal)
        if jup_protects:
            reasons.append(f"Jupiter_aspects_{target}_guru_grace")
            mitigation += 0.60   # strong cancellation

    # Target in own/exalt → planet strong enough to resist Rahu [Phaladeepika]
    if _planet_in_own_or_exalt(target, natal):
        reasons.append(f"{target}_dignified_resists_Rahu")
        mitigation += 0.35

    # Rahu in benefic sign (Sagittarius, Pisces, Taurus, Cancer) → Rahu acts less malefic
    rahu_rashi = _get_planet("Rahu", natal).get("rashi") or ""
    _RAHU_BENEFIC_SIGNS = {"Sagittarius", "Pisces", "Taurus", "Cancer", "Libra"}
    if rahu_rashi in _RAHU_BENEFIC_SIGNS:
        reasons.append(f"Rahu_in_{rahu_rashi}_benefic_sign")
        mitigation += 0.20

    # Guru Chandal special: Jupiter strong → cancels [BPHS Ch. 16]
    if target == "Jupiter":
        if _planet_in_own_or_exalt("Jupiter", natal):
            reasons.append("Jupiter_own_exalt_cancels_Guru_Chandal")
            mitigation += 0.70
        elif _planet_strong("Jupiter", natal):
            reasons.append("Jupiter_strong_resists_Guru_Chandal")
            mitigation += 0.50

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_angarak(natal: dict) -> dict:
    """Mars-Rahu conjunction (Angarak Yoga) — explosive desire, impulsive action.

    Cancellation conditions [Saravali Ch. 28, BPHS Ch. 47]:
      · Jupiter aspects Mars or Rahu → wisdom moderates aggression
      · Saturn aspects Mars → discipline restrains explosiveness
      · Mars in own/exalted → channelled warrior energy, not chaotic
    """
    conj = _is_conjunct("Mars", "Rahu", natal)
    if not conj:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter aspects Mars or Rahu → calms Angarak [BPHS Ch. 47]
    jup_on_mars = _aspect_or_conjunct("Mars", "Jupiter", natal)
    jup_on_rahu = _aspect_or_conjunct("Rahu", "Jupiter", natal)
    if jup_on_mars or jup_on_rahu:
        reasons.append("Jupiter_aspects_Mars_or_Rahu_calms_Angarak")
        mitigation += 0.55

    # Saturn aspects Mars → discipline [Saravali]
    sat_on_mars = _aspect_or_conjunct("Mars", "Saturn", natal)
    if sat_on_mars:
        reasons.append("Saturn_aspects_Mars_discipline")
        mitigation += 0.35

    # Mars dignified → controlled aggression [Phaladeepika]
    if _planet_in_own_or_exalt("Mars", natal):
        reasons.append("Mars_dignified_channels_energy")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_ketu_on_planet(target: str, natal: dict) -> dict:
    """Ketu afflicting a planet — detachment, abnormal expression.

    Cancellation [Jataka Parijata Ch. 8]:
      · Jupiter aspects target → spiritual wisdom redirects Ketu's detachment
      · Target in own/exalt → planet's nature dominates Ketu's influence
      · Ketu in Scorpio (own sign) → Ketu channelled, not disruptive
    """
    conj = _is_conjunct(target, "Ketu", natal)
    asp  = _receives_aspect(target, "Ketu", natal)
    afflicted = conj or asp
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    jup_protects = _aspect_or_conjunct(target, "Jupiter", natal)
    if jup_protects:
        reasons.append(f"Jupiter_aspects_{target}_neutralises_Ketu")
        mitigation += 0.50

    if _planet_in_own_or_exalt(target, natal):
        reasons.append(f"{target}_dignified_overrides_Ketu")
        mitigation += 0.30

    ketu_rashi = _get_planet("Ketu", natal).get("rashi") or ""
    if ketu_rashi in ("Scorpio", "Sagittarius", "Pisces"):
        reasons.append(f"Ketu_in_{ketu_rashi}_spiritual_sign")
        mitigation += 0.20

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_malefics_in_house(house_no: int, natal: dict, d9: dict = None) -> dict:
    """Malefics occupying a house (esp. 7th) — affliction on house significations.

    Cancellation [BPHS Ch. 15, Phaladeepika Ch. 7]:
      · Jupiter aspects the house → purifies and protects
      · Venus aspects the house (for 7th house) → romantic harmony maintained
      · House lord strong in kendra/trine → lord compensates for occupant malefics
      · Benefic planet also in the house → counterbalances malefic presence
    """
    planets_in = _get_planets_in_house(house_no, natal)
    malefics_in = [p for p in planets_in if p in NATURAL_MALEFICS]
    if not malefics_in:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "malefics": [],
                "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    hp = check_house_protection(house_no, natal)

    # Jupiter aspects house → purification [BPHS Ch. 15]
    if hp["jupiter_protects"]:
        reasons.append(f"Jupiter_aspects_H{house_no}_purifies")
        mitigation += 0.50

    # Venus aspects house (especially for 7th) → romantic harmony
    if hp["venus_graces"] and house_no in (7, 2, 4):
        reasons.append(f"Venus_aspects_H{house_no}_harmony")
        mitigation += 0.25

    # House lord strong → compensates malefic occupation
    if hp["lord_strong"]:
        reasons.append(f"H{house_no}_lord_strong_compensates")
        mitigation += 0.30

    # Benefic also in the house → counterbalance
    benefics_in = [p for p in planets_in if p in NATURAL_BENEFICS]
    if benefics_in:
        reasons.append(f"Benefic_{'_'.join(benefics_in)}_in_H{house_no}_counterbalances")
        mitigation += 0.20

    # D9 house protection (if D9 available)
    if d9:
        d9_hp = check_house_protection(house_no, d9)
        if d9_hp["jupiter_protects"]:
            reasons.append(f"D9_Jupiter_aspects_H{house_no}")
            mitigation += 0.15

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "malefics": malefics_in,
        "reasons": reasons,
    }


def resolve_papakartari(house_no: int, natal: dict) -> dict:
    """Papakartari Yoga — house hemmed by malefics in adjacent houses.

    Cancellation [Phaladeepika Ch. 7]:
      · Jupiter aspects the hemmed house → purification
      · Benefic also occupying the house → internal protection
      · House lord in kendra/trine → structural compensation
    """
    prev_h = 12 if house_no == 1 else house_no - 1
    next_h = 1 if house_no == 12 else house_no + 1
    prev_planets = _get_planets_in_house(prev_h, natal)
    next_planets = _get_planets_in_house(next_h, natal)
    prev_mal = any(p in NATURAL_MALEFICS for p in prev_planets)
    next_mal = any(p in NATURAL_MALEFICS for p in next_planets)

    afflicted = prev_mal and next_mal
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    hp = check_house_protection(house_no, natal)
    if hp["jupiter_protects"]:
        reasons.append(f"Jupiter_aspects_H{house_no}_breaks_Papakartari")
        mitigation += 0.50

    benefics_in = [p for p in _get_planets_in_house(house_no, natal) if p in NATURAL_BENEFICS]
    if benefics_in:
        reasons.append(f"Benefic_in_H{house_no}_internal_shield")
        mitigation += 0.30

    if hp["lord_strong"]:
        reasons.append(f"H{house_no}_lord_strong")
        mitigation += 0.25

    # Venus in the hemmed house (for 7th house) → love energy persists
    if hp["venus_graces"] and house_no == 7:
        reasons.append("Venus_graces_H7_romance_persists")
        mitigation += 0.20

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_combustion(planet: str, natal: dict) -> dict:
    """Combust planet — too close to Sun, significations weakened.

    Mitigation [BPHS Ch. 3, Jataka Parijata Ch. 2, Saravali Ch. 3]:
      · Planet retrograde → classically debated; retro planet "resists" Sun
      · Planet in own/exalted sign → inherent dignity reduces combustion effect
      · Sun in own/exalted sign → dignified Sun is less aggressive (Saravali Ch. 3)
      · Jupiter aspects planet → Guru's protection moderates combustion
      · Strong planet (str >= 60) → numerical strength buffers the proximity effect
    """
    pdata = _get_planet(planet, natal)
    # Check if actually combust: need Sun proximity
    sun_data = _get_planet("Sun", natal)
    if not sun_data or not pdata:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    sun_lon = float(sun_data.get("longitude") or 0)
    p_lon   = float(pdata.get("longitude") or 0)
    diff = abs(p_lon - sun_lon)
    if diff > 180: diff = 360 - diff

    # Combustion orbs by planet (BPHS standard)
    _COMBUST_ORBS = {
        "Moon": 12, "Mars": 17, "Mercury": 14, "Jupiter": 11,
        "Venus": 10, "Saturn": 15,
    }
    orb = _COMBUST_ORBS.get(planet, 10)
    is_combust_flag = bool(pdata.get("is_combust")) or diff < orb

    if not is_combust_flag:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Retrograde → resists combustion [Jataka Parijata Ch. 2]
    if pdata.get("retro") or pdata.get("is_retrograde"):
        reasons.append(f"{planet}_retrograde_resists_combustion")
        mitigation += 0.40

    # Own/exalted sign → dignity fights combustion [BPHS Ch. 3]
    if _planet_in_own_or_exalt(planet, natal):
        reasons.append(f"{planet}_dignified_resists_combustion")
        mitigation += 0.35

    # Sun in own/exalted sign → dignified Sun is less aggressive [Saravali Ch. 3]
    # A "comfortable" Sun doesn't burn as harshly — combustion effect is softer.
    if _planet_in_own_or_exalt("Sun", natal):
        reasons.append("Sun_dignified_softens_combustion")
        mitigation += 0.25

    # Jupiter aspects → Guru's protection [BPHS Ch. 25]
    if _aspect_or_conjunct(planet, "Jupiter", natal):
        reasons.append(f"Jupiter_protects_{planet}_from_combustion")
        mitigation += 0.30

    # Strong planet → numerical buffer
    if _get_strength(planet, natal) >= 60:
        reasons.append(f"{planet}_strong_buffers_combustion")
        mitigation += 0.20

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_weak_planet(planet: str, natal: dict) -> dict:
    """Weak planet (strength < 40, not exalted) — significations diminished.

    Protection [BPHS general principles]:
      · Jupiter aspects planet → Guru protects weak planet
      · Planet in kendra from Moon → angular placement gives strength
      · Benefic aspects (2+) → collective support
      · Planet has dignity cancellation (NBRY) from dignity_resolver → not truly weak
    """
    pdata = _get_planet(planet, natal)
    s = _get_strength(planet, natal)
    if s >= 40 or pdata.get("is_exalted"):
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Check NBRY from dignity resolver (already handled elsewhere, but double-check)
    dr = (natal.get("dignity_resolved") or {}).get(planet) or {}
    if dr.get("is_nbr") or dr.get("is_vargottama") or dr.get("is_exchange"):
        return {
            "afflicted": True, "cancelled": True, "multiplier": 0.0,
            "reasons": [f"{planet}_dignity_cancellation_covers_weakness"],
        }

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter aspects → protection
    if _aspect_or_conjunct(planet, "Jupiter", natal):
        reasons.append(f"Jupiter_protects_weak_{planet}")
        mitigation += 0.40

    # Planet in kendra from Moon → angular strength
    p_house = _get_house(planet, natal)
    moon_house = _get_house("Moon", natal)
    if p_house is not None and moon_house is not None:
        diff = ((p_house - moon_house) % 12)
        if diff in (0, 3, 6, 9):  # kendra offsets
            reasons.append(f"{planet}_in_kendra_from_Moon")
            mitigation += 0.25

    # Multiple benefic aspects → collective support
    bprotection = check_protective_aspects(planet, natal)
    if bprotection["benefic_count"] >= 2:
        reasons.append(f"{planet}_multiple_benefic_aspects")
        mitigation += 0.30

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


def resolve_h12_temptation(natal: dict) -> dict:
    """Venus in H12 or multiple malefics in H12 — hidden-affair/temptation risk.

    Mitigation:
      · Jupiter aspects H12 → spiritual protection over secret instincts
      · Venus in own/exalt in H12 → Venus dignified, not corrupted by house
      · Saturn aspects H12 → discipline over hidden desires
    """
    h12_planets = _get_planets_in_house(12, natal)
    malefics_12 = [p for p in h12_planets if p in NATURAL_MALEFICS]
    venus_in_12 = "Venus" in h12_planets
    afflicted = venus_in_12 or len(malefics_12) >= 2
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    hp = check_house_protection(12, natal)
    if hp["jupiter_protects"]:
        reasons.append("Jupiter_aspects_H12_spiritual_protection")
        mitigation += 0.45

    if venus_in_12 and _planet_in_own_or_exalt("Venus", natal):
        reasons.append("Venus_dignified_in_H12")
        mitigation += 0.35

    sat_asp_12 = _aspect_or_conjunct("Venus", "Saturn", natal) if venus_in_12 else False
    if not sat_asp_12:
        # Check Saturn aspects H12 directly
        aspectors = _get_house_aspectors(12, natal)
        sat_asp_12 = "Saturn" in aspectors
    if sat_asp_12:
        reasons.append("Saturn_disciplines_H12")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Marana Karaka Sthana — planet in its "death-inflicting" house
# ═══════════════════════════════════════════════════════════════════════════════

# BPHS Ch. 47, Phaladeepika Ch. 8:
# Each planet has one house where its significations are severely weakened,
# as if the planet "dies" in that house.
_MARANA_KARAKA_STHANA: Dict[str, int] = {
    "Sun":     12,  # Sun in H12: loss of identity, hidden self
    "Moon":     8,  # Moon in H8: emotional turmoil, fear, anxiety
    "Mars":     7,  # Mars in H7: aggression in marriage, conflict with partner
    "Mercury":  7,  # Mercury in H7: communication issues in partnerships
    "Jupiter":  3,  # Jupiter in H3: wasted wisdom, guru energy in minor house
    "Venus":    6,  # Venus in H6: love through enemies/service, romance afflicted
    "Saturn":   1,  # Saturn in H1: heavy burden on self, health issues
}


def resolve_marana_karaka_sthana(planet: str, natal: dict) -> dict:
    """Marana Karaka Sthana — planet in its death-inflicting house.

    BPHS Ch. 47: "A planet in its MKS loses the strength to produce good
    results for its significations."

    Cancellation conditions:
      · Planet in own/exalted sign → dignity overrides house weakness [BPHS Ch. 3]
      · Jupiter aspects planet → Guru's protection softens the blow
      · Planet retrograde → retro planets resist MKS (Jataka Parijata)
      · Strong numerical strength (>= 65) → can power through placement

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    mks_house = _MARANA_KARAKA_STHANA.get(planet)
    if mks_house is None:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    p_house = _get_house(planet, natal)
    if p_house is None or p_house != mks_house:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Own/exalted sign → dignity overrides house weakness
    if _planet_in_own_or_exalt(planet, natal):
        reasons.append(f"{planet}_dignified_overrides_MKS")
        mitigation += 0.50

    # Jupiter aspects → Guru's protection
    if _aspect_or_conjunct(planet, "Jupiter", natal) and planet != "Jupiter":
        reasons.append(f"Jupiter_protects_{planet}_from_MKS")
        mitigation += 0.35

    # Retrograde → resists MKS
    pdata = _get_planet(planet, natal)
    if pdata.get("retro") or pdata.get("is_retrograde"):
        reasons.append(f"{planet}_retrograde_resists_MKS")
        mitigation += 0.25

    # Strong planet → powers through
    if _get_strength(planet, natal) >= 65:
        reasons.append(f"{planet}_strong_buffers_MKS")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "mks_house": mks_house,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Gandanta — planet at water/fire sign junction (existential weakness)
# ═══════════════════════════════════════════════════════════════════════════════

# Jataka Parijata Ch. 2, BPHS Ch. 3:
# Gandanta = last 3°20' of Cancer/Scorpio/Pisces or first 3°20' of Leo/Sagittarius/Aries
# These are the junctions between water and fire signs where planets are
# in a "drowning" state — their effectiveness is severely compromised.
_GANDANTA_SIGNS_END   = {"Cancer", "Scorpio", "Pisces"}      # last 3°20'
_GANDANTA_SIGNS_START = {"Leo", "Sagittarius", "Aries"}       # first 3°20'
_GANDANTA_ORB = 3.333  # 3°20' = 3.333°


def resolve_gandanta(planet: str, natal: dict) -> dict:
    """Gandanta affliction — planet at the water/fire sign junction.

    Jataka Parijata Ch. 2: "A planet at gandanta is like a person drowning —
    its significations become unstable and require exceptional support."

    Cancellation conditions:
      · Jupiter aspects planet → spiritual rescue from the drowning state
      · Planet in own/exalted sign → dignity provides flotation
      · Strong planet (>= 60) → numerical strength keeps it afloat

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    pdata = _get_planet(planet, natal)
    rashi = pdata.get("rashi") or ""
    lon = float(pdata.get("longitude", 0) or 0)
    deg_in_sign = lon % 30.0

    is_gandanta = False
    if rashi in _GANDANTA_SIGNS_END and deg_in_sign >= (30.0 - _GANDANTA_ORB):
        is_gandanta = True
    elif rashi in _GANDANTA_SIGNS_START and deg_in_sign <= _GANDANTA_ORB:
        is_gandanta = True

    if not is_gandanta:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter aspects → spiritual rescue
    if _aspect_or_conjunct(planet, "Jupiter", natal) and planet != "Jupiter":
        reasons.append(f"Jupiter_rescues_{planet}_from_gandanta")
        mitigation += 0.45

    # Planet dignified → inherent strength
    if _planet_in_own_or_exalt(planet, natal):
        reasons.append(f"{planet}_dignified_resists_gandanta")
        mitigation += 0.35

    # Strong planet
    if _get_strength(planet, natal) >= 60:
        reasons.append(f"{planet}_strong_resists_gandanta")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "gandanta_deg": round(deg_in_sign, 2),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Graha Yuddha — Planetary War (two planets within 1°)
# ═══════════════════════════════════════════════════════════════════════════════

# BPHS Ch. 5: When two true planets (Mars/Mercury/Jupiter/Venus/Saturn)
# are within 1° of each other, they are in planetary war.  The planet
# with higher latitude (or brightness) wins; the loser is severely weakened.
# Simplified: the planet with higher computed strength wins.

_GRAHA_YUDDHA_PLANETS = {"Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
_GRAHA_YUDDHA_ORB = 1.0  # degrees


def resolve_graha_yuddha(planet: str, natal: dict) -> dict:
    """Graha Yuddha — Planetary War check for a planet.

    BPHS Ch. 5: When two planets are within 1° of longitude, the weaker
    one loses strength equivalent to debilitation-level damage.

    The loser gets afflicted; the winner actually gains slight strength.
    Cancellation for the loser:
      · Jupiter aspects loser → Guru's protection moderates war damage
      · Loser in own/exalted sign → dignity absorbs some battle damage

    Returns: {afflicted, cancelled, multiplier, opponent, winner, reasons}
    """
    if planet not in _GRAHA_YUDDHA_PLANETS:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    pdata = _get_planet(planet, natal)
    p_lon = float(pdata.get("longitude", 0) or 0)
    p_str = _get_strength(planet, natal)

    # Check against all other war-eligible planets
    for other in _GRAHA_YUDDHA_PLANETS:
        if other == planet:
            continue
        odata = _get_planet(other, natal)
        o_lon = float(odata.get("longitude", 0) or 0)
        diff = abs(p_lon - o_lon)
        if diff > 180:
            diff = 360 - diff

        if diff <= _GRAHA_YUDDHA_ORB:
            o_str = _get_strength(other, natal)

            # Determine winner: higher strength wins
            if p_str >= o_str:
                # E2: This planet wins — NOT afflicted, gains +0.15 winner bonus
                return {
                    "afflicted": False, "cancelled": False, "multiplier": 1.0,
                    "in_war": True, "winner": True, "opponent": other,
                    "winner_bonus": 0.15,
                    "reasons": [f"{planet}_wins_graha_yuddha_over_{other}"],
                }
            else:
                # This planet LOSES — afflicted
                reasons: List[str] = [f"{planet}_loses_graha_yuddha_to_{other}"]
                mitigation = 0.0

                # Jupiter aspect → protection
                if _aspect_or_conjunct(planet, "Jupiter", natal) and planet != "Jupiter":
                    reasons.append(f"Jupiter_protects_{planet}_in_war")
                    mitigation += 0.40

                # Dignified → absorbs damage
                if _planet_in_own_or_exalt(planet, natal):
                    reasons.append(f"{planet}_dignified_absorbs_war_damage")
                    mitigation += 0.30

                mitigation = min(1.0, mitigation)
                multiplier = round(1.0 - mitigation, 2)

                return {
                    "afflicted": True,
                    "cancelled": multiplier <= 0.0,
                    "multiplier": max(0.0, multiplier),
                    "in_war": True, "winner": False, "opponent": other,
                    "reasons": reasons,
                }

    return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}


# ═══════════════════════════════════════════════════════════════════════════════
# D1. Kemadruma Yoga — Moon isolation (BPHS Ch. 24)
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_kemadruma(natal: dict) -> dict:
    """Kemadruma Yoga — Moon has no planets in houses 2 or 12 from it.

    BPHS Ch. 24: "When there are no planets in the 2nd and 12th from the Moon,
    the native suffers poverty, sorrow, and instability of mind."

    Cancellation conditions:
      · Gajakesari Yoga (Jupiter in kendra 1/4/7/10 from Moon) → elephant-strength overrides isolation
      · Jupiter aspects Moon → Guru's protection breaks isolation (covers 5/7/9 drishti)
      · Moon in kendra from Lagna → angular Moon has inherent strength
      · Moon conjunct another planet → not truly isolated
      · Venus aspects Moon → emotional support and comfort
      · Moon exalted/own sign → emotional dignity intact despite isolation

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    moon_h = _get_house(planet="Moon", natal=natal)
    if moon_h is None:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Houses H2 and H12 from Moon
    h2_from_moon = (moon_h % 12) + 1   # moon_h + 1, wrapped
    h12_from_moon = ((moon_h - 2) % 12) + 1  # moon_h - 1, wrapped
    planets_h2 = _get_planets_in_house(h2_from_moon, natal)
    planets_h12 = _get_planets_in_house(h12_from_moon, natal)
    # Exclude Rahu/Ketu — they don't count for Kemadruma cancellation
    real_h2 = [p for p in planets_h2 if p not in ("Rahu", "Ketu", "Moon")]
    real_h12 = [p for p in planets_h12 if p not in ("Rahu", "Ketu", "Moon")]

    if real_h2 or real_h12:
        # Not Kemadruma — planets present in H2 or H12 from Moon
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Kemadruma confirmed — check cancellations
    reasons: List[str] = []
    mitigation = 0.0

    # Gajakesari Yoga — Jupiter in any kendra (1/4/7/10) from Moon fully cancels Kemadruma.
    # BPHS / Phala Deepika: Gajakesari confers strength of an elephant to Moon,
    # overriding the isolation indicated by Kemadruma.
    # _aspect_or_conjunct only covers conjunction + Jupiter's 5/7/9 drishti on Moon
    # (i.e. Jupiter at 5th, 7th, 9th from Moon). The 4th and 10th kendras are NOT
    # aspected by Jupiter but still form Gajakesari — so we check all 4 kendras explicitly.
    jup_h_kem = _get_house("Jupiter", natal)
    gajakesari = False
    if jup_h_kem is not None:
        dist_jup_from_moon = (jup_h_kem - moon_h) % 12 + 1
        if dist_jup_from_moon in {1, 4, 7, 10}:
            gajakesari = True
    if gajakesari:
        reasons.append("Gajakesari_yoga_Jupiter_kendra_from_Moon_breaks_Kemadruma")
        mitigation += 0.60
    elif _aspect_or_conjunct("Moon", "Jupiter", natal):
        # Jupiter aspects Moon but not in kendra (edge case: shouldn't happen for kendra
        # positions, but captures drishti-only configurations in unusual chart data)
        reasons.append("Jupiter_aspects_Moon_breaks_Kemadruma")
        mitigation += 0.50

    # Moon in kendra from Lagna → angular strength
    moon_house_set = {1, 4, 7, 10}
    if moon_h in moon_house_set:
        reasons.append("Moon_in_kendra_breaks_Kemadruma")
        mitigation += 0.35

    # Moon conjunct any true planet
    moon_occupants = _get_planets_in_house(moon_h, natal)
    conjuncts = [p for p in moon_occupants if p != "Moon" and p not in ("Rahu", "Ketu")]
    if conjuncts:
        reasons.append(f"Moon_conjunct_{'_'.join(conjuncts)}_not_isolated")
        mitigation += 0.40

    # Venus aspects Moon → emotional comfort
    if _aspect_or_conjunct("Moon", "Venus", natal):
        reasons.append("Venus_aspects_Moon_emotional_support")
        mitigation += 0.25

    # Moon exalted/own → emotional dignity
    if _planet_in_own_or_exalt("Moon", natal):
        reasons.append("Moon_dignified_resists_Kemadruma")
        mitigation += 0.30

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D2. Mangal Dosha — Mars in 1/2/4/7/8/12 (BPHS Ch. 77)
# ═══════════════════════════════════════════════════════════════════════════════

_MANGAL_DOSHA_HOUSES = {1, 2, 4, 7, 8, 12}

def resolve_mangal_dosha(natal: dict) -> dict:
    """Mangal Dosha (Kuja Dosha) — Mars in houses 1, 2, 4, 7, 8, or 12.

    BPHS Ch. 77, Phaladeepika Ch. 7:
    Mars in these houses creates aggression in marriage matters. This is one of
    the most commonly evaluated afflictions in Vedic marriage matching.

    Full BPHS cancellation conditions:
      1. Mars in own/exalted sign → disciplined Mars
      2. Jupiter aspects Mars → Guru moderates aggression
      3. Mars conjunct/aspected by benefic → softened Mars
      4. Mars in Leo/Aquarius in H7 → specific exception (BV Raman)
      5. If Mars is in H1 in Aries/Leo/Sagittarius → fire sign cancels in lagna
      6. If Mars is in H4 in Aries/Scorpio → own sign in H4 cancels
      7. If Mars is in H7 in Capricorn/Pisces → Mars exalted/friendly cancels
      8. If Mars is in H8 in Cancer/Capricorn/Pisces → specific exception
      9. If Mars is in H12 in Taurus/Libra → Venus sign softens
     10. Saturn conjunct Mars → discipline negates aggression (Saravali)

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), mars_house, reasons}
    """
    mars_h = _get_house("Mars", natal)
    if mars_h is None or mars_h not in _MANGAL_DOSHA_HOUSES:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0,
                "mars_house": mars_h, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0
    mars_rashi = (_get_planet("Mars", natal).get("rashi") or "")

    # 1. Mars in own/exalted sign → disciplined
    if _planet_in_own_or_exalt("Mars", natal):
        reasons.append("Mars_dignified_controls_dosha")
        mitigation += 0.35

    # 2. Jupiter aspects Mars → Guru moderates
    if _aspect_or_conjunct("Mars", "Jupiter", natal):
        reasons.append("Jupiter_aspects_Mars_moderates_dosha")
        mitigation += 0.40

    # 3. Benefic conjunct Mars
    mars_h_planets = _get_planets_in_house(mars_h, natal)
    benefics_with_mars = [p for p in mars_h_planets if p in NATURAL_BENEFICS and p != "Mars"]
    if benefics_with_mars:
        reasons.append(f"Benefic_{'_'.join(benefics_with_mars)}_with_Mars_softens")
        mitigation += 0.25

    # 4-9. House-specific cancellations (BV Raman / BPHS commentary)
    if mars_h == 1 and mars_rashi in ("Aries", "Leo", "Sagittarius"):
        reasons.append(f"Mars_H1_{mars_rashi}_fire_sign_cancellation")
        mitigation += 0.35
    elif mars_h == 4 and mars_rashi in ("Aries", "Scorpio"):
        reasons.append(f"Mars_H4_{mars_rashi}_own_sign_cancellation")
        mitigation += 0.35
    elif mars_h == 7 and mars_rashi in ("Capricorn", "Pisces", "Leo", "Aquarius"):
        reasons.append(f"Mars_H7_{mars_rashi}_cancellation")
        mitigation += 0.35
    elif mars_h == 8 and mars_rashi in ("Cancer", "Capricorn", "Pisces"):
        reasons.append(f"Mars_H8_{mars_rashi}_cancellation")
        mitigation += 0.30
    elif mars_h == 12 and mars_rashi in ("Taurus", "Libra"):
        reasons.append(f"Mars_H12_{mars_rashi}_Venus_sign_cancellation")
        mitigation += 0.30

    # 10. Saturn conjunct Mars → discipline
    if _aspect_or_conjunct("Mars", "Saturn", natal):
        reasons.append("Saturn_disciplines_Mars_dosha")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "mars_house": mars_h,
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D3. Kala Sarpa Yoga — all planets within Rahu-Ketu axis
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_kala_sarpa(natal: dict) -> dict:
    """Kala Sarpa Yoga — all 7 planets within the Rahu-Ketu nodal arc.

    BPHS commentary / modern Vedic tradition:
    When all planets (Sun through Saturn) fall on one side of the Rahu-Ketu axis,
    the chart is dominated by karmic bondage. This is considered a major affliction
    that constrains free will and causes sudden reversals.

    Cancellation conditions:
      · One planet conjunct Rahu or Ketu → "breaks" the serpent
      · Jupiter strong (own/exalt) → wisdom transcends karma
      · Multiple planets in kendras → structural strength offsets KSY

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    rahu_lon = float((_get_planet("Rahu", natal).get("longitude") or 0))
    ketu_lon = float((_get_planet("Ketu", natal).get("longitude") or 0))
    if rahu_lon == 0 and ketu_lon == 0:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Check if all 7 planets fall within the Rahu→Ketu arc (going clockwise)
    # Arc = longitudes that increase from Rahu to Ketu (mod 360)
    _TRUE_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    on_one_side = True
    conjunct_node = False

    for p in _TRUE_PLANETS:
        p_lon = float((_get_planet(p, natal).get("longitude") or 0))
        # Check if planet is between Rahu and Ketu going forward
        if rahu_lon < ketu_lon:
            in_arc = rahu_lon <= p_lon <= ketu_lon
        else:
            in_arc = p_lon >= rahu_lon or p_lon <= ketu_lon

        if not in_arc:
            on_one_side = False
            break

        # Check if planet is very close to Rahu or Ketu (within 5°)
        for node_lon in (rahu_lon, ketu_lon):
            diff = abs(p_lon - node_lon)
            if diff > 180:
                diff = 360 - diff
            if diff <= 5.0:
                conjunct_node = True

    if not on_one_side:
        # Try the other arc (Ketu→Rahu)
        on_one_side = True
        for p in _TRUE_PLANETS:
            p_lon = float((_get_planet(p, natal).get("longitude") or 0))
            if ketu_lon < rahu_lon:
                in_arc = ketu_lon <= p_lon <= rahu_lon
            else:
                in_arc = p_lon >= ketu_lon or p_lon <= rahu_lon
            if not in_arc:
                on_one_side = False
                break

    if not on_one_side:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Kala Sarpa confirmed
    reasons: List[str] = []
    mitigation = 0.0

    # Planet conjunct Rahu/Ketu breaks the snake
    if conjunct_node:
        reasons.append("Planet_conjunct_node_breaks_Kala_Sarpa")
        mitigation += 0.35

    # Jupiter strong → transcends karma
    if _planet_strong("Jupiter", natal):
        reasons.append("Jupiter_strong_transcends_Kala_Sarpa")
        mitigation += 0.35

    # Multiple planets in kendras → structural strength
    kendra_count = 0
    for p in _TRUE_PLANETS:
        ph = _get_house(p, natal)
        if ph in (1, 4, 7, 10):
            kendra_count += 1
    if kendra_count >= 3:
        reasons.append(f"{kendra_count}_planets_in_kendras_offsets_KSY")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D4. Vish Yoga — Moon-Saturn conjunction (Phaladeepika Ch. 7)
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_vish_yoga(natal: dict) -> dict:
    """Vish Yoga — Moon conjunct Saturn → emotional heaviness and depression.

    Phaladeepika Ch. 7: "Moon-Saturn conjunction is like poison (vish) to
    the mind — it creates chronic emotional burden, pessimism, and delayed
    emotional gratification."

    Cancellation conditions:
      · Jupiter aspects Moon → Guru's grace lifts the heaviness
      · Moon in own/exalted sign → emotional dignity withstands Saturn
      · Saturn in own/exalted sign → disciplined Saturn is constructive
      · Venus aspects Moon → love and comfort neutralise coldness
      · Moon strong (>= 60) → numerical strength buffers the impact

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    conj = _is_conjunct("Moon", "Saturn", natal)
    asp  = _receives_aspect("Moon", "Saturn", natal)
    afflicted = conj or asp
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter aspects Moon → lifts heaviness
    if _aspect_or_conjunct("Moon", "Jupiter", natal):
        reasons.append("Jupiter_aspects_Moon_lifts_Vish_Yoga")
        mitigation += 0.45

    # Moon dignified → emotional integrity
    if _planet_in_own_or_exalt("Moon", natal):
        reasons.append("Moon_dignified_resists_Vish_Yoga")
        mitigation += 0.30

    # Saturn dignified → constructive discipline, not oppressive
    if _planet_in_own_or_exalt("Saturn", natal):
        reasons.append("Saturn_dignified_constructive_not_oppressive")
        mitigation += 0.25

    # Venus aspects Moon → comfort and love
    if _aspect_or_conjunct("Moon", "Venus", natal):
        reasons.append("Venus_comforts_Moon_in_Vish_Yoga")
        mitigation += 0.20

    # Strong Moon → buffers impact
    if _get_strength("Moon", natal) >= 60:
        reasons.append("Moon_strong_buffers_Vish_Yoga")
        mitigation += 0.20

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D5. Shakata Yoga — Jupiter-Moon 6-8 position (Phaladeepika Ch. 8)
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_shakata_yoga(natal: dict) -> dict:
    """Shakata Yoga — Moon in 6th or 8th from Jupiter.

    Brihat Jataka Ch. 13: "When Moon is in 6th or 8th from Jupiter, the
    native experiences periodic reversals of fortune — like a cart wheel
    (shakata) that rises and falls."

    Cancellation conditions:
      · Jupiter in kendra from Lagna → structural strength offsets
      · Moon strong (>= 60) → emotional resilience
      · Jupiter aspects Moon → direct protection from the afflicting planet
      · Moon in kendra from Lagna → angular Moon has support

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    moon_h = _get_house("Moon", natal)
    jup_h  = _get_house("Jupiter", natal)
    if moon_h is None or jup_h is None:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    # Moon in 6 or 8 from Jupiter
    dist = ((moon_h - jup_h) % 12) + 1
    if dist not in (6, 8):
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter in kendra from Lagna → strong foundation
    if jup_h in (1, 4, 7, 10):
        reasons.append("Jupiter_in_kendra_offsets_Shakata")
        mitigation += 0.40

    # Moon strong → resilient emotions
    if _get_strength("Moon", natal) >= 60:
        reasons.append("Moon_strong_resists_Shakata")
        mitigation += 0.30

    # Jupiter aspects Moon → self-correcting
    if _receives_aspect("Moon", "Jupiter", natal):
        reasons.append("Jupiter_aspects_Moon_self_corrects_Shakata")
        mitigation += 0.30

    # Moon in kendra from Lagna → angular support
    if moon_h in (1, 4, 7, 10):
        reasons.append("Moon_in_kendra_supports_against_Shakata")
        mitigation += 0.25

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# D6. Sun-Saturn conjunction/aspect — authority vs restriction (BPHS Ch. 25)
# ═══════════════════════════════════════════════════════════════════════════════

def resolve_sun_saturn(natal: dict) -> dict:
    """Sun-Saturn conjunction/aspect — father-son conflict, ego vs discipline.

    BPHS Ch. 25, Saravali Ch. 5:
    Sun and Saturn are natural enemies. Their conjunction creates tension between
    authority/identity (Sun) and restriction/karma (Saturn). This manifests as
    conflicts with father, authority figures, and struggles with self-confidence.

    Cancellation conditions:
      · Jupiter aspects Sun or Saturn → Guru mediates father-son conflict
      · Sun in own/exalted sign → strong identity withstands Saturnine pressure
      · Saturn in own/exalted sign → disciplined Saturn isn't oppressive
      · Sun and Saturn in kendra → structural placement channels tension productively
      · Mercury conjunct → intellectual buffer mediates tension

    Returns: {afflicted, cancelled, multiplier (0.0-1.0), reasons}
    """
    conj = _is_conjunct("Sun", "Saturn", natal)
    asp  = (_receives_aspect("Sun", "Saturn", natal) or
            _receives_aspect("Saturn", "Sun", natal))
    afflicted = conj or asp
    if not afflicted:
        return {"afflicted": False, "cancelled": False, "multiplier": 1.0, "reasons": []}

    reasons: List[str] = []
    mitigation = 0.0

    # Jupiter aspects either Sun or Saturn → mediation
    jup_on_sun = _aspect_or_conjunct("Sun", "Jupiter", natal)
    jup_on_sat = _aspect_or_conjunct("Saturn", "Jupiter", natal)
    if jup_on_sun or jup_on_sat:
        reasons.append("Jupiter_mediates_Sun_Saturn_conflict")
        mitigation += 0.45

    # Sun dignified
    if _planet_in_own_or_exalt("Sun", natal):
        reasons.append("Sun_dignified_withstands_Saturn")
        mitigation += 0.30

    # Saturn dignified
    if _planet_in_own_or_exalt("Saturn", natal):
        reasons.append("Saturn_dignified_constructive_discipline")
        mitigation += 0.25

    # Both in kendra → channelled tension
    sun_h = _get_house("Sun", natal)
    sat_h = _get_house("Saturn", natal)
    if sun_h in (1, 4, 7, 10) and sat_h in (1, 4, 7, 10):
        reasons.append("Sun_Saturn_in_kendras_channelled_tension")
        mitigation += 0.20

    # Mercury conjunct (buffer)
    if _is_conjunct("Sun", "Mercury", natal) or _is_conjunct("Saturn", "Mercury", natal):
        reasons.append("Mercury_buffers_Sun_Saturn_tension")
        mitigation += 0.15

    mitigation = min(1.0, mitigation)
    multiplier = round(1.0 - mitigation, 2)

    return {
        "afflicted": True,
        "cancelled": multiplier <= 0.0,
        "multiplier": max(0.0, multiplier),
        "reasons": reasons,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Unified penalty multiplier — convenience for scoring functions
# ═══════════════════════════════════════════════════════════════════════════════

def get_penalty_multiplier(affliction_type: str, planet_or_house: str,
                           natal: dict, d9: dict = None) -> float:
    """Return a multiplier (0.0–1.0) for a given affliction.

    0.0 = fully cancelled, 1.0 = no cancellation (full penalty applies).

    Args:
        affliction_type: One of:
            "mars_venus", "rahu_venus", "rahu_moon", "rahu_jupiter",
            "rahu_mars", "angarak", "ketu_venus", "ketu_moon",
            "malefics_h7", "malefics_in_house", "papakartari",
            "combust", "weak_planet", "h12_temptation"
        planet_or_house: Planet name or house number (as string)
        natal: Natal chart dict
        d9: Optional D9 navamsa dict
    """
    try:
        if affliction_type == "mars_venus":
            return resolve_mars_venus(natal).get("multiplier", 1.0)
        elif affliction_type in ("rahu_venus", "rahu_moon", "rahu_jupiter", "rahu_mars"):
            target = affliction_type.split("_")[1].capitalize()
            if target == "Venus": target = "Venus"
            elif target == "Moon": target = "Moon"
            elif target == "Jupiter": target = "Jupiter"
            elif target == "Mars": target = "Mars"
            return resolve_rahu_on_planet(target, natal).get("multiplier", 1.0)
        elif affliction_type == "angarak":
            return resolve_angarak(natal).get("multiplier", 1.0)
        elif affliction_type.startswith("ketu_"):
            target = affliction_type.split("_")[1].capitalize()
            return resolve_ketu_on_planet(target, natal).get("multiplier", 1.0)
        elif affliction_type in ("malefics_h7", "malefics_in_house"):
            hno = int(planet_or_house) if planet_or_house.isdigit() else 7
            return resolve_malefics_in_house(hno, natal, d9).get("multiplier", 1.0)
        elif affliction_type == "papakartari":
            hno = int(planet_or_house) if planet_or_house.isdigit() else 7
            return resolve_papakartari(hno, natal).get("multiplier", 1.0)
        elif affliction_type == "combust":
            return resolve_combustion(planet_or_house, natal).get("multiplier", 1.0)
        elif affliction_type == "weak_planet":
            return resolve_weak_planet(planet_or_house, natal).get("multiplier", 1.0)
        elif affliction_type == "h12_temptation":
            return resolve_h12_temptation(natal).get("multiplier", 1.0)
        elif affliction_type == "marana_karaka_sthana":
            return resolve_marana_karaka_sthana(planet_or_house, natal).get("multiplier", 1.0)
        elif affliction_type == "gandanta":
            return resolve_gandanta(planet_or_house, natal).get("multiplier", 1.0)
        elif affliction_type == "graha_yuddha":
            return resolve_graha_yuddha(planet_or_house, natal).get("multiplier", 1.0)
        # ---- New affliction types (Group D) ----
        elif affliction_type == "kemadruma":
            return resolve_kemadruma(natal).get("multiplier", 1.0)
        elif affliction_type == "mangal_dosha":
            return resolve_mangal_dosha(natal).get("multiplier", 1.0)
        elif affliction_type == "kala_sarpa":
            return resolve_kala_sarpa(natal).get("multiplier", 1.0)
        elif affliction_type == "vish_yoga":
            return resolve_vish_yoga(natal).get("multiplier", 1.0)
        elif affliction_type == "shakata_yoga":
            return resolve_shakata_yoga(natal).get("multiplier", 1.0)
        elif affliction_type == "sun_saturn":
            return resolve_sun_saturn(natal).get("multiplier", 1.0)
    except Exception as e:
        logger.warning("affliction_resolver error for %s/%s: %s",
                       affliction_type, planet_or_house, e)
    return 1.0  # default: no cancellation


# ═══════════════════════════════════════════════════════════════════════════════
# Enrichment — cache all affliction resolutions on the natal dict
# ═══════════════════════════════════════════════════════════════════════════════

def enrich_natal_with_afflictions(natal: dict, d9: dict = None) -> None:
    """Resolve all affliction-cancellation checks and cache on natal dict.

    Called once per chart by service layers.  Downstream consumers can then
    access resolved affliction data via:

        natal["afflictions_resolved"]["mars_venus"]["multiplier"]  → 0.0–1.0
        natal["afflictions_resolved"]["rahu_on_Venus"]["cancelled"] → True/False
    """
    if natal.get("afflictions_resolved"):
        return  # Already enriched — idempotent

    result: Dict[str, Dict[str, Any]] = {}

    # Planet-planet afflictions
    result["mars_venus"] = resolve_mars_venus(natal)
    result["rahu_on_Venus"] = resolve_rahu_on_planet("Venus", natal)
    result["rahu_on_Moon"]  = resolve_rahu_on_planet("Moon", natal)
    result["rahu_on_Jupiter"] = resolve_rahu_on_planet("Jupiter", natal)
    result["angarak"] = resolve_angarak(natal)
    result["ketu_on_Venus"] = resolve_ketu_on_planet("Venus", natal)
    result["ketu_on_Moon"]  = resolve_ketu_on_planet("Moon", natal)

    # House afflictions (7th house = primary marital house)
    result["malefics_h7"] = resolve_malefics_in_house(7, natal, d9)
    result["papakartari_h7"] = resolve_papakartari(7, natal)

    # Combustion for key planets
    for planet in ("Venus", "Mars", "Jupiter", "Mercury", "Moon", "Saturn"):
        ckey = f"combust_{planet}"
        result[ckey] = resolve_combustion(planet, natal)

    # Weak planet checks
    for planet in ("Venus", "Mars", "Jupiter", "Saturn", "Moon", "Mercury"):
        wkey = f"weak_{planet}"
        result[wkey] = resolve_weak_planet(planet, natal)

    # H12 temptation
    result["h12_temptation"] = resolve_h12_temptation(natal)

    # Marana Karaka Sthana — planet in death-inflicting house [BPHS Ch. 47]
    for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        mks_key = f"mks_{planet}"
        result[mks_key] = resolve_marana_karaka_sthana(planet, natal)

    # Gandanta — planet at water/fire sign junction [Jataka Parijata Ch. 2]
    for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        gd_key = f"gandanta_{planet}"
        result[gd_key] = resolve_gandanta(planet, natal)

    # Graha Yuddha — Planetary War [BPHS Ch. 5]
    for planet in ("Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        gy_key = f"graha_yuddha_{planet}"
        result[gy_key] = resolve_graha_yuddha(planet, natal)

    # ---- Group D: Major new afflictions ----

    # Kemadruma Yoga — Moon isolation [BPHS Ch. 24]
    result["kemadruma"] = resolve_kemadruma(natal)

    # Mangal Dosha — Mars in marriage-sensitive houses [BPHS Ch. 77]
    result["mangal_dosha"] = resolve_mangal_dosha(natal)

    # Kala Sarpa Yoga — all planets within nodal arc
    result["kala_sarpa"] = resolve_kala_sarpa(natal)

    # Vish Yoga — Moon-Saturn conjunction [Phaladeepika Ch. 7]
    result["vish_yoga"] = resolve_vish_yoga(natal)

    # Shakata Yoga — Moon 6/8 from Jupiter [Phaladeepika Ch. 8]
    result["shakata_yoga"] = resolve_shakata_yoga(natal)

    # Sun-Saturn conjunction/aspect [BPHS Ch. 25]
    result["sun_saturn"] = resolve_sun_saturn(natal)

    natal["afflictions_resolved"] = result


# ═══════════════════════════════════════════════════════════════════════════════
# Convenience accessors
# ═══════════════════════════════════════════════════════════════════════════════

def get_affliction(key: str, natal: dict) -> dict:
    """Get a resolved affliction result by key.

    Returns empty dict if enrichment hasn't run.  Keys include:
      "mars_venus", "rahu_on_Venus", "rahu_on_Moon", "rahu_on_Jupiter",
      "angarak", "ketu_on_Venus", "ketu_on_Moon", "malefics_h7",
      "papakartari_h7", "combust_Venus", "combust_Mars", "combust_Jupiter",
      "weak_Venus", "weak_Mars", "weak_Jupiter", "weak_Saturn", "weak_Moon",
      "h12_temptation", "mks_Sun", ..., "mks_Saturn",
      "gandanta_Sun", ..., "gandanta_Saturn",
      "graha_yuddha_Mars", ..., "graha_yuddha_Saturn",
      "kemadruma", "mangal_dosha", "kala_sarpa",
      "vish_yoga", "shakata_yoga", "sun_saturn"
    """
    return (natal.get("afflictions_resolved") or {}).get(key, {})


def aff_mult(key: str, natal: dict) -> float:
    """Shortcut: get multiplier for an affliction key (1.0 = full penalty, 0.0 = cancelled)."""
    return get_affliction(key, natal).get("multiplier", 1.0)


def is_afflicted_active(key: str, natal: dict) -> bool:
    """True when the affliction is present and NOT fully cancelled.

    Use this instead of ``aff_mult(key) < 1.0`` which misses un-mitigated
    afflictions (multiplier == 1.0) and falsely triggers on cancelled ones
    (multiplier == 0.0 via the ``or`` fallback).
    """
    aff = get_affliction(key, natal)
    return bool(aff.get("afflicted")) and not aff.get("cancelled", False)
