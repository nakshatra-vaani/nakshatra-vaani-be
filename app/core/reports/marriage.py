"""
reports/marriage.py
-------------------
Pure-computation Individual Marriage Strength Score from D1 (Rasi) + D9 (Navamsa).

Classical sources: BPHS  /  Jaimini Sutras  /  Phaladeepika  /  Saravali  /  Jataka Parijata

Ten-module additive architecture (total 100 points):

  1. h7_lord      (20 pts)  -  7th house & 7th lord strength
  2. navamsa      (15 pts)  -  D9 validation (post-marriage reality)
  3. upapada      (15 pts)  -  Upapada Lagna (Jaimini spouse image)
  4. venus        (10 pts)  -  relationship capacity & desire
  5. moon         (10 pts)  -  emotional stability for commitment
  6. saturn       (10 pts)  -  commitment, longevity, discipline
  7. jupiter       (5 pts)  -  dharma, protection, grace
  8. second_house (10 pts)  -  family sustenance & marital longevity
  9. eighth_house  (5 pts)  -  longevity & transformation in marriage
 10. dasha         (5 pts)  -  timing activation (informational only)

Hierarchy: 7th house -> D9 -> Upapada -> Venus -> Moon -> Saturn -> Jupiter -> Houses -> Dasha.
Afflictions from Kuja Dosha, Papakartari, combustion, and debilitation
are applied as per-module penalties.  SAV / BAV scores enhance Module 1.
Divorce vulnerability index is a separate 0-10 risk accumulator.

For the DB-backed convenience wrapper see:
    app.core.services.marriage_service.generate_marriage_report_for_kundali
"""

from __future__ import annotations

from typing import Dict, Any, Optional, List

from app.core.services.helpers.chart_utils import (
    safe_get, norm, get_planet_house,
    is_combust, get_h7_drishti_raw, get_h7_incoming_planets,
    get_planets_in_h6_h8,
)
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports._constants import (
    NATURAL_MALEFICS, NATURAL_BENEFICS, SIGN_LORDS,
    KENDRA, TRIKONA, DUSTHANA,
    PLANET_OWN_SIGNS, EXALT_SIGN, DEBIL_SIGN,
    compute_kuja_dosha, get_score_label,
)
from app.core.analysis.yoga_detector import detect_marital_yogas
from app.core.analysis.dignity_resolver import resolve_planet_dignity, get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult, is_afflicted_active, enrich_natal_with_afflictions
from app.core.analysis.arudha_padas import compute_upapada as _canonical_upapada
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Vedic constants imported from app.core.reports._constants

# ---------------------------------------------------------------------------
# Module caps (additive architecture  -  total = 100)
# ---------------------------------------------------------------------------
_MAX_H7_LORD       = 20   # Module 1  -  7th house & 7th lord
_MAX_NAVAMSA       = 15   # Module 2  -  D9 / Navamsa validation
_MAX_UPAPADA       = 15   # Module 3  -  Upapada Lagna (Jaimini)
_MAX_VENUS         = 10   # Module 4  -  Venus relationship capacity
_MAX_MOON          = 10   # Module 5  -  Moon emotional stability
_MAX_SATURN        = 10   # Module 6  -  Saturn commitment & longevity
_MAX_JUPITER       =  5   # Module 7  -  Jupiter dharma & protection
_MAX_SECOND_HOUSE  = 10   # Module 8  -  2nd house family sustenance (absorbed dasha 5 pts)
_MAX_EIGHTH_HOUSE  =  5   # Module 9  -  8th house longevity in marriage
# Dasha timing kept for informational output only — not counted in score total
_MAX_DASHA         =  5   # (informational reference)  -  Dasha timing

_LABELS = [
    (90, "Exceptional Marriage Destiny"),
    (80, "Very Strong Marriage"),
    (70, "Good & Stable"),
    (60, "Moderate  -  Effort Needed"),
    (50, "Challenging"),
    (0,  "High Marital Difficulty"),
]


def _label_for_score(score: float) -> str:
    return get_score_label(score, _LABELS)


# ---------------------------------------------------------------------------
# Compatibility aliases  -  delegate to shared helpers in chart_utils
# ---------------------------------------------------------------------------
_safe_get         = safe_get
_norm             = norm
_planet_house_no  = lambda planet, hs: get_planet_house(planet, {}, hs)
_is_combust       = is_combust
_planets_in_h6_h8 = get_planets_in_h6_h8

# ---------------------------------------------------------------------------
# Planet dignity reference tables — imported from app.core.reports._constants
# ---------------------------------------------------------------------------

# SAV thresholds for 7th sign bonus (max 56 bindus per sign)
_SAV_GOOD   = 28   # >= this -> positive
_SAV_STRONG = 35   # >= this -> strong positive

# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


def _has_cancellation(planet_name: str, natal: dict) -> dict:
    """Check if planet has dignity cancellation (NBRY, vargottama, exchange, etc.).

    Returns dict with 'cancelled' bool and detail keys.
    Uses pre-enriched dignity_resolved when available, else resolves on-the-fly.
    """
    dr = get_resolved_dignity(planet_name, natal)
    if dr is None:
        # Not enriched yet — try on-the-fly resolution
        planets = natal.get("planets") or {}
        pd = planets.get(planet_name) or {}
        if not pd.get("is_debilitated"):
            return {"cancelled": False}
        try:
            dr = resolve_planet_dignity(planet_name, pd, planets, natal)
        except Exception:
            return {"cancelled": False}
    cancelled = (
        dr.get("is_nbr", False)
        or dr.get("is_vargottama", False)
        or dr.get("is_exchange", False)
        or dr.get("is_retro_reversed", False)
    )
    return {
        "cancelled": cancelled,
        "is_nbr": dr.get("is_nbr", False),
        "nbr_strength": dr.get("nbr_strength", 0),
        "is_vargottama": dr.get("is_vargottama", False),
        "is_exchange": dr.get("is_exchange", False),
        "is_protected": dr.get("is_protected", False),
        "is_retro_reversed": dr.get("is_retro_reversed", False),
    }


def _planet_dignity(planet_name: str, planet_dict: dict) -> str:
    """Return classical dignity string for a planet.

    Falls back to rashi-based table lookup when is_exalted/is_debilitated
    flags are absent — essential for D9 on-demand charts where planet dicts
    carry only the rashi field (no boolean flags).

    Note: some D9 generators store the sign under ``"sign"`` rather than
    ``"rashi"``.  Both keys are tried so that own-sign / exalt / debil
    classification works for all D9 chart sources.
    """
    if not isinstance(planet_dict, dict):
        return "unknown"
    if planet_dict.get("is_exalted"):
        return "exalted"
    if planet_dict.get("is_debilitated"):
        return "debilitated"
    # Accept both "rashi" (standard) and "sign" (some D9 generators)
    rashi = planet_dict.get("rashi") or planet_dict.get("sign", "")
    if rashi and rashi in PLANET_OWN_SIGNS.get(planet_name, []):
        return "own"
    # Rashi-based fallback: D9 on-demand charts lack is_exalted/is_debilitated
    # flags; use the reference tables to catch exaltation and debilitation.
    if rashi and rashi == EXALT_SIGN.get(planet_name):
        return "exalted"
    if rashi and rashi == DEBIL_SIGN.get(planet_name):
        return "debilitated"
    return "neutral"



def _is_strong(planet_name: str, planet_dict: dict, strength: float = 0.0,
               natal: dict = None) -> bool:
    """True when planet is exalted, own sign, high shadbala, or has strong NBRY.

    A strong Neech Bhanga Raja Yoga (4+ conditions / strength 3) effectively
    converts a debilitated planet into a strong one — the classical texts
    describe such a planet as "raja-yoga-kara" (capable of giving kingly results).
    """
    dig = _planet_dignity(planet_name, planet_dict)
    if dig in ("exalted", "own") or strength >= 60.0:
        return True
    # Strong NBRY (strength 3 = 4+ conditions) acts as recovered-to-strong
    if natal and planet_dict.get("is_debilitated"):
        canc = _has_cancellation(planet_name, natal)
        if canc.get("is_nbr") and canc.get("nbr_strength", 0) >= 3:
            return True
    return False


def _is_weak(planet_name: str, planet_dict: dict, strength: float = 0.0,
             natal: dict = None) -> bool:
    """True when a planet is debilitated (without cancellation) or has low shadbala.

    Dignity cancellations (NBRY, vargottama, sign exchange, retrograde reversal)
    override raw debilitation — an astrologer would not consider such a planet weak.
    """
    if not isinstance(planet_dict, dict):
        return False
    if planet_dict.get("is_debilitated", False):
        # Check for dignity cancellation before declaring weak
        if natal:
            canc = _has_cancellation(planet_name, natal)
            if canc["cancelled"]:
                return False  # Cancellation overrides debilitation
        return True
    return strength < 35.0


def _conj(p1: str, p2: str, planets: dict) -> bool:
    """Check if two planets occupy the same house."""
    h1 = (planets.get(p1) or {}).get("house")
    h2 = (planets.get(p2) or {}).get("house")
    return h1 is not None and h1 == h2


def _receives_asp(target: str, frm: str, planets: dict) -> bool:
    """Check if *target* has a drishti entry from *frm* planet."""
    p = (planets.get(target) or {})
    for entry in (p.get("drishti_received") or []):
        if isinstance(entry, dict):
            src = entry.get("from_planet") or entry.get("from") or entry.get("planet")
            if src == frm:
                return True
        elif isinstance(entry, str) and entry == frm:
            return True
    return False


def _aspected_by(target: str, frm: str, planets: dict) -> bool:
    """Conjunction or graha drishti from *frm* to *target*."""
    return _conj(target, frm, planets) or _receives_asp(target, frm, planets)


def _gph(planet: str, natal: dict) -> Optional[int]:
    """Convenience: house number of *planet* from natal dict."""
    return get_planet_house(
        planet,
        natal.get("houses", {}),
        natal.get("house_strengths", {}),
    )


def _resolve_sav_7(natal: dict, ashtakavarga: dict) -> Optional[float]:
    """Extract SAV bindu count for the 7th house sign."""
    natal_h7 = (natal.get("house_strengths") or {}).get("H7") or {}
    sav_7 = natal_h7.get("sav")
    if sav_7 is None:
        house_sign = (natal.get("houses") or {}).get("H7", {}).get("sign")
        if house_sign and ashtakavarga:
            sav = ashtakavarga.get("SAV")
            if isinstance(sav, dict):
                sav_7 = sav.get(house_sign)
            elif isinstance(sav, list):
                _SIGN_ORDER = [
                    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
                    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
                ]
                try:
                    idx = _SIGN_ORDER.index(house_sign)
                    if idx < len(sav):
                        sav_7 = sav[idx]
                except Exception:
                    pass
    return sav_7


# ---------------------------------------------------------------------------
# Internal helpers (classical yoga / dosha detection)
# ---------------------------------------------------------------------------

def _combine_bav_for_vj(house_bav: Dict[str, int]) -> float:
    if not house_bav:
        return 0.0
    v = house_bav.get("Venus", 0)
    j = house_bav.get("Jupiter", 0)
    return ((v + j) / 16.0) * 100.0


def _check_kartari_on_h7(houses: dict, planets: dict, house_strengths: dict) -> dict:
    """
    Check Papakartari Yoga (malefics in H6+H8) and Shubhakartari Yoga (benefics in H6+H8)
    around the 7th house. Source: Parashara BPHS.
    """
    h6_pts, h8_pts = _planets_in_h6_h8(houses)

    h6_malefic = h6_pts & NATURAL_MALEFICS
    h8_malefic = h8_pts & NATURAL_MALEFICS
    h6_benefic = h6_pts & NATURAL_BENEFICS
    h8_benefic = h8_pts & NATURAL_BENEFICS

    return {
        "papakartari":           bool(h6_malefic and h8_malefic),
        "papakartari_planets":   {"H6": sorted(h6_malefic), "H8": sorted(h8_malefic)},
        "shubhakartari":         bool(h6_benefic and h8_benefic),
        "shubhakartari_planets": {"H6": sorted(h6_benefic), "H8": sorted(h8_benefic)},
    }


def _dasha_alignment(active_dasha: Dict[str, str], important_planets: set) -> float:
    if not active_dasha:
        return 0.0
    maha  = active_dasha.get("maha")
    antar = active_dasha.get("antar")
    score = 0.0
    if maha in important_planets:
        score += 60.0
    if antar in important_planets:
        score += 40.0
    return min(score, 100.0)


# ---------------------------------------------------------------------------
# Upapada Lagna helper (Jaimini Sutras) — delegates to canonical module
# ---------------------------------------------------------------------------

def _compute_upapada(natal_houses: dict, planets: Optional[dict] = None):
    """
    Compute Upapada Lagna (Arudha of H12) per Jaimini Sutras.

    Now delegates to the canonical ``arudha_padas.compute_upapada()`` module
    for a single source of truth.  Returns the same (ul_house, ul_lord, ul_sign)
    tuple that downstream callers expect.
    """
    if not planets:
        # Build a minimal planets dict by scanning house occupants
        planets = {}
        for hk, hd in natal_houses.items():
            if isinstance(hd, dict):
                sign = hd.get("sign") or hd.get("rashi") or ""
                for pname in (hd.get("planets") or []):
                    planets.setdefault(pname, {})["rashi"] = sign

    result = _canonical_upapada(natal_houses, planets)
    if not result or not result.get("arudha_sign"):
        return None, None, None

    # Map new dict to legacy tuple interface
    arudha_sign_idx = result.get("arudha_sign_idx")
    ul_house = (arudha_sign_idx % 12) + 1 if arudha_sign_idx is not None else None
    # Try to map back to house number by matching sign to house
    for hk_num in range(1, 13):
        h_data = natal_houses.get(f"H{hk_num}", {})
        if isinstance(h_data, dict) and (h_data.get("sign") or h_data.get("rashi")) == result.get("arudha_sign"):
            ul_house = hk_num
            break

    ul_data = natal_houses.get(f"H{ul_house}", {}) if ul_house else {}
    return ul_house, result.get("lord") or ul_data.get("lord"), result.get("arudha_sign")


# ---------------------------------------------------------------------------
# NOTE: Yoga Detection has moved to app.core.analysis.yoga_detector
#       Use: from app.core.analysis.yoga_detector import detect_marital_yogas
# ---------------------------------------------------------------------------



# BPHS Ch. 18: The strength of the 7th and its lord is the primary indicator.
# ---------------------------------------------------------------------------

