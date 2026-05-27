"""
reports/loyalty.py
------------------
Pure-computation loyalty / fidelity scoring from a D1 natal chart.
No database dependency.

Final score (0-100) = sum of 5 fixed-max dimensions
                    + D9 navamsa adjustment (± points)
                    + Darakaraka adjustment (± points),
                    clamped to [0, 100].

Dimensions
----------
  emotional_loyalty       max  25   Moon: emotional consistency
  romantic_loyalty        max  25   Venus + Mars: romantic/physical fidelity
  commitment_stability    max  20   Saturn + 7th lord: keeping the vow
  temptation_resistance   max  20   Rahu disruption vs Jupiter/Saturn protection
  moral_dharma            max  10   Jupiter: ethical will over desire

Adjustments (centred, applied on top of 100-point core)
----------
  navamsa (D9)    −12 to +15   Confirms/denies D1; centred at 0 for average charts
                               (baseline-subtracted so avg chart gets ~0, not +14)
  darakaraka      −10 to  +5   Jaimini spouse-significator modifier

Classical references: BPHS ch. 5/11/15/24/26/34/47; Phaladeepika ch. 3/6/13;
Saravali ch. 28/34; Jaimini Sutras ch. 1.
"""
from __future__ import annotations
from typing import Dict, Any, Optional

