"""
yoga_detector.py
Detects classical Vedic yogas using planetary positions, rashis, and house data.

v1 (backward-compatible): detect_yogas() - basic yoga list from sign/house data.
v2 (marital yogas):       detect_marital_yogas() - 9 classical yogas that
    boost or harm individual marriage potential. Used by marriage.py,
    loyalty.py, and any future report that needs yoga-based scoring.

Classical sources: BPHS / Saravali Ch. 25 / Phaladeepika / Jataka Parijata

Public API (v2):
  detect_marital_yogas(planets, natal, strengths, lagna_sign) -> dict
  check_neechabhanga(planet_name, planets, natal, lagna_sign) -> dict
  check_kala_sarpa(planets, natal) -> dict
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from math import floor

from app.core.analysis.astrology_constants import (
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES, UPACHAYA_HOUSES,
    SIGN_LORDS as _SIGN_LORDS_MAP, PLANET_OWN_SIGNS as _PLANET_OWN_SIGNS,
    PLANET_EXALTATION as _EXALT_SIGNS, PLANET_DEBILITATION as _DEBIL_SIGNS,
    NATURAL_BENEFICS as _BENEFICS_SET, NATURAL_MALEFICS as _MALEFICS_SET,
    PLANET_DEBIL_SIGN_LORDS as NEECHA_SIGN_LORD,
    PLANET_EXALT_SIGN_LORDS as EXALT_SIGN_LORD
)
from app.core.analysis.astrology_helpers import (
    get_house_no as _gph,
    house_from,
    get_planet_data as _get_planet,
    is_conjunct as planet_conj,
    receives_aspect as planet_receives_asp,
    is_aspected_or_conjunct as planet_aspected_by,
    get_strength as _planet_strength,
    is_planet_strong
)
from app.core.services.helpers.chart_utils import safe_get as _safe_get, norm as _norm

# ---------------------------------------------------------------------------
# v1 helpers (kept for backward compatibility)
# ---------------------------------------------------------------------------

def sign_from_long(longitude: float) -> int:
    """Return 0-based sign index (0=Aries ... 11=Pisces)."""
    return floor(longitude / 30.0)


def in_kendra(house_index: int) -> bool:
    """Return True if the house is Kendra (1,4,7,10)."""
    return house_index in [1, 4, 7, 10]




# ---------------------------------------------------------------------------
# v2 helpers
# ---------------------------------------------------------------------------

def planet_dignity(planet_name: str, planet_dict: dict) -> str:
    """Return classical dignity: 'exalted' | 'own' | 'debilitated' | 'neutral' | 'unknown'."""
    if not isinstance(planet_dict, dict):
        return "unknown"
    if planet_dict.get("is_exalted"):
        return "exalted"
    if planet_dict.get("is_debilitated"):
        return "debilitated"
    rashi = planet_dict.get("rashi", "")
    if rashi and rashi in _PLANET_OWN_SIGNS.get(planet_name, []):
        return "own"
    return "neutral"


def is_planet_strong(planet_name: str, planet_dict: dict, strength: float = 0.0) -> bool:
    """True when a planet is exalted, in own sign, or has high shadbala (>=60)."""
    dig = planet_dignity(planet_name, planet_dict)
    return dig in ("exalted", "own") or strength >= 60.0


# v3 helper sets
_KENDRA_SET   = KENDRA_HOUSES
_TRIKONA_SET  = TRINE_HOUSES
_DUSTHANA_SET = DUSTHANA_HOUSES
_UPACHAYA_SET = UPACHAYA_HOUSES
_BENEFICS     = _BENEFICS_SET
_MALEFICS     = _MALEFICS_SET

def _v3_house(planet: str, natal: dict) -> Optional[int]:
    return _gph(planet, natal)

def _v3_lord_of_house(house_no: int, houses: dict) -> Optional[str]:
    h = houses.get(f"H{house_no}", {})
    if isinstance(h, dict):
        sign = h.get("sign") or h.get("rashi")
        if sign: return _SIGN_LORDS_MAP.get(sign)
    return None

def _v3_house_planets(house_no: int, houses: dict) -> List[str]:
    h = houses.get(f"H{house_no}", {})
    if isinstance(h, dict): return list(h.get("planets", []) or [])
    return []

def _v3_sign(planet: str, planets: dict) -> str:
    p = planets.get(planet, {})
    if isinstance(p, dict): return p.get("rashi") or p.get("sign") or ""
    return ""

def _v3_is_exalted(planet: str, planets: dict) -> bool:
    p = planets.get(planet, {})
    if isinstance(p, dict) and p.get("is_exalted"): return True
    return _v3_sign(planet, planets) == _EXALT_SIGNS.get(planet)

def _v3_is_debilitated(planet: str, planets: dict) -> bool:
    p = planets.get(planet, {})
    if isinstance(p, dict) and p.get("is_debilitated"): return True
    return _v3_sign(planet, planets) == _DEBIL_SIGNS.get(planet)

def _v3_is_own_sign(planet: str, planets: dict) -> bool:
    return _v3_sign(planet, planets) in _PLANET_OWN_SIGNS.get(planet, [])

def _v3_is_strong(planet: str, planets: dict, strengths: dict) -> bool:
    """Check if planet is strong (exalted, own sign, or high strength)."""
    # ensure natal has strengths for the helper
    natal_ctx = {"planets": planets, "strengths": strengths}
    return is_planet_strong(planet, natal_ctx)

def _v3_planets_in_sign_count(planets: dict) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for p, data in planets.items():
        if isinstance(data, dict):
            r = data.get("rashi", "")
            if r: counts[r] = counts.get(r, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# v2 yoga detection functions
# ---------------------------------------------------------------------------

def check_neechabhanga(
    planet_name: str,
    planets: dict,
    natal: dict,
    lagna_sign: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Neechabhanga Raja Yoga: cancellation of debilitation restores planetary strength.
    Delegates to canonical dignity_resolver implementation.
    """
    from app.core.analysis.dignity_resolver import check_neech_bhanga_comprehensive
    # The new comprehensive check returns a slightly different structure; 
    # we map it to maintain backward compatibility here.
    res = check_neech_bhanga_comprehensive(planet_name, natal)
    return {
        "present":   res.get("is_debilitated", False),
        "cancelled": res.get("cancelled", False),
        "planet":    planet_name,
        "reasons":   res.get("reasons", []),
    }


def check_kala_sarpa(planets: dict, natal: dict) -> Dict[str, Any]:
    """
    Kala Sarpa Yoga: all 7 core planets hemmed within one hemisphere of the Rahu-Ketu axis.
    Source: Phala Jyotisha / popular Parashara commentary.

    Types:
      Kala Sarpa  - all planets in arc Rahu -> Ketu (going forward in sign order).
      Kala Amrit  - all planets in arc Ketu -> Rahu (opposite). [less malefic]
      Partial     - 5 or 6 of 7 planets on one side.

    Returns dict: {present, full, partial, type, rahu_house, ketu_house, planets_outside}
    """
    rahu_h = _gph("Rahu", natal)
    ketu_h = _gph("Ketu", natal)
    if not rahu_h or not ketu_h:
        return {"present": False, "partial": False, "type": None}

    core = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    valid: Dict[str, int] = {p: _gph(p, natal) for p in core if _gph(p, natal) is not None}
    if not valid:
        return {"present": False, "partial": False, "type": None}

    def arc_forward(start: int, end: int) -> set:
        """Houses from start to end going forward 1..12 (inclusive, wrapping)."""
        result: set = set()
        h = start
        while True:
            result.add(h)
            if h == end:
                break
            h = h % 12 + 1
        return result

    rk_arc = arc_forward(rahu_h, ketu_h)
    kr_arc = arc_forward(ketu_h, rahu_h)

    all_rk = all(h in rk_arc for h in valid.values())
    all_kr = all(h in kr_arc for h in valid.values())
    outside_rk = [p for p, h in valid.items() if h not in rk_arc]
    outside_kr = [p for p, h in valid.items() if h not in kr_arc]

    if all_rk:
        return {"present": True, "full": True, "type": "Kala_Sarpa",
                "rahu_house": rahu_h, "ketu_house": ketu_h, "planets_outside": []}
    if all_kr:
        return {"present": True, "full": True, "type": "Kala_Amrit",
                "rahu_house": rahu_h, "ketu_house": ketu_h, "planets_outside": []}

    rk_inside = sum(1 for h in valid.values() if h in rk_arc and h not in {rahu_h, ketu_h})
    kr_inside = sum(1 for h in valid.values() if h in kr_arc and h not in {rahu_h, ketu_h})

    if rk_inside >= 5:
        return {"present": True, "full": False, "type": "Partial_Kala_Sarpa",
                "rahu_house": rahu_h, "ketu_house": ketu_h, "planets_outside": outside_rk}
    if kr_inside >= 5:
        return {"present": True, "full": False, "type": "Partial_Kala_Amrit",
                "rahu_house": rahu_h, "ketu_house": ketu_h, "planets_outside": outside_kr}

    return {"present": False, "partial": False, "type": None,
            "rahu_house": rahu_h, "ketu_house": ketu_h}