def _score_h7_lord(
    natal: dict,
    planets: dict,
    strengths: dict,
    natal_h_str: dict,
    lagna_sign: Optional[str],
    kuja: dict,
    kartari: dict,
    sav_7: Optional[float],
) -> Dict[str, Any]:
    """Module 1 — 7th House & Lord  (20 pts, base 10)."""
    base = 10
    notes: List[str] = []
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    seventh_lord = (natal.get("houses") or {}).get("H7", {}).get("lord")
    h7_planets   = list((natal.get("houses") or {}).get("H7", {}).get("planets") or [])
    h7_incoming  = get_h7_incoming_planets(natal)

    # ---- Positive: 7th lord dignity & placement ----
    if seventh_lord:
        lord_d = planets.get(seventh_lord) or {}
        lord_str = _norm(_safe_get(strengths, seventh_lord, "strength", default=0), 0, 100)
        lord_house = _gph(seventh_lord, natal)
        dig = _planet_dignity(seventh_lord, lord_d)

        if dig == "exalted":
            adds["7th_lord_exalted"] = 8
        elif dig == "own" or lord_house in (KENDRA | TRIKONA):
            adds["7th_lord_strong"] = 8 if dig == "own" else 3
        # Stacking position bonus: only stacks when genuine dignity is ALSO present.
        # BPHS: kendra/trine placement is one quality — awarding it again for a
        # neutral-dignity planet already scored via the elif branch would double-count
        # the same attribute.  For exalted/own-in-kendra the stack is valid but scaled:
        # exalted already represents the planet's maximum power; +1 avoids double-credit.
        # own-sign + kendra/trine = genuinely additive (+2).
        if dig == "exalted" and (lord_house in (KENDRA | TRIKONA)):
            adds["7th_lord_in_kendra_trine"] = 1  # exaltation already covers max strength
        elif dig == "own" and (lord_house in (KENDRA | TRIKONA)):
            adds["7th_lord_in_kendra_trine"] = 2

        # Yoga amplification / Moolatrikona (dignity_resolver enriched fields)
        _h7l_dr = get_resolved_dignity(seventh_lord, natal)
        if _h7l_dr and _h7l_dr.get("is_yoga_amplified"):
            adds["7th_lord_yoga_amplified"] = 2  # Pancha Mahapurusha / Gajakesari on H7L
        if _h7l_dr and _h7l_dr.get("is_moolatrikona"):
            adds["7th_lord_moolatrikona"] = 1
        # Pushkara Navamsa — 7th lord in a Pushkara degree is classically extraordinarily
        # auspicious (Phaladeepika Ch. 27): it amplifies all the lord's significations.
        if _h7l_dr and _h7l_dr.get("is_pushkara"):
            adds["7th_lord_pushkara"] = 2

        # ---- Negative: 7th lord affliction ----
        if dig == "debilitated" or _is_combust(seventh_lord, planets):
            # Centralized dignity resolver (BPHS Ch. 10 + extensions): checks 11
            # NBRY conditions, vargottama, sign exchange, retro reversal, etc.
            if dig == "debilitated":
                canc = _has_cancellation(seventh_lord, natal)
                if canc["cancelled"]:
                    if canc["is_nbr"] and canc["nbr_strength"] >= 3:
                        # Strong NBRY (4+ conditions): raja-yoga-kara, minimal residual
                        # Phaladeepika Ch. 4: debilitation rashi retains latent quality.
                        subs["7th_lord_debilitated_nbr"] = 1
                    else:
                        # Partial cancellation (vargottama/exchange/weak NBRY)
                        subs["7th_lord_debilitated_nbr"] = 2
                else:
                    subs["7th_lord_debilitated_or_combust"] = 8
            else:
                subs["7th_lord_debilitated_or_combust"] = 8   # combust without debil
        if _aspected_by(seventh_lord, "Mars", planets) and dig != "exalted":
            # Jupiter's aspect protecting the 7th lord (is_protected) halves the
            # Mars affliction penalty — BPHS Ch. 28: benefic drishti purifies.
            subs["7th_lord_mars_afflicted"] = 1 if (_h7l_dr and _h7l_dr.get("is_protected")) else 3
        # Retrograde 7th lord: Parashara - delay, repetition, unusual circumstances
        # Exalted retro is still strong (Vakri exaltation debate), so exempt it.
        # Chesta Bala (retrograde = max positional vigor) mitigates half the retro penalty.
        if lord_d.get("retro") and dig != "exalted":
            if _h7l_dr and _h7l_dr.get("has_chesta_bala"):
                subs["7th_lord_retrograde"] = 2  # chesta bala mitigates
            else:
                subs["7th_lord_retrograde"] = 3
        # 7th lord in dusthana (H6/H8/H12) — BPHS Ch. 18: H6 = strife, H8 = hidden
        # relationships / partner longevity, H12 = escapism / isolation.
        # Exalted lord partially neutralises the dusthana; apply reduced penalty only.
        if lord_house in DUSTHANA:
            if dig == "exalted":
                subs["7th_lord_dusthana_exalted"] = 1   # mitigated by dignity
            else:
                subs["7th_lord_in_dusthana"] = 3

        # MKS / Gandanta / Graha Yuddha on 7th lord [BPHS Ch.47, Jataka Parijata]
        if is_afflicted_active(f"mks_{seventh_lord}", natal):
            subs["7th_lord_mks"] = int(round(2 * aff_mult(f"mks_{seventh_lord}", natal))) or 1
        if is_afflicted_active(f"gandanta_{seventh_lord}", natal):
            subs["7th_lord_gandanta"] = int(round(2 * aff_mult(f"gandanta_{seventh_lord}", natal))) or 1
        if is_afflicted_active(f"graha_yuddha_{seventh_lord}", natal):
            subs["7th_lord_graha_yuddha"] = int(round(2 * aff_mult(f"graha_yuddha_{seventh_lord}", natal))) or 1

        # ---- Mutual reception (Parivartana Yoga) with lagna lord ----
        # BPHS Ch. 22: 7th lord in lagna sign AND lagna lord in 7th sign = exchange
        # of houses.  This is a powerful mutual strengthening — both lords gain full
        # positional benefit.  The 7th-lagna axis is specifically the most marriage-
        # relevant for Parivartana.
        lagna_lord = SIGN_LORDS.get(lagna_sign) if lagna_sign else None
        if lagna_lord and seventh_lord and lagna_lord != seventh_lord:
            ll_d       = planets.get(lagna_lord) or {}
            ll_rashi   = ll_d.get("rashi", "")
            h7_sign    = (natal.get("houses") or {}).get("H7", {}).get("sign")
            h1_sign    = lagna_sign
            lord_rashi = lord_d.get("rashi", "")
            # 7th lord in lagna sign AND lagna lord in 7th sign
            if lord_rashi == h1_sign and ll_rashi == h7_sign:
                adds["mutual_reception_h7_lagna"] = 3

        # ---- Darapada (A7) — Jaimini Arudha of H7 ----
        # A7 shows the public image/manifestation of marriage.  A7 in a kendra or
        # trine from lagna = marriage materialises prominently and auspiciously.
        # A7 in a dusthana = the marriage image is hidden, troubled, or delayed.
        if lord_house:
            _a7_raw   = 2 * lord_house - 7
            _a7_house = ((_a7_raw - 1) % 12) + 1
            if _a7_house == 7:       # Jaimini exception: shift to 10th from H7
                _a7_house = 4
            if _a7_house in (KENDRA | TRIKONA):
                adds["darapada_kendra_trine"] = 2
            elif _a7_house in DUSTHANA:
                subs["darapada_dusthana"] = 1

        # ---- 7th lord nakshatra (Phaladeepika / Hora Sara) ----
        # Same principle as Venus nakshatra: the lord's lunar mansion colours the
        # quality of the 7th-house significations.
        _H7_LORD_NAK_BONUS = {
            "Rohini": 2, "Hasta": 2, "Shravana": 2,       # Moon nakshatras: nurturing
            "Bharani": 2, "Purva Phalguni": 2,             # Venus nakshatras: romance
            "Anuradha": 2, "Mrigashira": 1, "Revati": 1,
        }
        _H7_LORD_NAK_MALUS = {
            "Ardra": -2, "Ashlesha": -2, "Jyeshtha": -2,  # Rahu/Mercury harsh
            "Moola": -2, "Shatabhisha": -2,                # Ketu/Rahu dissolution
        }
        h7_lord_nak = lord_d.get("nakshatra", "")
        h7_lord_nak_delta = (
            _H7_LORD_NAK_BONUS.get(h7_lord_nak)
            or _H7_LORD_NAK_MALUS.get(h7_lord_nak)
            or 0
        )
        if h7_lord_nak_delta > 0:
            adds[f"h7_lord_nak_{h7_lord_nak.replace(' ', '_')}"] = h7_lord_nak_delta
        elif h7_lord_nak_delta < 0:
            subs[f"h7_lord_nak_{h7_lord_nak.replace(' ', '_')}"] = abs(h7_lord_nak_delta)

    # ---- Rashi drishti on 7th sign (Jaimini Sutras) ----
    # Cardinal signs aspect cardinal (except opposite), fixed→fixed (except opp),
    # mutable→mutable (except opp).  Each benefic rashi drishti on H7 = gentle
    # protective influence; each malefic = additional affliction pressure.
    _h7_sign = (natal.get("houses") or {}).get("H7", {}).get("sign")
    _rd_benefics: List[str] = []   # initialized here so no-benefic check can access it
    _rd_malefics: List[str] = []
    if _h7_sign:
        for _rd in (natal.get("rashi_drishti") or []):
            if not isinstance(_rd, dict) or _rd.get("to_rashi") != _h7_sign:
                continue
            _src = _rd.get("from_planet") or _rd.get("from") or _rd.get("planet")
            if _src in NATURAL_BENEFICS:
                _rd_benefics.append(_src)
            elif _src in NATURAL_MALEFICS:
                _rd_malefics.append(_src)
        if _rd_benefics:
            adds["rashi_drishti_benefic_h7"] = min(2, len(_rd_benefics))
        if _rd_malefics:
            subs["rashi_drishti_malefic_h7"] = min(2, len(_rd_malefics))

    # ---- Benefic planet in 7th ----
    benefics_in_h7 = [p for p in h7_planets if p in NATURAL_BENEFICS]
    if benefics_in_h7:
        adds["benefic_in_h7"] = 5
        notes.append(f"Benefic in H7: {benefics_in_h7}")

    # ---- Jupiter aspect on 7th (Parashara: Jupiter drishti on H7 = grace) ----
    if "Jupiter" in h7_incoming:
        adds["jupiter_aspects_h7"] = 4

    # ---- Shubhakartari bonus ----
    if kartari["shubhakartari"]:
        adds["shubhakartari"] = 3

    # ---- SAV bonus for 7th sign ----
    if sav_7 is not None:
        try:
            sv = float(sav_7)
            if sv >= _SAV_STRONG:
                adds["sav_strong"] = 3
            elif sv >= _SAV_GOOD:
                adds["sav_good"] = 1
        except Exception:
            pass

    # ---- BAV (Bhinnashtakavarga) bindus for Venus + Jupiter in H7 sign ----
    # Classical Ashtakavarga: Venus >= 5 bindus or Jupiter >= 5 bindus in a sign
    # indicates strong support for marriage from that planet.  <= 2 = weak.
    bav_h7 = natal_h_str.get("H7", {}).get("bav") or {}
    if bav_h7:
        v_bav = bav_h7.get("Venus")
        j_bav = bav_h7.get("Jupiter")
        if v_bav is not None:
            if int(v_bav) >= 5:
                adds["bav_venus_h7_strong"] = 2
            elif int(v_bav) <= 2:
                subs["bav_venus_h7_weak"] = 1
        if j_bav is not None:
            if int(j_bav) >= 5:
                adds["bav_jupiter_h7_strong"] = 2
            elif int(j_bav) <= 2:
                subs["bav_jupiter_h7_weak"] = 1
        # Combined Venus+Jupiter BAV signal: when both are strong together
        # it gives a composite Ashtakavarga sanction for marriage in this sign.
        _bav_combined = _combine_bav_for_vj(bav_h7)
        if _bav_combined >= 62.5:   # both >= 5/8 bindus
            adds["bav_vj_combined_strong"] = 2
        elif _bav_combined <= 25.0:  # both <= 2/8 bindus
            subs["bav_vj_combined_weak"] = 1

    # ---- Negative: malefic occupation ----
    # Rahu/Ketu in H7 — mitigated if Jupiter/benefics protect H7 [BPHS Ch. 15]
    rahu_ketu_in_h7 = [p for p in h7_planets if p in ("Rahu", "Ketu")]
    if rahu_ketu_in_h7:
        subs["rahu_ketu_in_h7"] = int(round(6 * aff_mult("malefics_h7", natal)))
        notes.append(f"Rahu/Ketu in H7: {rahu_ketu_in_h7}")

    # Mars in H7: Kuja Dosha (active −8 / cancelled −2) covers this placement
    # completely.  No supplemental penalty here to avoid double-counting.

    # Sun in H7 — BPHS Ch. 7 / Phaladeepika Ch. 6: ego conflict, separation tendency.
    # The Sun burns the 7th house of the spouse — reducing partnership happiness.
    if "Sun" in h7_planets:
        subs["sun_in_h7"] = 3
        notes.append("Sun in H7: ego conflict/separation tendency (BPHS Ch.7)")

    # ---- (m) 7th from Moon  (BPHS Ch. 32 / Phaladeepika) ----
    # The 7th house from Moon shows the emotional perception of the spouse.
    # Benefic occupants / strong lord → emotional readiness for partnership.
    moon_d = planets.get("Moon") or {}
    moon_house = _gph("Moon", natal)
    if moon_house:
        h7_from_moon = ((moon_house - 1 + 6) % 12) + 1
        h7fm_key = f"H{h7_from_moon}"
        h7fm_data = natal_houses.get(h7fm_key) or {}
        h7fm_lord = h7fm_data.get("lord")
        h7fm_planets = list(h7fm_data.get("planets") or [])
        # Lord strength
        if h7fm_lord:
            _7fm_ld = planets.get(h7fm_lord) or {}
            _7fm_str = _norm(_safe_get(strengths, h7fm_lord, "strength", default=0), 0, 100)
            if _is_strong(h7fm_lord, _7fm_ld, _7fm_str, natal=natal):
                adds["h7_from_moon_lord_strong"] = 2
            elif _is_weak(h7fm_lord, _7fm_ld, _7fm_str, natal=natal):
                subs["h7_from_moon_lord_weak"] = 2
        # Benefics in 7th from Moon
        _bens_7fm = [p for p in h7fm_planets if p in NATURAL_BENEFICS]
        if len(_bens_7fm) >= 2:
            adds["benefics_7th_from_moon"] = 2
        elif _bens_7fm:
            adds["benefic_7th_from_moon"] = 1
        # Malefics in 7th from Moon
        _mals_7fm = [p for p in h7fm_planets if p in NATURAL_MALEFICS]
        if len(_mals_7fm) >= 2:
            subs["malefics_7th_from_moon"] = 2

    if kartari["papakartari"]:
        subs["papakartari"] = int(round(5 * aff_mult("papakartari_h7", natal))) or 1

    # ---- Kala Sarpa / Kala Amrita Yoga (affliction_resolver) ----
    # All planets hemmed between Rahu and Ketu creates a karmic axis that delays
    # and intensifies the karmic nature of relationships (Saravali / Phaladeepika).
    if is_afflicted_active("kala_sarpa", natal):
        subs["kala_sarpa_yoga"] = int(round(3 * aff_mult("kala_sarpa", natal))) or 1

    if "Saturn" in h7_incoming or "Saturn" in h7_planets:
        # BPHS: Saturn in/aspecting H7 always delays marriage, but the quality of
        # that effect depends on Saturn's strength.
        # Strong (exalted/own/str>=60): durability bonus outweighs the delay — mild penalty.
        # Weak/neutral: clear delay and restriction — full penalty.
        _sat_d   = planets.get("Saturn") or {}
        _sat_str = _norm(_safe_get(strengths, "Saturn", "strength", default=0), 0, 100)
        if _is_strong("Saturn", _sat_d, _sat_str):
            subs["saturn_afflicts_h7"] = 2   # strong Saturn: delay but durability
        else:
            subs["saturn_afflicts_h7"] = 4   # weak/neutral Saturn: delay + restriction

    # ---- Kuja Dosha ----
    if kuja["present"]:
        # Supplement local 6-condition check with resolver's 10-condition BPHS check.
        # If the resolver (afflictions_resolved) considers mangal_dosha cancelled,
        # honour that even if the local function did not detect the cancellation.
        _resolver_md_cancelled = (
            natal.get("afflictions_resolved")
            and not is_afflicted_active("mangal_dosha", natal)
        )
        if not kuja["cancelled"] and not _resolver_md_cancelled:
            _md_m = aff_mult("mangal_dosha", natal)
            subs["kuja_dosha_active"] = int(round(8 * _md_m)) or 1
        else:
            subs["kuja_dosha_cancelled"] = 2

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_H7_LORD, base + total_add - total_sub))

    return {
        "score":  score,
        "max":    _MAX_H7_LORD,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "notes":  notes,
        "seventh_lord": seventh_lord,
        "seventh_lord_dignity": _planet_dignity(seventh_lord, planets.get(seventh_lord) or {}) if seventh_lord else None,
        "seventh_lord_house":   _gph(seventh_lord, natal) if seventh_lord else None,
        "planets_in_h7":        h7_planets,
        "aspectors_on_h7":      h7_incoming,
        "kuja_dosha":           kuja,
        "kartari":              kartari,
        "sav_7":                sav_7,
        "h7_from_moon":         moon_house and ((moon_house - 1 + 6) % 12) + 1,
    }