from app.core.services.helpers.chart_utils import (
    safe_get, norm, get_planet_house, get_planets_in_house,
    is_combust, get_received_aspects, get_h7_incoming_planets,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity, resolve_planet_dignity
from app.core.reports._constants import (
    NATURAL_MALEFICS, NATURAL_BENEFICS, SIGN_LORDS,
    KENDRA, TRIKONA, DUSTHANA,
    FIXED_SIGNS, MOVABLE_SIGNS, DUAL_SIGNS,
    EXALT_SIGN, DEBIL_SIGN, PLANET_OWN_SIGNS,
)
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active, enrich_natal_with_afflictions, resolve_papakartari
from app.core.analysis.arudha_padas import compute_upapada as _compute_upapada
import logging
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Scoring config — single source of truth for all numeric constants
# Edit app/core/reports/loyalty_config.py to tune weights/thresholds.
# ---------------------------------------------------------------------------
from app.core.reports.loyalty_config import LOYALTY_CONFIG as _CFG
_TH = _CFG["thresholds"]   # strength / nakshatra thresholds

# ---------------------------------------------------------------------------
# Vedic planet/house constants imported from app.core.reports._constants
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Parashara friendship table
# ---------------------------------------------------------------------------
_P_FRIENDS: Dict[str, frozenset] = {
    "Sun":     frozenset({"Moon","Mars","Jupiter"}),
    "Moon":    frozenset({"Sun","Mercury"}),
    "Mars":    frozenset({"Sun","Moon","Jupiter"}),
    "Mercury": frozenset({"Sun","Venus"}),
    "Jupiter": frozenset({"Sun","Moon","Mars"}),
    "Venus":   frozenset({"Mercury","Saturn"}),
    "Saturn":  frozenset({"Mercury","Venus"}),
    "Rahu":    frozenset({"Venus","Saturn"}),
    "Ketu":    frozenset({"Mars","Jupiter"}),
}
_P_ENEMIES: Dict[str, frozenset] = {
    "Sun":     frozenset({"Venus","Saturn"}),
    "Moon":    frozenset({"Rahu","Ketu"}),
    "Mars":    frozenset({"Mercury","Rahu"}),
    "Mercury": frozenset({"Moon","Rahu","Ketu"}),
    "Jupiter": frozenset({"Mercury","Venus","Rahu","Ketu"}),
    "Venus":   frozenset({"Sun","Moon","Rahu","Ketu"}),
    "Saturn":  frozenset({"Sun","Moon","Mars","Rahu","Ketu"}),
    "Rahu":    frozenset({"Sun","Moon","Mars"}),
    "Ketu":    frozenset({"Venus","Saturn","Mercury"}),
}

# Exalt/debil/own imported from app.core.reports._constants as EXALT_SIGN, DEBIL_SIGN, PLANET_OWN_SIGNS

# Moon nakshatra emotional-stability table — sourced from loyalty_config.py
# Edit NAKSHATRA_STABILITY there to recalibrate any nakshatra.
_NAK_STABILITY: Dict[int, float] = _CFG["nakshatra_stability"]

# Overall labels
# Labels sourced from loyalty_config.py — edit there to retune boundaries
_LABELS     = _CFG["overall_labels"]   # [(threshold, label), ...]
_DIM_LABELS = _CFG["dim_labels"]        # [(pct_threshold, label), ...]

# ---------------------------------------------------------------------------
# Utility aliases
# ---------------------------------------------------------------------------
_safe  = safe_get
_norm  = norm
_gph   = get_planet_house
_comb  = is_combust
_pih   = get_planets_in_house
_ra    = get_received_aspects
_h7in  = get_h7_incoming_planets


def _label(score: float) -> str:
    for th, lab in _LABELS:
        if score >= th: return lab
    return "Unknown"

def _dim_label(score: int, maximum: int) -> str:
    pct = (score / maximum * 100) if maximum else 0
    for th, lab in _DIM_LABELS:
        if pct >= th: return lab
    return "Poor"

def _str(natal: dict, planet: str) -> float:
    """Planet strength 0-100 from natal.strengths."""
    return float(_safe(natal.get("strengths") or {}, planet, "strength", default=0) or 0)

def _strong(strength: float, pdata: dict, planet: str = "") -> bool:
    """True when planet is strong: exalted, own-sign, or str >= 60."""
    return strength >= 60 or bool(pdata.get("is_exalted")) or bool(pdata.get("rashi") in (PLANET_OWN_SIGNS.get(planet) or set()))

def _planet_strong(planet: str, natal: dict) -> bool:
    pdata = (natal.get("planets") or {}).get(planet) or {}
    s = _str(natal, planet)
    return s >= 60 or bool(pdata.get("is_exalted")) or bool(pdata.get("rashi") in (PLANET_OWN_SIGNS.get(planet) or set()))

def _planet_weak(planet: str, natal: dict) -> bool:
    pdata = (natal.get("planets") or {}).get(planet) or {}
    s = _str(natal, planet)
    return s < 40 and not pdata.get("is_exalted")

def _sign_dignity(planet: str, rashi: str) -> float:
    """+8 friend sign, -8 enemy sign, 0 neutral/own."""
    if not planet or not rashi: return 0.0
    lord = SIGN_LORDS.get(rashi)
    if not lord or lord == planet: return 0.0
    if lord in _P_FRIENDS.get(planet, frozenset()): return 8.0
    if lord in _P_ENEMIES.get(planet, frozenset()): return -8.0
    return 0.0

def _nbr(planet: str, natal: dict) -> bool:
    """Neech Bhanga Raja Yoga check."""
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    pdata = planets.get(planet) or {}
    rashi = pdata.get("rashi") or ""
    if not rashi: return False
    disp = SIGN_LORDS.get(rashi)
    exalt_sign = EXALT_SIGN.get(planet, "")
    esl  = SIGN_LORDS.get(exalt_sign, "")
    if disp:
        dh = _gph(disp, houses, house_str)
        if dh in KENDRA: return True
    if esl and esl != disp:
        eh = _gph(esl, houses, house_str)
        if eh in KENDRA: return True
    if disp:
        ph = _gph(planet, houses, house_str)
        dh = _gph(disp, houses, house_str)
        if ph is not None and ph == dh: return True
    received = _ra(planet, planets)
    if disp and disp in received: return True
    if esl  and esl  in received: return True
    return False

def _d9_strong(planet: str, navamsa: dict) -> bool:
    """True if planet is genuinely strong in D9 (exalted, own sign, or kendra with str>=55).

    Kendra alone does NOT qualify — in D9 the planet must also have real dignity
    (exalt/own) or meaningful numerical strength.  This prevents 1-in-3 random
    kendra placement from routinely triggering the D9 bonus.
    """
    if not navamsa: return False
    d9p  = (navamsa.get("planets") or {}).get(planet) or {}
    d9h  = (navamsa.get("houses")  or {})
    d9hs = (navamsa.get("house_strengths") or {})
    rashi = d9p.get("rashi") or ""
    if d9p.get("is_exalted"): return True
    if rashi in (PLANET_OWN_SIGNS.get(planet) or set()): return True
    # Kendra only counts when planet also has strength >= 55 in D9
    d9_str = float(_safe(navamsa.get("strengths") or {}, planet, "strength", default=0) or 0)
    house = _gph(planet, d9h, d9hs)
    if house in KENDRA and d9_str >= 55: return True
    return d9_str >= 65  # standalone high strength (no kendra, no dignity)

def _d9_rahu_afflicts(planet: str, navamsa: dict) -> bool:
    """True if Rahu conjuncts or aspects planet in D9."""
    if not navamsa: return False
    d9p = (navamsa.get("planets") or {}).get(planet) or {}
    d9h = (navamsa.get("houses")  or {})
    d9hs= (navamsa.get("house_strengths") or {})
    rahu_h = _gph("Rahu", d9h, d9hs)
    p_h    = _gph(planet,  d9h, d9hs)
    if rahu_h is not None and rahu_h == p_h: return True
    received = _ra(planet, navamsa.get("planets") or {})
    return "Rahu" in received

def _is_vargottama(planet: str, natal: dict, navamsa: dict) -> bool:
    if not navamsa: return False
    d1r = ((natal.get("planets") or {}).get(planet) or {}).get("rashi")
    d9r = ((navamsa.get("planets") or {}).get(planet) or {}).get("rashi")
    return bool(d1r and d9r and d1r == d9r)


def _asp_strength(aspector: str, planet: str, planets: dict) -> float:
    """Degree-closeness strength (0–1) of the drishti from *aspector* onto *planet*.

    aspects_analyzer.py stores ``strength`` on every ``drishti_received`` entry.
    Plain-string entries (older data format) default to 1.0 for backward compat.
    Returns 0.0 when no aspect exists at all.
    """
    received = (planets.get(planet) or {}).get("drishti_received") or []
    for entry in received:
        if isinstance(entry, dict):
            src = entry.get("from_planet") or entry.get("from") or entry.get("planet")
            if src == aspector:
                return float(entry.get("strength", 1.0))
        elif isinstance(entry, str) and entry == aspector:
            return 1.0   # plain string — no degree info, treat as full
    return 0.0


def _orb_adj(delta: int, strength: float) -> int:
    """Scale a score delta (positive bonus or negative penalty) by orb strength.

    Thresholds are read from loyalty_config.py ORB_FACTORS so they can be
    tuned without touching this function.  Conjunctions (same-house checks)
    should bypass this by passing strength=1.0.
    """
    _of = _CFG["orb_factors"]
    if strength >= _of["full"]:       factor = _of["full_factor"]
    elif strength >= _of["partial"]:  factor = _of["partial_factor"]
    else:                             factor = _of["weak_factor"]
    return round(delta * factor)


# ===========================================================================
# DIMENSION 1 — EMOTIONAL LOYALTY  (max 25)
# Based on Moon:  emotional consistency, attachment, mental stability
# Ref: BPHS ch. 15; Phaladeepika ch. 3
# ===========================================================================
def _dim_emotional_loyalty(natal: dict) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    md    = planets.get("Moon") or {}
    mrash = md.get("rashi") or ""
    mhse  = _gph("Moon", houses, house_str)
    mstr  = _str(natal, "Moon")
    received = _ra("Moon", planets)

    score = _CFG["bases"]["emotional"]  # base (see loyalty_config.py)

    # +6 strong Moon (own/exalted or strength >= STRONG)  [loyalty_config: EMOTIONAL["strong_moon"]]
    if mstr >= 60 or md.get("is_exalted") or mrash == "Cancer":
        score += _CFG["emotional"]["strong_moon"]

    # +4 Jupiter aspects Moon — scaled by orb strength from drishti_received
    if "Jupiter" in received:
        score += _orb_adj(_CFG["emotional"]["jupiter_asp_moon"],
                          _asp_strength("Jupiter", "Moon", planets))

    # +3 Moon in fixed sign  /  -2 Moon in dual sign
    if mrash in FIXED_SIGNS:
        score += _CFG["emotional"]["fixed_sign"]
    elif mrash in DUAL_SIGNS:
        score += _CFG["emotional"]["dual_sign"]

    # +2 Moon unafflicted (no Rahu/Mars/Saturn conjunct and no Rahu aspect)
    rahu_h = _gph("Rahu",    houses, house_str)
    mars_h = _gph("Mars",    houses, house_str)
    sat_h  = _gph("Saturn",  houses, house_str)
    rahu_conj_moon = mhse is not None and mhse == rahu_h
    mars_conj_moon = mhse is not None and mhse == mars_h
    sat_conj_moon  = mhse is not None and mhse == sat_h
    rahu_asp_moon  = "Rahu" in received
    afflicted = rahu_conj_moon or mars_conj_moon or sat_conj_moon or rahu_asp_moon
    if not afflicted:
        score += _CFG["emotional"]["unafflicted"]

    # -6 Moon conjunct Rahu  /  -4 conjunct Saturn  /  -3 conjunct Mars
    # Rahu on Moon mitigated if Jupiter protects Moon [BPHS Ch. 25]
    if rahu_conj_moon: score += int(round(_CFG["emotional"]["rahu_conj_moon"] * aff_mult("rahu_on_Moon", natal)))
    if sat_conj_moon:  score += _CFG["emotional"]["saturn_conj_moon"]
    if mars_conj_moon: score += _CFG["emotional"]["mars_conj_moon"]

    # -2 weak Moon (strength < 40)
    if mstr < 40 and not md.get("is_exalted"):
        # Moon NBRY: debilitated in Scorpio but cancelled → not weak
        if md.get("is_debilitated"):
            dr_moon = get_resolved_dignity("Moon", natal)
            if not (dr_moon and (dr_moon.get("is_nbr") or dr_moon.get("is_vargottama") or dr_moon.get("is_exchange"))):
                score += _CFG["emotional"]["weak_moon"]
        else:
            score += _CFG["emotional"]["weak_moon"]

    # +3 Gajakesari Yoga — Moon gets "elephant-strong" emotional fortitude
    # Saravali Ch. 25: Jupiter in kendra from Moon amplifies Moon's mind-karaka role
    gajakesari_moon = False
    jup_h_em = _gph("Jupiter", houses, house_str)
    if mhse is not None and jup_h_em is not None:
        dist_gk = (jup_h_em - mhse) % 12 + 1
        if dist_gk in KENDRA:
            gajakesari_moon = True
            score += _CFG["emotional"]["gajakesari_moon"]

    # --- Dignity-resolver bonuses / affliction penalties (Moon) ---
    dr_moon_e = get_resolved_dignity("Moon", natal)
    if dr_moon_e:
        if dr_moon_e.get("is_yoga_amplified"):
            score += _CFG["emotional"]["moon_yoga_amplified"]
        if dr_moon_e.get("is_moolatrikona"):
            score += _CFG["emotional"]["moon_moolatrikona"]
    if is_afflicted_active("mks_Moon", natal):
        score += int(round(_CFG["emotional"]["moon_mks"] * aff_mult("mks_Moon", natal))) or _CFG["emotional"]["moon_mks"]
    if is_afflicted_active("gandanta_Moon", natal):
        score += int(round(_CFG["emotional"]["moon_gandanta"] * aff_mult("gandanta_Moon", natal))) or _CFG["emotional"]["moon_gandanta"]

    # --- New resolver enrichments (Kemadruma, Vish Yoga, Chesta Bala, Pushkara) ---
    _kemadruma_active = is_afflicted_active("kemadruma", natal)
    if _kemadruma_active:
        score += int(round(_CFG["emotional"]["kemadruma"] * aff_mult("kemadruma", natal))) or _CFG["emotional"]["kemadruma"]
    _vish_yoga_active = is_afflicted_active("vish_yoga", natal)
    if _vish_yoga_active:
        score += int(round(_CFG["emotional"]["vish_yoga"] * aff_mult("vish_yoga", natal))) or _CFG["emotional"]["vish_yoga"]
    if dr_moon_e:
        if dr_moon_e.get("has_chesta_bala"):
            score += _CFG["emotional"]["moon_chesta_bala"]
        if dr_moon_e.get("is_pushkara"):
            score += _CFG["emotional"]["moon_pushkara"]

    # Nakshatra stability bonus/penalty — thresholds from loyalty_config.py THRESHOLDS
    nak_idx = md.get("nakshatra_index")
    if nak_idx is None:
        try: nak_idx = int(float(md.get("longitude", 0)) % 360 / 13.3333) + 1
        except: nak_idx = 1
    nak_stab = _NAK_STABILITY.get(int(nak_idx), 0.5)
    nak_name = md.get("nakshatra") or "Unknown"
    if nak_stab >= _TH["nak_stable_high"]:
        score += _CFG["emotional"]["nak_stable"]
    elif nak_stab < _TH["nak_stable_low"]:
        score += _CFG["emotional"]["nak_volatile"]

    score = max(0, min(25, score))
    return {
        "score": score, "max": 25,
        "pct": round(score/25*100),
        "label": _dim_label(score, 25),
        "flags": {
            "moon_house": mhse, "moon_rashi": mrash,
            "moon_strength": round(mstr),
            "is_exalted": bool(md.get("is_exalted")),
            "sign_type": ("fixed" if mrash in FIXED_SIGNS else "dual" if mrash in DUAL_SIGNS else "movable"),
            "nakshatra": nak_name, "nakshatra_stability": nak_stab,
            "rahu_conjunct_moon": rahu_conj_moon,
            "saturn_conjunct_moon": sat_conj_moon,
            "mars_conjunct_moon": mars_conj_moon,
            "rahu_aspects_moon": rahu_asp_moon,
            "jupiter_aspects_moon": "Jupiter" in received,
            "unafflicted": not afflicted,
            "gajakesari_moon": gajakesari_moon,
            "kemadruma": _kemadruma_active,
            "vish_yoga": _vish_yoga_active,
            "moon_chesta_bala": bool(dr_moon_e and dr_moon_e.get("has_chesta_bala")),
            "moon_pushkara": bool(dr_moon_e and dr_moon_e.get("is_pushkara")),
        },
    }


# ===========================================================================
# DIMENSION 2 — ROMANTIC / SEXUAL LOYALTY  (max 25)
# Venus (romantic values) + Mars (physical impulse control)
# Ref: BPHS ch. 24; Phaladeepika ch. 13
# ===========================================================================
def _dim_romantic_loyalty(natal: dict) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    vd    = planets.get("Venus") or {}
    md    = planets.get("Mars")  or {}
    vrash = vd.get("rashi") or ""
    vhse  = _gph("Venus", houses, house_str)
    mars_h= _gph("Mars",  houses, house_str)
    vstr  = _str(natal, "Venus")
    mstr  = _str(natal, "Mars")
    vrcvd = _ra("Venus", planets)
    mrcvd = _ra("Mars",  planets)
    rahu_h= _gph("Rahu", houses, house_str)

    score = _CFG["bases"]["romantic"]  # base (see loyalty_config.py)

    # --- Venus bonuses / penalties ---
    v_own_exalt = bool(vd.get("is_exalted")) or vrash in ("Taurus", "Libra")
    v_nbr       = False
    if v_own_exalt:
        score += _CFG["romantic"]["venus_own_exalt"]
    elif vd.get("is_debilitated"):
        # Centralized dignity resolver: 11-condition NBRY + vargottama/exchange/retro
        dr = get_resolved_dignity("Venus", natal)
        if dr and dr.get("is_nbr"):
            v_nbr = True
            if dr.get("nbr_strength", 0) >= 3:
                score += _CFG["romantic"]["venus_nbr"] + 1  # strong NBRY: extra bonus
            else:
                score += _CFG["romantic"]["venus_nbr"]       # partial NBRY
        elif dr and (dr.get("is_vargottama") or dr.get("is_exchange") or dr.get("is_retro_reversed")):
            v_nbr = True
            score += _CFG["romantic"]["venus_nbr"] - 1       # other cancellation: modest
        else:
            score += _CFG["romantic"]["venus_plain_debil"]

    # +4 Jupiter aspects/conjuncts Venus — full for house-conj, orb-scaled for drishti
    jup_h = _gph("Jupiter", houses, house_str)
    jup_conj_venus = vhse is not None and vhse == jup_h
    jupiter_asp_venus = jup_conj_venus or ("Jupiter" in vrcvd)
    if jup_conj_venus:
        score += _CFG["romantic"]["jupiter_asp_venus"]
    elif "Jupiter" in vrcvd:
        score += _orb_adj(_CFG["romantic"]["jupiter_asp_venus"],
                          _asp_strength("Jupiter", "Venus", planets))

    # +3 Venus in fixed sign  /  -4 Venus in dual sign
    if vrash in FIXED_SIGNS:
        score += _CFG["romantic"]["venus_fixed_sign"]
    elif vrash in DUAL_SIGNS:
        score += _CFG["romantic"]["venus_dual_sign"]

    # +2 Saturn aspect Venus — orb-scaled
    sat_asp_v = "Saturn" in vrcvd
    if sat_asp_v: score += _orb_adj(_CFG["romantic"]["saturn_asp_venus"],
                                    _asp_strength("Saturn", "Venus", planets))

    # -7 Rahu conjuncts or aspects Venus (most disruptive)
    # Conjunction = full penalty; aspect = orb-scaled
    # Mitigated if Jupiter aspects Venus → Guru grace cancels Rahu [BPHS Ch. 25]
    rahu_conj_v = vhse is not None and vhse == rahu_h
    rahu_asp_v  = "Rahu" in vrcvd
    _rv_m = aff_mult("rahu_on_Venus", natal)
    if rahu_conj_v:
        score += int(round(_CFG["romantic"]["rahu_on_venus"] * _rv_m))
    elif rahu_asp_v:
        score += int(round(_orb_adj(_CFG["romantic"]["rahu_on_venus"],
                          _asp_strength("Rahu", "Venus", planets)) * _rv_m))

    # -5 Mars conjuncts Venus (passion dominates commitment)
    # Mitigated if Saturn aspects Mars (discipline) or Jupiter aspects Venus (wisdom)
    mars_conj_v = vhse is not None and vhse == mars_h
    if mars_conj_v: score += int(round(_CFG["romantic"]["mars_conj_venus"] * aff_mult("mars_venus", natal)))

    # -4 Ketu conjuncts or aspects Venus (detachment / abnormal romantic values)
    # BPHS: Ketu in contact with Venus produces unusual or spiritually detached relationships
    ketu_h = _gph("Ketu", houses, house_str)
    ketu_conj_v = vhse is not None and vhse == ketu_h
    ketu_asp_v  = "Ketu" in vrcvd
    _kv_m = aff_mult("ketu_on_Venus", natal)
    if ketu_conj_v:
        score += int(round(_CFG["romantic"]["ketu_on_venus"] * _kv_m))
    elif ketu_asp_v:
        score += int(round(_orb_adj(_CFG["romantic"]["ketu_on_venus"],
                          _asp_strength("Ketu", "Venus", planets)) * _kv_m))

    # --- Mars penalties / corrections ---
    # -5 Mars conjunct Rahu (Angarak) — mitigated if Jupiter aspects Mars/Rahu
    mars_rahu = mars_h is not None and mars_h == rahu_h
    if mars_rahu: score += int(round(_CFG["romantic"]["mars_rahu_conj"] * aff_mult("angarak", natal)))

    # -3 Mars combust — mitigated if Mars retro/own-sign/Jupiter-aspected
    if _comb("Mars", planets): score += int(round(_CFG["romantic"]["mars_combust"] * aff_mult("combust_Mars", natal)))

    # +3 Saturn aspects Mars — orb-scaled
    sat_asp_m = "Saturn" in mrcvd
    if sat_asp_m: score += _orb_adj(_CFG["romantic"]["saturn_asp_mars"],
                                    _asp_strength("Saturn", "Mars", planets))

    # Sign dignity of Venus (Parashara)
    dig = _sign_dignity("Venus", vrash)
    if dig > 0:   score += _CFG["romantic"]["sign_dignity_bonus"]
    elif dig < 0: score += _CFG["romantic"]["sign_dignity_pen"]

    # --- Dignity-resolver bonuses / affliction penalties (Venus & Mars) ---
    dr_venus_r = get_resolved_dignity("Venus", natal)
    if dr_venus_r:
        if dr_venus_r.get("is_yoga_amplified"):
            score += _CFG["romantic"]["venus_yoga_amplified"]
        if dr_venus_r.get("is_moolatrikona"):
            score += _CFG["romantic"]["venus_moolatrikona"]
    if is_afflicted_active("mks_Venus", natal):
        score += int(round(_CFG["romantic"]["venus_mks"] * aff_mult("mks_Venus", natal))) or _CFG["romantic"]["venus_mks"]
    if is_afflicted_active("gandanta_Venus", natal):
        score += int(round(_CFG["romantic"]["venus_gandanta"] * aff_mult("gandanta_Venus", natal))) or _CFG["romantic"]["venus_gandanta"]
    if is_afflicted_active("graha_yuddha_Venus", natal):
        score += int(round(_CFG["romantic"]["venus_graha_yuddha"] * aff_mult("graha_yuddha_Venus", natal))) or _CFG["romantic"]["venus_graha_yuddha"]
    if is_afflicted_active("graha_yuddha_Mars", natal):
        score += int(round(_CFG["romantic"]["mars_graha_yuddha"] * aff_mult("graha_yuddha_Mars", natal))) or _CFG["romantic"]["mars_graha_yuddha"]

    # --- New resolver enrichments (Mangal Dosha, Pushkara, Chesta Bala) ---
    _mangal_dosha_active = is_afflicted_active("mangal_dosha", natal)
    if _mangal_dosha_active:
        score += int(round(_CFG["romantic"]["mangal_dosha"] * aff_mult("mangal_dosha", natal))) or _CFG["romantic"]["mangal_dosha"]
    if dr_venus_r:
        if dr_venus_r.get("is_pushkara"):
            score += _CFG["romantic"]["venus_pushkara"]
        if dr_venus_r.get("has_chesta_bala"):
            score += _CFG["romantic"]["venus_chesta_bala"]

    # --- Venus combustion & retrograde (BPHS ch. 26) ---
    _venus_combust = _comb("Venus", planets)
    if _venus_combust:
        score += int(round(_CFG["romantic"]["venus_combust"] * aff_mult("combust_Venus", natal))) or _CFG["romantic"]["venus_combust"]
    _venus_retro = bool(vd.get("retro"))
    if _venus_retro:
        _retro_pen = _CFG["romantic"]["venus_retrograde"]
        # Chesta Bala mitigates retrograde penalty by half
        if dr_venus_r and dr_venus_r.get("has_chesta_bala"):
            _retro_pen = _retro_pen // 2
        score += _retro_pen

    score = max(0, min(25, score))
    return {
        "score": score, "max": 25,
        "pct": round(score/25*100),
        "label": _dim_label(score, 25),
        "flags": {
            "venus_house": vhse, "venus_rashi": vrash,
            "venus_strength": round(vstr),
            "is_own_exalt": v_own_exalt,
            "is_debilitated": bool(vd.get("is_debilitated")),
            "neech_bhanga": v_nbr,
            "in_fixed_sign": vrash in FIXED_SIGNS,
            "in_dual_sign": vrash in DUAL_SIGNS,
            "jupiter_asp_venus": jupiter_asp_venus,
            "rahu_conjunct_venus": rahu_conj_v,
            "rahu_aspects_venus": rahu_asp_v,
            "saturn_asp_venus": sat_asp_v,
            "mars_conjunct_venus": mars_conj_v,
            "mars_conjunct_rahu": mars_rahu,
            "mars_combust": _comb("Mars", planets),
            "saturn_asp_mars": sat_asp_m,
            "ketu_conjunct_venus": ketu_conj_v,
            "ketu_aspects_venus": ketu_asp_v,
            "mangal_dosha": _mangal_dosha_active,
            "venus_pushkara": bool(dr_venus_r and dr_venus_r.get("is_pushkara")),
            "venus_chesta_bala": bool(dr_venus_r and dr_venus_r.get("has_chesta_bala")),
            "venus_combust": _venus_combust,
            "venus_retrograde": _venus_retro,
        },
    }


# ===========================================================================
# DIMENSION 3 — COMMITMENT STABILITY  (max 20)
# Saturn (discipline) + 7th lord (quality of commitment)
# Ref: Sanketa Nidhi; BPHS ch. 26
# ===========================================================================
def _dim_commitment_stability(natal: dict) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    karakas   = natal.get("karakas") or {}
    sd    = planets.get("Saturn") or {}
    sstr  = _str(natal, "Saturn")
    shse  = _gph("Saturn", houses, house_str)
    srash = sd.get("rashi") or ""
    h7lord= (houses.get("H7") or {}).get("lord") or ""

    score = _CFG["bases"]["commitment"]  # base (see loyalty_config.py)

    # +6 strong Saturn (str >= 60 or own/exalt)  [loyalty_config: COMMITMENT["saturn_strong"]]
    sat_strong = sstr >= 60 or bool(sd.get("is_exalted")) or srash in ("Capricorn","Aquarius")
    sat_weak   = sstr < 40 and not sd.get("is_exalted") and not (srash in ("Capricorn","Aquarius"))
    # Saturn NBRY: debilitated in Aries but cancelled → not weak, possibly strong
    if sd.get("is_debilitated") and not sat_strong:
        dr_sat = get_resolved_dignity("Saturn", natal)
        if dr_sat and (dr_sat.get("is_nbr") or dr_sat.get("is_vargottama") or dr_sat.get("is_exchange") or dr_sat.get("is_retro_reversed")):
            sat_weak = False
            if dr_sat.get("is_nbr") and dr_sat.get("nbr_strength", 0) >= 3:
                sat_strong = True  # strong NBRY: effectively recovered
    if sat_strong:  score += _CFG["commitment"]["saturn_strong"]
    elif sat_weak:  score += _CFG["commitment"]["saturn_weak"]

    # +4 Saturn aspects Venus OR 7th house
    # H7 incoming drishti is sign-based → full strength; Venus drishti_received → orb-scaled
    h7aspectors  = _h7in(natal)
    sat_asp_7    = "Saturn" in h7aspectors
    sat_asp_v    = "Saturn" in _ra("Venus", planets)
    if sat_asp_7:
        score += _CFG["commitment"]["saturn_asp_venus_or_h7"]
    elif sat_asp_v:
        score += _orb_adj(_CFG["commitment"]["saturn_asp_venus_or_h7"],
                          _asp_strength("Saturn", "Venus", planets))

    # 7th lord tiered bonus: exalted (+8) > own (+6) > strong (+4) / -3 afflicted
    lord_strong = False; lord_aff = False; lord_exalted = False; lord_own = False
    if h7lord:
        ld    = (planets.get(h7lord) or {})
        lstr  = _str(natal, h7lord)
        lrash = ld.get("rashi") or ""
        lhse  = _gph(h7lord, houses, house_str)
        nbr_l = False
        lord_exalted = bool(ld.get("is_exalted"))
        lord_own     = lrash in (PLANET_OWN_SIGNS.get(h7lord) or set())
        lord_strong  = lstr >= 60 or lord_exalted or lord_own
        if ld.get("is_debilitated"):
            # Centralized dignity resolver: comprehensive NBRY + vargottama/exchange/retro
            dr_7l = get_resolved_dignity(h7lord, natal)
            if dr_7l and (dr_7l.get("is_nbr") or dr_7l.get("is_vargottama") or dr_7l.get("is_exchange") or dr_7l.get("is_retro_reversed")):
                nbr_l = True
                if dr_7l.get("is_nbr") and dr_7l.get("nbr_strength", 0) >= 3:
                    lord_strong = True  # strong NBRY: raja-yoga-kara
                # else: cancellation removes affliction but doesn't make strong
        lord_aff = (
            (bool(ld.get("is_debilitated")) and not nbr_l)
            or _comb(h7lord, planets)
            or lhse in DUSTHANA
        )
        if lord_exalted:     score += _CFG["commitment"]["h7lord_exalted"]
        elif lord_own:       score += _CFG["commitment"]["h7lord_own"]
        elif lord_strong:    score += _CFG["commitment"]["h7lord_strong"]
        elif lord_aff:       score += _CFG["commitment"]["h7lord_afflicted"]

    # +2 Saturn in kendra/trine
    if shse in KENDRA or shse in TRIKONA:
        score += _CFG["commitment"]["saturn_kendra_trine"]

    # -5 Rahu in 7th — mitigated if Jupiter/benefics protect H7 [BPHS Ch. 15]
    rahu_h = _gph("Rahu", houses, house_str)
    _h7m = aff_mult("malefics_h7", natal)
    if rahu_h == 7:
        score += int(round(_CFG["commitment"]["rahu_in_h7"] * _h7m))

    # -4 Ketu in 7th — BPHS: Ketu in the 7th causes karmic detachment/unusual spouse
    ketu_hc = _gph("Ketu", houses, house_str)
    if ketu_hc == 7:
        score += int(round(_CFG["commitment"]["ketu_in_h7"] * _h7m))

    # +2 Ketu in own sign in dusthana — destroys enemies of marriage (BPHS Ch.36 Viparita principle)
    ketu_hc = _gph("Ketu", houses, house_str)
    ketu_data = planets.get("Ketu") or {}
    ketu_rashi = ketu_data.get("rashi") or ""
    ketu_own = ketu_rashi in (PLANET_OWN_SIGNS.get("Ketu") or set()) or bool(ketu_data.get("is_exalted"))
    if ketu_own and ketu_hc in DUSTHANA:
        score += _CFG["commitment"]["ketu_own_dusthana"]

    # Darakaraka bonus — Saturn as DK = maximum commitment karaka
    is_dk = (karakas.get("Darakaraka") or {}).get("planet") == "Saturn"
    if is_dk:
        score += _CFG["commitment"]["saturn_dk_bonus"]

    # --- Dignity-resolver bonuses / affliction penalties (Saturn & H7Lord) ---
    dr_sat_c = get_resolved_dignity("Saturn", natal)
    if dr_sat_c:
        if dr_sat_c.get("is_yoga_amplified"):
            score += _CFG["commitment"]["saturn_yoga_amplified"]
        if dr_sat_c.get("is_moolatrikona"):
            score += _CFG["commitment"]["saturn_moolatrikona"]
    if is_afflicted_active("mks_Saturn", natal):
        score += int(round(_CFG["commitment"]["saturn_mks"] * aff_mult("mks_Saturn", natal))) or _CFG["commitment"]["saturn_mks"]
    if is_afflicted_active("graha_yuddha_Saturn", natal):
        score += int(round(_CFG["commitment"]["saturn_graha_yuddha"] * aff_mult("graha_yuddha_Saturn", natal))) or _CFG["commitment"]["saturn_graha_yuddha"]
    if h7lord and h7lord not in ("Rahu", "Ketu"):
        dr_h7l = get_resolved_dignity(h7lord, natal)
        if dr_h7l:
            if dr_h7l.get("is_yoga_amplified"):
                score += _CFG["commitment"]["h7lord_yoga_amplified"]
            if dr_h7l.get("is_moolatrikona"):
                score += _CFG["commitment"]["h7lord_moolatrikona"]
        if is_afflicted_active(f"mks_{h7lord}", natal):
            score += int(round(_CFG["commitment"]["h7lord_mks"] * aff_mult(f"mks_{h7lord}", natal))) or _CFG["commitment"]["h7lord_mks"]
        if is_afflicted_active(f"graha_yuddha_{h7lord}", natal):
            score += int(round(_CFG["commitment"]["h7lord_graha_yuddha"] * aff_mult(f"graha_yuddha_{h7lord}", natal))) or _CFG["commitment"]["h7lord_graha_yuddha"]

    # --- New resolver enrichments (Shakata Yoga, Chesta Bala, Lagna Lord) ---
    _shakata_yoga_active = is_afflicted_active("shakata_yoga", natal)
    if _shakata_yoga_active:
        score += int(round(_CFG["commitment"]["shakata_yoga"] * aff_mult("shakata_yoga", natal))) or _CFG["commitment"]["shakata_yoga"]
    if dr_sat_c:
        if dr_sat_c.get("has_chesta_bala"):
            score += _CFG["commitment"]["saturn_chesta_bala"]
    _h7lord_is_lagna_lord = False
    if h7lord and h7lord not in ("Rahu", "Ketu"):
        dr_h7l_ll = get_resolved_dignity(h7lord, natal)
        if dr_h7l_ll and dr_h7l_ll.get("is_lagna_lord"):
            _h7lord_is_lagna_lord = True
            score += _CFG["commitment"]["h7lord_lagna_lord"]

    # --- Papakartari / Shubhakartari on H7 (BPHS ch. 15) ---
    _pk_h7 = resolve_papakartari(7, natal)
    _pk_h7_active = _pk_h7.get("afflicted", False) and not _pk_h7.get("cancelled", False)
    _sk_h7_active = _pk_h7.get("shubhakartari", False) if "shubhakartari" in _pk_h7 else False
    if _pk_h7_active:
        score += int(round(_CFG["commitment"]["papakartari_h7"] * _pk_h7.get("multiplier", 1.0)))
    elif _sk_h7_active:
        score += _CFG["commitment"]["shubhakartari_h7"]

    score = max(0, min(20, score))
    return {
        "score": score, "max": 20,
        "pct": round(score/20*100),
        "label": _dim_label(score, 20),
        "flags": {
            "saturn_house": shse, "saturn_rashi": srash,
            "saturn_strength": round(sstr),
            "saturn_strong": sat_strong, "saturn_weak": sat_weak,
            "saturn_aspects_h7": sat_asp_7,
            "saturn_aspects_venus": sat_asp_v,
            "h7_lord": h7lord,
            "h7_lord_strong": lord_strong,
            "h7_lord_exalted": lord_exalted,
            "h7_lord_own": lord_own,
            "h7_lord_afflicted": lord_aff,
            "rahu_in_h7": rahu_h == 7,
            "ketu_in_h7": ketu_hc == 7,
            "ketu_own_dusthana": bool(ketu_own and ketu_hc in DUSTHANA),
            "saturn_is_darakaraka": is_dk,
            "saturn_kendra_trine": (shse in KENDRA or shse in TRIKONA) if shse else False,
            "shakata_yoga": _shakata_yoga_active,
            "saturn_chesta_bala": bool(dr_sat_c and dr_sat_c.get("has_chesta_bala")),
            "h7lord_lagna_lord": _h7lord_is_lagna_lord,
            "papakartari_h7": _pk_h7_active,
            "shubhakartari_h7": _sk_h7_active,
        },
    }


# ===========================================================================
# DIMENSION 4 — TEMPTATION / AFFAIR RESISTANCE  (max 20)
# Rahu disruption vs Jupiter + Saturn protection.
# Jupiter/Saturn DOMINANCE over Rahu — core principle of this model.
# When both Jupiter and Saturn are strong, resistance is very high.
# Ref: BPHS ch. 47; Saravali ch. 28
# ===========================================================================
def _dim_temptation_resistance(natal: dict, navamsa: dict = None) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    jstr = _str(natal, "Jupiter")
    sstr = _str(natal, "Saturn")
    jd   = (planets.get("Jupiter") or {})
    sd   = (planets.get("Saturn") or {})

    rahu_h = _gph("Rahu",   houses, house_str)
    moon_h = _gph("Moon",   houses, house_str)
    mars_h = _gph("Mars",   houses, house_str)
    vhse   = _gph("Venus",  houses, house_str)
    h12_pts= _pih(12, houses)

    vrcvd  = _ra("Venus", planets)
    mrcvd  = _ra("Moon",  planets)

    score = _CFG["bases"]["temptation"]  # base (start full, subtract risk — see loyalty_config.py)

    # -8 Rahu conj or aspect Venus — conjunction = full; aspect = orb-scaled
    # Mitigated if Jupiter aspects Venus → Guru grace [BPHS Ch. 25]
    rahu_conj_v2 = rahu_h is not None and rahu_h == vhse
    rahu_asp_v2  = "Rahu" in vrcvd
    rahu_ven = rahu_conj_v2 or rahu_asp_v2
    _rv_mt = aff_mult("rahu_on_Venus", natal)
    if rahu_conj_v2:
        score += int(round(_CFG["temptation"]["rahu_venus"] * _rv_mt))
    elif rahu_asp_v2:
        score += int(round(_orb_adj(_CFG["temptation"]["rahu_venus"],
                          _asp_strength("Rahu", "Venus", planets)) * _rv_mt))

    # -7 Rahu in 7th house — mitigated if Jupiter/benefics protect H7
    _h7mt = aff_mult("malefics_h7", natal)
    if rahu_h == 7: score += int(round(_CFG["temptation"]["rahu_h7"] * _h7mt))

    # -4 Ketu in 7th house — withdrawal / karmic detachment from partnership (BPHS)
    ketu_ht = _gph("Ketu", houses, house_str)
    if ketu_ht == 7: score += int(round(_CFG["temptation"]["ketu_h7"] * _h7mt))

    # -6 Rahu conjunct Moon (emotional boundary-crossing) — mitigated if Jupiter protects Moon
    rahu_conj_moon = moon_h is not None and moon_h == rahu_h
    if rahu_conj_moon: score += int(round(_CFG["temptation"]["rahu_moon"] * aff_mult("rahu_on_Moon", natal)))

    # -5 Rahu conjunct Mars (explosive desire) — mitigated if Jupiter/Saturn on Mars
    rahu_conj_mars = mars_h is not None and mars_h == rahu_h
    if rahu_conj_mars: score += int(round(_CFG["temptation"]["rahu_mars"] * aff_mult("angarak", natal)))

    # -4 strong 12th house temptation (Venus in H12 or 2+ malefics in H12)
    # Mitigated if Jupiter aspects H12 or Venus dignified in H12
    mal12 = [p for p in h12_pts if p in NATURAL_MALEFICS]
    strong_h12_risk = ("Venus" in h12_pts) or (len(mal12) >= 2)
    if strong_h12_risk: score += int(round(_CFG["temptation"]["strong_h12"] * aff_mult("h12_temptation", natal)))

    # --- MKS weakens Venus/Moon → less resistance to temptation ---
    if is_afflicted_active("mks_Venus", natal):
        score += int(round(_CFG["temptation"]["venus_mks_weaken"] * aff_mult("mks_Venus", natal))) or _CFG["temptation"]["venus_mks_weaken"]
    if is_afflicted_active("mks_Moon", natal):
        score += int(round(_CFG["temptation"]["moon_mks_weaken"] * aff_mult("mks_Moon", natal))) or _CFG["temptation"]["moon_mks_weaken"]

    # --- PROTECTION: Jupiter + Saturn override ---
    # Jupiter: dharmic will — conscience prevents acting on temptation
    jup_strong = jstr >= 65 or bool(jd.get("is_exalted")) or (jd.get("rashi") in (PLANET_OWN_SIGNS.get("Jupiter") or set()))
    # Jupiter NBRY: debilitated in Capricorn but cancelled → qualifies for protection
    if jd.get("is_debilitated") and not jup_strong:
        dr_jup = get_resolved_dignity("Jupiter", natal)
        if dr_jup and dr_jup.get("is_nbr") and dr_jup.get("nbr_strength", 0) >= 3:
            jup_strong = True
    if jup_strong: score += _CFG["temptation"]["jupiter_protection"]

    # Saturn: self-restraint — discipline suppresses acting-out
    sat_strong = sstr >= 60 or bool(sd.get("is_exalted")) or (sd.get("rashi") in ("Capricorn","Aquarius"))
    # Saturn NBRY: debilitated but cancelled → qualifies for protection
    if sd.get("is_debilitated") and not sat_strong:
        dr_sat2 = get_resolved_dignity("Saturn", natal)
        if dr_sat2 and dr_sat2.get("is_nbr") and dr_sat2.get("nbr_strength", 0) >= 3:
            sat_strong = True
    if sat_strong: score += _CFG["temptation"]["saturn_protection"]

    # SYNERGY BONUS: Both Jupiter AND Saturn strong = ethical backbone
    # Even Rahu on Venus cannot override when both are strong — BPHS principle
    if jup_strong and sat_strong:
        score += _CFG["temptation"]["jup_sat_synergy"]

    # +2 per dusthana house aspected by Jupiter (max 2 counted) — BPHS Ch.15
    # Jupiter's 5th/7th/9th drishti purifies malefic houses, preventing secret affairs/enemies
    jup_h  = _gph("Jupiter", houses, house_str)
    jup_dusthana_count = 0
    if jup_h is not None:
        jup_asp_houses = set()
        # Jupiter special aspects: 5th, 7th, 9th from its position
        # Uses canonical formula from aspects_analyzer.py: ((house + drishti - 2) % 12) + 1
        for off in [5, 7, 9]:
            asp_h = ((jup_h + off - 2) % 12) + 1
            jup_asp_houses.add(asp_h)
        jup_asp_houses.add(jup_h)  # conjunction = same house
        jup_dusthana_count = min(2, len(jup_asp_houses & DUSTHANA))
    if jup_dusthana_count > 0:
        score += _CFG["temptation"]["jup_dusthana_purify"] * jup_dusthana_count

    # +2 Rahu-Ketu axis NOT on 1-7 or 2-8 — nodes away from marriage/family axis
    ketu_ht2 = _gph("Ketu", houses, house_str)
    rahu_ketu_good_axis = True
    if rahu_h is not None and ketu_ht2 is not None:
        axis = frozenset({rahu_h, ketu_ht2})
        _BAD_AXES = [frozenset({1, 7}), frozenset({2, 8})]
        if axis in _BAD_AXES:
            rahu_ketu_good_axis = False
    if rahu_ketu_good_axis:
        score += _CFG["temptation"]["rahu_ketu_good_axis"]

    # D9 Venus strong: adds another layer of protection
    if navamsa and _d9_strong("Venus", navamsa): score += _CFG["temptation"]["d9_venus_protection"]

    # --- New resolver enrichment (Kala Sarpa Yoga) ---
    _kala_sarpa_active = is_afflicted_active("kala_sarpa", natal)
    if _kala_sarpa_active:
        score += int(round(_CFG["temptation"]["kala_sarpa"] * aff_mult("kala_sarpa", natal))) or _CFG["temptation"]["kala_sarpa"]

    # --- 8th house expansion (BPHS ch. 34: H8 = hidden desires & secrets) ---
    h8_pts = _pih(8, houses)
    h8_sign = None
    for s, hdata in (houses or {}).items():
        if isinstance(hdata, dict) and hdata.get("house") == 8:
            h8_sign = s
            break
    h8_lord = SIGN_LORDS.get(h8_sign) if h8_sign else None
    _h8_lord_weak = False
    _h8_lord_strong = False
    if h8_lord and h8_lord not in ("Rahu", "Ketu"):
        h8l_str = _str(natal, h8_lord)
        h8l_data = planets.get(h8_lord) or {}
        if h8l_str < 35 or h8l_data.get("is_debilitated"):
            _h8_lord_weak = True
            score += _CFG["temptation"]["h8_lord_weak"]
        elif h8l_str >= 60 or h8l_data.get("is_exalted") or h8l_data.get("rashi") in (h8_sign,):
            _h8_lord_strong = True
            score += _CFG["temptation"]["h8_lord_strong"]
    _rahu_ketu_h8 = ("Rahu" in h8_pts) or ("Ketu" in h8_pts)
    if _rahu_ketu_h8:
        score += _CFG["temptation"]["rahu_ketu_in_h8"]
    _mars_h8 = "Mars" in h8_pts
    if _mars_h8:
        score += _CFG["temptation"]["mars_in_h8"]

    score = max(0, min(20, score))
    return {
        "score": score, "max": 20,
        "pct": round(score/20*100),
        "label": _dim_label(score, 20),
        "flags": {
            "rahu_house": rahu_h,
            "rahu_venus_affliction": rahu_ven,
            "rahu_in_h7": rahu_h == 7,
            "ketu_in_h7": ketu_ht == 7,
            "rahu_conj_moon": rahu_conj_moon,
            "rahu_conj_mars": rahu_conj_mars,
            "strong_h12_risk": strong_h12_risk,
            "jupiter_strong": jup_strong,
            "saturn_strong": sat_strong,
            "jup_sat_synergy": jup_strong and sat_strong,
            "jup_dusthana_purify": jup_dusthana_count,
            "rahu_ketu_good_axis": rahu_ketu_good_axis,
            "d9_venus_protection": bool(navamsa and _d9_strong("Venus", navamsa)),
            "kala_sarpa": _kala_sarpa_active,
            "h8_lord_weak": _h8_lord_weak,
            "h8_lord_strong": _h8_lord_strong,
            "rahu_ketu_in_h8": _rahu_ketu_h8,
            "mars_in_h8": _mars_h8,
        },
    }


# ===========================================================================
# DIMENSION 5 — MORAL / DHARMA FACTOR  (max 10)
# Jupiter as ethical conscience — the "will not cheat" factor
# When Jupiter is strong, OVERRIDES Rahu/Venus afflictions
# Ref: Saravali ch. 28; BPHS ch. 16
# ===========================================================================
def _dim_moral_dharma(natal: dict, navamsa: dict = None) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    jd    = planets.get("Jupiter") or {}
    jstr  = _str(natal, "Jupiter")
    jrash = jd.get("rashi") or ""

    vrcvd = _ra("Venus", planets)
    mrcvd = _ra("Moon",  planets)
    jrcvd = _ra("Jupiter", planets)

    score = _CFG["bases"]["dharma"]  # base (see loyalty_config.py)

    # +5 Jupiter exalted/own or strength >= 65  [loyalty_config: DHARMA["jupiter_strong"]]
    jup_strong = jstr >= 65 or bool(jd.get("is_exalted")) or jrash in (PLANET_OWN_SIGNS.get("Jupiter") or set())
    jup_weak   = jstr < 35  and not jd.get("is_exalted")
    # Jupiter NBRY: debilitated but cancelled → not weak, possibly strong
    if jd.get("is_debilitated") and not jup_strong:
        dr_jup_d = get_resolved_dignity("Jupiter", natal)
        if dr_jup_d and (dr_jup_d.get("is_nbr") or dr_jup_d.get("is_vargottama") or dr_jup_d.get("is_exchange")):
            jup_weak = False
            if dr_jup_d.get("is_nbr") and dr_jup_d.get("nbr_strength", 0) >= 3:
                jup_strong = True
    if jup_strong:  score += _CFG["dharma"]["jupiter_strong"]
    elif jup_weak:  score += _CFG["dharma"]["jupiter_weak"]

    # +3 Jupiter aspects Venus or Moon — orb-scaled (use max strength of the two)
    jup_asp_venus = "Jupiter" in vrcvd
    jup_asp_moon  = "Jupiter" in mrcvd
    if jup_asp_venus or jup_asp_moon:
        _jstr = max(
            _asp_strength("Jupiter", "Venus",   planets) if jup_asp_venus else 0.0,
            _asp_strength("Jupiter", "Moon",    planets) if jup_asp_moon  else 0.0,
        ) or 1.0   # 1.0 fallback for plain-string entries or house conjunctions
        score += _orb_adj(_CFG["dharma"]["jup_asp_venus_or_moon"], _jstr)

    # +2 D9 Jupiter strong (after-marriage dharmic protection)
    if navamsa and _d9_strong("Jupiter", navamsa):
        score += _CFG["dharma"]["d9_jupiter_strong"]

    # +2 Sun in own sign (Leo) or exalted (Aries) — Surya = atma-karaka, dharma backbone
    sun_d = planets.get("Sun") or {}
    sun_rashi = sun_d.get("rashi") or ""
    sun_own_exalt = bool(sun_d.get("is_exalted")) or sun_rashi in (PLANET_OWN_SIGNS.get("Sun") or set())
    if sun_own_exalt:
        score += _CFG["dharma"]["sun_own_exalt"]

    # +2 Gajakesari Yoga — Jupiter in kendra (1/4/7/10) from Moon
    # BPHS Ch.36: confers wisdom, moral authority, and reputation protection
    jup_h  = _gph("Jupiter", houses, house_str)
    moon_h = _gph("Moon",    houses, house_str)
    gajakesari = False
    if jup_h is not None and moon_h is not None:
        _jup_from_moon = (jup_h - moon_h) % 12 + 1
        if _jup_from_moon in KENDRA:
            gajakesari = True
            score += _CFG["dharma"]["gajakesari"]

    # -3 Rahu influences Jupiter — conjunction = full; aspect = orb-scaled
    rahu_h = _gph("Rahu", houses, house_str)
    rahu_conj_jup = jup_h is not None and jup_h == rahu_h
    rahu_asp_jup  = "Rahu" in jrcvd
    _rj_m = aff_mult("rahu_on_Jupiter", natal)
    if rahu_conj_jup:
        score += int(round(_CFG["dharma"]["rahu_on_jupiter"] * _rj_m))
    elif rahu_asp_jup:
        score += int(round(_orb_adj(_CFG["dharma"]["rahu_on_jupiter"],
                          _asp_strength("Rahu", "Jupiter", planets)) * _rj_m))

    # --- Dignity-resolver bonuses / affliction penalties (Jupiter) ---
    dr_jup_dh = get_resolved_dignity("Jupiter", natal)
    if dr_jup_dh:
        if dr_jup_dh.get("is_yoga_amplified"):
            score += _CFG["dharma"]["jup_yoga_amplified"]
        if dr_jup_dh.get("is_moolatrikona"):
            score += _CFG["dharma"]["jup_moolatrikona"]
    if is_afflicted_active("mks_Jupiter", natal):
        score += int(round(_CFG["dharma"]["jup_mks"] * aff_mult("mks_Jupiter", natal))) or _CFG["dharma"]["jup_mks"]
    if is_afflicted_active("gandanta_Jupiter", natal):
        score += int(round(_CFG["dharma"]["jup_gandanta"] * aff_mult("gandanta_Jupiter", natal))) or _CFG["dharma"]["jup_gandanta"]
    if is_afflicted_active("graha_yuddha_Jupiter", natal):
        score += int(round(_CFG["dharma"]["jup_graha_yuddha"] * aff_mult("graha_yuddha_Jupiter", natal))) or _CFG["dharma"]["jup_graha_yuddha"]

    # --- New resolver enrichments (Sun-Saturn, Chesta Bala) ---
    _sun_saturn_active = is_afflicted_active("sun_saturn", natal)
    if _sun_saturn_active:
        score += int(round(_CFG["dharma"]["sun_saturn_pen"] * aff_mult("sun_saturn", natal))) or _CFG["dharma"]["sun_saturn_pen"]
    if dr_jup_dh:
        if dr_jup_dh.get("has_chesta_bala"):
            score += _CFG["dharma"]["jupiter_chesta_bala"]

    score = max(0, min(10, score))
    return {
        "score": score, "max": 10,
        "pct": round(score/10*100),
        "label": _dim_label(score, 10),
        "flags": {
            "jupiter_house": jup_h,
            "jupiter_rashi": jrash,
            "jupiter_strength": round(jstr),
            "jupiter_strong": jup_strong,
            "jupiter_weak": jup_weak,
            "jup_aspects_venus": jup_asp_venus,
            "jup_aspects_moon": jup_asp_moon,
            "rahu_conjunct_jupiter": rahu_conj_jup,
            "rahu_aspects_jupiter": rahu_asp_jup,
            "sun_own_exalt": sun_own_exalt,
            "gajakesari": gajakesari,
            "d9_jupiter_strong": bool(navamsa and _d9_strong("Jupiter", navamsa)),
            "sun_saturn": _sun_saturn_active,
            "jupiter_chesta_bala": bool(dr_jup_dh and dr_jup_dh.get("has_chesta_bala")),
        },
    }


# ===========================================================================
# D9 ADJUSTMENT  (approx −6 to +19)
# D9 = long-term marital loyalty layer (Navamsa = marriage chart)
# Greater weight given to D9 for loyalty_after_marriage output
# ===========================================================================
def _adj_navamsa(natal: dict, navamsa: dict) -> dict:
    if not navamsa:
        return {"points": 0, "available": False, "flags": {}}

    houses   = navamsa.get("houses")  or {}
    hstr     = navamsa.get("house_strengths") or {}
    pts = 0

    # +4 D9 Venus strong (exalt/own/kendra-with-str AND not Rahu-afflicted)
    ven_strong = _d9_strong("Venus", navamsa)
    ven_rahu   = _d9_rahu_afflicts("Venus", navamsa)
    if ven_strong and not ven_rahu: pts += _CFG["navamsa"]["venus_strong"]

    # -6 D9 Venus afflicted by Rahu (marital relationship poisoned at karmic level)
    if ven_rahu: pts += _CFG["navamsa"]["venus_rahu"]

    # +4 D9 7th lord strong
    d9_h7lord = (houses.get("H7") or {}).get("lord") or ""
    if d9_h7lord and _d9_strong(d9_h7lord, navamsa): pts += _CFG["navamsa"]["h7lord_strong"]

    # +3 D9 Jupiter strong
    if _d9_strong("Jupiter", navamsa): pts += _CFG["navamsa"]["jupiter_strong"]

    # +2 D9 Saturn strong
    if _d9_strong("Saturn", navamsa): pts += _CFG["navamsa"]["saturn_strong"]

    # Vargottama bonuses (same rashi in D1 and D9 = doubled strength)
    v_vargo = _is_vargottama("Venus",   natal, navamsa)
    j_vargo = _is_vargottama("Jupiter", natal, navamsa)
    s_vargo = _is_vargottama("Saturn",  natal, navamsa)
    if v_vargo: pts += _CFG["navamsa"]["venus_vargottama"]
    if j_vargo: pts += _CFG["navamsa"]["jupiter_vargottama"]
    if s_vargo: pts += _CFG["navamsa"]["saturn_vargottama"]

    # --- BASELINE SUBTRACTION -------------------------------------------
    # Subtracting the baseline CENTRES the D9 adjustment around zero for an
    # average chart (1 decently-placed planet in D9 ~ baseline raw points).
    # Effect: average chart gets D9 adj ~0; strong D9 = positive; weak D9 = negative.
    # This prevents D9 from acting as a universal score inflator.
    _baseline = _CFG["navamsa"].get("baseline", 0)
    pts = pts - _baseline
    # Cap so even a catastrophic D9 can't wipe out a strong D1 completely
    pts = max(-12, min(15, pts))

    return {
        "points": pts,
        "available": True,
        "flags": {
            "d9_venus_strong": ven_strong,
            "d9_venus_rahu_afflicted": ven_rahu,
            "d9_h7lord": d9_h7lord,
            "d9_h7lord_strong": bool(d9_h7lord and _d9_strong(d9_h7lord, navamsa)),
            "d9_jupiter_strong": _d9_strong("Jupiter", navamsa),
            "d9_saturn_strong":  _d9_strong("Saturn",  navamsa),
            "venus_vargottama":  v_vargo,
            "jupiter_vargottama": j_vargo,
            "saturn_vargottama":  s_vargo,
        },
    }


# ===========================================================================
# DARAKARAKA ADJUSTMENT  (approx −7 to +6)
# Jaimini Darakaraka = planet with lowest sign-degree = natal spouse karaka
# ===========================================================================
def _adj_darakaraka(natal: dict) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}
    house_str = natal.get("house_strengths") or {}
    karakas   = natal.get("karakas") or {}
    dk_info   = karakas.get("Darakaraka") or {}
    dk_planet = dk_info.get("planet") or ""
    if not dk_planet or dk_planet not in planets:
        dk_planet = (houses.get("H7") or {}).get("lord") or ""
    if not dk_planet:
        return {"points": 0, "dk_planet": None, "flags": {}}

    dkd   = (planets.get(dk_planet) or {})
    dkstr = _str(natal, dk_planet)
    dkh   = _gph(dk_planet, houses, house_str)
    dkr   = dkd.get("rashi") or ""
    pts   = 0

    # +3 strong DK (exalt/own/str >= 60)
    dk_strong = dkstr >= 60 or bool(dkd.get("is_exalted")) or dkr in (PLANET_OWN_SIGNS.get(dk_planet) or set())
    # DK NBRY: debilitated but cancelled → qualifies as strong
    if dkd.get("is_debilitated") and not dk_strong:
        dr_dk = get_resolved_dignity(dk_planet, natal)
        if dr_dk and dr_dk.get("is_nbr") and dr_dk.get("nbr_strength", 0) >= 3:
            dk_strong = True
    if dk_strong: pts += _CFG["darakaraka"]["dk_strong"]

    # +3 DK in 1st / 5th / 7th (partner energy in dharmic houses)
    if dkh in {1, 4, 5, 7, 9}: pts += _CFG["darakaraka"]["dk_favorable_house"]

    # -4 DK in dusthana (6/8/12)
    if dkh in DUSTHANA: pts += _CFG["darakaraka"]["dk_dusthana"]

    # -3 DK conjunct Rahu or Ketu (karmic confusion about partner)
    rahu_h = _gph("Rahu", houses, house_str)
    ketu_h = _gph("Ketu", houses, house_str)
    dk_rahu_ketu = (dkh is not None and (dkh == rahu_h or dkh == ketu_h))
    if dk_rahu_ketu: pts += _CFG["darakaraka"]["dk_rahu_ketu_conj"]

    # Planet nature inherent loyalty quality (sourced from loyalty_config.py DARAKARAKA)
    _DK_NATURE = {
        "Jupiter": _CFG["darakaraka"]["nature_jupiter"],
        "Saturn":  _CFG["darakaraka"]["nature_saturn"],
        "Venus":   _CFG["darakaraka"]["nature_venus"],
        "Mars":    _CFG["darakaraka"]["nature_mars"],
        "Rahu":    _CFG["darakaraka"]["nature_rahu"],
        "Ketu":    _CFG["darakaraka"]["nature_ketu"],
    }
    pts += _DK_NATURE.get(dk_planet, _CFG["darakaraka"]["nature_default"])

    return {
        "points": pts,
        "dk_planet": dk_planet,
        "flags": {
            "dk_house": dkh, "dk_rashi": dkr, "dk_strength": round(dkstr),
            "dk_strong": dk_strong,
            "dk_in_favorable": dkh in {1, 4, 5, 7, 9} if dkh else False,
            "dk_in_dusthana":  dkh in DUSTHANA   if dkh else False,
            "dk_rahu_ketu_conj": dk_rahu_ketu,
        },
    }