def detect_marital_yogas(
    planets: dict,
    natal: dict,
    strengths: dict,
    lagna_sign: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Detect classical yogas that materially boost or harm individual marriage potential.

    Positive yogas & sources:
      Gaja Kesari Yoga          Saravali Ch. 25 / BPHS             +3
      Shukra-Guru Yoga          Phaladeepika Ch. 7                 +4
      Adhi Yoga                 Saravali Ch. 25                    +2/+4
      Kalatra Yoga              Jataka Parijata                    +2
      Chandra-Shukra Yoga       Saravali                           +2
      Neechabhanga Raja Yoga    BPHS Ch. 10                        +2 each (max +6)

    Negative yogas & sources:
      Kala Sarpa (full)         Phala Jyotisha                     -6
      Kala Sarpa (partial)      Phala Jyotisha                     -2
      Vidhwa Yoga               Phaladeepika                       -5
      Papi Drishti Double       BPHS principle                     -3

    Returns dict:
      positive      list of positive yoga dicts
      negative      list of negative yoga dicts
      neechabhanga  per-planet NBR check results
      kala_sarpa    kala sarpa check result
      score_adds    {yoga_key: points}
      score_subs    {yoga_key: points}
      yoga_bonus    net score delta (sum adds - sum subs)
    """
    positive: List[Dict] = []
    negative: List[Dict] = []
    score_adds: Dict[str, int] = {}
    score_subs: Dict[str, int] = {}

    moon_h  = _gph("Moon",    natal)
    jup_h   = _gph("Jupiter", natal)
    ven_h   = _gph("Venus",   natal)
    sat_h   = _gph("Saturn",  natal)
    mars_h  = _gph("Mars",    natal)
    seventh_lord = (natal.get("houses") or {}).get("H7", {}).get("lord")

    # ------------------------------------------------------------------
    # 1. Gaja Kesari Yoga: Jupiter in kendra (1/4/7/10) from Moon
    #    Saravali Ch. 25 / BPHS: prosperity, fame, good partner
    # ------------------------------------------------------------------
    if moon_h and jup_h and house_from(moon_h, jup_h) in KENDRA_HOUSES:
        positive.append({
            "name":    "Gaja_Kesari_Yoga",
            "desc":    "Jupiter in kendra from Moon - prosperity and good partner",
            "source":  "Saravali Ch. 25 / BPHS",
            "planets": ["Jupiter", "Moon"],
        })
        score_adds["gaja_kesari"] = 3

    # ------------------------------------------------------------------
    # 2. Shukra-Guru Yoga: Venus AND Jupiter both strong AND mutually related
    #    Phaladeepika Ch. 7: highest grace and happiness in marriage
    # ------------------------------------------------------------------
    ven_str = _norm(_safe_get(strengths, "Venus",   "strength", default=0), 0, 100)
    jup_str = _norm(_safe_get(strengths, "Jupiter", "strength", default=0), 0, 100)
    ven_dig = planet_dignity("Venus",   planets.get("Venus")   or {})
    jup_dig = planet_dignity("Jupiter", planets.get("Jupiter") or {})
    ven_ok  = ven_dig in ("exalted", "own") or ven_str >= 55
    jup_ok  = jup_dig in ("exalted", "own") or jup_str >= 55
    mutual_vj = (
        planet_aspected_by("Venus",   "Jupiter", planets) or
        planet_aspected_by("Jupiter", "Venus",   planets) or
        planet_conj("Venus", "Jupiter", planets)
    )
    if ven_ok and jup_ok and mutual_vj:
        positive.append({
            "name":    "Shukra_Guru_Yoga",
            "desc":    "Venus and Jupiter mutually strong and connected - highest marital grace",
            "source":  "Phaladeepika Ch. 7",
            "planets": ["Venus", "Jupiter"],
        })
        score_adds["shukra_guru_yoga"] = 4

    # ------------------------------------------------------------------
    # 3. Adhi Yoga: Jupiter, Mercury, Venus in 6/7/8 from Moon
    #    Saravali Ch. 25: distinguished life, faithful partner, prosperity
    # ------------------------------------------------------------------
    if moon_h:
        benefics_678: List[str] = [
            p for p in ("Jupiter", "Mercury", "Venus")
            if _gph(p, natal) is not None and house_from(moon_h, _gph(p, natal)) in (6, 7, 8)
        ]
        if len(benefics_678) >= 2:
            positive.append({
                "name":    "Adhi_Yoga",
                "desc":    f"{benefics_678} in 6/7/8 from Moon - prosperity, happy harmonious marriage",
                "source":  "Saravali Ch. 25",
                "planets": benefics_678,
            })
            score_adds["adhi_yoga"] = 2 if len(benefics_678) == 2 else 4

    # ------------------------------------------------------------------
    # 4. Kalatra Yoga: 7th lord and Venus in mutual kendra or mutual aspect
    #    Jataka Parijata: direct linkage of the two marriage significators
    # ------------------------------------------------------------------
    if seventh_lord and ven_h:
        sl_h = _gph(seventh_lord, natal)
        # Bug fix: abs(sl_h - ven_h) in {0,3,6,9} fails at wrap-around
        # (e.g. H11–H2 gives |9| which incorrectly fires — they are NOT in
        # mutual kendra).  Use house_from() for correct modular count.
        in_mutual_kendra = bool(sl_h and house_from(sl_h, ven_h) in KENDRA_HOUSES)
        has_mutual_aspect = bool(sl_h and planet_aspected_by(seventh_lord, "Venus", planets))
        if in_mutual_kendra or has_mutual_aspect:
            positive.append({
                "name":    "Kalatra_Yoga",
                "desc":    f"7th lord ({seventh_lord}) in kendric relationship with Venus",
                "source":  "Jataka Parijata",
                "planets": [seventh_lord, "Venus"],
            })
            score_adds["kalatra_yoga"] = 2

    # ------------------------------------------------------------------
    # 5. Chandra-Shukra Yoga: Moon and Venus mutual conjunction or aspect
    #    Saravali: charm, romantic nature, beautiful and agreeable partner
    # ------------------------------------------------------------------
    if (
        planet_conj("Moon", "Venus", planets) or
        planet_aspected_by("Moon", "Venus", planets) or
        planet_aspected_by("Venus", "Moon", planets)
    ):
        positive.append({
            "name":    "Chandra_Shukra_Yoga",
            "desc":    "Moon and Venus mutually related - charm, harmonious romance",
            "source":  "Saravali",
            "planets": ["Moon", "Venus"],
        })
        score_adds["chandra_shukra"] = 2

    # ------------------------------------------------------------------
    # 5a. Malavya Yoga (Pancha Mahapurusha): Venus in kendra in own/exalted sign
    #     BPHS / Brihat Jataka Ch. 13: attractive, wealthy, loving partner
    # ------------------------------------------------------------------
    if ven_h and ven_h in KENDRA_HOUSES:
        ven_rashi = (planets.get("Venus") or {}).get("rashi", "")
        if ven_dig in ("exalted", "own") or ven_rashi in _PLANET_OWN_SIGNS.get("Venus", []):
            positive.append({
                "name":    "Malavya_Yoga",
                "desc":    "Venus in kendra in own/exalted sign — exceptional romantic nature, attractive partner",
                "source":  "BPHS / Brihat Jataka Ch. 13",
                "planets": ["Venus"],
            })
            score_adds["malavya_yoga"] = 3

    # ------------------------------------------------------------------
    # 5b. Hamsa Yoga (Pancha Mahapurusha): Jupiter in kendra in own/exalted sign
    #     BPHS / Brihat Jataka Ch. 13: virtuous, wise, blessed marriage
    # ------------------------------------------------------------------
    if jup_h and jup_h in KENDRA_HOUSES:
        jup_rashi = (planets.get("Jupiter") or {}).get("rashi", "")
        if jup_dig in ("exalted", "own") or jup_rashi in _PLANET_OWN_SIGNS.get("Jupiter", []):
            positive.append({
                "name":    "Hamsa_Yoga",
                "desc":    "Jupiter in kendra in own/exalted sign — righteous, blessed partner & family",
                "source":  "BPHS / Brihat Jataka Ch. 13",
                "planets": ["Jupiter"],
            })
            score_adds["hamsa_yoga"] = 3

    # ------------------------------------------------------------------
    # 5c. Sasa Yoga (Pancha Mahapurusha): Saturn in kendra in own/exalted sign
    #     BPHS / Brihat Jataka Ch. 13: powerful, enduring commitment
    # ------------------------------------------------------------------
    if sat_h and sat_h in KENDRA_HOUSES:
        sat_rashi = (planets.get("Saturn") or {}).get("rashi", "")
        sat_dig_local = planet_dignity("Saturn", planets.get("Saturn") or {})
        if sat_dig_local in ("exalted", "own") or sat_rashi in _PLANET_OWN_SIGNS.get("Saturn", []):
            positive.append({
                "name":    "Sasa_Yoga",
                "desc":    "Saturn in kendra in own/exalted sign — powerful, committed, enduring marriage",
                "source":  "BPHS / Brihat Jataka Ch. 13",
                "planets": ["Saturn"],
            })
            score_adds["sasa_yoga"] = 2

    # ------------------------------------------------------------------
    # 5d. Amala Yoga: Only benefics in 10th house from Lagna
    #     BPHS: virtuous character, respected, good karma
    # ------------------------------------------------------------------
    h10_data = (natal.get("houses") or {}).get("H10", {})
    h10_planets = h10_data.get("planets", []) if isinstance(h10_data, dict) else []
    _benefic_set = {"Jupiter", "Venus", "Mercury", "Moon"}
    if h10_planets and all(p in _benefic_set for p in h10_planets):
        positive.append({
            "name":    "Amala_Yoga",
            "desc":    f"Only benefics in 10th house ({', '.join(h10_planets)}) — virtuous character",
            "source":  "BPHS",
            "planets": list(h10_planets),
        })
        score_adds["amala_yoga"] = 2

    # ------------------------------------------------------------------
    # 6. Neechabhanga Raja Yoga for key marriage planets
    #    BPHS Ch. 10: debilitation cancellation -> strength restored
    # ------------------------------------------------------------------
    nbry_results: Dict[str, Any] = {}
    nbry_bonus = 0
    for p_check in filter(None, ["Venus", "Jupiter", "Moon", seventh_lord]):
        nb = check_neechabhanga(p_check, planets, natal, lagna_sign)
        nbry_results[p_check] = nb
        if nb.get("present") and nb.get("cancelled"):
            positive.append({
                "name":    f"NBRY_{p_check}",
                "desc":    f"Neechabhanga Raja Yoga - {p_check} debilitation reversed by classical rules",
                "source":  "BPHS Ch. 10",
                "planets": [p_check],
                "reasons": nb.get("reasons", []),
            })
            nbry_bonus += 2
    if nbry_bonus:
        score_adds["neechabhanga_yoga"] = min(nbry_bonus, 6)

    # ------------------------------------------------------------------
    # 7. Kala Sarpa / Kala Amrit Yoga
    #    Phala Jyotisha tradition: all planets within Rahu-Ketu axis
    # ------------------------------------------------------------------
    ksy = check_kala_sarpa(planets, natal)
    if ksy.get("present"):
        ksy_type = ksy.get("type", "Kala_Sarpa")
        if ksy.get("full"):
            # Cancellation check: Jupiter or Venus aspect on Rahu mitigates
            rahu_aspected = (
                planet_aspected_by("Rahu", "Jupiter", planets) or
                planet_aspected_by("Rahu", "Venus", planets)
            )
            if rahu_aspected:
                negative.append({
                    "name":    ksy_type,
                    "desc":    "All planets in Rahu-Ketu arc — karmic delays "
                               "(PARTIALLY CANCELLED by benefic aspect on Rahu)",
                    "source":  "Phala Jyotisha",
                    "planets": ["Rahu", "Ketu"],
                })
                score_subs["kala_sarpa_full"] = 3  # Reduced from 6
            else:
                negative.append({
                    "name":    ksy_type,
                    "desc":    "All planets in Rahu-Ketu arc - karmic delays, unusual marriage circumstances",
                    "source":  "Phala Jyotisha",
                    "planets": ["Rahu", "Ketu"],
                })
                score_subs["kala_sarpa_full"] = 6
        else:
            negative.append({
                "name":    f"Partial_{ksy_type}",
                "desc":    "Most planets within Rahu-Ketu arc - moderate karmic pressure on marriage",
                "source":  "Phala Jyotisha",
                "planets": ["Rahu", "Ketu"] + (ksy.get("planets_outside") or []),
            })
            score_subs["kala_sarpa_partial"] = 2

    # ------------------------------------------------------------------
    # 8. Vidhwa / extreme difficulty configuration
    #    Phaladeepika: Saturn in 7th AND Mars in 8th or 12th
    # ------------------------------------------------------------------
    if sat_h == 7 and mars_h in (8, 12):
        negative.append({
            "name":    "Vidhwa_Yoga",
            "desc":    "Saturn in 7th, Mars in 8/12 - severe difficulties sustaining marriage",
            "source":  "Phaladeepika",
            "planets": ["Saturn", "Mars"],
        })
        # Cancellation check: Jupiter aspect on Saturn or Mars mitigates
        jup_protects = (
            planet_aspected_by("Saturn", "Jupiter", planets) or
            planet_aspected_by("Mars", "Jupiter", planets)
        )
        if jup_protects:
            score_subs["vidhwa_yoga"] = 2  # Mitigated from 5 to 2
            negative[-1]["desc"] += " (MITIGATED by Jupiter aspect — severity reduced)"
        else:
            score_subs["vidhwa_yoga"] = 5

    # ------------------------------------------------------------------
    # 9. Dual Papi Graha affliction: Venus AND 7th lord both malefic-afflicted
    #    BPHS principle: double obstruction on both marriage significators
    # ------------------------------------------------------------------
    malefics_list = ("Mars", "Saturn", "Rahu", "Sun")
    ven_aff = [m for m in malefics_list if planet_aspected_by("Venus", m, planets)]
    sl_aff  = [m for m in malefics_list if seventh_lord and planet_aspected_by(seventh_lord, m, planets)]
    if len(ven_aff) >= 2 and len(sl_aff) >= 1:
        negative.append({
            "name":    "Papi_Drishti_Double",
            "desc":    f"Venus afflicted by {ven_aff} and 7th lord by {sl_aff} - dual obstruction",
            "source":  "BPHS principle",
            "planets": sorted(set(ven_aff + sl_aff)),
        })
        score_subs["papi_drishti_dual"] = 3

    yoga_bonus = sum(score_adds.values()) - sum(score_subs.values())
    return {
        "positive":     positive,
        "negative":     negative,
        "neechabhanga": nbry_results,
        "kala_sarpa":   ksy,
        "score_adds":   score_adds,
        "score_subs":   score_subs,
        "yoga_bonus":   yoga_bonus,
    }


# ---------------------------------------------------------------------------
# v2 public-API alias
# ---------------------------------------------------------------------------

__all__ = [
    # v1
    "sign_from_long", "in_kendra", "detect_yogas",
    # v2 constants
    "KENDRA_HOUSES", "TRINE_HOUSES", "DUSTHANA_HOUSES",
    "NEECHA_SIGN_LORD", "EXALT_SIGN_LORD",
    # v2 helpers
    "house_from", "planet_dignity", "is_planet_strong",
    "planet_conj", "planet_receives_asp", "planet_aspected_by",
    # v2 yoga functions
    "check_neechabhanga", "check_kala_sarpa", "detect_marital_yogas",
    # v3 general yoga detection (80+ yogas)
    "detect_general_yogas",
]


# ---------------------------------------------------------------------------
# v3 — COMPREHENSIVE GENERAL YOGA DETECTION (80+ classical yogas)
# Sources: BPHS, Saravali, Phaladeepika, Brihat Jataka, Jataka Parijata,
#          Phala Jyotisha, Uttara Kalamrita, Brihat Parashara Hora Shastra.
# ---------------------------------------------------------------------------



def detect_general_yogas(
    planets: dict,
    natal: dict,
    strengths: dict,
    lagna_sign: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Detect 80+ classical Vedic yogas across all life domains.

    Categories:
      - Raja Yogas (kendra-trikona lord connections)
      - Pancha Mahapurusha Yogas (Mars/Mercury/Jupiter/Venus/Saturn)
      - Dhana Yogas (wealth combinations)
      - Daridra Yogas (poverty indicators)
      - Knowledge Yogas (Saraswati, Budha-Aditya)
      - Spiritual Yogas (Pravrajya, Sanyasa)
      - Negative Yogas (Kemadruma, Shakata, Grahan)
      - Special Yogas (Lakshmi, Gajakesari, Chandra Yogas)
      - Neechabhanga Raja Yogas (debilitation cancellation)
      - Kala Sarpa / Kala Amrit Yoga

    Returns dict:
      yogas           : list of yoga dicts {name, category, desc, source, planets, impact}
      summary         : {total, positive_count, negative_count, neutral_count}
      categories      : {category_name: [yoga_names]}
    """
    houses = natal.get("houses", {})
    yogas: List[Dict[str, Any]] = []

    def _add(name, category, desc, source, involved, impact="positive"):
        yogas.append({
            "name": name, "category": category, "desc": desc,
            "source": source, "planets": involved, "impact": impact,
        })

    # Cache house positions
    _hp: Dict[str, Optional[int]] = {}
    for p in list(planets.keys()) + ["Rahu", "Ketu"]:
        _hp[p] = _v3_house(p, natal)

    # Cache house lords
    _hl: Dict[int, Optional[str]] = {}
    for h in range(1, 13):
        _hl[h] = _v3_lord_of_house(h, houses)

    # ================================================================
    # 1. RAJA YOGAS — Kendra-Trikona lord connections (BPHS Ch. 41)
    # ================================================================
    kendra_lords = set(filter(None, [_hl.get(h) for h in (1, 4, 7, 10)]))
    trikona_lords = set(filter(None, [_hl.get(h) for h in (1, 5, 9)]))

    for kl in kendra_lords:
        for tl in trikona_lords:
            if kl == tl:
                # Same planet lords both kendra & trikona = Yoga Karaka
                kl_h = _hp.get(kl)
                if kl_h and kl_h in _KENDRA_SET | _TRIKONA_SET:
                    _add(f"Yoga_Karaka_{kl}", "Raja Yoga",
                         f"{kl} lords both kendra and trikona — supreme Raja Yoga",
                         "BPHS Ch. 41", [kl])
                continue
            # Conjunction
            if planet_conj(kl, tl, natal):
                _add(f"Raja_Yoga_{kl}_{tl}_Conj", "Raja Yoga",
                     f"Kendra lord {kl} conjunct trikona lord {tl}",
                     "BPHS Ch. 41", [kl, tl])
            # Mutual aspect
            elif planet_aspected_by(kl, tl, natal) or planet_aspected_by(tl, kl, natal):
                _add(f"Raja_Yoga_{kl}_{tl}_Aspect", "Raja Yoga",
                     f"Kendra lord {kl} aspects trikona lord {tl}",
                     "BPHS Ch. 41", [kl, tl])
            # Exchange (parivartana)
            kl_house_actual = _hp.get(kl)
            tl_house_actual = _hp.get(tl)
            if kl_house_actual and tl_house_actual:
                kl_lord_of_houses = [h for h, lord in _hl.items() if lord == kl]
                tl_lord_of_houses = [h for h, lord in _hl.items() if lord == tl]
                if kl_house_actual in tl_lord_of_houses and tl_house_actual in kl_lord_of_houses:
                    _add(f"Raja_Yoga_{kl}_{tl}_Exchange", "Raja Yoga",
                         f"Parivartana (exchange) between kendra lord {kl} and trikona lord {tl}",
                         "BPHS Ch. 41 / Phaladeepika", [kl, tl])

    # 1st + 5th lord connection (special raja yoga)
    l1, l5 = _hl.get(1), _hl.get(5)
    if l1 and l5 and l1 != l5:
        if planet_conj(l1, l5, natal) or planet_aspected_by(l1, l5, natal):
            _add("Raja_Yoga_1st_5th", "Raja Yoga",
                 f"1st lord ({l1}) connected with 5th lord ({l5}) — dharma raja yoga",
                 "BPHS Ch. 41", [l1, l5])

    # 9th + 10th lord connection (Dharma-Karma-Adhipati Yoga)
    l9, l10 = _hl.get(9), _hl.get(10)
    if l9 and l10 and l9 != l10:
        if planet_conj(l9, l10, natal) or planet_aspected_by(l9, l10, natal):
            _add("Dharma_Karmadhipati_Yoga", "Raja Yoga",
                 f"9th lord ({l9}) conjunct/aspecting 10th lord ({l10}) — supreme career yoga",
                 "BPHS Ch. 41", [l9, l10])

    # ================================================================
    # 2. PANCHA MAHAPURUSHA YOGAS — BPHS / Brihat Jataka Ch. 13
    # ================================================================
    _pmp_planets = {
        "Mars":    ("Ruchaka",  "Courageous, commanding, military/physical prowess"),
        "Mercury": ("Bhadra",   "Articulate, intellectual, skilled in commerce/arts"),
        "Jupiter": ("Hamsa",    "Virtuous, wise, spiritual, blessed life"),
        "Venus":   ("Malavya",  "Attractive, luxurious, artistic, romantic"),
        "Saturn":  ("Sasa",     "Powerful, authoritative, enduring success"),
    }
    for pmp_planet, (pmp_name, pmp_desc) in _pmp_planets.items():
        pmp_h = _hp.get(pmp_planet)
        if pmp_h and pmp_h in _KENDRA_SET:
            if _v3_is_exalted(pmp_planet, planets) or _v3_is_own_sign(pmp_planet, planets):
                _add(f"{pmp_name}_Yoga", "Pancha Mahapurusha",
                     f"{pmp_planet} in kendra H{pmp_h} in own/exalted sign — {pmp_desc}",
                     "BPHS / Brihat Jataka Ch. 13", [pmp_planet])

    # ================================================================
    # 3. DHANA YOGAS — Wealth (BPHS Ch. 42 / Uttara Kalamrita)
    # ================================================================
    l2, l11 = _hl.get(2), _hl.get(11)
    # 3a. 2nd lord + 11th lord connection
    if l2 and l11 and l2 != l11:
        if planet_conj(l2, l11, natal) or planet_aspected_by(l2, l11, natal):
            _add("Dhana_Yoga_2_11", "Dhana Yoga",
                 f"2nd lord ({l2}) connected with 11th lord ({l11}) — wealth accumulation",
                 "BPHS Ch. 42", [l2, l11])
    # 3b. 5th lord + 9th lord in mutual relationship (Lakshmi Yoga variant)
    if l5 and l9 and l5 != l9:
        if planet_conj(l5, l9, natal) or planet_aspected_by(l5, l9, natal):
            _add("Dhana_Yoga_5_9", "Dhana Yoga",
                 f"5th lord ({l5}) connected with 9th lord ({l9}) — fortune & past-life merit bringing wealth",
                 "BPHS Ch. 42", [l5, l9])
    # 3c. Jupiter in 2nd or 5th or 11th AND strong
    jup_h = _hp.get("Jupiter")
    if jup_h in (2, 5, 11) and _v3_is_strong("Jupiter", planets, strengths):
        _add("Dhana_Yoga_Jupiter", "Dhana Yoga",
             f"Jupiter strong in H{jup_h} — natural wealth significator in gain house",
             "Uttara Kalamrita", ["Jupiter"])
    # 3d. Venus + Mercury in 2nd or 11th
    ven_h, mer_h = _hp.get("Venus"), _hp.get("Mercury")
    if ven_h in (2, 11) and mer_h in (2, 11):
        _add("Dhana_Yoga_Venus_Mercury", "Dhana Yoga",
             "Venus and Mercury both in wealth houses (2/11) — commercial prosperity",
             "Phaladeepika", ["Venus", "Mercury"])
    # 3e. 9th lord exalted or in own sign (fortune from father/luck)
    if l9 and (_v3_is_exalted(l9, planets) or _v3_is_own_sign(l9, planets)):
        _add("Bhagya_Yoga", "Dhana Yoga",
             f"9th lord ({l9}) in exalted/own sign — extremely fortunate, wealth through luck",
             "BPHS Ch. 42", [l9])
    # 3f. Lord of 1st in 2nd or 11th
    if l1:
        l1_h = _hp.get(l1)
        if l1_h in (2, 11):
            _add("Dhana_Yoga_Lagna_Lord", "Dhana Yoga",
                 f"Lagna lord ({l1}) in house {l1_h} — self-earned wealth",
                 "BPHS Ch. 42", [l1])

    # ================================================================
    # 4. LAKSHMI YOGA — Venus strong + 9th lord exalted (BPHS)
    # ================================================================
    if l9 and _v3_is_strong("Venus", planets, strengths) and _v3_is_exalted(l9, planets):
        _add("Lakshmi_Yoga", "Special Yoga",
             f"Venus strong, 9th lord ({l9}) exalted — great wealth, beauty, and grace",
             "BPHS", ["Venus", l9])

    # ================================================================
    # 5. SARASWATI YOGA — Jupiter + Venus + Mercury in kendra/trikona
    # ================================================================
    svp = ["Jupiter", "Venus", "Mercury"]
    svp_in_kt = [p for p in svp if _hp.get(p) in (_KENDRA_SET | _TRIKONA_SET)]
    if len(svp_in_kt) == 3:
        _add("Saraswati_Yoga", "Knowledge Yoga",
             "Jupiter, Venus, Mercury all in kendra/trikona — mastery of arts, learning, eloquence",
             "BPHS / Saravali", svp)

    # ================================================================
    # 6. BUDHA-ADITYA YOGA — Sun + Mercury same sign/house (Saravali)
    # ================================================================
    if planet_conj("Sun", "Mercury", natal):
        sun_h = _hp.get("Sun")
        # Combust Mercury weakens this
        mer_data = planets.get("Mercury", {})
        combust_note = " (weakened: Mercury combust)" if mer_data.get("is_combust") else ""
        _add("Budha_Aditya_Yoga", "Knowledge Yoga",
             f"Sun conjunct Mercury in H{sun_h} — intelligence, analytical skill{combust_note}",
             "Saravali Ch. 25", ["Sun", "Mercury"])

    # ================================================================
    # 7. GAJAKESARI YOGA — Jupiter in kendra from Moon (Saravali/BPHS)
    # ================================================================
    moon_h = _hp.get("Moon")
    if moon_h and jup_h:
        dist = house_from(moon_h, jup_h)
        if dist in _KENDRA_SET:
            _add("Gajakesari_Yoga", "Special Yoga",
                 "Jupiter in kendra from Moon — fame, prosperity, respected by many",
                 "Saravali Ch. 25 / BPHS", ["Jupiter", "Moon"])

    # ================================================================
    # 8. CHANDRA MANGALA YOGA — Moon + Mars conjunction
    # ================================================================
    if planet_conj("Moon", "Mars", natal):
        _add("Chandra_Mangala_Yoga", "Special Yoga",
             "Moon conjunct Mars — wealth through bold endeavors, trade",
             "Saravali", ["Moon", "Mars"])

    # ================================================================
    # 9. CHANDRA-MANGALA in kendra = additional strength
    # ================================================================
    if moon_h and _hp.get("Mars") == moon_h and moon_h in _KENDRA_SET:
        _add("Chandra_Mangala_Kendra", "Special Yoga",
             f"Moon + Mars in kendra H{moon_h} — leadership, courage, prosperity",
             "Phaladeepika", ["Moon", "Mars"])

    # ================================================================
    # 10. SUNAPHA / ANAPHA / DURUDHURA — Planets 2nd/12th from Moon
    # ================================================================
    if moon_h:
        h_after_moon = (moon_h % 12) + 1   # 2nd from moon
        h_before_moon = ((moon_h - 2) % 12) + 1  # 12th from moon
        pts_after = [p for p in ["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
                     if _hp.get(p) == h_after_moon]
        pts_before = [p for p in ["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
                      if _hp.get(p) == h_before_moon]
        if pts_after and pts_before:
            _add("Durudhura_Yoga", "Chandra Yoga",
                 f"Planets in 2nd ({pts_after}) and 12th ({pts_before}) from Moon — prosperous, generous",
                 "BPHS / Saravali", pts_after + pts_before)
        elif pts_after:
            _add("Sunapha_Yoga", "Chandra Yoga",
                 f"Planets in 2nd from Moon ({pts_after}) — self-made wealth and status",
                 "BPHS", pts_after)
        elif pts_before:
            _add("Anapha_Yoga", "Chandra Yoga",
                 f"Planets in 12th from Moon ({pts_before}) — spiritual inclination, generous",
                 "BPHS", pts_before)

    # ================================================================
    # 11. KEMADRUMA YOGA — No planets in 2nd or 12th from Moon (BPHS)
    # ================================================================
    if moon_h:
        h2m = (moon_h % 12) + 1
        h12m = ((moon_h - 2) % 12) + 1
        core_no_sun = ["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
        any_2nd = any(_hp.get(p) == h2m for p in core_no_sun)
        any_12th = any(_hp.get(p) == h12m for p in core_no_sun)
        if not any_2nd and not any_12th:
            # Check cancellation: planet in kendra from Moon or Lagna
            cancel = any(
                _hp.get(p) in _KENDRA_SET for p in core_no_sun
                if _hp.get(p) is not None
            )
            if cancel:
                _add("Kemadruma_Cancelled", "Chandra Yoga",
                     "Kemadruma Yoga cancelled by planet in kendra — initial hardship but recovery",
                     "BPHS", ["Moon"], impact="neutral")
            else:
                _add("Kemadruma_Yoga", "Chandra Yoga",
                     "No planets adjacent to Moon — poverty, emotional isolation, fluctuating fortune",
                     "BPHS", ["Moon"], impact="negative")

    # ================================================================
    # 12. SHAKATA YOGA — Jupiter 6th or 8th from Moon
    # ================================================================
    if moon_h and jup_h:
        dist_mj = house_from(moon_h, jup_h)
        if dist_mj in (6, 8):
            _add("Shakata_Yoga", "Negative Yoga",
                 f"Jupiter in {dist_mj}th from Moon — fluctuating fortune, repeated ups and downs",
                 "Phaladeepika", ["Jupiter", "Moon"], impact="negative")

    # ================================================================
    # 13. ADHI YOGA — Benefics in 6/7/8 from Moon (Saravali)
    # ================================================================
    if moon_h:
        adhi_benefics = [
            p for p in ("Jupiter", "Mercury", "Venus")
            if _hp.get(p) and house_from(moon_h, _hp[p]) in (6, 7, 8)
        ]
        if len(adhi_benefics) >= 2:
            _add("Adhi_Yoga", "Special Yoga",
                 f"{adhi_benefics} in 6/7/8 from Moon — distinguished life, leader/minister",
                 "Saravali Ch. 25", adhi_benefics)

    # ================================================================
    # 14. AMALA YOGA — Only benefics in 10th from Lagna or Moon (BPHS)
    # ================================================================
    h10_pts = _v3_house_planets(10, houses)
    if h10_pts and all(p in _BENEFICS for p in h10_pts):
        _add("Amala_Yoga", "Special Yoga",
             f"Only benefics in 10th house ({h10_pts}) — virtuous character, pure actions",
             "BPHS", h10_pts)

    # ================================================================
    # 15. VIPARITA RAJA YOGA — Lords of 6/8/12 in each other's houses
    # ================================================================
    l6, l8, l12 = _hl.get(6), _hl.get(8), _hl.get(12)
    dusthana_lords = {6: l6, 8: l8, 12: l12}
    for h_a, lord_a in dusthana_lords.items():
        if not lord_a:
            continue
        lord_a_h = _hp.get(lord_a)
        for h_b, lord_b in dusthana_lords.items():
            if h_a >= h_b or not lord_b:
                continue
            if lord_a_h == h_b or _hp.get(lord_b) == h_a:
                _add(f"Viparita_Raja_Yoga_{h_a}_{h_b}", "Raja Yoga",
                     f"Lord of {h_a}th in {h_b}th (or vice versa) — success through adversity/enemies",
                     "BPHS Ch. 42", [lord_a, lord_b])

    # ================================================================
    # 16. NEECHABHANGA RAJA YOGA — for all planets (BPHS Ch. 10)
    # ================================================================
    for p_name in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        nb = check_neechabhanga(p_name, planets, natal, lagna_sign)
        if nb.get("present") and nb.get("cancelled"):
            _add(f"Neechabhanga_Raja_{p_name}", "Raja Yoga",
                 f"{p_name} debilitation cancelled — gains strength from adversity",
                 "BPHS Ch. 10", [p_name])

    # ================================================================
    # 17. DARIDRA YOGAS — Poverty indicators (BPHS / Phaladeepika)
    # ================================================================
    # 17a. Lord of 11th in 6/8/12
    if l11:
        l11_h = _hp.get(l11)
        if l11_h in _DUSTHANA_SET:
            _add("Daridra_Yoga_11th_Lord", "Daridra Yoga",
                 f"11th lord ({l11}) in H{l11_h} (dusthana) — obstructed gains, financial struggles",
                 "BPHS", [l11], impact="negative")
    # 17b. Lord of 2nd in 6/8/12
    if l2:
        l2_h = _hp.get(l2)
        if l2_h in _DUSTHANA_SET:
            _add("Daridra_Yoga_2nd_Lord", "Daridra Yoga",
                 f"2nd lord ({l2}) in H{l2_h} (dusthana) — wealth dissipation, family troubles",
                 "BPHS", [l2], impact="negative")
    # 17c. Jupiter debilitated and 2nd lord weak
    if _v3_is_debilitated("Jupiter", planets):
        if l2 and _v3_is_debilitated(l2, planets):
            _add("Daridra_Yoga_Jupiter_2nd", "Daridra Yoga",
                 f"Jupiter debilitated + 2nd lord ({l2}) debilitated — severe poverty risk",
                 "Phaladeepika", ["Jupiter", l2], impact="negative")

    # ================================================================
    # 18. PRAVRAJYA / SANYASA YOGA — Renunciation (Saravali / BPHS)
    # ================================================================
    # 18a. 4+ planets in one sign
    sign_counts = _v3_planets_in_sign_count(planets)
    for sign, cnt in sign_counts.items():
        if cnt >= 4:
            _add(f"Pravrajya_Yoga_{sign}", "Spiritual Yoga",
                 f"{cnt} planets in {sign} — intense focus; potential for renunciation or spiritual life",
                 "Saravali / BPHS", [sign], impact="neutral")
            break  # report once
    # 18b. Saturn aspects Moon and Jupiter aspects Saturn (classic sanyasa)
    if (planet_aspected_by("Moon", "Saturn", planets) and
            planet_aspected_by("Saturn", "Jupiter", planets)):
        _add("Sanyasa_Yoga_Classic", "Spiritual Yoga",
             "Saturn aspects Moon, Jupiter aspects Saturn — spiritual detachment, monastic tendency",
             "BPHS", ["Saturn", "Moon", "Jupiter"], impact="neutral")

    # ================================================================
    # 19. GRAHAN YOGA — Sun/Moon with Rahu/Ketu (eclipse axis)
    # ================================================================
    for luminary in ("Sun", "Moon"):
        for node in ("Rahu", "Ketu"):
            if planet_conj(luminary, node, planets):
                _add(f"Grahan_Yoga_{luminary}_{node}", "Negative Yoga",
                     f"{luminary} conjunct {node} — eclipse-like effect, identity/emotional confusion",
                     "BPHS / Phaladeepika", [luminary, node], impact="negative")

    # ================================================================
    # 20. GURU-CHANDALA YOGA — Jupiter + Rahu/Ketu conjunction
    # ================================================================
    for node in ("Rahu", "Ketu"):
        if planet_conj("Jupiter", node, planets):
            _add(f"Guru_Chandala_{node}", "Negative Yoga",
                 f"Jupiter conjunct {node} — corrupted wisdom, unconventional spirituality",
                 "BPHS", ["Jupiter", node], impact="negative")

    # ================================================================
    # 21. SHUKRA-SHANI YOGA — Venus + Saturn conjunction
    # ================================================================
    if planet_conj("Venus", "Saturn", planets):
        _add("Shukra_Shani_Yoga", "Special Yoga",
             "Venus conjunct Saturn — delayed but enduring relationships, artistic discipline",
             "Phaladeepika", ["Venus", "Saturn"], impact="neutral")

    # ================================================================
    # 22. PARVATA YOGA — Benefics in kendra, no malefics in kendra
    # ================================================================
    benefics_in_kendra = [p for p in _BENEFICS if _hp.get(p) in _KENDRA_SET]
    malefics_in_kendra = [p for p in _MALEFICS if _hp.get(p) in _KENDRA_SET]
    if len(benefics_in_kendra) >= 2 and not malefics_in_kendra:
        _add("Parvata_Yoga", "Special Yoga",
             f"Benefics {benefics_in_kendra} in kendra, no malefics — high status, fame",
             "BPHS", benefics_in_kendra)

    # ================================================================
    # 23. CHAMARA YOGA — Lagna lord exalted in kendra aspected by Jupiter
    # ================================================================
    if l1 and _v3_is_exalted(l1, planets) and _hp.get(l1) in _KENDRA_SET:
        if planet_aspected_by(l1, "Jupiter", planets) or planet_conj(l1, "Jupiter", planets):
            _add("Chamara_Yoga", "Special Yoga",
                 f"Lagna lord ({l1}) exalted in kendra, aspected by Jupiter — royalty, honor",
                 "Phaladeepika", [l1, "Jupiter"])

    # ================================================================
    # 24. KAHALA YOGA — Lord of 4th and Jupiter in mutual kendras
    # ================================================================
    l4 = _hl.get(4)
    if l4 and l4 != "Jupiter" and _hp.get(l4) in _KENDRA_SET and jup_h in _KENDRA_SET:
        _add("Kahala_Yoga", "Special Yoga",
             f"4th lord ({l4}) and Jupiter both in kendras — courageous, commanding, bold",
             "Phaladeepika", [l4, "Jupiter"])

    # ================================================================
    # 25. VASUMATHI YOGA — Benefics in upachaya (3/6/10/11) from Moon
    # ================================================================
    if moon_h:
        upachaya_from_moon = [(moon_h + d - 1) % 12 + 1 for d in (3, 6, 10, 11)]
        bene_upachaya = [p for p in _BENEFICS if _hp.get(p) in upachaya_from_moon]
        if len(bene_upachaya) >= 3:
            _add("Vasumathi_Yoga", "Dhana Yoga",
                 f"Benefics {bene_upachaya} in upachaya from Moon — steady wealth growth",
                 "Saravali", bene_upachaya)

    # ================================================================
    # 26. NIPUNA YOGA — Sun + Mercury in kendra/trikona, Mercury not combust
    # ================================================================
    sun_h = _hp.get("Sun")
    if (sun_h and sun_h in (_KENDRA_SET | _TRIKONA_SET) and
            planet_conj("Sun", "Mercury", planets)):
        mer_data = planets.get("Mercury", {})
        if not mer_data.get("is_combust"):
            _add("Nipuna_Yoga", "Knowledge Yoga",
                 f"Sun + uncombust Mercury in kendra/trikona H{sun_h} — sharp intellect, skilled communicator",
                 "Saravali", ["Sun", "Mercury"])

    # ================================================================
    # 27. AKHANDA SAMRAJYA YOGA — Jupiter lords 2/5/11, in kendra from Moon
    # ================================================================
    jup_lords = [h for h, lord in _hl.items() if lord == "Jupiter"]
    if any(h in (2, 5, 11) for h in jup_lords) and moon_h and jup_h:
        if house_from(moon_h, jup_h) in _KENDRA_SET:
            _add("Akhanda_Samrajya_Yoga", "Raja Yoga",
                 "Jupiter lords wealth/merit house in kendra from Moon — unbroken sovereignty/success",
                 "BPHS Ch. 41", ["Jupiter"])

    # ================================================================
    # 28. HARSHA YOGA — Lord of 6th in 6th (Viparita variant)
    # ================================================================
    if l6 and _hp.get(l6) == 6:
        _add("Harsha_Yoga", "Special Yoga",
             f"6th lord ({l6}) in 6th house — victory over enemies, good health",
             "BPHS", [l6])

    # ================================================================
    # 29. SARALA YOGA — Lord of 8th in 8th
    # ================================================================
    if l8 and _hp.get(l8) == 8:
        _add("Sarala_Yoga", "Special Yoga",
             f"8th lord ({l8}) in 8th house — long-lived, courageous, occult knowledge",
             "BPHS", [l8])

    # ================================================================
    # 30. VIMALA YOGA — Lord of 12th in 12th
    # ================================================================
    if l12 and _hp.get(l12) == 12:
        _add("Vimala_Yoga", "Special Yoga",
             f"12th lord ({l12}) in 12th house — spiritual liberation, minimal losses",
             "BPHS", [l12])

    # ================================================================
    # 31. KARTARI YOGAS — Hemming between planets
    # ================================================================
    # Shubha Kartari (benefic hemming of lagna)
    h12_pts = _v3_house_planets(12, houses)
    h2_pts = _v3_house_planets(2, houses)
    if (any(p in _BENEFICS for p in h12_pts) and any(p in _BENEFICS for p in h2_pts)):
        _add("Shubha_Kartari_Yoga", "Special Yoga",
             "Benefics in 2nd and 12th from Lagna — protected, auspicious life",
             "BPHS", list(set(h12_pts + h2_pts)))
    # Papa Kartari (malefic hemming of lagna)
    if (any(p in _MALEFICS for p in h12_pts) and any(p in _MALEFICS for p in h2_pts)):
        _add("Papa_Kartari_Yoga", "Negative Yoga",
             "Malefics in 2nd and 12th from Lagna — hemmed in, restricted, stressful",
             "BPHS", list(set(h12_pts + h2_pts)), impact="negative")

    # ================================================================
    # 32. KALA SARPA / KALA AMRIT (recheck at general level)
    # ================================================================
    ksy = check_kala_sarpa(planets, natal)
    if ksy.get("present") and ksy.get("full"):
        _add(ksy.get("type", "Kala_Sarpa_Yoga"), "Kala Sarpa Yoga",
             "All planets between Rahu-Ketu axis — karmic yoga, unusual life path",
             "Phala Jyotisha", ["Rahu", "Ketu"], impact="negative")
    elif ksy.get("present"):
        _add("Partial_Kala_Sarpa", "Kala Sarpa Yoga",
             "Most planets between Rahu-Ketu axis — moderate karmic influence",
             "Phala Jyotisha", ["Rahu", "Ketu"], impact="negative")

    # ================================================================
    # 33. PARIVARTANA YOGA — Mutual exchange of house lords
    # ================================================================
    reported_exchanges = set()
    for h_a in range(1, 13):
        lord_a = _hl.get(h_a)
        if not lord_a:
            continue
        for h_b in range(h_a + 1, 13):
            lord_b = _hl.get(h_b)
            if not lord_b or lord_a == lord_b:
                continue
            pair = tuple(sorted([h_a, h_b]))
            if pair in reported_exchanges:
                continue
            if _hp.get(lord_a) == h_b and _hp.get(lord_b) == h_a:
                reported_exchanges.add(pair)
                # Classify: both good houses = Maha, one dusthana = Dainya, both dusthana = Khala
                a_good = h_a in (_KENDRA_SET | _TRIKONA_SET | {2, 11})
                b_good = h_b in (_KENDRA_SET | _TRIKONA_SET | {2, 11})
                if a_good and b_good:
                    _add(f"Maha_Parivartana_{h_a}_{h_b}", "Raja Yoga",
                         f"Mutual exchange H{h_a} lord ({lord_a}) ↔ H{h_b} lord ({lord_b}) — powerful elevation",
                         "BPHS Ch. 41", [lord_a, lord_b])
                elif h_a in _DUSTHANA_SET or h_b in _DUSTHANA_SET:
                    _add(f"Dainya_Parivartana_{h_a}_{h_b}", "Negative Yoga",
                         f"Dusthana exchange H{h_a} ↔ H{h_b} — karmic debt, hidden difficulties",
                         "BPHS Ch. 41", [lord_a, lord_b], impact="negative")
                else:
                    _add(f"Parivartana_{h_a}_{h_b}", "Special Yoga",
                         f"Exchange H{h_a} ↔ H{h_b} — mutual strengthening",
                         "BPHS Ch. 41", [lord_a, lord_b])

    # ================================================================
    # 34. VARGOTTAMA — Planet in same sign in D1 and D9
    # ================================================================
    d9_data = natal.get("d9", {})
    for p_name in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        d1_sign = _v3_sign(p_name, planets)
        d9_sign = None
        if isinstance(d9_data, dict):
            d9p = d9_data.get(p_name, {})
            if isinstance(d9p, dict):
                d9_sign = d9p.get("rashi") or d9p.get("sign")
        if d1_sign and d9_sign and d1_sign == d9_sign:
            _add(f"Vargottama_{p_name}", "Special Yoga",
                 f"{p_name} in same sign ({d1_sign}) in D1 and D9 — extra strength and stability",
                 "BPHS", [p_name])

    # ================================================================
    # 35. PUSHKARA NAVAMSHA / PUSHKARA BHAGA — (simplified)
    # ================================================================
    # (simplified: planets in exalted navamsha position)
    # Skipped for now — requires D9 degree-level precision

    # ================================================================
    # 36. SAKATA YOGA — Moon + Jupiter in 6/8 (variant from Saravali)
    # Duplicate check with #12 is prevented by category
    # ================================================================
    # (already covered in #12)

    # ================================================================
    # 37. CHAPA YOGA — All planets in 10th, 11th, 12th, 1st houses
    # ================================================================
    chapa_houses = {10, 11, 12, 1}
    core_planets = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    if all(_hp.get(p) in chapa_houses for p in core_planets if _hp.get(p) is not None):
        _add("Chapa_Yoga", "Special Yoga",
             "All planets concentrated in houses 10-11-12-1 — focused, intense life direction",
             "Saravali", core_planets, impact="neutral")

    # ================================================================
    # 38. ARDHA-CHANDRA YOGA — All planets in 7 consecutive houses
    # ================================================================
    occupied_houses = sorted(set(h for h in [_hp.get(p) for p in core_planets] if h))
    if len(occupied_houses) >= 5:
        # Check if they fit within 7 consecutive houses
        for start in range(1, 13):
            window = set((start + i - 1) % 12 + 1 for i in range(7))
            if all(h in window for h in occupied_houses):
                _add("Ardha_Chandra_Yoga", "Special Yoga",
                     "All planets within 7 consecutive houses — half-moon pattern, determined nature",
                     "BPHS", core_planets, impact="neutral")
                break

    # ================================================================
    # 39. MARANA KARAKA STHANA — Planet in worst house
    # ================================================================
    _mks = {"Sun": 12, "Moon": 8, "Mars": 7, "Mercury": 4,
            "Jupiter": 3, "Venus": 6, "Saturn": 1, "Rahu": 9, "Ketu": 3}
    for mk_planet, mk_house in _mks.items():
        if _hp.get(mk_planet) == mk_house:
            _add(f"Marana_Karaka_{mk_planet}", "Negative Yoga",
                 f"{mk_planet} in H{mk_house} (Marana Karaka Sthana) — deep suffering in {mk_planet} significations",
                 "Jataka Parijata", [mk_planet], impact="negative")

    # ================================================================
    # 40. KENDRADHIPATI DOSHA — Benefic owning kendra loses beneficence
    # ================================================================
    for kh in (1, 4, 7, 10):
        k_lord = _hl.get(kh)
        if k_lord in _BENEFICS and k_lord not in ("Moon",):  # Moon exempted
            _add(f"Kendradhipati_{k_lord}_H{kh}", "Dosha",
                 f"Benefic {k_lord} lords kendra H{kh} — functional neutral, reduced beneficence",
                 "BPHS Ch. 34", [k_lord], impact="neutral")

    # ================================================================
    # 41. MOKSHA YOGA — Lords of 4, 8, 12 in mutual aspect/conjunction
    # ================================================================
    l4 = _hl.get(4)
    l8 = _hl.get(8)
    l12_loc = _hl.get(12)
    moksha_lords = [l for l in (l4, l8, l12_loc) if l]
    moksha_in_moksha = [l for l in moksha_lords if _hp.get(l) in {4, 8, 12}]
    if len(moksha_in_moksha) >= 2:
        _add("Moksha_Yoga", "Spiritual Yoga",
             f"Moksha trikona lords ({', '.join(moksha_in_moksha)}) in moksha houses — strong liberation potential",
             "BPHS / Brihat Jataka", moksha_in_moksha, impact="neutral")

    # ================================================================
    # 42. VIDYA YOGA — 5th lord conjunct Mercury in kendra/trikona
    # ================================================================
    if l5 and l5 != "Mercury":
        if (planet_conj(l5, "Mercury", planets) and
                _hp.get(l5) in (_KENDRA_SET | _TRIKONA_SET)):
            _add("Vidya_Yoga", "Knowledge Yoga",
                 f"5th lord ({l5}) conjunct Mercury in kendra/trikona — exceptional learning ability",
                 "Saravali", [l5, "Mercury"])

    # ================================================================
    # 43. KALAANIDHI YOGA — Jupiter in 2 or 5 aspected by Mercury & Venus
    # ================================================================
    if jup_h in (2, 5):
        if (planet_aspected_by("Jupiter", "Mercury", planets) or planet_conj("Jupiter", "Mercury", planets)):
            if (planet_aspected_by("Jupiter", "Venus", planets) or planet_conj("Jupiter", "Venus", planets)):
                _add("Kalaanidhi_Yoga", "Knowledge Yoga",
                     f"Jupiter in H{jup_h} aspected/conj Mercury & Venus — mastery of arts and science",
                     "Saravali", ["Jupiter", "Mercury", "Venus"])

    # ================================================================
    # 44. VAIRAGYA YOGA — Luminaries weak + Saturn/Ketu strong
    # ================================================================
    sun_weak = (planets.get("Sun", {}).get("is_debilitated") or
                _hp.get("Sun") in _DUSTHANA_SET)
    moon_weak = (planets.get("Moon", {}).get("is_debilitated") or
                 _hp.get("Moon") in _DUSTHANA_SET)
    if sun_weak and moon_weak:
        ketu_strong = _hp.get("Ketu") in (_KENDRA_SET | _TRIKONA_SET)
        sat_strong = _v3_is_strong("Saturn", planets, strengths)
        if ketu_strong or sat_strong:
            _add("Vairagya_Yoga", "Spiritual Yoga",
                 "Weak luminaries + strong Ketu/Saturn — renunciation tendency, spiritual detachment",
                 "Saravali / BPHS", ["Sun", "Moon", "Ketu", "Saturn"], impact="neutral")

    # ================================================================
    # BUILD SUMMARY
    # ================================================================
    positive_count = sum(1 for y in yogas if y["impact"] == "positive")
    negative_count = sum(1 for y in yogas if y["impact"] == "negative")
    neutral_count = sum(1 for y in yogas if y["impact"] == "neutral")

    categories: Dict[str, List[str]] = {}
    for y in yogas:
        cat = y["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(y["name"])

    return {
        "yogas": yogas,
        "summary": {
            "total": len(yogas),
            "positive_count": positive_count,
            "negative_count": negative_count,
            "neutral_count": neutral_count,
        },
        "categories": categories,
    }


# ---------------------------------------------------------------------------
# v1 yoga detector (backward compatible)
# ---------------------------------------------------------------------------

def detect_yogas(planets: dict, houses: dict) -> list[str]:
    yogas = []

    # Simplify structure: get sign indexes for each planet
    signs = {p: sign_from_long(data["longitude"]) for p, data in planets.items()}

    # Build planet -> house mapping from enriched houses structure
    planet_house = {}
    for h_key, h_val in houses.items():
        # skip Ascendant alias
        if h_key == 'Ascendant':
            continue
        if isinstance(h_val, dict):
            # H1..H12
            try:
                idx = int(h_key.lstrip('H'))
            except Exception:
                continue
            # Try both 'planets' and 'planets_in_house' keys
            planets_list = h_val.get('planets', []) or h_val.get('planets_in_house', [])
            for p in planets_list:
                planet_house[p] = idx

    # ----------------
    # 1️⃣ Gajakesari Yoga
    # ----------------
    if "Moon" in signs and "Jupiter" in signs:
        diff = abs(signs["Moon"] - signs["Jupiter"])
        if diff in [0, 4, 7, 10]:  # same or Kendra from each other
            yogas.append("Gajakesari Yoga")

    # ----------------
    # 2️⃣ Budha–Aditya Yoga  (Sun + Mercury in same sign)
    # ----------------
    if "Sun" in signs and "Mercury" in signs and signs["Sun"] == signs["Mercury"]:
        yogas.append("Budha–Aditya Yoga")

    # ----------------
    # 3️⃣ Chandra–Mangala Yoga (Moon + Mars in same sign)
    # ----------------
    if "Moon" in signs and "Mars" in signs and signs["Moon"] == signs["Mars"]:
        yogas.append("Chandra–Mangala Yoga")

    # ----------------
    # 4️⃣ Raja Yoga (Kendra–Trikona lord connection – simplified)
    # ----------------
    # Check Jupiter & Venus in Kendra as a positive yoga
    # BUT: Skip if the planet is debilitated (will be handled by Neech Banga Raj instead)
    for planet in ["Jupiter", "Venus"]:
        h_no = planet_house.get(planet)
        if h_no and in_kendra(h_no):
            # Skip if planet is debilitated (will be detected as Neech Banga Raj Yoga instead)
            if not planets.get(planet, {}).get('is_debilitated', False):
                yogas.append(f"Raja Yoga by {planet} in Kendra")

    # ----------------
    # 5️⃣ Neech Banga & Neech Banga Raj Yoga
    # ----------------
    # Simple rule: if a debilitated planet is conjunct or aspected by an exalted one,
    # that’s Neech Banga Yog.  If it happens in a Kendra house, it becomes
    # Neech Banga Rāj Yog.

    # Reference tables
    exaltation = {
        "Sun": "Aries", "Moon": "Taurus", "Mars": "Capricorn",
        "Mercury": "Virgo", "Jupiter": "Cancer", "Venus": "Pisces", "Saturn": "Libra"
    }
    debilitation = {
        "Sun": "Libra", "Moon": "Scorpio", "Mars": "Cancer",
        "Mercury": "Pisces", "Jupiter": "Capricorn",
        "Venus": "Virgo", "Saturn": "Aries"
    }
    sign_names = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
    ]

    # Map sign index → name
    sign_for_index = {i: name for i, name in enumerate(sign_names)}

    for p_deb, deb_sign in debilitation.items():
        if p_deb in planets:
            # Use derived flag if available
            p_info = planets[p_deb]
            current_sign = sign_for_index[signs[p_deb]]
            if current_sign == deb_sign or p_info.get('is_debilitated'):
                # Find ONE exalted planet in the SAME HOUSE (conjunction)
                # First, get the house of the debilitated planet
                deb_house = planet_house.get(p_deb)
                
                # Fallback: if planet not found in mapping, calculate house from longitude
                if deb_house is None:
                    planet_lon = planets[p_deb].get('longitude', 0)
                    sorted_cusps = []
                    for i in range(1, 13):
                        h_key = f"H{i}"
                        if h_key in houses and isinstance(houses[h_key], dict):
                            cusp_deg = houses[h_key].get('degree')
                            if cusp_deg is not None:
                                sorted_cusps.append((i, float(cusp_deg)))
                    
                    if sorted_cusps:
                        sorted_cusps.sort(key=lambda x: x[1])
                        for idx in range(len(sorted_cusps)):
                            h_idx, deg1 = sorted_cusps[idx]
                            h_idx2, deg2 = sorted_cusps[(idx + 1) % len(sorted_cusps)]
                            
                            if deg1 <= deg2:
                                if deg1 <= planet_lon < deg2:
                                    deb_house = h_idx
                                    break
                            else:
                                if planet_lon >= deg1 or planet_lon < deg2:
                                    deb_house = h_idx
                                    break
                    
                    if deb_house is None:
                        deb_house = 1
                
                # Now find an exalted planet in the SAME HOUSE
                exalted_found = None
                for p_exc, exc_sign in exaltation.items():
                    if p_exc != p_deb and p_exc in planets:
                        exc_house = planet_house.get(p_exc)
                        
                        # Fallback for exalted planet house if not in mapping
                        if exc_house is None:
                            exc_lon = planets[p_exc].get('longitude', 0)
                            sorted_cusps_exc = []
                            for i in range(1, 13):
                                h_key = f"H{i}"
                                if h_key in houses and isinstance(houses[h_key], dict):
                                    cusp_deg = houses[h_key].get('degree')
                                    if cusp_deg is not None:
                                        sorted_cusps_exc.append((i, float(cusp_deg)))
                            
                            if sorted_cusps_exc:
                                sorted_cusps_exc.sort(key=lambda x: x[1])
                                for idx in range(len(sorted_cusps_exc)):
                                    h_idx, deg1 = sorted_cusps_exc[idx]
                                    h_idx2, deg2 = sorted_cusps_exc[(idx + 1) % len(sorted_cusps_exc)]
                                    
                                    if deg1 <= deg2:
                                        if deg1 <= exc_lon < deg2:
                                            exc_house = h_idx
                                            break
                                    else:
                                        if exc_lon >= deg1 or exc_lon < deg2:
                                            exc_house = h_idx
                                            break
                        
                        # Check if exalted planet is in SAME HOUSE and is actually exalted
                        if exc_house == deb_house and planets[p_exc].get('is_exalted'):
                            exalted_found = p_exc
                            break  # Stop after first match to avoid duplicates

                if exalted_found:
                    # If debilitated planet is in a Kendra house -> ONLY report Neech Banga Raj Yoga
                    if in_kendra(deb_house):
                        yogas.append(f"Neech Banga Rāj Yoga ({p_deb} with exalted {exalted_found} in Kendra H{deb_house})")
                    else:
                        # If NOT in Kendra -> ONLY report regular Neech Banga Yoga
                        yogas.append(f"Neech Banga Yoga ({p_deb} with exalted {exalted_found} in H{deb_house})")

    # ----------------
    # Return all found yogas (unique)
    # ----------------
    return list(set(yogas))