# ---------------------------------------------------------------------------
# Module 2  -  Navamsa (D9) Validation  (15 pts, base 7)
# BPHS Ch. 24: D9 shows post-marriage reality and marriage maturity.
# Jaimini: Darakaraka (lowest degrees planet) is the spouse indicator.
# ---------------------------------------------------------------------------

def _score_navamsa(
    d9: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    base = 7
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    if not d9 or not isinstance(d9, dict):
        return {
            "score": min(7, _MAX_NAVAMSA), "max": _MAX_NAVAMSA, "base": 7,
            "adds": {}, "subs": {}, "notes": ["No D9 chart provided"],
        }

    d9_planets    = d9.get("planets") or {}
    d9_strengths  = d9.get("strengths") or {}
    d9_h7_data    = (d9.get("house_strengths") or {}).get("H7") or {}
    d9_h7_planets = list((d9.get("houses") or {}).get("H7", {}).get("planets") or [])
    d9_h7_lord    = (d9.get("houses") or {}).get("H7", {}).get("lord")

    # Reverse planet-to-house lookup for D9.
    # The on-demand D9 generator populates d9.houses.HX.planets (list) but leaves
    # d9.planets[name].house = None.  Any D9 house-based planet check MUST use this
    # reverse lookup instead of d9.planets[X].house (which is always None).
    _d9_houses_raw = d9.get("houses") or {}
    _d9_ph: Dict[str, int] = {
        p: h
        for h in range(1, 13)
        for p in (_d9_houses_raw.get(f"H{h}") or {}).get("planets") or []
    }

    # D9 lagna lord — needed for lagna-lord-in-H7 partnership check
    _d9_lagna_sign = (_d9_houses_raw.get("H1") or {}).get("sign")
    _d9_lagna_lord = SIGN_LORDS.get(_d9_lagna_sign) if _d9_lagna_sign else None

    # D9 H7 drishti_incoming: the generator stores this under d9.houses.H7, NOT under
    # d9.house_strengths.H7 (the latter is empty for on-demand D9 charts).
    # Fall back to house_strengths source so persisted D9 docs still work.
    d9_incoming = list(
        (_d9_houses_raw.get("H7") or {}).get("drishti_incoming")
        or d9_h7_data.get("drishti_incoming")
        or []
    )

    # ---- D9 7th lord ----
    if d9_h7_lord:
        d9_lord_d = d9_planets.get(d9_h7_lord) or {}
        d9_lord_str = _norm(_safe_get(d9_strengths, d9_h7_lord, "strength", default=0), 0, 100)
        d9_lord_dig = _planet_dignity(d9_h7_lord, d9_lord_d)

        if d9_lord_dig == "exalted":
            adds["d9_7th_lord_exalted"] = 8
        elif d9_lord_dig == "own" or _is_strong(d9_h7_lord, d9_lord_d, d9_lord_str):
            adds["d9_7th_lord_strong"] = 8
        if d9_lord_dig == "debilitated":
            # If the same planet has D1 NBRY, mitigate the D9 penalty.
            d9l_canc = _has_cancellation(d9_h7_lord, natal)
            if d9l_canc["cancelled"]:
                subs["d9_7th_lord_debilitated"] = 2  # D1 cancellation halves the D9 penalty
            else:
                subs["d9_7th_lord_debilitated"] = 4   # reduced from 8; other signals layer on top

    # ---- Venus as D9 7th lord — natural karaka affinity ----
    # Venus is the universal natural karaka for the 7th house.  When Venus is
    # also the functional 7th lord in D9, it reflects an inherent alignment
    # between natural and functional signification — a baseline affinity bonus
    # independent of dignity.  This partially offsets debilitation.
    if d9_h7_lord == "Venus":
        adds["venus_natural_h7_karaka"] = 2

    # ---- D9 Venus ----
    d9_venus    = d9_planets.get("Venus") or {}
    d9_ven_str  = _norm(_safe_get(d9_strengths, "Venus", "strength", default=0), 0, 100)
    d9_ven_dig  = _planet_dignity("Venus", d9_venus)
    if d9_ven_dig == "exalted" or d9_ven_dig == "own":
        adds["d9_venus_strong"] = 5
    else:
        # D9 chart from the generator does not carry enriched drishti entries,
        # so _aspected_by() (which relies on drishti_received) will silently miss
        # aspects.  Use house-based conjunction as the reliable check instead.
        def _d9_conj(p1: str, p2: str) -> bool:
            h1 = (d9_planets.get(p1) or {}).get("house")
            h2 = (d9_planets.get(p2) or {}).get("house")
            return h1 is not None and h1 == h2
        # Double-count guard: when Venus is the D9 7th lord, its debilitation is
        # already penalised by d9_7th_lord_debilitated (−4).  Adding
        # d9_venus_afflicted (−5) on top for the same condition gives −13 from
        # one fact.  Only fire d9_venus_afflicted when Venus is NOT the D9 7th
        # lord, OR when the non-debilitation triggers (Rahu/Mars/Saturn conj)
        # are the cause.
        _venus_is_d9_lord = (d9_h7_lord == "Venus")
        _d9_ven_conj_malefic = (
            _d9_conj("Venus", "Rahu")
            or _d9_conj("Venus", "Mars")
            or _d9_conj("Venus", "Saturn")
        )
        d9_ven_aff = (
            (d9_ven_dig == "debilitated" and not _venus_is_d9_lord)
            or _d9_ven_conj_malefic
        )
        if d9_ven_aff:
            # If Venus is debilitated in D9 but has D1 NBRY, mitigate
            if d9_ven_dig == "debilitated" and not _d9_ven_conj_malefic:
                d9v_canc = _has_cancellation("Venus", natal)
                subs["d9_venus_afflicted"] = 2 if d9v_canc["cancelled"] else 5
            else:
                subs["d9_venus_afflicted"] = 5

    # ---- D9 Jupiter ----
    # On-demand D9 generation does not compute shadbala, so d9_strengths is empty
    # and strength would default to 0.  Using 0 as shadbala incorrectly marks every
    # neutral Jupiter (e.g. Libra) as weak because 0 < 35 threshold.
    # Fix: only apply the strength-threshold leg when D9 shadbala is present;
    # otherwise fall back to dignity-only classification.
    d9_jup          = d9_planets.get("Jupiter") or {}
    _d9_jup_str_raw = (d9_strengths.get("Jupiter") or {}).get("strength")
    if _d9_jup_str_raw is not None:
        d9_jup_str = _norm(float(_d9_jup_str_raw), 0, 100)
        if _is_strong("Jupiter", d9_jup, d9_jup_str):
            adds["d9_jupiter_strong"] = 4
        elif _is_weak("Jupiter", d9_jup, d9_jup_str):
            subs["d9_jupiter_weak"] = 2
    else:
        # No D9 shadbala available — use dignity only
        _d9_jup_dig = _planet_dignity("Jupiter", d9_jup)
        if _d9_jup_dig in ("exalted", "own"):
            adds["d9_jupiter_strong"] = 4
        elif _d9_jup_dig == "debilitated":
            subs["d9_jupiter_weak"] = 2
        # neutral (e.g. Libra) → neither add nor sub

    # ---- Vargottama: same sign in D1 and D9 (BPHS: highest positional strength) ----
    # A planet in the same rashi in both D1 and D9 is vargottama -- a major strength.
    d1_planets = natal.get("planets") or {}
    d1_ven_sign = (d1_planets.get("Venus") or {}).get("rashi")
    d9_ven_sign = d9_venus.get("rashi")
    if d1_ven_sign and d9_ven_sign and d1_ven_sign == d9_ven_sign:
        if d9_ven_dig == "debilitated":
            # Vargottama in debilitation means the debilitation is confirmed in both
            # D1 and D9 — classically this intensifies the weakness, not reverses it.
            # BPHS / Phaladeepika: vargottama amplifies the planet's existing state.
            # No bonus; d9_venus_afflicted (if set) stays to capture the affliction.
            pass
        else:
            adds["venus_vargottama"] = 5
            # Vargottama supersedes the generic strong/afflicted D9 Venus signals
            adds.pop("d9_venus_strong", None)
            subs.pop("d9_venus_afflicted", None)
    if d9_h7_lord:
        d1_lord_sign = (d1_planets.get(d9_h7_lord) or {}).get("rashi")
        d9_lord_sign = (d9_planets.get(d9_h7_lord) or {}).get("rashi")
        d9_lord_dig  = _planet_dignity(d9_h7_lord, d9_planets.get(d9_h7_lord) or {})
        if d1_lord_sign and d9_lord_sign and d1_lord_sign == d9_lord_sign:
            if d9_lord_dig == "debilitated":
                # Debilitated vargottama lord: the debilitation is locked in both charts.
                # d9_7th_lord_debilitated (−8) already handles this; no bonus to award.
                pass
            else:
                adds["7th_lord_vargottama"] = 4
                # Supersedes generic d9_7th_lord_strong to avoid double-count
                adds.pop("d9_7th_lord_strong", None)

    # ---- D9 7th house  -  benefic occupant (excluding 7th lord itself) ----
    # Bug fix: the D9 7th lord is already scored under d9_7th_lord_strong/exalted.
    # Including it again here as a benefic H7 occupant is a double-count.
    # Exclude d9_h7_lord from this list.
    d9_benefics_h7 = [p for p in d9_h7_planets if p in NATURAL_BENEFICS and p != d9_h7_lord]
    if d9_benefics_h7:
        adds["d9_benefic_in_h7"] = 3

    # ---- D9 malefics in H7 (Mars / Saturn) — BPHS Ch. 24 ----
    # An afflicted pattern echoing from D1 into the D9 7th confirms marital difficulty.
    # Exclude: (a) the D9 7th lord itself (already scored above)
    #          (b) the D9 lagna lord — lagna lord in 7th is a partnership focus
    #              placement, not a pure malefic intrusion.
    d9_malefics_h7 = [
        p for p in d9_h7_planets
        if p in ("Mars", "Saturn")
        and p != d9_h7_lord
        and p != _d9_lagna_lord
    ]
    if d9_malefics_h7:
        subs["d9_malefic_in_h7"] = 2

    # ---- Mars in D9 7th — passion in married life ----
    # Mars physically in the D9 marriage house ignites drive, passion, and
    # physical attraction between partners.  Score this separately from any
    # malefic-intrusion penalty — both dimensions are classically real.
    # Skip when Mars IS the 7th lord (already scored under lord quality).
    if "Mars" in d9_h7_planets and "Mars" != d9_h7_lord:
        adds["mars_d9_h7_passion"] = 1

    # ---- D9 lagna lord in H7 — soul oriented toward partnership ----
    # When the D9 ascendant lord occupies D9 H7, the native's self-expression
    # (lagna) merges with the 7th house of marriage.  Classically this shows
    # the soul is partnership-oriented; marriage becomes a primary life theme.
    if _d9_lagna_lord and _d9_ph.get(_d9_lagna_lord) == 7:
        adds["d9_lagna_lord_in_h7"] = 2

    # ---- Rahu in D9 7th ----
    if "Rahu" in d9_h7_planets or "Rahu" in [
        (e.get("from_planet") or e.get("from") or "") if isinstance(e, dict) else e
        for e in d9_incoming
    ]:
        subs["rahu_d9_h7"] = 6

    # ---- Saturn graha-drishti on D9 7th (from outside H7) ----
    # Saturn in D9 H1 gives classical 7th-house drishti to H7; same for H5 (3rd aspect
    # to H7) and H10 (10th aspect to H7).  This reflects the natal Saturn's shadow
    # falling on the marriage house in the soul-chart.  Penalised separately from
    # d9_malefics_h7 (physical occupancy) — both can legitimately apply.
    # Skip if Saturn is already captured in d9_malefics_h7 (physically in H7).
    if "Saturn" not in d9_malefics_h7:
        _d9_sat_asp = any(
            (e.get("from_planet") if isinstance(e, dict) else e) == "Saturn"
            for e in d9_incoming
        )
        if _d9_sat_asp:
            subs["d9_saturn_aspects_h7"] = 2

    # ---- Jupiter graha-drishti on D9 7th — protective aspect ----
    # Jupiter in D9 H1 (5th aspect to H5, 7th to H7, 9th to H9), H3 (7th to H9, etc.),
    # H11 (5th to H3, 7th to H5) — wherever Jupiter's trine/kendra aspect falls on H7
    # it is a classical blessing on the marriage house in the soul-chart.
    _d9_jup_asp_h7 = any(
        (e.get("from_planet") if isinstance(e, dict) else e) == "Jupiter"
        for e in d9_incoming
    )
    if _d9_jup_asp_h7 and "d9_jupiter_strong" not in adds:
        adds["d9_jupiter_aspects_h7"] = 2

    # ---- Atmakaraka in D9 7th (Jaimini Sutras) ----
    # AK = planet with highest degree-in-sign = the soul's primary significator.
    # AK occupying D9 H7 shows the soul's purpose aligns with marriage and
    # partnership — a strong classical indicator of a fated, meaningful union.
    _ak_planet = _safe_get(natal.get("karakas") or {}, "Atmakaraka", "planet", default=None)
    if _ak_planet:
        # Use reverse house lookup — d9.planets[X].house is None for on-demand D9.
        _ak_d9_house = _d9_ph.get(_ak_planet)
        if _ak_d9_house == 7:
            adds["atmakaraka_in_d9_h7"] = 3

    # ---- Darakaraka (Jaimini) — comprehensive spouse-significator scoring ----
    # DK = planet with lowest degree-in-sign = Jaimini's dedicated spouse karaka.
    # Rules: DK strong in D1 (dignity / kendra-trine) = capable, reliable spouse.
    #        DK in D9 7th = the spouse-planet "arrives" at the marriage house.
    #        DK conjunct Venus in D1 = fate and desire aligned.
    karakas_data      = natal.get("karakas") or {}
    darakaraka_planet = _safe_get(karakas_data, "Darakaraka", "planet", default=None)
    dk_d1_house: Optional[int] = None
    dk_d9_house: Optional[int] = None
    if darakaraka_planet:
        dk_d     = (d1_planets.get(darakaraka_planet) or {})
        dk_dig   = _planet_dignity(darakaraka_planet, dk_d)
        dk_d1_house = dk_d.get("house") or _gph(darakaraka_planet, natal)

        # Combined D1 + D9 strength (backbone)
        dk_natal_str = _norm(_safe_get(strengths, darakaraka_planet, "strength", default=0), 0, 100)
        dk_d9_str    = _norm(_safe_get(d9_strengths, darakaraka_planet, "strength", default=0), 0, 100)
        dk_combined  = dk_natal_str * 0.6 + dk_d9_str * 0.4
        if dk_combined >= 60:
            adds["darakaraka_strong"] = 3
        elif dk_combined < 35:
            subs["darakaraka_weak"] = 2

        # Dignity in D1
        if dk_dig == "exalted":
            adds["darakaraka_exalted"] = 2
        elif dk_dig == "own":
            adds["darakaraka_own_sign"] = 1
        elif dk_dig == "debilitated":
            # Check cancellation before penalising
            dk_canc = _has_cancellation(darakaraka_planet, natal)
            if dk_canc["cancelled"]:
                if dk_canc["is_nbr"] and dk_canc["nbr_strength"] >= 3:
                    pass  # strong NBRY: fully cancelled
                else:
                    subs["darakaraka_debilitated"] = 1  # partial cancellation
            else:
                subs["darakaraka_debilitated"] = 3

        # D1 house placement
        if dk_d1_house and dk_d1_house in (KENDRA | TRIKONA):
            adds["darakaraka_kendra_trine"] = 2
        elif dk_d1_house and dk_d1_house in DUSTHANA:
            subs["darakaraka_dusthana"] = 2

        # DK in D9 7th house — the classical Jaimini marriage marker
        # Use reverse house lookup (_d9_ph) since d9.planets[X].house is None for
        # on-demand D9 generation; only d9.houses.HX.planets list is reliably populated.
        dk_d9_house = _d9_ph.get(darakaraka_planet)
        if dk_d9_house == 7:
            adds["darakaraka_in_d9_h7"] = 3

        # DK conjunct Venus in D1 (same house = karaka + desire aligned)
        if _conj(darakaraka_planet, "Venus", d1_planets):
            adds["darakaraka_venus_conj"] = 2

        # ---- DK as dusthana lord — Jaimini warning (context-aware) ----
        # When the Darakaraka also rules a dusthana (6/8/12), it can import difficulty
        # into the marriage signification.  However, the penalty must account for:
        #   1. Whether the DK ALSO rules a trikona (1/5/9) — trikona lordship offsets
        #      dusthana lordship significantly (BPHS: functional nature is the NET of
        #      all house ownerships, trikona quality dominates).
        #   2. Natural affinity: Saturn ruling H8 = ayur karaka in its own domain
        #      (H8 = longevity).  Mars ruling H6/H8 = natural malefic in dusthana =
        #      less alarming than a benefic owning those houses.
        natal_h_raw = natal.get("houses") or {}
        dk_all_houses = [
            h for h in range(1, 13)
            if (natal_h_raw.get(f"H{h}") or {}).get("lord") == darakaraka_planet
        ]
        dk_dusthana_houses = [h for h in dk_all_houses if h in DUSTHANA]
        dk_trikona_houses  = [h for h in dk_all_houses if h in TRIKONA]

        if dk_dusthana_houses and not dk_trikona_houses:
            # Pure dusthana lord DK (no trikona ownership) — genuine concern
            if 8 in dk_dusthana_houses:
                subs["darakaraka_8th_lord"] = 2
            else:
                subs["darakaraka_dusthana_lord"] = 1
        elif dk_dusthana_houses and dk_trikona_houses:
            # DK rules both a dusthana AND a trikona — trikona quality dominates,
            # only a mild residual concern for the dusthana dimension.
            # (e.g. Saturn for Gemini lagna: H8+H9 lord — H9 trikona overrides H8 concern)
            subs["darakaraka_mixed_lordship"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_NAVAMSA, base + total_add - total_sub))

    # Post-marriage outlook: D9 better/worse than D1?
    #
    # Preferred method: direct comparison of persisted H7 strength values.
    # Fallback (common case): D9 docs generated on-demand rarely carry a
    # house_strengths.H7.strength value, so it defaults to 0.  Comparing
    # D1 strength ~50-70 against D9 strength 0 always produced "decline",
    # making the risk factor appear for almost every chart regardless of
    # actual D9 quality.
    #
    # When D9 H7 strength is absent (None or 0), we derive the outlook from
    # the module's own adds/subs balance — which reflects D9 7th lord dignity,
    # Venus dignity, vargottama, DK placement, benefic/malefic occupants, etc.
    # These are computed above and always available.  A net +8 or above is a
    # meaningfully improved D9; net -8 or below is a genuinely weak D9.
    d1_h7_str    = _norm((natal.get("house_strengths") or {}).get("H7", {}).get("strength", 0), 0, 100)
    _d9_str_raw  = d9_h7_data.get("strength")
    _d9_str_val  = float(_d9_str_raw) if _d9_str_raw is not None else 0.0
    if _d9_str_val > 0:
        # Full D9 house strength is available — use raw comparison (original logic)
        d9_h7_str = _norm(_d9_str_val, 0, 100)
        _margin   = d9_h7_str - d1_h7_str
        _improve_thresh, _decline_thresh = 10.0, -10.0
    else:
        # D9 house strength absent — derive from module add/sub balance.
        # Net > +8: D9 clearly better (strong lord/Venus, vargottama, good DK etc.)
        # Net < -8: D9 clearly worse (debilitated lord/Venus, malefics, weak DK)
        # Otherwise: no definitive signal → stable
        _margin = float(total_add - total_sub)
        _improve_thresh, _decline_thresh = 8.0, -8.0

    if _margin > _improve_thresh:
        post_marriage_outlook = "improvement"
    elif _margin < _decline_thresh:
        post_marriage_outlook = "decline"
    else:
        post_marriage_outlook = "stable"

    return {
        "score":  score,
        "max":    _MAX_NAVAMSA,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "d9_h7_sign":          (d9.get("houses") or {}).get("H7", {}).get("sign"),
        "d9_h7_lord":          d9_h7_lord,
        "d9_h7_lord_dignity":  _planet_dignity(d9_h7_lord, (d9_planets.get(d9_h7_lord) or {})) if d9_h7_lord else None,
        "d9_venus_dignity":    d9_ven_dig,
        "d9_venus_rashi":      d9_venus.get("rashi"),
        "venus_vargottama":    "venus_vargottama" in adds,
        "7th_lord_vargottama": "7th_lord_vargottama" in adds,
        "darakaraka":          darakaraka_planet,
        "darakaraka_d1_house": dk_d1_house,
        "darakaraka_d9_house": dk_d9_house,
        "post_marriage_outlook": post_marriage_outlook,
    }