# ===========================================================================
# UPAPADA LAGNA (A12) ADJUSTMENT  (approx −5 to +4)
# Jaimini Sutras: Arudha of 12th = spouse & marriage sustenance indicator
# ===========================================================================
def _adj_upapada(natal: dict) -> dict:
    planets   = natal.get("planets") or {}
    houses    = natal.get("houses") or {}

    try:
        ul_data = _compute_upapada(houses, planets)
    except Exception:
        return {"points": 0, "flags": {}}

    ul_lord = ul_data.get("upapada_lord")
    ul_dignity = ul_data.get("upapada_lord_dignity", "neutral")
    second_lord = ul_data.get("second_from_upapada_lord")
    pts = 0

    # UL lord strength
    _ul_lord_strong = False
    _ul_lord_weak = False
    if ul_lord and ul_lord in planets:
        ul_str = _str(natal, ul_lord)
        ul_pd = planets.get(ul_lord) or {}
        if ul_dignity in ("exalted", "own_sign") or ul_str >= 60:
            _ul_lord_strong = True
            pts += _CFG["upapada"]["ul_lord_strong"]
        elif ul_dignity == "debilitated" or ul_str < 35:
            _ul_lord_weak = True
            pts += _CFG["upapada"]["ul_lord_weak"]

    # Benefic / malefic aspects on UL sign (check planets aspecting UL house)
    ul_sign = ul_data.get("arudha_sign")
    ul_house_no = None
    if ul_sign:
        for s, hdata in (houses or {}).items():
            if isinstance(hdata, dict) and s == ul_sign:
                ul_house_no = hdata.get("house")
                break
    _ul_benefic_asp = False
    _ul_malefic_asp = False
    if ul_house_no:
        ul_occ = _pih(ul_house_no, houses)
        if "Jupiter" in ul_occ or "Venus" in ul_occ:
            _ul_benefic_asp = True
            pts += _CFG["upapada"]["ul_benefic_aspect"]
        if "Rahu" in ul_occ or "Saturn" in ul_occ:
            _ul_malefic_asp = True
            pts += _CFG["upapada"]["ul_malefic_aspect"]

    # 2nd from UL — sustenance of marriage
    _second_ok = False
    _second_bad = False
    if second_lord and second_lord in planets:
        sl_str = _str(natal, second_lord)
        sl_data = planets.get(second_lord) or {}
        if sl_str >= 55 or sl_data.get("is_exalted"):
            _second_ok = True
            pts += _CFG["upapada"]["second_from_ul_ok"]
        elif sl_str < 35 or sl_data.get("is_debilitated"):
            _second_bad = True
            pts += _CFG["upapada"]["second_from_ul_bad"]

    return {
        "points": pts,
        "flags": {
            "ul_sign": ul_sign,
            "ul_lord": ul_lord,
            "ul_lord_dignity": ul_dignity,
            "ul_lord_strong": _ul_lord_strong,
            "ul_lord_weak": _ul_lord_weak,
            "ul_benefic_aspect": _ul_benefic_asp,
            "ul_malefic_aspect": _ul_malefic_asp,
            "second_from_ul_ok": _second_ok,
            "second_from_ul_bad": _second_bad,
        },
    }