# ---------------------------------------------------------------------------
# Module 4  -  Venus Relationship Capacity  (10 pts, base 5)
# Phaladeepika Ch. 7: Venus governs love, desire, and the spouse's beauty.
# ---------------------------------------------------------------------------

def _score_venus(
    planets: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    base = 5
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    venus  = planets.get("Venus") or {}
    ven_str = _norm(_safe_get(strengths, "Venus", "strength", default=0), 0, 100)
    dig    = _planet_dignity("Venus", venus)
    v_house = _gph("Venus", natal)

    if dig == "exalted":
        adds["venus_exalted"] = 5
    elif dig == "own":
        adds["venus_own_sign"] = 5

    if _aspected_by("Venus", "Jupiter", planets):
        adds["venus_jupiter_influence"] = 3

    if v_house in (KENDRA | TRIKONA):
        adds["venus_kendra_trine"] = 2

    # Yoga amplification / Moolatrikona for Venus
    _ven_dr = get_resolved_dignity("Venus", natal)
    if _ven_dr and _ven_dr.get("is_yoga_amplified"):
        adds["venus_yoga_amplified"] = 2   # Malavya yoga etc.
    if _ven_dr and _ven_dr.get("is_moolatrikona"):
        adds["venus_moolatrikona"] = 1

    # Rahu-Venus — mitigated if Jupiter aspects Venus [BPHS Ch. 25]
    _rv_m = aff_mult("rahu_on_Venus", natal)
    if _conj("Venus", "Rahu", planets):
        subs["rahu_venus_conj"] = int(round(6 * _rv_m))
    elif _receives_asp("Venus", "Rahu", planets):
        subs["rahu_venus_aspect"] = int(round(3 * _rv_m))

    # Mars-Venus — mitigated if Saturn disciplines Mars or Jupiter protects Venus
    _mv_m = aff_mult("mars_venus", natal)
    if _conj("Venus", "Mars", planets):
        subs["mars_venus_conj"] = int(round(5 * _mv_m))
    elif _receives_asp("Venus", "Mars", planets):
        subs["mars_venus_aspect"] = int(round(2 * _mv_m))

    if dig == "debilitated":
        # Centralized dignity resolver: 11-condition NBRY + vargottama/exchange/retro
        canc = _has_cancellation("Venus", natal)
        if canc["cancelled"]:
            if canc["is_nbr"] and canc["nbr_strength"] >= 3:
                # Strong NBRY (4+ conditions): BPHS Ch.10 equates this to exaltation.
                # No penalty — the debilitation is fully reversed.
                pass
            elif canc["is_nbr"]:
                subs["venus_debilitated_nbr"] = 1   # weak/partial NBRY: residual only
            else:
                subs["venus_debilitated_nbr"] = 1   # vargottama/exchange cancellation
        else:
            subs["venus_debilitated"] = 4

    if v_house in DUSTHANA:
        subs["venus_dusthana"] = 3

    if _aspected_by("Venus", "Saturn", planets):
        # BPHS / Phaladeepika: Saturn on Venus delays romantic expression and desire,
        # but does not fundamentally destroy the marriage.  Mild penalty (-2).
        subs["saturn_venus_aspect"] = 2

    if _is_combust("Venus", planets):
        subs["venus_combust"] = int(round(3 * aff_mult("combust_Venus", natal))) or 1

    if venus.get("retro"):
        subs["venus_retrograde"] = 2

    # MKS / Gandanta / Graha Yuddha on Venus [BPHS Ch.47, Jataka Parijata]
    if is_afflicted_active("mks_Venus", natal):
        subs["venus_mks"] = int(round(2 * aff_mult("mks_Venus", natal))) or 1   # Venus in H6
    if is_afflicted_active("gandanta_Venus", natal):
        subs["venus_gandanta"] = int(round(1 * aff_mult("gandanta_Venus", natal))) or 1
    if is_afflicted_active("graha_yuddha_Venus", natal):
        subs["venus_graha_yuddha"] = int(round(2 * aff_mult("graha_yuddha_Venus", natal))) or 1

    # ---- Pushkara Navamsa for Venus (Phaladeepika Ch. 27) ----
    # Venus in a Pushkara degree is an extremely auspicious placement for marriage
    # significations — spouse of beauty/grace, strong romantic fulfilment.
    if _ven_dr and _ven_dr.get("is_pushkara"):
        adds["venus_pushkara"] = 2
    # ---- Chesta Bala for Venus ----
    # Retrograde Venus has maximum positional vigor (chesta bala).  This offsets
    # the delay/internalization effect of retrograde, halving that penalty.
    if _ven_dr and _ven_dr.get("has_chesta_bala") and "venus_retrograde" in subs:
        subs["venus_retrograde"] = max(1, subs["venus_retrograde"] - 1)

    # ---- Nakshatra of Venus (Phaladeepika / Hora Sara) ----
    # Venus in its own nakshatras (Bharani, Purva Phalguni, Purva Ashadha) is
    # doubly strong for romance.  Moon-ruled nakshatras give emotional warmth.
    # Rahu/Ketu nakshatras (Ardra, Swati, Shatabhisha / Ashwini, Magha, Moola)
    # introduce instability or unconventional desires.
    _VEN_NAK_BONUS = {
        "Bharani": 3, "Purva Phalguni": 3, "Purva Ashadha": 3,   # Venus own
        "Rohini": 2, "Hasta": 2, "Shravana": 2,                   # Moon nakshatras
        "Revati": 1, "Anuradha": 1,                               # Mercury/Saturn friendly
    }
    _VEN_NAK_MALUS = {
        "Ardra": -2, "Ashlesha": -2, "Jyeshtha": -2,             # Rahu/Mercury harsh
        "Moola": -2, "Shatabhisha": -2,                           # Ketu/Rahu dissolution
    }
    ven_nak = venus.get("nakshatra", "")
    ven_nak_delta = _VEN_NAK_BONUS.get(ven_nak) or _VEN_NAK_MALUS.get(ven_nak) or 0
    if ven_nak_delta > 0:
        adds[f"venus_nakshatra_{ven_nak.replace(' ', '_')}"] = ven_nak_delta
    elif ven_nak_delta < 0:
        subs[f"venus_nakshatra_{ven_nak.replace(' ', '_')}"] = abs(ven_nak_delta)

    # ---- (n) 7th from Venus (Phaladeepika / Hora Sara) ----
    # The 7th sign from Venus shows the partner's nature through the lens of
    # relationship desire.  Strong lord / benefic occupants → clear spouse image.
    if v_house:
        h7_from_venus = ((v_house - 1 + 6) % 12) + 1
        h7fv_key = f"H{h7_from_venus}"
        h7fv_data = (natal.get("houses") or {}).get(h7fv_key) or {}
        h7fv_lord = h7fv_data.get("lord")
        if h7fv_lord:
            _7fv_ld = planets.get(h7fv_lord) or {}
            _7fv_str = _norm(_safe_get(strengths, h7fv_lord, "strength", default=0), 0, 100)
            if _is_strong(h7fv_lord, _7fv_ld, _7fv_str, natal=natal):
                adds["h7_from_venus_lord_strong"] = 2
            elif _is_weak(h7fv_lord, _7fv_ld, _7fv_str, natal=natal):
                subs["h7_from_venus_lord_weak"] = 1
        h7fv_planets = list(h7fv_data.get("planets") or [])
        _bens_7fv = [p for p in h7fv_planets if p in NATURAL_BENEFICS]
        if _bens_7fv:
            adds["benefic_7th_from_venus"] = 1
    else:
        h7_from_venus = None

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_VENUS, base + total_add - total_sub))

    return {
        "score":  score,
        "max":    _MAX_VENUS,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "venus_house":      v_house,
        "venus_rashi":      venus.get("rashi"),
        "venus_nakshatra":  ven_nak,
        "venus_nak_delta":  ven_nak_delta,
        "venus_dignity":    dig,
        "venus_combust":    _is_combust("Venus", planets),
        "venus_retro":      bool(venus.get("retro")),
        "h7_from_venus":    h7_from_venus,
    }


# ---------------------------------------------------------------------------
# Module 5  -  Emotional Stability (Moon)  (10 pts, base 5)
# Saravali Ch. 13: Moon rules mind  -  its affliction delays or damages marriage.
# ---------------------------------------------------------------------------

def _score_moon(
    planets: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    base = 5
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    moon     = planets.get("Moon") or {}
    moo_str  = _norm(_safe_get(strengths, "Moon", "strength", default=0), 0, 100)
    m_house  = _gph("Moon", natal)
    dig      = _planet_dignity("Moon", moon)

    if _is_strong("Moon", moon, moo_str, natal=natal):
        adds["moon_strong"] = 3
    elif _is_weak("Moon", moon, moo_str, natal=natal):
        subs["moon_weak"] = 2

    # ---- Lunar Paksha (Muhurta Chintamani / Saravali Ch. 13) ----
    # Shukla Paksha (waxing / bright fortnight): Moon is gaining light and strength.
    # Krishna Paksha (waning / dark fortnight): Moon loses light progressively.
    # Strongly waxing Moon (near Purnima) is intrinsically stronger for marriage.
    _moon_paksha = moon.get("paksha") or moon.get("phase") or moon.get("lunar_phase") or ""
    if isinstance(_moon_paksha, str):
        _pk = _moon_paksha.lower()
        if "shukla" in _pk or "bright" in _pk or "wax" in _pk:
            adds["shukla_paksha"] = 1
        elif "krishna" in _pk or "dark" in _pk or "wan" in _pk:
            subs["krishna_paksha"] = 1

    if _aspected_by("Moon", "Jupiter", planets):
        adds["jupiter_aspects_moon"] = 2

    # Yoga amplification / Moolatrikona for Moon
    _moon_dr = get_resolved_dignity("Moon", natal)
    if _moon_dr and _moon_dr.get("is_yoga_amplified"):
        adds["moon_yoga_amplified"] = 2   # Gajakesari Moon
    if _moon_dr and _moon_dr.get("is_moolatrikona"):
        adds["moon_moolatrikona"] = 1

    if _conj("Moon", "Rahu", planets):
        subs["moon_rahu_conj"] = int(round(5 * aff_mult("rahu_on_Moon", natal)))  # mitigated if Jupiter protects Moon

    if _conj("Moon", "Saturn", planets):
        # Vish Yoga (Moon + Saturn conjunction): Phaladeepika emotional toxicity.
        # When resolver confirms Vish Yoga active, scale penalty by its multiplier.
        _vy_m = aff_mult("vish_yoga", natal) if is_afflicted_active("vish_yoga", natal) else 1.0
        subs["moon_saturn_conj"] = int(round(4 * _vy_m))

    if _conj("Moon", "Mars", planets):
        subs["moon_mars_conj"] = 3

    # Saravali Ch. 13 / Jataka Parijata: Moon in H8 (Randhra) is adversarial
    # for the spouse's wellbeing and the longevity of the marriage.  H8 Moon
    # creates emotional fear/morbidity around loss that strains partnerships.
    if m_house == 8:
        subs["moon_in_h8"] = 2

    # MKS / Gandanta on Moon [BPHS Ch.47, Jataka Parijata Ch.2]
    if is_afflicted_active("mks_Moon", natal):
        subs["moon_mks"] = int(round(2 * aff_mult("mks_Moon", natal))) or 1   # Moon in H8
    if is_afflicted_active("gandanta_Moon", natal):
        subs["moon_gandanta"] = int(round(2 * aff_mult("gandanta_Moon", natal))) or 1

    # ---- Kemadruma Yoga (Moon isolated — no planets in 2nd/12th) ----
    # Saravali / Phaladeepika: Moon without immediate neighbours = emotional
    # isolation.  The native struggles to sustain partnership focus; marriage
    # readiness is directly impaired.  Gajakesari cancels (already wired in resolver).
    if is_afflicted_active("kemadruma", natal):
        subs["kemadruma_yoga"] = int(round(3 * aff_mult("kemadruma", natal))) or 1

    # ---- Shakata Yoga (Jupiter–Moon in 6/8 or 12 from each other) ----
    # Saravali Ch. 16: Jupiter and Moon in a harsh mutual angle = inconsistent
    # emotional fortune; periodic setbacks in marriage harmony and family happiness.
    if is_afflicted_active("shakata_yoga", natal):
        subs["shakata_yoga"] = int(round(2 * aff_mult("shakata_yoga", natal))) or 1

    # ---- Chesta Bala / Pushkara for Moon ----
    if _moon_dr and _moon_dr.get("has_chesta_bala"):
        adds["moon_chesta_bala"] = 1
    if _moon_dr and _moon_dr.get("is_pushkara"):
        adds["moon_pushkara"] = 1

    # ---- Nakshatra of Moon (Saravali Ch. 13 / Muhurta Chintamani) ----
    # Moon's nakshatra strongly colours emotional nature for relationships.
    # Rohini (Moon's own) = most auspicious for marriage; gives loyalty, beauty.
    # Ardra (Rahu) = restlessness, turbulent emotions; Ashlesha/Jyeshtha = discord.
    _MOO_NAK_BONUS = {
        "Rohini": 3,                             # Moon own — best for marriage
        "Hasta": 2, "Shravana": 2,              # Moon nakshatras
        "Anuradha": 2,                           # Saturn: devotion and loyalty
        "Mrigashira": 1, "Revati": 1,           # gentle, refined
    }
    _MOO_NAK_MALUS = {
        "Ardra": -3,                             # Rahu: storms, restlessness
        "Ashlesha": -2, "Jyeshtha": -2,         # Mercury harsh: distrust, discord
        "Moola": -2,                             # Ketu: dissolution
        "Shatabhisha": -1,                       # Rahu: isolation
    }
    moon_nak = moon.get("nakshatra", "")
    moon_nak_delta = _MOO_NAK_BONUS.get(moon_nak) or _MOO_NAK_MALUS.get(moon_nak) or 0
    if moon_nak_delta > 0:
        adds[f"moon_nakshatra_{moon_nak.replace(' ', '_')}"] = moon_nak_delta
    elif moon_nak_delta < 0:
        subs[f"moon_nakshatra_{moon_nak.replace(' ', '_')}"] = abs(moon_nak_delta)

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_MOON, base + total_add - total_sub))

    return {
        "score":  score,
        "max":    _MAX_MOON,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "moon_house":      m_house,
        "moon_rashi":      moon.get("rashi"),
        "moon_nakshatra":  moon_nak,
        "moon_nak_delta":  moon_nak_delta,
        "moon_dignity":    dig,
    }


# ---------------------------------------------------------------------------
# Module 6  -  Commitment & Longevity (Saturn)  (10 pts, base 5)
# Jataka Parijata: Saturn gives longevity and discipline to relationships.
# ---------------------------------------------------------------------------

def _score_saturn(
    planets: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    base = 5
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    saturn   = planets.get("Saturn") or {}
    sat_str  = _norm(_safe_get(strengths, "Saturn", "strength", default=0), 0, 100)
    s_house  = _gph("Saturn", natal)
    dig      = _planet_dignity("Saturn", saturn)
    h7_incoming = get_h7_incoming_planets(natal)

    if _is_strong("Saturn", saturn, sat_str, natal=natal):
        adds["saturn_strong"] = 5
    elif _is_weak("Saturn", saturn, sat_str, natal=natal):
        subs["saturn_weak"] = 5

    if "Saturn" in h7_incoming:
        # Classical: Saturn aspect on 7th = delay/restriction (Jataka Parijata).
        # A strong Saturn gives longevity benefit but still imposes lateness.
        # Weak/afflicted Saturn = clear obstruction.
        if _is_strong("Saturn", saturn, sat_str, natal=natal):
            adds["saturn_aspects_h7_longevity"] = 1   # strong Saturn: durability benefit
        else:
            subs["saturn_delays_h7"] = 2              # default: delay & restriction

    if s_house in KENDRA:
        adds["saturn_in_kendra"] = 2

    # Yoga amplification / Moolatrikona for Saturn
    _sat_dr = get_resolved_dignity("Saturn", natal)
    if _sat_dr and _sat_dr.get("is_yoga_amplified"):
        adds["saturn_yoga_amplified"] = 1   # Sasa yoga
    if _sat_dr and _sat_dr.get("is_moolatrikona"):
        adds["saturn_moolatrikona"] = 1

    if _conj("Saturn", "Rahu", planets):
        subs["saturn_rahu_conj"] = 3  # Shrapit yoga  -  karmic delays

    # Jataka Parijata: Saturn in any dusthana (H6/H8/H12) is problematic.
    # H6: conflicts; H8: hidden relationships / marital loss; H12: escapism / vyaya.
    if s_house in DUSTHANA:
        subs["saturn_in_dusthana"] = 3

    # MKS / Gandanta / Graha Yuddha on Saturn [BPHS Ch.47]
    if is_afflicted_active("mks_Saturn", natal):
        subs["saturn_mks"] = int(round(2 * aff_mult("mks_Saturn", natal))) or 1   # Saturn in H1
    if is_afflicted_active("gandanta_Saturn", natal):
        subs["saturn_gandanta"] = int(round(1 * aff_mult("gandanta_Saturn", natal))) or 1
    if is_afflicted_active("graha_yuddha_Saturn", natal):
        subs["saturn_graha_yuddha"] = int(round(2 * aff_mult("graha_yuddha_Saturn", natal))) or 1

    # ---- Sun-Saturn Yoga (dharmic obstruction to commitment) ----
    # Phaladeepika / Jataka Parijata: Sun opposing or aspecting Saturn creates
    # authority-vs-freedom tension.  In marriage, this manifests as difficulty
    # accepting the partner's authority or sustaining dharmic constraint.
    if is_afflicted_active("sun_saturn", natal):
        subs["sun_saturn_yoga"] = int(round(2 * aff_mult("sun_saturn", natal))) or 1

    # ---- Chesta Bala for Saturn ----
    # Retrograde Saturn has vigorous karmic drive; partially offsets the delay
    # tendency Saturn brings to marriage timing.
    if _sat_dr and _sat_dr.get("has_chesta_bala"):
        adds["saturn_chesta_bala"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_SATURN, base + total_add - total_sub))

    return {
        "score":  score,
        "max":    _MAX_SATURN,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "saturn_house":  s_house,
        "saturn_rashi":  saturn.get("rashi"),
        "saturn_dignity": dig,
        "saturn_aspects_h7": "Saturn" in h7_incoming,
    }


# ---------------------------------------------------------------------------
# Module 7  -  Dharma Factor (Jupiter)  (5 pts, base 3)
# BPHS: Jupiter as Karaka for husband (female chart) and marriage sanction.
# ---------------------------------------------------------------------------

def _score_jupiter(
    planets: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    base = 3
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    jupiter  = planets.get("Jupiter") or {}
    jup_str  = _norm(_safe_get(strengths, "Jupiter", "strength", default=0), 0, 100)
    j_house  = _gph("Jupiter", natal)
    dig      = _planet_dignity("Jupiter", jupiter)
    h7_incoming = get_h7_incoming_planets(natal)

    if _is_strong("Jupiter", jupiter, jup_str, natal=natal):
        adds["jupiter_strong"] = 5
    elif _is_weak("Jupiter", jupiter, jup_str, natal=natal):
        subs["jupiter_weak"] = 5

    jup_asp_h7  = "Jupiter" in h7_incoming
    jup_asp_ven = _receives_asp("Venus", "Jupiter", planets) or _conj("Jupiter", "Venus", planets)
    if jup_asp_h7:
        adds["jupiter_aspects_h7"] = 3
    elif jup_asp_ven:
        # Venus module (Module 3) already fully credits Jupiter's influence on Venus (+3).
        # Only a supplemental +1 here to avoid inflating the total by +6 for one event.
        adds["jupiter_aspects_venus"] = 1

    if j_house in (KENDRA | TRIKONA):
        adds["jupiter_kendra_trine"] = 2

    # Yoga amplification / Moolatrikona for Jupiter
    _jup_dr = get_resolved_dignity("Jupiter", natal)
    if _jup_dr and _jup_dr.get("is_yoga_amplified"):
        adds["jupiter_yoga_amplified"] = 2   # Hamsa / Gajakesari
    if _jup_dr and _jup_dr.get("is_moolatrikona"):
        adds["jupiter_moolatrikona"] = 1

    # Rahu on Jupiter (Guru Chandal) — mitigated if Jupiter strong/own/exalt [BPHS Ch. 16]
    if _conj("Jupiter", "Rahu", planets) or _receives_asp("Jupiter", "Rahu", planets):
        subs["rahu_influences_jupiter"] = int(round(3 * aff_mult("rahu_on_Jupiter", natal)))

    if _is_combust("Jupiter", planets):
        subs["jupiter_combust"] = int(round(2 * aff_mult("combust_Jupiter", natal))) or 1

    # MKS / Gandanta / Graha Yuddha on Jupiter [BPHS Ch.47]
    if is_afflicted_active("mks_Jupiter", natal):
        subs["jupiter_mks"] = int(round(1 * aff_mult("mks_Jupiter", natal))) or 1   # Jupiter in H3
    if is_afflicted_active("gandanta_Jupiter", natal):
        subs["jupiter_gandanta"] = int(round(1 * aff_mult("gandanta_Jupiter", natal))) or 1
    if is_afflicted_active("graha_yuddha_Jupiter", natal):
        subs["jupiter_graha_yuddha"] = int(round(1 * aff_mult("graha_yuddha_Jupiter", natal))) or 1

    # ---- Chesta Bala for Jupiter ----
    # Retrograde Jupiter has maximum philosophical depth and karmic wisdom.
    # Acts as a supplemental dharma-factor strength indicator for marriage sanction.
    if _jup_dr and _jup_dr.get("has_chesta_bala"):
        adds["jupiter_chesta_bala"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_JUPITER, base + total_add - total_sub))

    return {
        "score":  score,
        "max":    _MAX_JUPITER,
        "base":   base,
        "adds":   adds,
        "subs":   subs,
        "jupiter_house":  j_house,
        "jupiter_rashi":  jupiter.get("rashi"),
        "jupiter_dignity": dig,
        "jupiter_aspects_h7": jup_asp_h7,
        "jupiter_aspects_venus": jup_asp_ven,
    }


# ---------------------------------------------------------------------------
# Module 3  -  Upapada Lagna  (15 pts, base 7)
# Jaimini Sutras: Upapada = Arudha of H12.  Reveals spouse quality and the
# marriage's public image.  2nd from UL governs marriage continuation.
# ---------------------------------------------------------------------------

def _score_upapada(
    natal: dict,
    planets: dict,
    strengths: dict,
) -> Dict[str, Any]:
    """Module 3 — Upapada Lagna  (15 pts, base 7).

    Jaimini rules:
      +5  UL lord exalted / own
      +4  benefic (Venus/Jupiter/Moon) in UL
      +4  strong 2nd-from-UL lord
      -6  malefics dominant in 2nd from UL
      -4  UL lord debilitated
      -3  Rahu influence on UL
    """
    base = 7
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    ul_house, ul_lord, ul_sign = _compute_upapada(natal_houses)

    if not ul_house or not ul_lord:
        score = base
        return {
            "score": score, "max": _MAX_UPAPADA, "base": base,
            "adds": adds, "subs": subs,
            "upapada_house": None, "upapada_lord": None, "upapada_sign": None,
            "ul_2nd_house": None,
        }

    ul_lord_d   = planets.get(ul_lord) or {}
    ul_lord_dig = _planet_dignity(ul_lord, ul_lord_d)
    ul_lord_h   = _gph(ul_lord, natal)
    ul_planets  = list((natal_houses.get(f"H{ul_house}") or {}).get("planets") or [])

    # ---- UL lord strength ----
    ul_lord_str = _norm(_safe_get(strengths, ul_lord, "strength", default=0), 0, 100)
    if ul_lord_dig == "exalted":
        adds["ul_lord_exalted"] = 5
    elif ul_lord_dig == "own" or _is_strong(ul_lord, ul_lord_d, ul_lord_str, natal=natal):
        adds["ul_lord_strong"] = 4
    elif ul_lord_dig == "debilitated":
        # Check cancellation before penalising
        ul_canc = _has_cancellation(ul_lord, natal)
        if ul_canc["cancelled"]:
            if ul_canc["is_nbr"] and ul_canc["nbr_strength"] >= 3:
                # Strong NBRY: BPHS Ch.10 — full reversal, no residual penalty
                adds["ul_lord_strong"] = 2  # recovered but not full own/exalt level
            else:
                subs["ul_lord_debilitated"] = 2  # partial cancellation: halved
        else:
            subs["ul_lord_debilitated"] = 4
    elif _is_weak(ul_lord, ul_lord_d, ul_lord_str, natal=natal):
        subs["ul_lord_weak"] = 2

    # ---- UL lord house placement — Jaimini: assessed FROM the UL, not from lagna ----
    # Classical Jaimini rule (Sanjay Rath, K.N. Rao): the UL lord's placement must be
    # evaluated relative to the UL itself, not the lagna.  A planet in a kendra from
    # lagna but in the 6th from UL = dusthana from UL → negative for marriage image.
    # Distance from UL (1-12, 1 = UL itself):
    ul_lord_from_ul = ((ul_lord_h - 1) - (ul_house - 1)) % 12 + 1  # 1-indexed distance
    KENDRA_FROM_UL  = {1, 4, 7, 10}
    TRIKONA_FROM_UL = {1, 5, 9}
    DUSTHANA_FROM_UL = {6, 8, 12}

    if ul_lord_from_ul in (KENDRA_FROM_UL | TRIKONA_FROM_UL) and ul_lord_from_ul != 1:
        adds["ul_lord_kendra_trine_from_ul"] = 2
    elif ul_lord_from_ul in DUSTHANA_FROM_UL:
        subs["ul_lord_dusthana_from_ul"] = 2
    # ul_lord_from_ul == 1 means lord is IN the UL — already captured by occupants check

    # ---- Benefic occupants of UL ----
    # Venus in UL = spouse of Venusian nature; very auspicious (Jaimini)
    if "Venus" in ul_planets:
        adds["venus_in_upapada"] = 4
    elif "Jupiter" in ul_planets:
        adds["jupiter_in_upapada"] = 3
    elif "Moon" in ul_planets and "Moon" not in (subs or {}):
        # Moon in UL — emotional warmth but check affliction
        adds["moon_in_upapada"] = 2

    # ---- Malefic in UL ----
    ul_malefics = [p for p in ul_planets if p in ("Rahu", "Mars", "Saturn")]
    if "Rahu" in ul_planets:
        subs["rahu_in_upapada"] = 3
    elif ul_malefics:
        subs["malefic_in_upapada"] = 2

    # ---- UL in dusthana — Jaimini tiered penalty ----
    # H8 UL: marriage image connected to transformation, hidden wealth, depth, or karmic
    # complexity.  Not purely negative — H8 can give a spouse of hidden resources or
    # unusual background.  But it IS challenging for the public marriage image.
    # H12 UL: marriage carries vyaya/sacrifice/foreign dimension — emotionally taxing.
    # H6 UL: marriage image associated with conflict or service context — least severe.
    # Penalty is moderated: H8 is serious but not catastrophic when the UL sign's lord
    # is strong (e.g. Saturn own in Capricorn H8 = structured karmic marriage, not ruin).
    if ul_house in DUSTHANA:
        if ul_house == 8:
            subs["upapada_in_h8"] = 4   # Jaimini: challenging, transformative marriage image
        elif ul_house == 12:
            subs["upapada_in_h12"] = 3
        else:  # H6
            subs["upapada_in_dusthana"] = 2

    # ---- 2nd from UL (marriage continuation / sustenance) ----
    ul2_house   = ((ul_house) % 12) + 1   # 2nd house from UL (1-indexed)
    ul2_data    = natal_houses.get(f"H{ul2_house}") or {}
    ul2_lord    = ul2_data.get("lord")
    ul2_planets = list(ul2_data.get("planets") or [])

    if ul2_lord:
        ul2_lord_d   = planets.get(ul2_lord) or {}
        ul2_lord_str = _norm(_safe_get(strengths, ul2_lord, "strength", default=0), 0, 100)
        ul2_lord_dig = _planet_dignity(ul2_lord, ul2_lord_d)
        ul2_lord_h   = _gph(ul2_lord, natal)

        if ul2_lord_dig in ("exalted", "own") or _is_strong(ul2_lord, ul2_lord_d, ul2_lord_str):
            adds["ul2_lord_strong"] = 4
        elif ul2_lord_dig == "debilitated" or _is_weak(ul2_lord, ul2_lord_d, ul2_lord_str):
            subs["ul2_lord_weak"] = 2

    # Malefics dominating 2nd from UL = breakup of marriage image
    ul2_malefics = [p for p in ul2_planets if p in ("Rahu", "Mars", "Saturn", "Ketu")]
    if len(ul2_malefics) >= 2:
        subs["multiple_malefics_ul2"] = 6
    elif "Rahu" in ul2_planets or "Ketu" in ul2_planets:
        subs["rahu_ketu_in_ul2"] = 4
    elif ul2_malefics:
        subs["malefic_in_ul2"] = 2

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_UPAPADA, base + total_add - total_sub))

    return {
        "score":         score,
        "max":           _MAX_UPAPADA,
        "base":          base,
        "adds":          adds,
        "subs":          subs,
        "upapada_house": ul_house,
        "upapada_lord":  ul_lord,
        "upapada_sign":  ul_sign,
        "ul_2nd_house":  ul2_house,
        "ul_2nd_lord":   ul2_lord,
        "ul_planets":    ul_planets,
        "ul2_planets":   ul2_planets,
    }