# ===========================================================================
# MAIN ENTRY POINT
# ===========================================================================
def generate_loyalty_report(
    natal: Dict[str, Any],
    navamsa: Optional[Dict[str, Any]] = None,
    options: Optional[Dict[str, Any]] = None,
    active_dasha: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute multi-dimensional loyalty analysis.

    Dimensions (max 100 core):
        emotional_loyalty       25
        romantic_loyalty        25
        commitment_stability    20
        temptation_resistance   20
        moral_dharma            10

    Plus D9 adjustment (-6 to +19), Darakaraka adjustment (-7 to +6),
    and Upapada Lagna adjustment (-5 to +4).
    Returns: summary, details, active_dasha context, llm_context.
    """
    options = options or {}

    # ---- Ensure dignity resolution is available (idempotent) ----
    if not natal.get("dignity_resolved"):
        try:
            from app.core.analysis.dignity_resolver import enrich_natal_with_dignity as _enrich
            _enrich(natal)
        except Exception:
            pass  # graceful: code falls back to raw checks

    # ---- Ensure affliction resolution is available (idempotent) ----
    if not natal.get("afflictions_resolved"):
        try:
            enrich_natal_with_afflictions(natal, navamsa)
        except Exception:
            pass  # graceful: penalties apply at full strength if resolver fails

    # ---- 5 core dimensions ------------------------------------------------
    em = _dim_emotional_loyalty(natal)
    ro = _dim_romantic_loyalty(natal)
    cm = _dim_commitment_stability(natal)
    tr = _dim_temptation_resistance(natal, navamsa)
    md = _dim_moral_dharma(natal, navamsa)

    core_score = em["score"] + ro["score"] + cm["score"] + tr["score"] + md["score"]

    # ---- adjustments -------------------------------------------------------
    d9  = _adj_navamsa(natal, navamsa)
    dk  = _adj_darakaraka(natal)
    ul  = _adj_upapada(natal)

    raw_overall = core_score + d9["points"] + dk["points"] + ul["points"]
    overall     = max(0.0, min(100.0, float(raw_overall)))

    # loyalty_after_marriage amplifies D9 influence (marriage chart matters more once married)
    # years_married → smooth multiplier 1.0 → 2.0 over 15 years
    # loyalty_after_marriage=True (binary) → 1.5× (mid-marriage default)
    # Neither provided → 2.0 to show the maximum post-marriage scenario
    ym = options.get("years_married")
    if ym is not None:
        _d9_mlt = min(2.0, 1.0 + int(ym) / 15.0)
    elif options.get("loyalty_after_marriage"):
        _d9_mlt = 1.5
    else:
        _d9_mlt = 2.0
    lam_raw = max(0.0, min(100.0, float(core_score + d9["points"] * _d9_mlt + dk["points"] + ul["points"])))

    cheating_risk = round(100.0 - overall, 1)

    # Behavioral loyalty: emotional consistency + temptation resistance.
    # These capture actual character/behavior — independent of karmic
    # Venus placement, D9 navamsha, and Darakaraka indicators.
    behavioral_loyalty_pct = round(
        (em["score"] / 25.0 + tr["score"] / 20.0) / 2.0 * 100.0, 1
    )
    behavioral_risk_pct = round(100.0 - behavioral_loyalty_pct, 1)

    # ---- Jupiter/Saturn dominance flag ------------------------------------
    # Commitment >= 18/20 AND dharma >= 8/10 = ethical backbone present
    _dom = _CFG["dominance"]
    jup_sat_dominant = (cm["score"] >= _dom["commitment_min"] and md["score"] >= _dom["dharma_min"])

    # ---- dimensions output ------------------------------------------------
    def _ds(dim, mx):
        pct = round(dim["score"] / mx * 100, 1)
        return {"score": dim["score"], "max": mx,
                "pct": pct, "label": _dim_label(dim["score"], mx)}

    dimensions = {
        "emotional_loyalty":      _ds(em, 25),
        "romantic_loyalty":       _ds(ro, 25),
        "commitment_stability":   _ds(cm, 20),
        "temptation_resistance":  _ds(tr, 20),
        "moral_dharma":           _ds(md, 10),
    }

    # ---- dasha temporal context -------------------------------------------
    dasha_info: Dict[str, Any] = {}
    if active_dasha:
        maha  = (active_dasha.get("maha")
                 or active_dasha.get("planet")
                 or active_dasha.get("mahadasha") or "")
        antar = (active_dasha.get("antar")
                 or active_dasha.get("antardasha") or "")
        _DASHA_LOYALTY = {"Saturn", "Venus", "Jupiter", "Moon"}
        _DASHA_RISK    = {"Rahu", "Mars"}
        end_key = next(
            (k for k in ("end","md_end","maha_end") if active_dasha.get(k)), None
        )
        md_end = active_dasha.get(end_key) if end_key else None
        t_adj  = (5 if maha in _DASHA_LOYALTY else -5 if maha in _DASHA_RISK else 0)
        # Wire dasha into scored total (was informational-only before)
        if maha in _DASHA_RISK:
            overall = max(0.0, min(100.0, overall + _CFG["temptation"]["dasha_risk_planet"]))
        elif maha in _DASHA_LOYALTY:
            overall = max(0.0, min(100.0, overall + _CFG["temptation"]["dasha_safe_planet"]))
        dasha_info = {
            "mahadasha": maha, "antardasha": antar, "md_end": md_end,
            "loyalty_favorable": maha in _DASHA_LOYALTY,
            "loyalty_risky":     maha in _DASHA_RISK,
            "temporal_adjustment": t_adj,
            "note": ("{} major planetary period {} loyalty patterns".format(
                maha,
                "supports" if maha in _DASHA_LOYALTY else
                "challenges" if maha in _DASHA_RISK else
                "is neutral for"
            )),
        }

    # ---- Context note: score split explanation (character vs. karmic) -----
    _em_pct = em["score"] / 25.0 * 100
    _tr_pct = tr["score"] / 20.0 * 100
    if _em_pct >= 80 and _tr_pct >= 75 and overall < 67:
        context_note = (
            "Behavioral loyalty is strong: emotional consistency (%.0f%%) and "
            "temptation resistance (%.0f%%) score high. The overall score is "
            "partially pulled down by Vedic destiny indicators (Venus sign "
            "placement, marriage chart, spouse indicator planet position) — these reflect "
            "relationship destiny and life circumstances, not character disloyalty."
            % (_em_pct, _tr_pct)
        )
    elif overall >= 67:
        context_note = "Strong across both character and destiny-related dimensions."
    else:
        context_note = (
            "Mixed character and destiny-related indicators. Review the dimension "
            "breakdown: emotional and temptation dims reflect character; "
            "romantic, marriage chart, and spouse indicator dims reflect destiny-related factors."
        )

    # ---- LLM-oriented positive / risk summary -----------------------------
    positives: list = []
    risks: list     = []

    # Positives
    ef = em["flags"]; rf = ro["flags"]; cf = cm["flags"]
    tf = tr["flags"]; mf = md["flags"]; d9f = d9["flags"]; dkf = dk["flags"]
    ulf = ul["flags"]

    if ef.get("moon_strength",0) >= 60:           positives.append("Strong Moon — emotionally stable")
    if ef.get("jupiter_aspects_moon"):             positives.append("Jupiter influences Moon — moral emotional filter")
    if ef.get("sign_type") == "fixed":             positives.append("Moon in fixed sign — consistent affections")
    if rf.get("is_own_exalt"):                     positives.append("Venus own/exalted — naturally faithful in love")
    if rf.get("neech_bhanga"):                     positives.append("Venus Neech Bhanga (cancelled weakness) — reformed romanticism")
    if rf.get("jupiter_asp_venus"):                positives.append("Jupiter influences Venus — righteous romantic values")
    if cf.get("saturn_strong"):                    positives.append("Strong Saturn — disciplined commitment")
    if cf.get("h7_lord_strong"):                   positives.append("Strong 7th lord — healthy marriage energy")
    if mf.get("jupiter_strong"):                   positives.append("Strong Jupiter — powerful moral/spiritual conscience")
    if mf.get("jup_aspects_venus") or mf.get("jup_aspects_moon"):
                                                   positives.append("Jupiter influences Venus/Moon — ethical romantic filter")
    if tf.get("jup_sat_synergy"):                  positives.append("Jupiter+Saturn synergy — ethical backbone active")
    if d9f.get("d9_venus_strong"):                 positives.append("Marriage chart Venus strong — deep destiny-level faithfulness")
    if d9f.get("venus_vargottama"):                positives.append("Venus Vargottama (same sign in birth and marriage chart) — relationship values doubled")
    if dkf.get("dk_strong"):                       positives.append("Spouse indicator planet (Darakaraka) strong — positive partner destiny")
    if jup_sat_dominant:                           positives.append("Jupiter+Saturn dominant — cheating impulse overridden by ethics")
    # New resolver enrichment positives
    if ef.get("moon_chesta_bala"):                  positives.append("Moon Chesta Bala — driven emotional bonding")
    if ef.get("moon_pushkara"):                     positives.append("Moon in Pushkara Navamsa (favorable divisional placement) — favorable emotional destiny")
    if rf.get("venus_pushkara"):                    positives.append("Venus in Pushkara Navamsa (favorable divisional placement) — blessed romantic destiny")
    if rf.get("venus_chesta_bala"):                 positives.append("Venus Chesta Bala — active romantic drive")
    if cf.get("saturn_chesta_bala"):                positives.append("Saturn Chesta Bala — extra structural resilience")
    if cf.get("h7lord_lagna_lord"):                 positives.append("7th lord is Lagna lord — self-identity fused with marriage")
    if mf.get("jupiter_chesta_bala"):               positives.append("Jupiter Chesta Bala — active moral/spiritual conscience")
    if ulf.get("ul_lord_strong"):                    positives.append("Marriage image point (Upapada) lord strong — solid marriage foundation")
    if ulf.get("second_from_ul_ok"):                 positives.append("2nd from marriage image point (Upapada) strong — marriage sustenance supported")
    if cf.get("shubhakartari_h7"):                   positives.append("Shubhakartari (protected by supportive planets) on H7 — supportive planets around marriage house")

    # Risks
    if ef.get("rahu_conjunct_moon"):               risks.append("Rahu conjunct Moon — emotional boundary issues")
    if ef.get("moon_strength", 100) < 40:          risks.append("Weak Moon — emotional inconsistency")
    if rf.get("rahu_conjunct_venus") or rf.get("rahu_aspects_venus"):
                                                   risks.append("Rahu negatively affects Venus — temptation susceptibility")
    if rf.get("is_debilitated") and not rf.get("neech_bhanga"):
                                                   risks.append("Venus debilitated (no cancelled weakness) — compromised romantic values")
    if cf.get("rahu_in_h7"):                       risks.append("Rahu in 7th — disruptive relationship patterns")
    if cf.get("saturn_weak"):                      risks.append("Weak Saturn — commitment may waver under pressure")
    if tf.get("rahu_venus_affliction"):            risks.append("Rahu disrupts Venus — affair temptation active")
    if mf.get("rahu_conjunct_jupiter") or mf.get("rahu_aspects_jupiter"):
                                                   risks.append("Rahu on Jupiter — moral/spiritual judgment clouded")
    if d9f.get("d9_venus_rahu_afflicted"):         risks.append("Marriage chart Venus negatively affected by Rahu — destiny-related marital risk")
    if rf.get("ketu_conjunct_venus") or rf.get("ketu_aspects_venus"):
                                                   risks.append("Ketu negatively affects Venus — detached/unusual romantic values")
    if cf.get("ketu_in_h7"):                       risks.append("Ketu in 7th — destiny-related detachment from partner")
    if dkf.get("dk_in_dusthana"):                  risks.append("Spouse indicator planet (Darakaraka) in difficult house — marriage destiny needs work")
    # New resolver enrichment risks
    if ef.get("kemadruma"):                         risks.append("Kemadruma Yoga (Moon isolation pattern) — emotional instability")
    if ef.get("vish_yoga"):                         risks.append("Vish Yoga (Moon-Saturn stress pattern) — heaviness clouds emotions")
    if rf.get("mangal_dosha"):                      risks.append("Mangal Dosha (Mars impact on marriage) — Mars in sensitive house, marital strife")
    if tf.get("kala_sarpa"):                        risks.append("Kala Sarpa Yoga (all planets between Rahu-Ketu) — destiny-related sweep")
    if cf.get("shakata_yoga"):                      risks.append("Shakata Yoga (Moon-Jupiter distance stress) — Moon 6/8 from Jupiter, fortune reversals")
    if mf.get("sun_saturn"):                        risks.append("Sun-Saturn tension — moral/spiritual authority weakened")
    if rf.get("venus_combust"):                      risks.append("Venus too close to Sun (combust) — romantic self hidden behind ego")
    if rf.get("venus_retrograde"):                   risks.append("Venus retrograde — internalised romantic dissatisfaction")
    if cf.get("papakartari_h7"):                     risks.append("Papakartari (hemmed by tough planets) on H7 — tough planets squeezing marriage house")
    if tf.get("rahu_ketu_in_h8"):                    risks.append("Rahu/Ketu in 8th — hidden desires, secret affairs risk")
    if tf.get("h8_lord_weak"):                       risks.append("Weak 8th lord — poor control over hidden impulses")
    if ulf.get("ul_lord_weak"):                      risks.append("Marriage image point (Upapada) lord weak — fragile marriage foundation")
    if ulf.get("ul_malefic_aspect"):                 risks.append("Tough planets on marriage image point (Upapada) — pressure on marriage indicator")

    # ---- resolver enrichments summary (new data surface) -------------------
    _aff_res = natal.get("afflictions_resolved") or {}
    _dig_resolved = natal.get("dignity_resolved") or {}
    _chesta_planets = [p for p in ("Moon", "Venus", "Mars", "Jupiter", "Saturn")
                       if (_dig_resolved.get(p) or {}).get("has_chesta_bala")]
    _pushkara_planets = [p for p in ("Moon", "Venus", "Mars", "Jupiter", "Saturn")
                         if (_dig_resolved.get(p) or {}).get("is_pushkara")]
    _lagna_lord_planet = next((p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
                               if (_dig_resolved.get(p) or {}).get("is_lagna_lord")), None)
    resolver_enrichments = {
        "kemadruma":       {"active": bool(_aff_res.get("kemadruma", {}).get("active")),
                            "severity": _aff_res.get("kemadruma", {}).get("severity", 0)},
        "vish_yoga":       {"active": bool(_aff_res.get("vish_yoga", {}).get("active")),
                            "severity": _aff_res.get("vish_yoga", {}).get("severity", 0)},
        "mangal_dosha":    {"active": bool(_aff_res.get("mangal_dosha", {}).get("active")),
                            "severity": _aff_res.get("mangal_dosha", {}).get("severity", 0)},
        "kala_sarpa":      {"active": bool(_aff_res.get("kala_sarpa", {}).get("active")),
                            "severity": _aff_res.get("kala_sarpa", {}).get("severity", 0)},
        "shakata_yoga":    {"active": bool(_aff_res.get("shakata_yoga", {}).get("active")),
                            "severity": _aff_res.get("shakata_yoga", {}).get("severity", 0)},
        "sun_saturn":      {"active": bool(_aff_res.get("sun_saturn", {}).get("active")),
                            "severity": _aff_res.get("sun_saturn", {}).get("severity", 0)},
        "chesta_bala_planets": _chesta_planets,
        "pushkara_planets":    _pushkara_planets,
        "lagna_lord":          _lagna_lord_planet,
    }

    # ---- assemble output --------------------------------------------------
    return {
        "score": round(overall, 1),
        "max_score": 100,
        "summary": {
            "overall_score":       round(overall, 1),
            "overall_label":       _label(overall),
            "cheating_risk_pct":         cheating_risk,
            "behavioral_loyalty_pct":    behavioral_loyalty_pct,
            "behavioral_risk_pct":       behavioral_risk_pct,
            "context_note":              context_note,
            "loyalty_after_marriage": {
                "score": round(lam_raw, 1),
                "label": _label(lam_raw),
            },
            "jup_sat_dominant": jup_sat_dominant,
            "jup_sat_note": (
                "Jupiter+Saturn dominance: ethical backbone overrides Rahu/Venus negative influences"
                if jup_sat_dominant else None
            ),
            "dimensions": dimensions,
            "adjustments": {
                "navamsa": {
                    "points":    d9["points"],
                    "available": d9["available"],
                    **d9["flags"],
                },
                "darakaraka": {
                    "points":    dk["points"],
                    "dk_planet": dk.get("dk_planet"),
                    **dk["flags"],
                },
                "upapada": {
                    "points":    ul["points"],
                    **ul["flags"],
                },
            },
        },
        "details": {
            "emotional_loyalty":     {"score": em["score"], **em["flags"]},
            "romantic_loyalty":      {"score": ro["score"], **ro["flags"]},
            "commitment_stability":  {"score": cm["score"], **cf},
            "temptation_resistance": {"score": tr["score"], **tf},
            "moral_dharma":          {"score": md["score"], **mf},
            "resolver_enrichments":  resolver_enrichments,
        },
        "active_dasha": dasha_info,
        "llm_context": {
            "score":               round(overall, 1),
            "label":               _label(overall),
            "cheating_risk_pct":         cheating_risk,
            "behavioral_loyalty_pct":    behavioral_loyalty_pct,
            "behavioral_risk_pct":       behavioral_risk_pct,
            "jup_sat_dominant":          jup_sat_dominant,
            "positive_indicators":       positives,
            "risk_factors":              risks,
            "strength_highlights":       [n for n, v in dimensions.items() if v["pct"] >= 70],
            "context_note":              context_note,
            "interpretation": (
                "82-100 Highly Loyal | 67-81 Loyal | "
                "60-66 Mostly Loyal | 50-59 Moderate | "
                "33-49 Variable | 0-32 Unpredictable"
            ),
        },
    }