# ---------------------------------------------------------------------------
# Module 8  -  Family Sustenance / 2nd House  (5 pts, base 3)
# BPHS: 2nd house (Dhana/Kutumba) governs family, speech, and post-marriage
# stability.  A strong 2nd supports lasting marital happiness through resources
# and family support.
# ---------------------------------------------------------------------------

def _score_second_house(
    natal: dict,
    planets: dict,
    strengths: dict,
) -> Dict[str, Any]:
    """Module 8 — 2nd House Family Sustenance  (10 pts, base 5)."""
    base = 5
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    h2_data    = natal_houses.get("H2") or {}
    h2_lord    = h2_data.get("lord")
    h2_planets = list(h2_data.get("planets") or [])

    # ---- 2nd lord strength ----
    if h2_lord:
        lord_d   = planets.get(h2_lord) or {}
        lord_str = _norm(_safe_get(strengths, h2_lord, "strength", default=0), 0, 100)
        lord_h   = _gph(h2_lord, natal)
        dig      = _planet_dignity(h2_lord, lord_d)

        if dig in ("exalted", "own") or _is_strong(h2_lord, lord_d, lord_str, natal=natal):
            adds["2nd_lord_strong"] = 2
        elif dig == "debilitated":
            # Check cancellation before penalising
            h2_canc = _has_cancellation(h2_lord, natal)
            if h2_canc["cancelled"]:
                subs["2nd_lord_weak"] = 1  # mitigated
            else:
                subs["2nd_lord_weak"] = 2
        elif _is_weak(h2_lord, lord_d, lord_str, natal=natal):
            subs["2nd_lord_weak"] = 2

        # 2nd lord in a kendra or trine supports the family house institutionally
        if lord_h in (KENDRA | TRIKONA):
            adds["2nd_lord_kendra_trine"] = 1

    # ---- Benefic in 2nd ----
    benefics_h2 = [p for p in h2_planets if p in NATURAL_BENEFICS]
    if benefics_h2:
        adds["benefic_in_h2"] = 2

    # ---- Malefic heavy influence on 2nd ----
    malefics_h2 = [p for p in h2_planets if p in NATURAL_MALEFICS]
    if len(malefics_h2) >= 2:
        subs["multiple_malefics_h2"] = 3
    elif "Rahu" in h2_planets or "Ketu" in h2_planets:
        subs["rahu_ketu_in_h2"] = 2
    elif malefics_h2:
        subs["malefic_in_h2"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_SECOND_HOUSE, base + total_add - total_sub))

    return {
        "score":      score,
        "max":        _MAX_SECOND_HOUSE,
        "base":       base,
        "adds":       adds,
        "subs":       subs,
        "h2_lord":    h2_lord,
        "h2_planets": h2_planets,
    }


# ---------------------------------------------------------------------------
# Module 9  -  Marriage Longevity / 8th House  (5 pts, base 3)
# BPHS: 8th house (Ayur/Randhra) governs longevity and hidden transformations.
# It also governs the spouse's resources (2nd lord from 7th) and the hidden
# life of the marriage.  A clean 8th = sustained marriage; Rahu/Ketu there =
# hidden upheaval, karmic breaks.
# ---------------------------------------------------------------------------

def _score_eighth_house(
    natal: dict,
    planets: dict,
    strengths: dict,
) -> Dict[str, Any]:
    """Module 9 — 8th House Marriage Longevity  (5 pts, base 3)."""
    base = 3
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    h8_data    = natal_houses.get("H8") or {}
    h8_lord    = h8_data.get("lord")
    h8_planets = list(h8_data.get("planets") or [])

    # ---- 8th lord strength ----
    if h8_lord:
        lord_d   = planets.get(h8_lord) or {}
        lord_str = _norm(_safe_get(strengths, h8_lord, "strength", default=0), 0, 100)
        dig      = _planet_dignity(h8_lord, lord_d)

        if dig in ("exalted", "own") or _is_strong(h8_lord, lord_d, lord_str, natal=natal):
            adds["8th_lord_strong"] = 2
        elif dig == "debilitated":
            # Check cancellation before penalising
            h8_canc = _has_cancellation(h8_lord, natal)
            if h8_canc["cancelled"]:
                subs["8th_lord_weak"] = 1  # mitigated
            else:
                subs["8th_lord_weak"] = 2
        elif _is_weak(h8_lord, lord_d, lord_str, natal=natal):
            subs["8th_lord_weak"] = 2

    # ---- Saturn in H8: classical longevity indicator ----
    # Saturn's natural affinity with the 8th (Kaalpurusha H8 = Scorpio)
    # supports longevity when strong; burdens it when weak.
    sat_d   = planets.get("Saturn") or {}
    sat_str = _norm(_safe_get(strengths, "Saturn", "strength", default=0), 0, 100)
    sat_h   = _gph("Saturn", natal)
    if sat_h == 8:
        if _is_strong("Saturn", sat_d, sat_str):
            adds["saturn_in_h8_strong"] = 2
        else:
            subs["saturn_in_h8_weak"] = 1

    # ---- Rahu/Ketu in H8: hidden upheaval, karmic disruption ----
    if "Rahu" in h8_planets or "Ketu" in h8_planets:
        subs["rahu_ketu_in_h8"] = 3

    # ---- Mars in H8: 8th is a Kuja Dosha house — additional strain ----
    if "Mars" in h8_planets and sat_h != 8:   # avoid double when Saturn already scored
        subs["mars_in_h8"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_EIGHTH_HOUSE, base + total_add - total_sub))

    return {
        "score":      score,
        "max":        _MAX_EIGHTH_HOUSE,
        "base":       base,
        "adds":       adds,
        "subs":       subs,
        "h8_lord":    h8_lord,
        "h8_planets": h8_planets,
    }


# ---------------------------------------------------------------------------
# Module 11  -  4th House Domestic Happiness  (adjuster, ±3 pts)
# BPHS Ch. 6 / Saravali: 4th house = sukha sthana (house of happiness).
# Strong 4th lord / benefics in H4 → domestic harmony supportive of marriage.
# ---------------------------------------------------------------------------

def _score_fourth_house(
    natal: dict,
    planets: dict,
    strengths: dict,
) -> Dict[str, Any]:
    """Module 11 — 4th House Domestic Happiness  (adjuster, ±3)."""
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    h4_data    = natal_houses.get("H4") or {}
    h4_lord    = h4_data.get("lord")
    h4_planets = list(h4_data.get("planets") or [])

    # ---- 4th lord strength ----
    if h4_lord:
        lord_d   = planets.get(h4_lord) or {}
        lord_str = _norm(_safe_get(strengths, h4_lord, "strength", default=0), 0, 100)
        lord_h   = _gph(h4_lord, natal)
        dig      = _planet_dignity(h4_lord, lord_d)

        if dig in ("exalted", "own") or _is_strong(h4_lord, lord_d, lord_str, natal=natal):
            adds["4th_lord_strong"] = 2
        elif dig == "debilitated":
            h4_canc = _has_cancellation(h4_lord, natal)
            if h4_canc["cancelled"]:
                subs["4th_lord_weak"] = 1
            else:
                subs["4th_lord_weak"] = 2
        elif _is_weak(h4_lord, lord_d, lord_str, natal=natal):
            subs["4th_lord_weak"] = 1

        if lord_h in (KENDRA | TRIKONA):
            adds["4th_lord_kendra_trine"] = 1

    # ---- Moon in H4  (natural significator of domestic bliss) ----
    moon_h = _gph("Moon", natal)
    if moon_h == 4:
        moon_d   = planets.get("Moon") or {}
        moon_str = _norm(_safe_get(strengths, "Moon", "strength", default=0), 0, 100)
        if _is_strong("Moon", moon_d, moon_str, natal=natal):
            adds["moon_in_h4_strong"] = 2
        else:
            adds["moon_in_h4"] = 1

    # ---- Benefics in H4 ----
    benefics_h4 = [p for p in h4_planets if p in NATURAL_BENEFICS]
    if len(benefics_h4) >= 2:
        adds["benefics_in_h4"] = 2
    elif benefics_h4:
        adds["benefic_in_h4"] = 1

    # ---- Malefics in H4 ----
    malefics_h4 = [p for p in h4_planets if p in NATURAL_MALEFICS]
    if len(malefics_h4) >= 2:
        subs["multiple_malefics_h4"] = 2
    elif malefics_h4:
        subs["malefic_in_h4"] = 1

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    adj = max(-3, min(3, total_add - total_sub))

    return {
        "adj":        adj,
        "adds":       adds,
        "subs":       subs,
        "h4_lord":    h4_lord,
        "h4_planets": h4_planets,
    }


# ---------------------------------------------------------------------------
# Module 12  -  12th House Bed Pleasures / Intimacy  (adjuster, ±3 pts)
# BPHS Ch. 7 / Phaladeepika: 12th house = vyaya sthana (bed pleasures).
# Venus or benefics in H12 → strong intimacy dimension.
# Rahu/malefics → hidden desires, unconventional bed pleasures.
# ---------------------------------------------------------------------------

def _score_twelfth_house(
    natal: dict,
    planets: dict,
    strengths: dict,
) -> Dict[str, Any]:
    """Module 12 — 12th House Bed Pleasures  (adjuster, ±3)."""
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}

    natal_houses = natal.get("houses") or {}
    h12_data    = natal_houses.get("H12") or {}
    h12_lord    = h12_data.get("lord")
    h12_planets = list(h12_data.get("planets") or [])

    # ---- 12th lord strength ----
    if h12_lord:
        lord_d   = planets.get(h12_lord) or {}
        lord_str = _norm(_safe_get(strengths, h12_lord, "strength", default=0), 0, 100)
        dig      = _planet_dignity(h12_lord, lord_d)

        if dig in ("exalted", "own") or _is_strong(h12_lord, lord_d, lord_str, natal=natal):
            adds["12th_lord_strong"] = 1
        elif dig == "debilitated":
            h12_canc = _has_cancellation(h12_lord, natal)
            if not h12_canc["cancelled"]:
                subs["12th_lord_weak"] = 1
        elif _is_weak(h12_lord, lord_d, lord_str, natal=natal):
            subs["12th_lord_weak"] = 1

    # ---- Venus in H12  (natural karaka for bed pleasures — very positive) ----
    venus_h = _gph("Venus", natal)
    if venus_h == 12:
        venus_d   = planets.get("Venus") or {}
        venus_str = _norm(_safe_get(strengths, "Venus", "strength", default=0), 0, 100)
        if _is_strong("Venus", venus_d, venus_str, natal=natal):
            adds["venus_in_h12_strong"] = 2
        else:
            adds["venus_in_h12"] = 1

    # ---- Benefics in H12 ----
    benefics_h12 = [p for p in h12_planets if p in NATURAL_BENEFICS and p != "Venus"]
    if benefics_h12:
        adds["benefic_in_h12"] = 1

    # ---- Rahu in H12  (hidden desires, obsessive bed pleasures) ----
    if "Rahu" in h12_planets:
        subs["rahu_in_h12"] = 2

    # ---- Multiple malefics in H12  (excessive loss, separation) ----
    malefics_h12 = [p for p in h12_planets if p in NATURAL_MALEFICS]
    if len(malefics_h12) >= 2:
        subs["multiple_malefics_h12"] = 2
    elif malefics_h12 and "Rahu" not in h12_planets:
        subs["malefic_in_h12"] = 1

    # ---- Jupiter aspect on H12 mitigates ----
    if _receives_asp("Venus", "Jupiter", planets) and venus_h == 12:
        if subs:
            _mit = min(1, sum(subs.values()))
            adds["jupiter_protects_h12"] = _mit

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    adj = max(-3, min(3, total_add - total_sub))

    return {
        "adj":         adj,
        "adds":        adds,
        "subs":        subs,
        "h12_lord":    h12_lord,
        "h12_planets": h12_planets,
    }


# ---------------------------------------------------------------------------
# Module 10  -  Dasha Timing  (5 pts, base 3)
# A favourable dasha (7th lord / Venus / Jupiter) activates the marriage
# promise; an adverse dasha (Rahu / Saturn gripping the 7th) suppresses it.
# ---------------------------------------------------------------------------

def _score_dasha_timing(
    active_dasha: Optional[Dict[str, Any]],
    seventh_lord: Optional[str],
    natal: Optional[dict] = None,
) -> Dict[str, Any]:
    """Module 10 — Dasha Timing Activation  (5 pts, base 3).

    Classical principle (BPHS / Phaladeepika):
    A real astrologer never dismisses an entire Mahadasha — they look at the
    ANTARDASHA within it.  Even Rahu Mahadasha can trigger marriage in the
    Rahu–Jupiter or Rahu–Venus antardasha, because the sub-lord activates its
    own significations during that window.

    Scoring combines Maha and Antar quality:
      +3  Favorable Maha (7th lord / Venus / Jupiter / DK)
      -3  Adverse Maha, but reduced to -2 when Antar is favorable
      +2  Favorable Antar (even inside an adverse Maha — the real trigger)
      -1  Adverse Antar

    Also scans upcoming antardashas in the current Mahadasha and reports the
    next likely favorable marriage window in next_favorable_window.
    """
    base = 3
    adds: Dict[str, int] = {}
    subs: Dict[str, int] = {}
    next_favorable_window: Optional[Dict[str, Any]] = None

    if not active_dasha or not isinstance(active_dasha, dict):
        return {
            "score": base, "max": _MAX_DASHA, "base": base,
            "adds": adds, "subs": subs,
            "maha_dasha": None, "antar_dasha": None,
            "is_favorable": False, "next_favorable_window": None,
        }

    maha  = active_dasha.get("maha")
    antar = active_dasha.get("antar")

    # Build favorable set: 7th lord + natural karakas + Darakaraka
    favorable_planets: set = {"Venus", "Jupiter"}
    if seventh_lord:
        favorable_planets.add(seventh_lord)
    if natal:
        dk_raw = (natal.get("karakas") or {})
        dk_planet = (
            dk_raw.get("Darakaraka", {}).get("planet")
            if isinstance(dk_raw.get("Darakaraka"), dict)
            else dk_raw.get("Darakaraka")
        )
        if dk_planet:
            favorable_planets.add(dk_planet)

    # Adverse for timing: Rahu/Ketu (karmic delay).  Saturn only if NOT a marriage
    # significator for this lagna (7th lord / DK) — a strong Saturn AS 7th lord
    # delays marriage in a disciplined way but ultimately brings it.
    adverse_planets: set = {"Rahu", "Ketu"}
    if "Saturn" not in favorable_planets:
        adverse_planets.add("Saturn")

    maha_favorable  = maha  in favorable_planets
    maha_adverse    = maha  in adverse_planets
    antar_favorable = antar in favorable_planets
    antar_adverse   = antar in adverse_planets

    # Mahadasha scoring
    if maha_favorable:
        adds["favorable_maha_dasha"] = 3
    elif maha_adverse:
        # Reduce penalty when the current antardasha is itself favorable —
        # the Antar lord is actively triggering marriage significations
        subs["adverse_maha_dasha"] = 2 if antar_favorable else 3

    # Antardasha scoring — this is the real activation trigger
    if antar_favorable:
        adds["favorable_antar_dasha"] = 2   # +2 even inside an adverse Maha
    elif antar_adverse:
        subs["adverse_antar_dasha"] = 1

    # Scan upcoming antardashas for the next favorable marriage window
    if natal and not antar_favorable:
        try:
            from datetime import date as _date
            vim = natal.get("vimshottari") or {}
            mahadasha_list = vim.get("mahadasha", []) if isinstance(vim, dict) else []
            today = _date.today()
            for maha_period in (mahadasha_list or []):
                if (maha_period or {}).get("planet") != maha:
                    continue
                for antar_period in (maha_period.get("antardasha") or []):
                    ap = antar_period.get("planet")
                    ap_start_raw = antar_period.get("start")
                    if not ap or not ap_start_raw:
                        continue
                    try:
                        ap_start = _date.fromisoformat(str(ap_start_raw)[:10])
                    except Exception:
                        continue
                    if ap_start <= today:
                        continue   # already past or current
                    if ap in favorable_planets:
                        ap_end_raw = antar_period.get("end")
                        ap_end = None
                        try:
                            ap_end = _date.fromisoformat(str(ap_end_raw)[:10]) if ap_end_raw else None
                        except Exception:
                            pass
                        next_favorable_window = {
                            "maha_planet":  maha,
                            "antar_planet": ap,
                            "starts":       str(ap_start),
                            "ends":         str(ap_end) if ap_end else None,
                        }
                        adds["next_favorable_antar_approaching"] = 1
                        break
                if next_favorable_window:
                    break
        except Exception:
            pass   # best-effort; never crash the report

    total_add = sum(adds.values())
    total_sub = sum(subs.values())
    score = max(0, min(_MAX_DASHA, base + total_add - total_sub))

    return {
        "score":                 score,
        "max":                   _MAX_DASHA,
        "base":                  base,
        "adds":                  adds,
        "subs":                  subs,
        "maha_dasha":            maha,
        "antar_dasha":           antar,
        "is_favorable":          maha_favorable or antar_favorable,
        "next_favorable_window": next_favorable_window,
    }



# ---------------------------------------------------------------------------
# Divorce Vulnerability Index  (0-10 risk accumulator, separate from score)
# Higher = more risk factors present.  Label: low / moderate / elevated / high
# ---------------------------------------------------------------------------

def _compute_divorce_vulnerability(
    m1: dict,
    m2: dict,
    m_venus: dict,      # Venus module (m4 from caller)
    natal_houses: dict,
    kuja: dict,
    kartari: dict,
    natal: dict = None,
) -> Dict[str, Any]:
    """Accumulate divorce-risk indicators across all modules.

    Returns a dict with ``score`` (0-10), ``label``, and ``factors`` list.
    Independent of the marriage score — a chart can score well overall but
    still carry elevated risk if specific malefic patterns are present.
    """
    score   = 0
    factors: List[str] = []

    # Major structural risks
    if kuja.get("present") and not kuja.get("cancelled"):
        score += 2
        factors.append("Mars impact on marriage (Kuja Dosha) active")

    if kartari.get("papakartari"):
        score += 2
        factors.append("Papakartari Yoga (hemmed by tough planets) on 7th house")

    # Rahu / Ketu physically in 7th
    h7_planets = list((natal_houses.get("H7") or {}).get("planets") or [])
    if "Rahu" in h7_planets or "Ketu" in h7_planets:
        score += 2
        factors.append("Rahu/Ketu in 7th house")

    # 7th lord debilitated / combust (Module 1)
    if "7th_lord_debilitated_or_combust" in (m1.get("subs") or {}):
        score += 1
        factors.append("7th lord in its weakest sign or too close to Sun (weakened)")
    elif "7th_lord_debilitated_nbr" in (m1.get("subs") or {}):
        # Neechabhanga mitigates but doesn't fully eliminate risk
        score += 1
        factors.append("7th lord in its weakest sign — Neech Bhanga (cancelled weakness) partially cancels")

    # D9 7th lord debilitated (Module 2)
    if "d9_7th_lord_debilitated" in (m2.get("subs") or {}):
        score += 1
        factors.append("Marriage chart 7th lord in its weakest sign")

    # Rahu–Venus conjunction (Module 4 — Venus module)
    if "rahu_venus_conj" in (m_venus.get("subs") or {}):
        score += 1
        factors.append("Rahu-Venus conjunction")

    # Post-marriage decline signal from Navamsa
    if m2.get("post_marriage_outlook") == "decline":
        score += 1
        factors.append("Marriage chart indicates post-marriage decline")

    # Resolver-based yogas — each adds a direct risk increment when active
    if natal:
        if is_afflicted_active("kemadruma", natal):
            score += 1
            factors.append("Kemadruma Yoga (Moon isolation pattern) — Moon isolated, emotional unavailability")
        if is_afflicted_active("kala_sarpa", natal):
            score += 1
            factors.append("Kala Sarpa Yoga (all planets between Rahu-Ketu pattern) — destiny-related axis holds marriage timing")
        if is_afflicted_active("vish_yoga", natal):
            score += 1
            factors.append("Vish Yoga (Moon-Saturn stress pattern) — emotional toxicity layer")

    # Determine label
    if score <= 2:
        label = "low"
    elif score <= 4:
        label = "moderate"
    elif score <= 6:
        label = "elevated"
    else:
        label = "high"

    return {
        "score":   min(score, 10),
        "max":     10,
        "label":   label,
        "factors": factors,
    }


# ---------------------------------------------------------------------------
# Main pure computation function
# ---------------------------------------------------------------------------

def generate_marriage_report(
    natal: Dict[str, Any],
    d9: Dict[str, Any],
    ashtakavarga: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None,
    active_dasha: Optional[Dict[str, Any]] = None,
    gender: str = "M",
) -> Dict[str, Any]:
    """
    Produce a 10-module Individual Marriage Strength Score (0 - 100).

    Args:
        gender: ``"M"`` (male, default) or ``"F"`` (female).
                BPHS / Phaladeepika: in female charts Jupiter is the primary
                husband karaka (max 15 pts) and Venus is secondary (max 10 pts).
                In male charts Venus is the primary wife karaka (max 15 pts).

    Classical hierarchy (BPHS / Jaimini):
      7th house -> D9 Navamsa -> Venus -> Moon -> Saturn -> Jupiter.

    All three data arguments must already be pre-computed and formatted like API outputs.
    ``active_dasha`` can be pre-computed and passed in directly (preferred);
    if omitted it is derived from the ``vimshottari`` mahadasha list in ``natal``.
    """
    # ------------------------------------------------------------------
    # Unpack common structures
    # ------------------------------------------------------------------
    natal_planets = natal.get("planets") or {}
    natal_houses  = natal.get("houses") or {}
    natal_h_str   = natal.get("house_strengths") or {}
    strengths     = natal.get("strengths") or {}
    lagna_sign    = (natal.get("lagna") or {}).get("sign") or (natal_houses.get("H1") or {}).get("sign")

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
            enrich_natal_with_afflictions(natal, d9 if isinstance(d9, dict) else None)
        except Exception:
            pass  # graceful: penalties apply at full strength if resolver fails

    # ------------------------------------------------------------------
    # Resolve active dasha
    # ------------------------------------------------------------------
    if active_dasha is None:
        active_dasha = natal.get("active_dasha")
    if not active_dasha or not isinstance(active_dasha, dict) or "maha" not in active_dasha:
        active_dasha = extract_active_dasha(natal)

    # ------------------------------------------------------------------
    # Pre-compute shared data used across modules
    # ------------------------------------------------------------------
    kuja    = compute_kuja_dosha(natal_planets, lagna_sign)
    # Resolver override: if afflictions_resolved and mangal_dosha is not active,
    # the 10-condition BPHS check cancels the dosha — patch the kuja dict so
    # all downstream consumers (divorce_vuln, details, llm_context) are consistent.
    _resolver_md_cancelled = (
        natal.get("afflictions_resolved")
        and not is_afflicted_active("mangal_dosha", natal)
    )
    if _resolver_md_cancelled and kuja.get("present") and not kuja.get("cancelled"):
        kuja["cancelled"] = True
        kuja["cancel_reasons"].append("resolver_10_condition_BPHS")
    kartari = _check_kartari_on_h7(natal_houses, natal_planets, natal_h_str)
    sav_7   = _resolve_sav_7(natal, ashtakavarga)

    # BAV for Venus + Jupiter in H7 (ashtakavarga detail)
    natal_h7_data = natal_h_str.get("H7") or {}
    bav_map       = natal_h7_data.get("bav") or {}

    # ------------------------------------------------------------------
    # Run the 10 modules
    # ------------------------------------------------------------------
    m1  = _score_h7_lord(natal, natal_planets, strengths, natal_h_str, lagna_sign, kuja, kartari, sav_7)
    m2  = _score_navamsa(d9, strengths, natal)
    m3  = _score_upapada(natal, natal_planets, strengths)
    m4  = _score_venus(natal_planets, strengths, natal)
    m5  = _score_moon(natal_planets, strengths, natal)
    m6  = _score_saturn(natal_planets, strengths, natal)
    m7  = _score_jupiter(natal_planets, strengths, natal)
    m8  = _score_second_house(natal, natal_planets, strengths)
    m9  = _score_eighth_house(natal, natal_planets, strengths)
    m11 = _score_fourth_house(natal, natal_planets, strengths)
    m12 = _score_twelfth_house(natal, natal_planets, strengths)
    seventh_lord = natal_houses.get("H7", {}).get("lord")
    m10 = _score_dasha_timing(active_dasha if isinstance(active_dasha, dict) else {}, seventh_lord, natal)

    # ------------------------------------------------------------------
    # Gender-aware karaka weighting (BPHS Ch. 32 / Phaladeepika)
    # Female chart: Jupiter = husband karaka (primary, max 10)
    #               Venus   = secondary karaka (max 5)
    # Male chart  : Venus   = wife karaka (primary, max 10)  [default]
    #               Jupiter = secondary karaka (max 5)
    # ------------------------------------------------------------------
    gender_norm = (gender or "M").upper()
    if gender_norm == "F":
        venus_score_g   = int(m4["score"] / _MAX_VENUS   * 5  + 0.5)   # scale 10→5, half-up
        jupiter_score_g = int(m7["score"] / _MAX_JUPITER * 10 + 0.5)   # scale  5→10, half-up
    else:
        venus_score_g   = m4["score"]   # Venus primary (max 10)
        jupiter_score_g = m7["score"]   # Jupiter secondary (max 5)

    # ------------------------------------------------------------------
    # Yoga adjustments (classical yoga bonus/penalty  —  cross-module)
    # Added to the 9-module subtotal so exceptional yoga charts are not
    # artificially capped.  Bounded [−15, +15]; final score capped at 100.
    # ------------------------------------------------------------------
    yogas      = detect_marital_yogas(natal_planets, natal, strengths, lagna_sign)
    yoga_bonus_raw = max(-15, min(15, yogas["yoga_bonus"]))

    # Taper the upward yoga bonus when module scores are already saturated.
    # BPHS: yogas amplify an already-strong chart but cannot indefinitely push
    # a maxed chart higher — the 100-pt ceiling represents destiny's maximum.
    # Negative yoga penalties always apply in full (classical texts never mitigate
    # negative yogas just because a chart is already weak).
    module_subtotal = (
        m1["score"] + m2["score"] + m3["score"] +
        venus_score_g + m5["score"] + m6["score"] +
        jupiter_score_g + m8["score"] + m9["score"]
    )
    if yoga_bonus_raw > 0:
        if module_subtotal >= 90:
            yoga_bonus = min(3, yoga_bonus_raw)   # near-maxed chart — minimal headroom
        elif module_subtotal >= 85:
            yoga_bonus = min(5, yoga_bonus_raw)   # strong chart — moderate headroom
        else:
            yoga_bonus = yoga_bonus_raw            # normal range — full yoga bonus
    else:
        yoga_bonus = yoga_bonus_raw                # penalties always apply in full

    # 9-module additive score  +  yoga adjustment  +  house adjusters (cap 0–100)
    h4_adj  = m11.get("adj", 0)
    h12_adj = m12.get("adj", 0)
    marriage_score = float(
        module_subtotal
        + yoga_bonus + h4_adj + h12_adj
    )
    marriage_score = max(0.0, min(100.0, marriage_score))
    label          = _label_for_score(marriage_score)

    # ------------------------------------------------------------------
    # Dasha timing (informational context — Module 10 already scores timing)
    # ------------------------------------------------------------------
    karakas_data      = natal.get("karakas") or {}
    darakaraka_planet = _safe_get(karakas_data, "Darakaraka", "planet", default=None)
    important: set = {"Venus", "Jupiter"}
    if seventh_lord:
        important.add(seventh_lord)
    if darakaraka_planet:
        important.add(darakaraka_planet)
    dasha_score     = _dasha_alignment(active_dasha if isinstance(active_dasha, dict) else {}, important)
    dasha_favorable = bool(active_dasha and active_dasha.get("maha") in important)

    # ------------------------------------------------------------------
    # Divorce vulnerability index (independent risk accumulator)
    # ------------------------------------------------------------------
    divorce_vuln = _compute_divorce_vulnerability(m1, m2, m4, natal_houses, kuja, kartari, natal=natal)

    # ------------------------------------------------------------------
    # Aggregate flags across all 10 modules
    # ------------------------------------------------------------------
    all_adds: List[str] = []
    all_subs: List[str] = []
    for m in (m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11, m12):
        all_adds.extend(m.get("adds", {}).keys())
        all_subs.extend(m.get("subs", {}).keys())

    # ------------------------------------------------------------------
    # Strength & weakness summary
    # ------------------------------------------------------------------
    strength_areas: List[str] = []
    weak_areas: List[str] = []
    risk_factors: List[str] = []

    if m1["score"] >= 15:
        strength_areas.append("Strong 7th house and lord")
    elif m1["score"] <= 8:
        weak_areas.append("Weak 7th house or lord")
    if kuja["present"] and not kuja["cancelled"]:
        risk_factors.append("Mars impact on marriage (Kuja Dosha) active  -  potential conflict and delay")
    if kartari["papakartari"]:
        risk_factors.append("Papakartari Yoga (hemmed by tough planets) on 7th  -  tough planet siege")

    if m2["score"] >= 11:
        strength_areas.append("Strong marriage chart (Navamsa)  -  positive post-marriage trajectory")
    elif m2["score"] <= 5:
        weak_areas.append("Weak marriage chart (Navamsa)  -  post-marriage challenges")
    if m2.get("post_marriage_outlook") == "decline":
        risk_factors.append("Marriage chart weaker than birth chart  -  post-marriage difficulties may increase")

    if m3["score"] >= 11:
        strength_areas.append("Strong marriage image point (Upapada)  -  favorable spouse image")
    elif m3["score"] <= 4:
        weak_areas.append("Weak marriage image point (Upapada)  -  challenges in spouse image")

    if venus_score_g >= 7:
        strength_areas.append("Venus well-placed  -  strong relationship capacity")
    elif venus_score_g <= 3:
        weak_areas.append("Venus negatively affected  -  relationship instability")
    if "rahu_venus_conj" in all_subs:
        risk_factors.append("Rahu - Venus conjunction  -  unusual or foreign partner, obsessive patterns")
    if "venus_combust" in all_subs:
        risk_factors.append("Venus too close to Sun (weakened)  -  diminished romantic fulfilment")

    if m5["score"] >= 8:
        strength_areas.append("Stable Moon  -  emotional maturity for partnership")
    elif m5["score"] <= 3:
        weak_areas.append("Negatively affected Moon  -  emotional instability, mind unsteady")
    if "moon_rahu_conj" in all_subs:
        risk_factors.append("Moon - Rahu conjunction  -  psychological turbulence, unconventional desires")

    if m6["score"] >= 8:
        strength_areas.append("Strong Saturn  -  longevity and commitment in marriage")
    elif m6["score"] <= 3:
        weak_areas.append("Weak Saturn  -  difficulty sustaining long-term commitment")
    if "saturn_rahu_conj" in all_subs:
        risk_factors.append("Saturn - Rahu conjunction — Shrapit Yoga (Saturn-Rahu destiny delay pattern)  -  destiny-related delays in marriage")

    if jupiter_score_g >= 4:
        strength_areas.append("Strong Jupiter  -  moral/spiritual sanction and protection")
    elif jupiter_score_g <= 1:
        weak_areas.append("Weak Jupiter  -  reduced grace and moral support")

    # ---- 4th house (domestic happiness) ----
    if h4_adj >= 2:
        strength_areas.append("Strong 4th house  -  domestic happiness and home stability")
    elif h4_adj <= -2:
        weak_areas.append("Negatively affected 4th house  -  domestic disharmony")

    # ---- 12th house (bed pleasures / intimacy) ----
    if h12_adj >= 2:
        strength_areas.append("Strong 12th house  -  intimate fulfilment")
    elif h12_adj <= -2:
        weak_areas.append("Negatively affected 12th house  -  intimacy challenges or hidden losses")
    if "rahu_in_h12" in all_subs:
        risk_factors.append("Rahu in 12th house  -  unconventional intimacy, hidden desires")

    # ---- 7th from Moon ----
    if "h7_from_moon_lord_strong" in all_adds:
        strength_areas.append("7th from Moon strong  -  emotional readiness for partnership")
    elif "h7_from_moon_lord_weak" in all_subs:
        weak_areas.append("7th from Moon weak  -  emotional perception of spouse impaired")

    # ---- 7th from Venus ----
    if "h7_from_venus_lord_strong" in all_adds:
        strength_areas.append("7th from Venus strong  -  clear spouse image through desire")

    # Divorce vulnerability flag
    if divorce_vuln["label"] in ("elevated", "high"):
        risk_factors.append(f"Divorce vulnerability: {divorce_vuln['label']}  -  {', '.join(divorce_vuln['factors'][:2])}")

    # Resolver yoga risk flags (from affliction_resolver Phase 2 enrichments)
    if is_afflicted_active("kemadruma", natal):
        risk_factors.append("Kemadruma Yoga (Moon isolation pattern) — Moon isolated, emotional unavailability for partnership")
    if is_afflicted_active("kala_sarpa", natal):
        risk_factors.append("Kala Sarpa Yoga (all planets between Rahu-Ketu pattern) — destiny-related axis constrains marriage timing and destiny")
    if is_afflicted_active("vish_yoga", natal):
        risk_factors.append("Vish Yoga (Moon-Saturn stress pattern) — emotional toxicity, pessimism in long-term partnership")
    if is_afflicted_active("shakata_yoga", natal):
        risk_factors.append("Shakata Yoga (Moon-Jupiter instability pattern) — sporadic emotional fortune; periodic marriage harmony disruptions")
    if is_afflicted_active("sun_saturn", natal):
        risk_factors.append("Sun-Saturn Yoga — moral/spiritual authority conflict, difficulty with sustained commitment")

    # Yoga-derived strength areas and risk factors
    for y in yogas["positive"]:
        name_clean = y["name"].replace("_", " ")
        if y["name"].startswith("NBRY_"):
            strength_areas.append(f"{name_clean} active  -  weakness cancelled")
        else:
            strength_areas.append(f"{name_clean}")
    for y in yogas["negative"]:
        name_clean = y["name"].replace("_", " ")
        risk_factors.append(f"{name_clean}  -  {y['desc'].split(' - ')[-1] if ' - ' in y['desc'] else y['desc']}")

    # ------------------------------------------------------------------
    # LLM context
    # ------------------------------------------------------------------
    h7_aspectors_raw = get_h7_drishti_raw(natal)
    llm_context = {
        "lagna": {
            "sign": lagna_sign,
            "lord": SIGN_LORDS.get(lagna_sign) if lagna_sign else None,
        },
        "seventh_house": {
            "sign":            natal_houses.get("H7", {}).get("sign"),
            "lord":            seventh_lord,
            "lord_house":      m1.get("seventh_lord_house"),
            "lord_dignity":    m1.get("seventh_lord_dignity"),
            "planets_in_h7":   m1.get("planets_in_h7"),
            "aspectors":       m1.get("aspectors_on_h7"),
            "kuja_dosha":      kuja,
            "kartari":         kartari,
            "sav_7":           sav_7,
            "bav_vj_venus":    bav_map.get("Venus"),
            "bav_vj_jupiter":  bav_map.get("Jupiter"),
        },
        "navamsa": {
            "d9_h7_sign":            m2.get("d9_h7_sign"),
            "d9_h7_lord":            m2.get("d9_h7_lord"),
            "d9_h7_lord_dignity":    m2.get("d9_h7_lord_dignity"),
            "d9_venus_rashi":        m2.get("d9_venus_rashi"),
            "d9_venus_dignity":      m2.get("d9_venus_dignity"),
            "darakaraka":            m2.get("darakaraka"),
            "darakaraka_d1_house":   m2.get("darakaraka_d1_house"),
            "darakaraka_d9_house":   m2.get("darakaraka_d9_house"),
            "post_marriage_outlook": m2.get("post_marriage_outlook"),
        },
        "upapada": {
            "house":        m3.get("upapada_house"),
            "lord":         m3.get("upapada_lord"),
            "sign":         m3.get("upapada_sign"),
            "ul_2nd_house": m3.get("ul_2nd_house"),
            "ul_2nd_lord":  m3.get("ul_2nd_lord"),
            "ul_planets":   m3.get("ul_planets"),
        },
        "venus": {
            "house":     m4.get("venus_house"),
            "rashi":     m4.get("venus_rashi"),
            "nakshatra": m4.get("venus_nakshatra"),
            "dignity":   m4.get("venus_dignity"),
            "combust":   m4.get("venus_combust"),
            "retro":     m4.get("venus_retro"),
        },
        "moon": {
            "house":     m5.get("moon_house"),
            "rashi":     m5.get("moon_rashi"),
            "nakshatra": m5.get("moon_nakshatra"),
            "dignity":   m5.get("moon_dignity"),
        },
        "saturn": {
            "house":       m6.get("saturn_house"),
            "rashi":       m6.get("saturn_rashi"),
            "dignity":     m6.get("saturn_dignity"),
            "aspects_h7":  m6.get("saturn_aspects_h7"),
        },
        "jupiter": {
            "house":         m7.get("jupiter_house"),
            "rashi":         m7.get("jupiter_rashi"),
            "dignity":       m7.get("jupiter_dignity"),
            "aspects_h7":    m7.get("jupiter_aspects_h7"),
            "aspects_venus": m7.get("jupiter_aspects_venus"),
        },
        "timing": {
            "active_maha_dasha":      (active_dasha or {}).get("maha"),
            "active_antar_dasha":     (active_dasha or {}).get("antar"),
            "dasha_favorable":        dasha_favorable,
            "marriage_dasha_planets": sorted(important),
            "upcoming_dashas": [
                {"planet": md.get("planet"), "start": md.get("start"), "end": md.get("end")}
                for md in ((natal.get("vimshottari") or {}).get("mahadasha") or [])
                if md.get("planet") in important
            ][:3],
        },
        "yogas_detected": {
            "positive":   [y["name"] for y in yogas["positive"]],
            "negative":   [y["name"] for y in yogas["negative"]],
            "yoga_bonus": yoga_bonus,
        },
        "resolver_yogas": {
            k: {
                "active":   is_afflicted_active(k, natal),
                "severity": round(1.0 - aff_mult(k, natal), 2),
            }
            for k in ("kemadruma", "kala_sarpa", "vish_yoga", "shakata_yoga",
                      "sun_saturn", "mangal_dosha")
        },
        "rashi_drishti_on_h7": [
            rd for rd in (natal.get("rashi_drishti") or [])
            if isinstance(rd, dict) and rd.get("to_rashi") == natal_houses.get("H7", {}).get("sign")
        ],
        "divorce_vulnerability": divorce_vuln,
        "score":          round(marriage_score, 1),
        "label":          label,
        "strength_areas": strength_areas,
        "weak_areas":     weak_areas,
        "risk_factors":   risk_factors,
    }

    return {
        "score": round(marriage_score, 1),
        "max_score": 100,
        "summary": {
            "score":                  round(marriage_score, 1),
            "label":                  label,
            "gender":                 gender_norm,
            "strength_areas":         strength_areas,
            "weak_areas":             weak_areas,
            "risk_factors":           risk_factors,
            "post_marriage_outlook":  m2.get("post_marriage_outlook"),
            "dasha_favorable":        dasha_favorable,
            "yoga_bonus":             yoga_bonus,
            "yogas_positive":         [y["name"] for y in yogas["positive"]],
            "yogas_negative":         [y["name"] for y in yogas["negative"]],
            "divorce_vulnerability":  divorce_vuln,
        },
        "breakdown": {
            "h7_lord": {
                "score": m1["score"], "max": m1["max"],
                "adds":  m1["adds"],  "subs": m1["subs"],
            },
            "navamsa": {
                "score": m2["score"], "max": m2["max"],
                "adds":  m2["adds"],  "subs": m2["subs"],
            },
            "upapada": {
                "score": m3["score"], "max": m3["max"],
                "adds":  m3["adds"],  "subs": m3["subs"],
            },
            "venus": {
                "score":         venus_score_g,
                "score_raw":     m4["score"],
                "max":           5 if gender_norm == "F" else _MAX_VENUS,
                "gender_scaled": gender_norm == "F",
                "adds":          m4["adds"],
                "subs":          m4["subs"],
            },
            "moon": {
                "score": m5["score"], "max": m5["max"],
                "adds":  m5["adds"],  "subs": m5["subs"],
            },
            "saturn": {
                "score": m6["score"], "max": m6["max"],
                "adds":  m6["adds"],  "subs": m6["subs"],
            },
            "jupiter": {
                "score":         jupiter_score_g,
                "score_raw":     m7["score"],
                "max":           10 if gender_norm == "F" else _MAX_JUPITER,
                "gender_scaled": gender_norm == "F",
                "adds":          m7["adds"],
                "subs":          m7["subs"],
            },
            "second_house": {
                "score": m8["score"], "max": m8["max"],
                "adds":  m8["adds"],  "subs": m8["subs"],
            },
            "eighth_house": {
                "score": m9["score"], "max": m9["max"],
                "adds":  m9["adds"],  "subs": m9["subs"],
            },
            "fourth_house": {
                "adj":   h4_adj,
                "adds":  m11["adds"],  "subs": m11["subs"],
                "note":  "domestic happiness adjuster (±3, not a full module)",
            },
            "twelfth_house": {
                "adj":   h12_adj,
                "adds":  m12["adds"],  "subs": m12["subs"],
                "note":  "bed pleasures / intimacy adjuster (±3, not a full module)",
            },
            "dasha_timing": {
                "score": m10["score"], "max": m10["max"],
                "adds":  m10["adds"],  "subs": m10["subs"],
            },
            "yoga_adjustments": {
                "score": yoga_bonus,
                "adds":  yogas["score_adds"],
                "subs":  yogas["score_subs"],
                "note":  "included in total score (bounded ±15)",
            },
        },
        "details": {
            "seventh_house": {
                "sign":          natal_houses.get("H7", {}).get("sign"),
                "lord":          seventh_lord,
                "lord_house":    m1.get("seventh_lord_house"),
                "lord_dignity":  m1.get("seventh_lord_dignity"),
                "planets_in_h7": m1.get("planets_in_h7"),
                "strength":      natal_h7_data.get("strength"),
                "sav":           sav_7,
                "bav":           bav_map,
                "kuja_dosha":    kuja,
                "kartari":       kartari,
            },
            "navamsa": {
                "d9_h7_sign":            m2.get("d9_h7_sign"),
                "d9_h7_lord":            m2.get("d9_h7_lord"),
                "d9_venus":              m2.get("d9_venus_rashi"),
                "darakaraka":            m2.get("darakaraka"),
                "darakaraka_d1_house":   m2.get("darakaraka_d1_house"),
                "darakaraka_d9_house":   m2.get("darakaraka_d9_house"),
                "post_marriage_outlook": m2.get("post_marriage_outlook"),
            },
            "upapada": {k: v for k, v in m3.items() if k not in ("score", "max", "base", "adds", "subs")},
            "venus":   {k: v for k, v in m4.items() if k not in ("score", "max", "base", "adds", "subs")},
            "moon":    {k: v for k, v in m5.items() if k not in ("score", "max", "base", "adds", "subs")},
            "saturn":  {k: v for k, v in m6.items() if k not in ("score", "max", "base", "adds", "subs")},
            "jupiter": {k: v for k, v in m7.items() if k not in ("score", "max", "base", "adds", "subs")},
            "second_house": {k: v for k, v in m8.items() if k not in ("score", "max", "base", "adds", "subs")},
            "eighth_house":  {k: v for k, v in m9.items() if k not in ("score", "max", "base", "adds", "subs")},
            "fourth_house":  {k: v for k, v in m11.items() if k not in ("adj", "adds", "subs")},
            "twelfth_house": {k: v for k, v in m12.items() if k not in ("adj", "adds", "subs")},
            "dasha": {
                "active":            active_dasha,
                "module_score":      m10["score"],
                "dasha_score_pct":   round(dasha_score, 1),
                "dasha_favorable":   dasha_favorable,
                "important_planets": sorted(important),
            },
            "yogas": {
                "positive":     yogas["positive"],
                "negative":     yogas["negative"],
                "neechabhanga": yogas["neechabhanga"],
                "kala_sarpa":   yogas["kala_sarpa"],
                "score_adds":   yogas["score_adds"],
                "score_subs":   yogas["score_subs"],
                "yoga_bonus":   yoga_bonus,
            },
            "resolver_enrichments": {
                "afflictions": {
                    k: {
                        "active":   is_afflicted_active(k, natal),
                        "severity": round(1.0 - aff_mult(k, natal), 2),
                    }
                    for k in ("kemadruma", "kala_sarpa", "vish_yoga", "shakata_yoga",
                              "sun_saturn", "mangal_dosha")
                },
                "dignity_boosts": {
                    "chesta_bala_planets": [
                        p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
                        if (get_resolved_dignity(p, natal) or {}).get("has_chesta_bala")
                    ],
                    "pushkara_planets": [
                        p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
                        if (get_resolved_dignity(p, natal) or {}).get("is_pushkara")
                    ],
                },
            },
            "divorce_vulnerability": divorce_vuln,
        },
        "llm_context": llm_context,
    }
