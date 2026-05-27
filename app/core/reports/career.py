"""
reports/career.py
-----------------
Pure-computation Career Report from D1 (Rasi) + D10 (Dashamsha).

Classical sources: BPHS / Jaimini Sutras / Phaladeepika / Saravali / Jataka Parijata

Nine-module additive architecture (total 100 points):

  1. tenth_house      (20 pts) — 10th house & 10th lord strength
  2. d10_validation   (15 pts) — D10 Dashamsha confirmation
  3. sun_authority     (10 pts) — Sun (authority, leadership, government)
  4. saturn_discipline (10 pts) — Saturn (discipline, service, longevity)
  5. mercury_intellect (10 pts) — Mercury (business, intellect, communication)
  6. amatyakaraka      (10 pts) — Jaimini career significator
  7. career_yogas      (10 pts) — Raja, Pancha Mahapurusha, Amala, Dhana yogas
  8. support_houses    (10 pts) — H2 (wealth), H6 (service), H11 (gains)
  9. dasha_timing       (5 pts) — Active Vimshottari period career quality

Additionally: Business vs. Service differential scorer (separate from main score).

For the DB-backed convenience wrapper see:
    app.core.services.career_service.generate_career_report_for_kundali
"""

from __future__ import annotations

from datetime import date as _date_type
from typing import Dict, Any, Optional, List, Tuple

from app.core.services.helpers.chart_utils import (
    safe_get, norm, get_planet_house, get_planets_in_house, is_combust,
    get_received_aspects,
)
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports._constants import (
    NATURAL_MALEFICS, NATURAL_BENEFICS, SIGN_LORDS,
    KENDRA, TRIKONA, DUSTHANA, UPACHAYA,
    ZODIAC_SIGNS, SIGN_INDEX,
    get_score_label,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import (
    aff_mult, is_afflicted_active,
    resolve_papakartari, resolve_graha_yuddha,
)
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Vedic house/planet constants imported from app.core.reports._constants

# Module caps (additive architecture — total = 100)
_MAX_TENTH_HOUSE     = 20   # Module 1 — 10th house & 10th lord
_MAX_D10_VALIDATION  = 15   # Module 2 — D10 Dashamsha confirmation
_MAX_SUN             = 10   # Module 3 — Sun authority & leadership
_MAX_SATURN          = 10   # Module 4 — Saturn discipline & service
_MAX_MERCURY         = 10   # Module 5 — Mercury intellect & business
_MAX_AMATYAKARAKA    = 10   # Module 6 — Jaimini career significator
_MAX_CAREER_YOGAS    = 10   # Module 7 — Career-relevant yogas
_MAX_SUPPORT_HOUSES  = 10   # Module 8 — H2/H6/H11 support
_MAX_DASHA           =  5   # Module 9 — Dasha timing

_SAV_GOOD   = 28
_SAV_STRONG = 35

_LABELS = [
    (85, "Exceptional Career Destiny"),
    (75, "Very Strong Career Potential"),
    (65, "Good Career Prospects"),
    (55, "Moderate — Steady Growth with Effort"),
    (45, "Average — Room for Growth"),
    (0,  "Challenging — Requires Persistence"),
]

# ---------------------------------------------------------------------------
# Profession domain mapping (10th lord planet + 10th sign)
# ---------------------------------------------------------------------------
_PLANET_DOMAINS: Dict[str, List[str]] = {
    "Sun":     ["Government", "Politics", "Administration", "Leadership", "Medicine"],
    "Moon":    ["Government", "Public Service", "Nursing", "Hospitality", "Public Relations", "Shipping", "Dairy"],
    "Mars":    ["Military", "Engineering", "Real Estate", "Surgery", "Sports"],
    "Mercury": ["IT/Technology", "Commerce", "Writing", "Accounting", "Mathematics", "Data Analytics"],
    "Jupiter": ["Finance", "Teaching", "Law", "Religion", "Consulting"],
    "Venus":   ["Arts", "Entertainment", "Fashion", "Luxury Goods", "Tourism"],
    "Saturn":  ["Mining", "Agriculture", "Labour", "Manufacturing", "Construction"],
    "Rahu":    ["Foreign Trade", "Technology", "Aviation", "Research", "Unconventional Fields"],
    "Ketu":    ["Spirituality", "Occult Sciences", "Mathematics", "Software", "Detachment-based Fields"],
}

_SIGN_DOMAINS: Dict[str, List[str]] = {
    "Aries":       ["Military", "Sports", "Surgery", "Entrepreneurship"],
    "Taurus":      ["Finance", "Banking", "Agriculture", "Art Collection"],
    "Gemini":      ["Media", "Journalism", "Marketing", "Communication"],
    "Cancer":      ["Government", "Public Service", "Social Leadership", "Nursing", "Real Estate", "Food Industry", "Psychology"],
    "Leo":         ["Government", "Entertainment", "Leadership", "Politics"],
    "Virgo":       ["Healthcare", "Accounting", "Analysis", "Mathematics", "Quality Control"],
    "Libra":       ["Law", "Diplomacy", "Fashion", "Partnerships"],
    "Scorpio":     ["Research", "Investigation", "Insurance", "Occult"],
    "Sagittarius": ["Education", "Law", "Philosophy", "International Trade"],
    "Capricorn":   ["Management", "Administration", "Mining", "Architecture"],
    "Aquarius":    ["Technology", "Social Work", "Innovation", "Networking"],
    "Pisces":      ["Spirituality", "Music", "Healthcare", "Film"],
}

# Career karakas and their inherent career planets for dasha quality
_CAREER_SIGNIFICATORS = {"Sun", "Saturn", "Mercury", "Jupiter", "Mars"}

# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _label_for_score(score: float) -> str:
    return get_score_label(score, _LABELS)


def _get_house_no(planet: str, natal: dict) -> Optional[int]:
    """Get house number for a planet from natal dict."""
    return get_planet_house(
        planet,
        natal.get("houses", {}),
        natal.get("house_strengths", {}),
    )


def _planet_strength(planet: str, natal: dict) -> float:
    """Get 0–100 strength for a planet from stored strengths."""
    s = safe_get(natal, "strengths", planet, "strength", default=0)
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def _house_sav(house_no: int, natal: dict) -> float:
    """Get SAV score for a house."""
    return float(safe_get(natal, "house_strengths", f"H{house_no}", "sav", default=0) or 0)


def _house_strength_label(house_no: int, natal: dict) -> str:
    return str(safe_get(natal, "house_strengths", f"H{house_no}", "label", default="Unknown") or "Unknown")


def _sign_of_house(house_no: int, natal: dict) -> str:
    h = safe_get(natal, "houses", f"H{house_no}", default={})
    return str(h.get("sign") or h.get("rashi") or "Unknown")


def _lord_of_house(house_no: int, natal: dict) -> str:
    """Return the lord of a house (from stored data or computed from sign)."""
    h = safe_get(natal, "houses", f"H{house_no}", default={})
    lord = h.get("lord")
    if lord:
        return str(lord)
    sign = h.get("sign") or h.get("rashi")
    if sign:
        return SIGN_LORDS.get(str(sign), "Unknown")
    return "Unknown"


def _get_dignity_label(planet: str, natal: dict) -> str:
    """Get the resolved dignity label for a planet."""
    try:
        dig = get_resolved_dignity(planet, natal)
        return str(dig.get("effective_dignity", "Neutral"))
    except Exception:
        return "Neutral"


def _get_amatyakaraka(natal: dict) -> Dict[str, Any]:
    """Extract Amatyakaraka from stored karakas."""
    karakas = natal.get("karakas") or {}
    amk = karakas.get("Amatyakaraka") or {}
    if isinstance(amk, dict):
        return amk
    return {}


def _get_a10(natal: dict) -> Dict[str, Any]:
    """Extract A10 (Rajya Pada) from stored arudha padas."""
    padas = natal.get("arudha_padas") or {}
    a10 = padas.get("A10") or {}
    return a10 if isinstance(a10, dict) else {}


def _get_career_yogas(natal: dict) -> List[Dict[str, Any]]:
    """Extract career-relevant yogas from the stored yogas data.

    Handles both storage shapes:
      - list directly:          natal["yogas"] = [{"name": ...}, ...]
      - dict with "yogas" key:  natal["yogas"] = {"yogas": [...], "categories": {...}}
    """
    yogas_data = natal.get("yogas") or {}
    if isinstance(yogas_data, list):
        all_yogas = yogas_data
    elif isinstance(yogas_data, dict):
        all_yogas = yogas_data.get("yogas") or []
    else:
        all_yogas = []
    career_keywords = {
        "Ruchaka", "Sasa", "Hamsa", "Bhadra", "Amala",
        "Raja_Yoga", "Dhana_Yoga", "Pancha_Mahapurusha",
        "Malavya",  # Venus in kendra — creative professions
    }
    result = []
    for y in all_yogas:
        if not isinstance(y, dict):
            continue
        name = str(y.get("name") or y.get("yoga") or "")
        category = str(y.get("category") or y.get("type") or "")
        matched = False
        for kw in career_keywords:
            if kw.lower() in name.lower() or kw.lower() in category.lower():
                matched = True
                break
        # Also catch any yoga mentioning "10th" or "career" in description
        desc = str(y.get("description") or y.get("desc") or "")
        if "10th" in desc.lower() or "career" in desc.lower() or "profession" in desc.lower():
            matched = True
        if matched:
            result.append(y)
    return result


# ---------------------------------------------------------------------------
# MODULE 1: 10th House & 10th Lord (20 pts)
# ---------------------------------------------------------------------------

def _score_tenth_house(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate 10th house strength, 10th lord placement & dignity.

    Classical basis (BPHS Ch.24, Phaladeepika Ch.6):
    - 10th lord in kendra/trine → strong career
    - 10th lord in 2nd → wealth through profession
    - 10th lord in 5th/9th → dharma-karma connection
    - 10th lord in 11th → gains through profession
    - 10th lord exalted/own → natural prominence
    - Natural benefic as 10th lord → smoother career path
    """
    score = 0.0
    details: Dict[str, Any] = {}

    h10_sign = _sign_of_house(10, natal)
    h10_lord = _lord_of_house(10, natal)
    h10_planets = get_planets_in_house(10, natal.get("houses", {}))
    h10_sav = _house_sav(10, natal)
    h10_str_label = _house_strength_label(10, natal)

    details["sign"] = h10_sign
    details["lord"] = h10_lord
    details["planets_in_10th"] = h10_planets
    details["house_sav"] = h10_sav
    details["house_strength_label"] = h10_str_label

    # (a) 10th lord strength (max 6 pts)
    lord_strength = _planet_strength(h10_lord, natal)
    lord_house = _get_house_no(h10_lord, natal)
    lord_dignity = _get_dignity_label(h10_lord, natal)
    details["lord_strength"] = round(lord_strength, 1)
    details["lord_house"] = lord_house
    details["lord_dignity"] = lord_dignity

    # Base from strength (0–6 pts)
    score += norm(lord_strength, 0, 100) * 0.06

    # Dignity bonus (max +3 / -1.5)
    dig_lower = lord_dignity.lower()
    if "exalted" in dig_lower:
        score += 3.0
    elif "own" in dig_lower or "mooltrikona" in dig_lower:
        score += 2.5
    elif "friend" in dig_lower:
        score += 1.5
    elif "nbr_strong" in dig_lower or "retro_reversed_strong" in dig_lower:
        score += 1.5  # NBR strong: debilitation cancelled & reversed — equivalent to own-sign
    elif "nbr_moderate" in dig_lower or "exchange_mitigated" in dig_lower:
        score += 0.5  # partial cancellation — neutral-positive
    elif "debilitated" in dig_lower:
        score -= 1.5

    # (b) 10th lord house placement (BPHS Ch.24)
    if lord_house in KENDRA:
        score += 2.0
    elif lord_house in TRIKONA:
        score += 1.5
    elif lord_house in (2, 11):
        # 10th lord in 2nd = wealth through profession (BPHS Ch.24)
        # 10th lord in 11th = gains through career — prime artha placements
        score += 2.0
        details["lord_in_artha_house"] = True
    elif lord_house == 3:
        # Upachaya — effort-driven success
        score += 0.5
    elif lord_house in DUSTHANA:
        score -= 1.0
    else:
        details["lord_in_artha_house"] = False

    # (c) Natural benefic as 10th lord — smoother career per Phaladeepika
    if h10_lord in NATURAL_BENEFICS:
        score += 1.0
        details["benefic_lord"] = True
    else:
        details["benefic_lord"] = False

    # (d) SAV of 10th house (max 3 pts)
    if h10_sav >= 32:
        score += 3.0
    elif h10_sav >= 28:
        score += 2.0
    elif h10_sav >= 22:
        # 22-27 range is still respectable
        score += 1.0
    elif h10_sav > 0:
        score += 0.5

    # (e) Benefics in 10th house (max 3 pts)
    benefics_in_10 = [p for p in h10_planets if p in NATURAL_BENEFICS]
    malefics_in_10 = [p for p in h10_planets if p in NATURAL_MALEFICS]
    details["benefics_in_10th"] = benefics_in_10
    details["malefics_in_10th"] = malefics_in_10

    score += min(len(benefics_in_10) * 1.5, 3.0)
    # Sun/Mars in 10th have dig bala — treat as positive
    for p in h10_planets:
        if p in ("Sun", "Mars"):
            score += 0.5  # dig bala bonus

    # Malefics in 10th (excluding Sun/Mars dig bala) penalize mildly
    non_digbala_malefics = [p for p in malefics_in_10 if p not in ("Sun", "Mars")]
    score -= min(len(non_digbala_malefics) * 0.5, 1.0)

    # (e2) Benefic / malefic ASPECTS on 10th house (drishti_incoming)
    # BPHS Ch.28: Jupiter's aspect purifies any house; benefic aspects on 10th = career grace.
    # Saturn's disciplined gaze on H10 is career-positive (structured success).
    h10_data = natal.get("houses", {}).get("H10", {})
    h10_drishti = h10_data.get("drishti_incoming") or []
    aspecting_planets = list({d["from_planet"] for d in h10_drishti if isinstance(d, dict) and d.get("from_planet")})
    aspect_bonus = 0.0
    aspect_details = []

    for ap in aspecting_planets:
        if ap in NATURAL_BENEFICS:
            aspect_bonus += 1.5
            aspect_details.append(f"{ap} (supportive planet) influences H10")
            # Extra bonus if the aspecting supportive planet IS the 10th lord
            if ap == h10_lord:
                aspect_bonus += 2.0
                aspect_details.append(f"{ap} influences its own 10th house — powerful career activation")
        elif ap == "Saturn":
            # Saturn's disciplined aspect on H10 is career-positive
            aspect_bonus += 0.75
            aspect_details.append("Saturn influences H10 — structured, enduring career")
        elif ap in ("Sun", "Mars"):
            # Sun/Mars aspecting 10th — authoritative energy, mildly positive
            aspect_bonus += 0.25
            aspect_details.append(f"{ap} influences H10 — assertive career energy")
        elif ap in ("Rahu", "Ketu"):
            aspect_bonus -= 0.25
            aspect_details.append(f"{ap} influences H10 — unconventional career path")

    aspect_bonus = min(aspect_bonus, 4.0)  # cap
    score += aspect_bonus
    details["h10_aspects"] = aspect_details
    details["h10_aspect_bonus"] = round(aspect_bonus, 2)

    # (f) Affliction on 10th lord
    try:
        aff = aff_mult("conjunction", h10_lord, natal)
        if aff < 0.8:
            penalty = (1.0 - aff) * 2.5
            score -= penalty
            details["lord_afflicted"] = True
        else:
            details["lord_afflicted"] = False
    except Exception:
        details["lord_afflicted"] = False

    # (g) Combustion of 10th lord
    if is_combust(h10_lord, natal.get("planets", {})):
        score -= 1.5
        details["lord_combust"] = True
    else:
        details["lord_combust"] = False

    # (h) Papakartari / Shubhakartari on H10 (BPHS Ch.7)
    # House hemmed by malefics → career squeezed; hemmed by benefics → career graced.
    try:
        pk = resolve_papakartari(10, natal)
        if pk.get("afflicted") and not pk.get("cancelled"):
            pk_penalty = 2.0 * pk.get("multiplier", 1.0)
            score -= pk_penalty
            details["papakartari_h10"] = True
            details["papakartari_details"] = pk.get("reasons", [])
        else:
            details["papakartari_h10"] = False
            # Check for Shubhakartari (benefics hemming H10)
            prev_h = 9
            next_h = 11
            prev_planets = get_planets_in_house(prev_h, natal.get("houses", {}))
            next_planets = get_planets_in_house(next_h, natal.get("houses", {}))
            prev_ben = any(p in NATURAL_BENEFICS for p in prev_planets)
            next_ben = any(p in NATURAL_BENEFICS for p in next_planets)
            if prev_ben and next_ben:
                score += 1.0
                details["shubhakartari_h10"] = True
            else:
                details["shubhakartari_h10"] = False
    except Exception:
        details["papakartari_h10"] = False
        details["shubhakartari_h10"] = False

    # (i) Graha Yuddha (Planetary War) on 10th lord
    # BPHS Ch.5: loser gets debilitation-level damage; winner gains strength.
    try:
        gw = resolve_graha_yuddha(h10_lord, natal)
        if gw.get("afflicted") and not gw.get("cancelled"):
            gw_penalty = 1.5 * gw.get("multiplier", 1.0)
            score -= gw_penalty
            details["lord_graha_yuddha"] = f"lost to {gw.get('opponent', '?')}"
        elif gw.get("in_war") and gw.get("winner"):
            score += 0.5
            details["lord_graha_yuddha"] = f"won over {gw.get('opponent', '?')}"
        else:
            details["lord_graha_yuddha"] = None
    except Exception:
        details["lord_graha_yuddha"] = None

    # (j) D1 Lagna lord strength — weak lagna lord reduces capacity to act
    lagna_lord = _lord_of_house(1, natal)
    ll_strength = _planet_strength(lagna_lord, natal)
    ll_house = _get_house_no(lagna_lord, natal)
    ll_bonus = norm(ll_strength, 0, 100) * 0.02  # max 2 pts
    if ll_house in (KENDRA | TRIKONA):
        ll_bonus += 0.5
    ll_dig = _get_dignity_label(lagna_lord, natal).lower()
    if "debilitated" in ll_dig:
        ll_bonus -= 0.5
    if is_combust(lagna_lord, natal.get("planets", {})):
        ll_bonus -= 0.5
    score += max(-0.5, min(2.5, ll_bonus))
    details["lagna_lord"] = lagna_lord
    details["lagna_lord_strength"] = round(ll_strength, 1)

    # (k) H10 Stellium — 3+ planets in H10 (concentrated career energy)
    n_in_10 = len(h10_planets)
    if n_in_10 >= 3:
        benefic_count = len(benefics_in_10)
        if benefic_count > n_in_10 // 2:
            score += 1.5  # majority benefic stellium
            details["h10_stellium"] = "benefic"
        elif len(malefics_in_10) > n_in_10 // 2:
            score -= 0.5  # majority malefic stellium
            details["h10_stellium"] = "malefic"
        else:
            score += 0.5  # mixed energy
            details["h10_stellium"] = "mixed"
    else:
        details["h10_stellium"] = None

    # (l) A10 Rajya Pada scoring — public perception of career
    a10 = _get_a10(natal)
    a10_sign = a10.get("sign") or a10.get("rashi") or ""
    if a10_sign:
        a10_lord = SIGN_LORDS.get(str(a10_sign), "")
        if a10_lord:
            a10_str = _planet_strength(a10_lord, natal)
            a10_dig = _get_dignity_label(a10_lord, natal).lower()
            if a10_str >= 60 or "exalted" in a10_dig or "own" in a10_dig:
                score += 1.0
                details["a10_strong"] = True
            elif a10_str < 30 or "debilitated" in a10_dig:
                score -= 0.5
                details["a10_strong"] = False
            else:
                details["a10_strong"] = None
        else:
            details["a10_strong"] = None
    else:
        details["a10_strong"] = None

    score = max(0, min(20.0, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 2: D10 Dashamsha Validation (15 pts)
# ---------------------------------------------------------------------------

def _yoga_strength_label(y: dict) -> str:
    """Derive a human-readable strength label from a yoga dict's impact/category."""
    cat    = str(y.get("category") or y.get("type", "")).lower()
    name   = str(y.get("name", "")).lower()
    impact = str(y.get("impact", "positive")).lower()
    planets = y.get("planets") or []
    if impact == "negative" or "daridra" in name or "daridra" in cat:
        return "Challenging"
    if "pancha" in cat or any(x in name for x in ["hamsa", "ruchaka", "bhadra", "malavya", "sasa"]):
        return "Very High"
    if "yoga_karaka" in name or "yoga karaka" in name:
        return "Very High"
    if "viparita" in name:
        return "High"
    if "neecha_bhanga" in name or "neechabhanga" in name:
        return "High"
    if "raja" in cat:
        return "High" if len(planets) >= 2 else "Medium-High"
    if "dhana" in cat or "dhana" in name or "bhagya" in name:
        return "Medium-High"
    if "special" in cat or any(x in name for x in ["gajakesari", "adhi", "budhaditya", "saraswati"]):
        return "Medium-High"
    if impact in ("positive",):
        return "Medium"
    return "Low"


def _score_d10(d10: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate D10 chart for career confirmation."""
    score = 0.0
    details: Dict[str, Any] = {}

    if not d10 or not d10.get("planets"):
        details["available"] = False
        return 0.0, details

    details["available"] = True

    d10_houses = d10.get("houses", {})
    d10_planets = d10.get("planets", {})
    d10_strengths = d10.get("strengths", {})
    d10_yogas = d10.get("yogas", {})
    d10_house_strengths = d10.get("house_strengths", {})

    # (a) D10 Lagna lord strength (max 4 pts)
    d10_h1 = d10_houses.get("H1", {})
    d10_lagna_sign = d10_h1.get("sign") or d10_h1.get("rashi") or "Unknown"
    d10_lagna_lord = d10_h1.get("lord") or SIGN_LORDS.get(d10_lagna_sign, "Unknown")
    d10_ll_str = safe_get(d10_strengths, d10_lagna_lord, "strength", default=0)
    try:
        d10_ll_str = float(d10_ll_str)
    except (TypeError, ValueError):
        d10_ll_str = 0.0

    details["lagna_sign"] = d10_lagna_sign
    details["lagna_lord"] = d10_lagna_lord
    details["lagna_lord_strength"] = round(d10_ll_str, 1)

    score += norm(d10_ll_str, 0, 100) * 0.04  # 0–4

    # (b) D10 10th house & lord (max 5 pts)
    d10_h10 = d10_houses.get("H10", {})
    d10_h10_sign = d10_h10.get("sign") or d10_h10.get("rashi") or "Unknown"
    d10_h10_lord = d10_h10.get("lord") or SIGN_LORDS.get(d10_h10_sign, "Unknown")
    d10_h10_planets = list(d10_h10.get("planets") or [])
    d10_h10_lord_str = safe_get(d10_strengths, d10_h10_lord, "strength", default=0)
    try:
        d10_h10_lord_str = float(d10_h10_lord_str)
    except (TypeError, ValueError):
        d10_h10_lord_str = 0.0

    details["tenth_house_sign"] = d10_h10_sign
    details["tenth_house_lord"] = d10_h10_lord
    details["tenth_house_lord_strength"] = round(d10_h10_lord_str, 1)
    details["planets_in_d10_10th"] = d10_h10_planets

    score += norm(d10_h10_lord_str, 0, 100) * 0.03  # 0–3
    benefics_d10_10 = [p for p in d10_h10_planets if p in NATURAL_BENEFICS]
    score += min(len(benefics_d10_10) * 1.0, 2.0)

    # (c) D10 career planet strengths — Sun, Saturn, Mercury (max 3 pts)
    d10_career_str = {}
    for p in ("Sun", "Saturn", "Mercury"):
        s = safe_get(d10_strengths, p, "strength", default=0)
        try:
            d10_career_str[p] = round(float(s), 1)
        except (TypeError, ValueError):
            d10_career_str[p] = 0.0
    details["d10_career_planet_strengths"] = d10_career_str
    avg_d10_career = sum(d10_career_str.values()) / max(len(d10_career_str), 1)
    score += norm(avg_d10_career, 0, 100) * 0.03  # 0–3

    # (d) D10 yogas (max 3 pts)
    d10_yoga_list = d10_yogas.get("yogas", []) if isinstance(d10_yogas, dict) else []
    details["d10_yoga_count"] = len(d10_yoga_list)
    career_d10_yogas = []
    for y in d10_yoga_list:
        if isinstance(y, dict):
            career_d10_yogas.append({
                "name": y.get("name") or y.get("yoga", ""),
                "type": y.get("category") or y.get("type", ""),
                "strength": _yoga_strength_label(y),
                "planets": y.get("planets") or [],
                "desc": y.get("desc", ""),
            })
    details["d10_yogas"] = career_d10_yogas[:10]  # cap for response size

    # Separate positive yogas from negative (Daridra, etc.)
    raja_count = 0
    pmp_d10 = 0
    special_d10 = 0
    negative_d10 = 0
    for y in d10_yoga_list:
        if not isinstance(y, dict):
            continue
        yname = str(y.get("name", "")).lower()
        ycat = str(y.get("category", y.get("type", ""))).lower()
        if "daridra" in yname or "daridra" in ycat:
            negative_d10 += 1
        elif "raja" in yname or "raja" in ycat:
            raja_count += 1
        elif any(x in yname for x in ["hamsa", "ruchaka", "bhadra", "malavya", "sasa"]):
            pmp_d10 += 1
        elif any(x in yname for x in ["gajakesari", "adhi", "bhagya", "lakshmi",
                                       "budhaditya", "saraswati", "sunapha", "anapha"]):
            special_d10 += 1

    positive_count = raja_count + pmp_d10 + special_d10
    yoga_score = (raja_count * 1.0 + pmp_d10 * 0.75 + min(special_d10, 4) * 0.5
                  + min(positive_count, 8) * 0.15)
    yoga_score -= negative_d10 * 0.5
    yoga_score = max(0, min(yoga_score, 5.0))  # cap raised from 3 to 5
    score += yoga_score
    details["d10_positive_yogas"] = positive_count
    details["d10_negative_yogas"] = negative_d10

    score = max(0, min(15.0, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 3: Sun — Authority & Leadership (10 pts)
# ---------------------------------------------------------------------------

def _score_sun(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate Sun's career potential — government, authority, leadership."""
    score = 0.0
    details: Dict[str, Any] = {}

    sun_strength = _planet_strength("Sun", natal)
    sun_house = _get_house_no("Sun", natal)
    sun_dignity = _get_dignity_label("Sun", natal)

    details["strength"] = round(sun_strength, 1)
    details["house"] = sun_house
    details["dignity"] = sun_dignity

    # Base strength (max 5 pts)
    score += norm(sun_strength, 0, 100) * 0.05

    # Dignity
    dig_l = sun_dignity.lower()
    if "exalted" in dig_l:
        score += 2.0
    elif "own" in dig_l or "mooltrikona" in dig_l:
        score += 1.5
    elif "friend" in dig_l:
        score += 0.5
    elif "nbr_strong" in dig_l or "retro_reversed_strong" in dig_l:
        score += 1.5
    elif "nbr_moderate" in dig_l or "exchange_mitigated" in dig_l:
        score += 0.5
    elif "debilitated" in dig_l:
        score -= 1.0

    # Dig Bala: Sun in 10th house — strongest directional strength
    if sun_house == 10:
        score += 2.5
        details["dig_bala"] = True
    else:
        details["dig_bala"] = False

    # Sun in kendra (1/4/7/10) good for career authority
    if sun_house in KENDRA and sun_house != 10:
        score += 1.0
        details["in_kendra"] = True
    else:
        details["in_kendra"] = False

    # Sun in trine — dharma + career
    if sun_house in TRIKONA:
        score += 1.0

    # Sun (natural malefic) in upachaya houses (3/6/11) — grows over time (BPHS)
    # Malefics in upachaya give increasing success through effort
    if sun_house in UPACHAYA:
        score += 1.0
        details["in_upachaya"] = True
    else:
        details["in_upachaya"] = False

    # Sun in dusthana (8/12) — difficulties (6 is upachaya, handled above)
    if sun_house in DUSTHANA:
        # Budhaditya mitigation: if Mercury is dignified in the same house,
        # the intellectual power of the combination softens the Sun's isolation penalty.
        _merc_h_for_sun = _get_house_no("Mercury", natal)
        _merc_dig_for_sun = _get_dignity_label("Mercury", natal).lower()
        if (_merc_h_for_sun == sun_house
                and any(kw in _merc_dig_for_sun for kw in ("exalted", "own", "mooltrikona", "nbr_strong"))):
            score -= 0.5  # softened: Budhaditya with dignified Mercury in same house
        else:
            score -= 1.0

    # Affliction penalty
    if is_afflicted_active("Sun", natal):
        score -= 1.0
        details["afflicted"] = True
    else:
        details["afflicted"] = False

    score = max(0, min(10.0, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 4: Saturn — Discipline, Service & Longevity (10 pts)
# ---------------------------------------------------------------------------

def _score_saturn(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate Saturn's role in career persistence, service sector."""
    score = 0.0
    details: Dict[str, Any] = {}

    sat_strength = _planet_strength("Saturn", natal)
    sat_house = _get_house_no("Saturn", natal)
    sat_dignity = _get_dignity_label("Saturn", natal)

    details["strength"] = round(sat_strength, 1)
    details["house"] = sat_house
    details["dignity"] = sat_dignity

    # Base strength (max 5 pts)
    score += norm(sat_strength, 0, 100) * 0.05

    # Dignity
    dig_l = sat_dignity.lower()
    if "exalted" in dig_l:
        score += 2.0
    elif "own" in dig_l or "mooltrikona" in dig_l:
        score += 1.5
    elif "friend" in dig_l:
        score += 0.5
    elif "nbr_strong" in dig_l or "retro_reversed_strong" in dig_l:
        score += 1.5
    elif "nbr_moderate" in dig_l or "exchange_mitigated" in dig_l:
        score += 0.5
    elif "debilitated" in dig_l:
        score -= 1.0

    # Saturn in upachaya houses (3/6/10/11) — malefics thrive
    if sat_house in UPACHAYA:
        score += 2.0
        details["in_upachaya"] = True
    else:
        details["in_upachaya"] = False

    # Saturn in kendra — good for stability
    if sat_house in KENDRA:
        score += 1.0

    # Saturn aspecting 10th house — structured career growth
    # Saturn special aspects: 3rd, 7th, 10th from itself (0-based offsets: 2, 6, 9)
    if sat_house is not None:
        _saturn_aspect_targets = set()
        for offset in (2, 6, 9):
            _saturn_aspect_targets.add(((sat_house - 1 + offset) % 12) + 1)
        if 10 in _saturn_aspect_targets:
            score += 1.5
            details["aspects_h10"] = True
        else:
            details["aspects_h10"] = False
    else:
        details["aspects_h10"] = False

    # Saturn in dusthana (8/12 specifically) — challenges
    if sat_house in DUSTHANA:
        score -= 1.0

    if is_afflicted_active("Saturn", natal):
        score -= 0.5
        details["afflicted"] = True
    else:
        details["afflicted"] = False

    # Combustion check (Saturn combust = discipline and longevity sapped)
    if is_combust("Saturn", natal.get("planets", {})):
        score -= 1.0
        details["combust"] = True
    else:
        details["combust"] = False

    # Graha Yuddha on Saturn
    try:
        gw = resolve_graha_yuddha("Saturn", natal)
        if gw.get("afflicted") and not gw.get("cancelled"):
            score -= 1.0 * gw.get("multiplier", 1.0)
            details["graha_yuddha"] = f"lost to {gw.get('opponent', '?')}"
        elif gw.get("in_war") and gw.get("winner"):
            score += 0.5
            details["graha_yuddha"] = f"won over {gw.get('opponent', '?')}"
        else:
            details["graha_yuddha"] = None
    except Exception:
        details["graha_yuddha"] = None

    score = max(0, min(10.0, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 5: Mercury — Intellect, Business & Communication (10 pts)
# ---------------------------------------------------------------------------

def _score_mercury(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate Mercury for business acumen, communication skills."""
    score = 0.0
    details: Dict[str, Any] = {}

    merc_strength = _planet_strength("Mercury", natal)
    merc_house = _get_house_no("Mercury", natal)
    merc_dignity = _get_dignity_label("Mercury", natal)

    details["strength"] = round(merc_strength, 1)
    details["house"] = merc_house
    details["dignity"] = merc_dignity

    # Base strength (max 4 pts)
    score += norm(merc_strength, 0, 100) * 0.04

    # Dignity
    dig_l = merc_dignity.lower()
    if "exalted" in dig_l:
        score += 2.0
    elif "own" in dig_l or "mooltrikona" in dig_l:
        score += 1.5
    elif "friend" in dig_l:
        score += 0.5
    elif "nbr_strong" in dig_l or "retro_reversed_strong" in dig_l:
        score += 1.5
    elif "nbr_moderate" in dig_l or "exchange_mitigated" in dig_l:
        score += 0.5
    elif "debilitated" in dig_l:
        score -= 1.0

    # Mercury in 2nd (speech/wealth), 7th (trade), 10th (career), 11th (gains) — excellent
    if merc_house in (2, 7, 10, 11):
        score += 2.0
        details["in_commerce_house"] = True
    else:
        details["in_commerce_house"] = False

    # Mercury in kendra (1/4/7/10)
    if merc_house in KENDRA:
        score += 0.5
        # BHADRA YOGA: Mercury in kendra in own sign (Gemini/Virgo) or exalted (Virgo)
        # Phaladeepika Ch.7: "Bhadra Yoga native is intelligent, learned, wealthy,
        # eloquent, blessed with all comforts"
        if "exalted" in dig_l or "own" in dig_l or "mooltrikona" in dig_l:
            score += 1.5
            details["bhadra_yoga"] = True
        else:
            details["bhadra_yoga"] = False
    else:
        details["bhadra_yoga"] = False

    # Mercury in 4th house — education, property, vehicles, intellectual pursuits
    if merc_house == 4:
        score += 0.5

    # Combustion — Mercury is frequently combust
    if is_combust("Mercury", natal.get("planets", {})):
        score -= 1.0
        details["combust"] = True
    else:
        details["combust"] = False

    if is_afflicted_active("Mercury", natal):
        score -= 0.5
        details["afflicted"] = True
    else:
        details["afflicted"] = False

    # Graha Yuddha on Mercury
    try:
        gw = resolve_graha_yuddha("Mercury", natal)
        if gw.get("afflicted") and not gw.get("cancelled"):
            score -= 1.0 * gw.get("multiplier", 1.0)
            details["graha_yuddha"] = f"lost to {gw.get('opponent', '?')}"
        elif gw.get("in_war") and gw.get("winner"):
            score += 0.5
            details["graha_yuddha"] = f"won over {gw.get('opponent', '?')}"
        else:
            details["graha_yuddha"] = None
    except Exception:
        details["graha_yuddha"] = None

    score = max(0, min(10.0, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 6: Amatyakaraka — Jaimini Career Significator (10 pts)
# ---------------------------------------------------------------------------

def _score_amatyakaraka(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate Amatyakaraka (2nd highest degree planet) for career."""
    score = 0.0
    details: Dict[str, Any] = {}

    amk = _get_amatyakaraka(natal)
    planet = amk.get("planet") or ""
    details["planet"] = planet
    details["sign"] = ""
    details["house"] = None

    if not planet:
        # If karakas not stored, try to compute
        try:
            from app.core.analysis.karakas import calculate_chara_karakas
            karakas = calculate_chara_karakas(natal.get("planets", {}))
            amk = karakas.get("Amatyakaraka") or {}
            planet = amk.get("planet") or ""
            details["planet"] = planet
        except Exception:
            pass

    if not planet:
        return 0.0, details

    amk_strength = _planet_strength(planet, natal)
    amk_house = _get_house_no(planet, natal)
    amk_dignity = _get_dignity_label(planet, natal)

    details["strength"] = round(amk_strength, 1)
    details["house"] = amk_house
    details["dignity"] = amk_dignity

    # Get sign of Amatyakaraka
    p_data = safe_get(natal, "planets", planet, default={})
    details["sign"] = str(p_data.get("rashi") or "") if isinstance(p_data, dict) else ""

    # Base strength (max 5 pts)
    score += norm(amk_strength, 0, 100) * 0.05

    # Dignity bonus
    dig_l = amk_dignity.lower()
    if "exalted" in dig_l:
        score += 2.5
    elif "own" in dig_l or "mooltrikona" in dig_l:
        score += 2.0
    elif "friend" in dig_l:
        score += 0.5
    elif "nbr_strong" in dig_l or "retro_reversed_strong" in dig_l:
        score += 1.5
    elif "nbr_moderate" in dig_l or "exchange_mitigated" in dig_l:
        score += 0.5
    elif "debilitated" in dig_l:
        score -= 1.0

    # Amatyakaraka in kendra/trine from lagna — excellent
    if amk_house in KENDRA:
        score += 2.0
    elif amk_house in TRIKONA:
        score += 1.5
    elif amk_house in (2, 11):
        # AMK in 2nd (wealth) or 11th (gains) — career brings material prosperity
        # Jaimini: AMK in labha sthana = profession yields financial gains
        score += 1.5
    elif amk_house == 3:
        # AMK in 3rd — self-effort, communication career
        score += 0.5
    elif amk_house in DUSTHANA:
        score -= 1.0

    # Amatyakaraka in 10th house — strongest placement for career
    if amk_house == 10:
        score += 1.0
    # Amatyakaraka in 11th — career fulfills gains
    elif amk_house == 11:
        score += 0.5

    if is_afflicted_active(planet, natal):
        score -= 0.5
        details["afflicted"] = True
    else:
        details["afflicted"] = False

    # Combustion check (AMK combust = career significator weakened)
    if planet != "Sun" and is_combust(planet, natal.get("planets", {})):
        score -= 1.0
        details["combust"] = True
    else:
        details["combust"] = False

    # Graha Yuddha on Amatyakaraka
    if planet not in ("Sun", "Moon", "Rahu", "Ketu"):
        try:
            gw = resolve_graha_yuddha(planet, natal)
            if gw.get("afflicted") and not gw.get("cancelled"):
                score -= 1.0 * gw.get("multiplier", 1.0)
                details["graha_yuddha"] = f"lost to {gw.get('opponent', '?')}"
            elif gw.get("in_war") and gw.get("winner"):
                score += 0.5
                details["graha_yuddha"] = f"won over {gw.get('opponent', '?')}"
            else:
                details["graha_yuddha"] = None
        except Exception:
            details["graha_yuddha"] = None
    else:
        details["graha_yuddha"] = None

    score = max(0, min(_MAX_AMATYAKARAKA, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 7: Career Yogas (10 pts)
# ---------------------------------------------------------------------------

def _score_career_yogas(natal: dict, d10: dict) -> Tuple[float, Dict[str, Any]]:
    """Score based on career-relevant yogas in D1 and D10.

    Two sources:
      1) Stored yogas (from detect_general_yogas) — keyword-matched
      2) Inline detection of classical career yogas that may be missed:
         - Dhana Yoga: 2nd lord in 11th / 11th lord in 2nd (BPHS Ch.41)
         - Dharma-Karma Adhipati Yoga: 9th + 10th lord connection (BPHS Ch.40)
         - Pancha Mahapurusha: Mercury/Jupiter/Saturn/Mars/Venus in kendra own/exalted
         - Yoga Karaka: single planet ruling kendra + trine
         - Lakshmi Yoga: 9th lord strong in kendra (Phaladeepika)
         - Gajakesari: Jupiter in kendra from Moon
    """
    score = 0.0
    details: Dict[str, Any] = {}
    inline_yogas: List[Dict[str, str]] = []

    # ── Part A: Stored yogas (broader keyword matching) ──
    d1_yogas = _get_career_yogas(natal)

    # Also pick up broader keywords from stored list
    _extra_keywords = {
        "gajakesari", "yoga_karaka", "lakshmi", "saraswati",
        "bhagya", "viparita_raja", "neechabhanga", "chandra",
        "sunapha", "anapha", "adhi_yoga", "budhaditya",
    }

    yogas_data = natal.get("yogas") or {}
    if isinstance(yogas_data, list):
        all_stored = yogas_data
    elif isinstance(yogas_data, dict):
        all_stored = yogas_data.get("yogas") or []
    else:
        all_stored = []

    for y in all_stored:
        if not isinstance(y, dict):
            continue
        name = str(y.get("name") or y.get("yoga") or "").lower()
        cat = str(y.get("category") or y.get("type") or "").lower()
        if any(kw in name or kw in cat for kw in _extra_keywords):
            if y not in d1_yogas:
                d1_yogas.append(y)

    details["d1_career_yogas"] = [
        {"name": y.get("name", ""), "type": y.get("category", y.get("type", "")),
         "strength": y.get("strength", "")}
        for y in d1_yogas[:15]
    ]

    # Count from stored yogas
    raja_count = 0
    pmp_count = 0  # Pancha Mahapurusha
    amala_found = False
    dhana_count = 0
    other_career_count = 0

    for y in d1_yogas:
        name = str(y.get("name", "")).lower()
        cat = str(y.get("category", y.get("type", ""))).lower()
        if "raja" in name or "raja" in cat:
            raja_count += 1
        if any(x in name for x in ["ruchaka", "sasa", "hamsa", "bhadra", "malavya"]):
            pmp_count += 1
        if "amala" in name:
            amala_found = True
        if "dhana" in name or "dhana" in cat or "bhagya" in name:
            dhana_count += 1
        # Career-supportive yogas: Gajakesari, Budhaditya, Yoga Karaka, etc.
        if any(x in name for x in ["gajakesari", "yoga_karaka", "budhaditya",
                                     "saraswati", "lakshmi", "adhi_yoga", "sunapha"]):
            other_career_count += 1

    # ── Part B: Inline detection of career yogas the stored list may miss ──
    houses = natal.get("houses", {})
    planets = natal.get("planets", {})

    # Helper: get lord of a house
    def _lord(hno: int) -> str:
        return _lord_of_house(hno, natal)

    # B1: DHANA YOGA — 2nd lord in 11th / 11th lord in 2nd / mutual exchange
    # BPHS Ch.41: "If 2nd lord is in 11th and 11th lord in 2nd, great wealth"
    lord_2 = _lord(2)
    lord_11 = _lord(11)
    house_of_l2 = _get_house_no(lord_2, natal)
    house_of_l11 = _get_house_no(lord_11, natal)

    dhana_inline = False
    if house_of_l2 == 11:
        dhana_count += 1
        dhana_inline = True
        inline_yogas.append({"name": "Dhana_Yoga_2nd_Lord_in_11th",
                              "type": "Dhana Yoga",
                              "desc": f"2nd lord {lord_2} in 11th house — wealth through gains"})
    if house_of_l11 == 2:
        dhana_count += 1
        dhana_inline = True
        inline_yogas.append({"name": "Dhana_Yoga_11th_Lord_in_2nd",
                              "type": "Dhana Yoga",
                              "desc": f"11th lord {lord_11} in 2nd house — gains through accumulated wealth"})
    if house_of_l2 == 11 and house_of_l11 == 2:
        dhana_count += 1
        inline_yogas.append({"name": "Dhana_Yoga_2_11_Exchange",
                              "type": "Dhana Yoga (Exchange)",
                              "desc": f"Parivartana (mutual sign exchange) between 2nd lord {lord_2} and 11th lord {lord_11} — powerful wealth combination"})

    # Also check 5th-9th dhana connection (lord of 5th in 9th or vice versa)
    lord_5 = _lord(5)
    lord_9 = _lord(9)
    house_of_l5 = _get_house_no(lord_5, natal)
    house_of_l9 = _get_house_no(lord_9, natal)
    if house_of_l5 == 9 or house_of_l9 == 5:
        dhana_count += 1
        inline_yogas.append({"name": "Dhana_Yoga_5_9_Connection",
                              "type": "Dhana Yoga",
                              "desc": f"5th lord ({lord_5}) and 9th lord ({lord_9}) connected — fortune and intelligence combine for wealth"})

    # B2: DHARMA-KARMA ADHIPATI YOGA — 9th + 10th lord conjunction/exchange/mutual aspect
    # BPHS Ch.40: Most powerful Raja Yoga when 9th and 10th lords combine
    lord_10 = _lord(10)
    house_of_l10 = _get_house_no(lord_10, natal)
    house_of_l9_2 = _get_house_no(lord_9, natal)

    if house_of_l10 is not None and house_of_l9_2 is not None:
        # Conjunction (same house)
        if house_of_l10 == house_of_l9_2:
            raja_count += 1
            inline_yogas.append({"name": "Dharma_Karma_Adhipati_Conj",
                                  "type": "Raja Yoga",
                                  "desc": f"9th lord ({lord_9}) and 10th lord ({lord_10}) conjunct in H{house_of_l10} — most powerful career Raja Yoga (powerful success combination)"})
        # Exchange
        if house_of_l10 == house_of_l9_2 is None:  # avoid double-counting conjunction
            pass
        if (lord_9 != lord_10) and (house_of_l9_2 == 10 and house_of_l10 == 9):
            raja_count += 1
            inline_yogas.append({"name": "Dharma_Karma_Adhipati_Exchange",
                                  "type": "Raja Yoga (Exchange)",
                                  "desc": f"9th lord ({lord_9}) and 10th lord ({lord_10}) in mutual exchange — extraordinary career success"})

    # B3: 10th lord + lagna lord connection (career + self)
    lord_1 = _lord(1)
    house_of_l1 = _get_house_no(lord_1, natal)
    if lord_1 != lord_10:
        if house_of_l10 is not None and house_of_l1 is not None and house_of_l10 == house_of_l1:
            raja_count += 1
            inline_yogas.append({"name": "Raja_Yoga_1st_10th_Conj",
                                  "type": "Raja Yoga",
                                  "desc": f"Lagna lord ({lord_1}) and 10th lord ({lord_10}) conjunct — self and career aligned"})

    # B4: PANCHA MAHAPURUSHA — inline detect from planet positions
    _PMP_PLANETS = {
        "Mars":    ("Aries", "Scorpio", "Capricorn"),   # own + exalted
        "Mercury": ("Gemini", "Virgo"),                  # own + exalted
        "Jupiter": ("Sagittarius", "Pisces", "Cancer"),  # own + exalted
        "Venus":   ("Taurus", "Libra", "Pisces"),        # own + exalted
        "Saturn":  ("Capricorn", "Aquarius", "Libra"),   # own + exalted
    }
    for pname, valid_signs in _PMP_PLANETS.items():
        p_house = _get_house_no(pname, natal)
        p_data = safe_get(natal, "planets", pname, default={})
        p_rashi = str(p_data.get("rashi") or "") if isinstance(p_data, dict) else ""
        if p_house in KENDRA and p_rashi in valid_signs:
            pmp_count += 1
            pmp_names = {"Mars": "Ruchaka", "Mercury": "Bhadra", "Jupiter": "Hamsa",
                         "Venus": "Malavya", "Saturn": "Sasa"}
            inline_yogas.append({"name": f"{pmp_names[pname]}_Yoga_Inline",
                                  "type": "Pancha Mahapurusha (exceptional planetary power)",
                                  "desc": f"{pname} in angular house (H{p_house}) in {p_rashi} — {pmp_names[pname]} Yoga (exceptional planetary power)"})

    # B5: GAJAKESARI — Jupiter in kendra from Moon
    jup_house = _get_house_no("Jupiter", natal)
    moon_house = _get_house_no("Moon", natal)
    if jup_house is not None and moon_house is not None:
        diff = ((jup_house - moon_house) % 12) or 12
        if diff in (12, 3, 6, 9):  # kendra from Moon: same(12), 4th(3), 7th(6), 10th(9) houses away
            other_career_count += 1
            inline_yogas.append({"name": "Gajakesari_Yoga_Inline",
                                  "type": "Special Yoga",
                                  "desc": f"Jupiter (H{jup_house}) in angular house from Moon (H{moon_house}) — fame and wisdom"})

    # B6: BUDHADITYA — Sun-Mercury conjunction
    sun_house = _get_house_no("Sun", natal)
    merc_house = _get_house_no("Mercury", natal)
    if sun_house is not None and merc_house is not None and sun_house == merc_house:
        other_career_count += 1
        inline_yogas.append({"name": "Budhaditya_Yoga_Inline",
                              "type": "Special Yoga",
                              "desc": f"Sun and Mercury conjunct in H{sun_house} — intelligence and authority combined"})

    # B7: AMALA YOGA — only benefics in 10th from lagna
    h10_planets = get_planets_in_house(10, houses)
    if h10_planets and all(p in NATURAL_BENEFICS for p in h10_planets):
        amala_found = True
        inline_yogas.append({"name": "Amala_Yoga_Inline",
                              "type": "Special Yoga",
                              "desc": "Only supportive planets in 10th house — unblemished career reputation"})

    # B8: NEECHA BHANGA RAJAYOGA — debilitation cancelled → powerful Raja Yoga
    # BPHS Ch.10: When a debilitated planet has its cancellation conditions met,
    # the native rises to great prominence. Key career planets (10th lord, AMK) get double weight.
    _h10_lord_for_nbr = _lord(10)
    _amk_for_nbr      = _get_amatyakaraka(natal).get("planet", "")
    for _nbr_p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        _nbr_res = get_resolved_dignity(_nbr_p, natal)
        if _nbr_res.get("is_nbr"):
            _nbr_str  = _nbr_res.get("nbr_strength", 1)
            _is_key   = _nbr_p in (_h10_lord_for_nbr, _amk_for_nbr)
            raja_count += 2 if _is_key else 1
            inline_yogas.append({
                "name": f"Neecha_Bhanga_Rajayoga_{_nbr_p}",
                "type": "Raja Yoga (Neech Bhanga — cancelled weakness)",
                "desc": (f"{_nbr_p} in its weakest sign but Neech Bhanga (cancelled weakness) active (strength {_nbr_str}/3) — "
                         "converts apparent weakness into royal career power"
                         + ("; key career planet (10th lord/Amatyakaraka)" if _is_key else "")),
            })

    # B9: VIPARITA RAJA YOGA — dusthana lord in own/exalted dusthana
    # BPHS Ch.28: Harsha (6th in 6th), Sarala (8th in 8th), Vimala (12th in 12th).
    # Native rises through mastery of hidden forces; career benefits from obstacles.
    for _dust_h, _vry_name in [(6, "Harsha"), (8, "Sarala"), (12, "Vimala")]:
        _dust_lord    = _lord(_dust_h)
        _dust_lord_h  = _get_house_no(_dust_lord, natal)
        if _dust_lord_h == _dust_h:
            _ddl = _get_dignity_label(_dust_lord, natal).lower()
            if any(kw in _ddl for kw in ("own", "exalted", "mooltrikona", "nbr_strong")):
                raja_count += 1
                inline_yogas.append({
                    "name": f"Viparita_Raja_{_vry_name}_Yoga",
                    "type": "Raja Yoga (Viparita — hidden-strength from adversity)",
                    "desc": (f"{_vry_name} Yoga (hidden-strength from adversity): {_dust_lord} (H{_dust_h} lord) "
                             f"in H{_dust_h} own/at peak strength — rise through mastery of difficult house forces"),
                })

    # B10: YOGA KARAKA — single planet ruling both a kendra AND a trine
    # BPHS Ch.34: Most auspicious single-planet Raja Yoga. Applicable to Mars for
    # Cancer/Leo lagna, Saturn for Libra/Taurus lagna, Venus for Capricorn/Aquarius, etc.
    _yk_seen: set = set()
    for _yp in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]:
        if _yp in _yk_seen:
            continue
        _yp_kendras = [h for h in [1, 4, 7, 10] if _lord(h) == _yp]
        _yp_trines  = [h for h in [5, 9]         if _lord(h) == _yp]
        if _yp_kendras and _yp_trines:
            _yk_seen.add(_yp)
            _yk_h = _get_house_no(_yp, natal)
            raja_count += 1
            if _yk_h in UPACHAYA or _yk_h in KENDRA or _yk_h in TRIKONA:
                raja_count += 1  # well-placed Yoga Karaka: double raja benefit
            inline_yogas.append({
                "name": f"Yoga_Karaka_{_yp}",
                "type": "Yogakaraka (most beneficial planet)",
                "desc": (f"{_yp} rules angular house H{','.join(str(h) for h in _yp_kendras)} "
                         f"AND fortunate house H{','.join(str(h) for h in _yp_trines)} — Yogakaraka (most beneficial planet): "
                         f"most powerful single-planet success combination (placed H{_yk_h or '?'})"),
            })

    # B11: VENUS–SATURN IN SAME UPACHAYA — combined professional tenacity
    # Classical: Venus+Saturn conjunction in upachaya produces sustained career ascendancy;
    # Venus provides artistic grace, Saturn provides structure and longevity.
    _venus_h_b11  = _get_house_no("Venus", natal)
    _saturn_h_b11 = _get_house_no("Saturn", natal)
    if (_venus_h_b11 is not None and _saturn_h_b11 is not None
            and _venus_h_b11 == _saturn_h_b11
            and _venus_h_b11 in UPACHAYA):
        other_career_count += 1
        inline_yogas.append({
            "name": "Venus_Saturn_Upachaya_Conjunction",
            "type": "Special Yoga",
            "desc": (f"Venus and Saturn conjunct in growth house H{_venus_h_b11} — "
                     "professional ascendancy through disciplined effort and creative refinement"),
        })

    # Deduplicate PMP count (don't double-count same planet from stored + inline)
    # Use unique names to cap
    pmp_count = min(pmp_count, 5)  # max 5 PMPs possible
    raja_count = min(raja_count, 8)  # cap

    details["inline_yogas"] = inline_yogas
    details["raja_yoga_count"] = raja_count
    details["pancha_mahapurusha_count"] = pmp_count
    details["amala_yoga"] = amala_found
    details["dhana_yoga_count"] = dhana_count
    details["other_career_yogas"] = other_career_count

    # ── Scoring ──
    # Raja Yogas (max 4 pts)
    score += min(raja_count * 1.0, 4.0)

    # Pancha Mahapurusha (max 2.5 pts) — each PMP is a very significant yoga
    score += min(pmp_count * 1.5, 2.5)

    # Amala Yoga (1.0 pts)
    if amala_found:
        score += 1.0

    # Dhana Yoga (max 2.0 pts) — wealth through career is highly relevant
    score += min(dhana_count * 0.75, 2.0)

    # Other career yogas — Gajakesari, Budhaditya, Yoga Karaka (max 1.5 pts)
    score += min(other_career_count * 0.5, 1.5)

    # ── Part C: D10 cross-validation bonus (max 1.5 pts) ──
    # Charts where career yogas appear in D10 get extra credit
    d10_yogas_data = d10.get("yogas", {}) if d10 else {}
    d10_y_list = d10_yogas_data.get("yogas", []) if isinstance(d10_yogas_data, dict) else []
    d10_career_yoga_ct = 0
    for y in d10_y_list:
        if not isinstance(y, dict):
            continue
        yname = str(y.get("name", "")).lower()
        ycat = str(y.get("category", y.get("type", ""))).lower()
        if any(x in yname or x in ycat for x in [
            "raja", "hamsa", "ruchaka", "bhadra", "malavya", "sasa",
            "gajakesari", "adhi", "bhagya", "lakshmi", "budhaditya",
            "yoga_karaka", "saraswati",
        ]):
            d10_career_yoga_ct += 1
    d10_bonus = min(d10_career_yoga_ct * 0.3, 1.5)
    score += d10_bonus
    details["d10_career_yogas_counted"] = d10_career_yoga_ct
    details["d10_yoga_bonus"] = round(d10_bonus, 2)

    score = max(0, min(_MAX_CAREER_YOGAS, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 8: Support Houses — H2 (wealth), H6 (service), H11 (gains) (10 pts)
# ---------------------------------------------------------------------------

def _score_support_houses(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate support houses for career sustenance."""
    score = 0.0
    details: Dict[str, Any] = {}

    for hno, label, weight in [(2, "wealth", 3.3), (6, "service", 3.3), (11, "gains", 3.4)]:
        h_sav = _house_sav(hno, natal)
        h_label = _house_strength_label(hno, natal)
        h_lord = _lord_of_house(hno, natal)
        h_lord_str = _planet_strength(h_lord, natal)

        details[f"H{hno}"] = {
            "label": label,
            "sav": h_sav,
            "strength_label": h_label,
            "lord": h_lord,
            "lord_strength": round(h_lord_str, 1),
        }

        # SAV contribution
        if h_sav >= _SAV_STRONG:
            score += weight * 0.6
        elif h_sav >= _SAV_GOOD:
            score += weight * 0.4
        elif h_sav > 0:
            score += weight * 0.2

        # Lord strength contribution
        score += norm(h_lord_str, 0, 100) * weight * 0.005  # up to 50% of weight

    score = max(0, min(_MAX_SUPPORT_HOUSES, score))
    return score, details


# ---------------------------------------------------------------------------
# MODULE 9: Dasha Timing (5 pts)
# ---------------------------------------------------------------------------

def _score_dasha(natal: dict) -> Tuple[float, Dict[str, Any]]:
    """Evaluate whether the active dasha period is favorable for career.

    Starts from a neutral base of 2.0 (not 0) so that unknown/mixed dashas
    still contribute something.  Rahu/Ketu handled specially — they act as
    agent of their sign lord and house dispositor, and Rahu in 12th can
    indicate foreign career (not purely negative).
    """
    score = 2.0  # neutral base — every chart gets a minimum dasha contribution
    details: Dict[str, Any] = {}

    active_dasha = extract_active_dasha(natal)
    if not active_dasha:
        details["available"] = False
        details["quality"] = "Unknown"
        details["reason"] = "Dasha data not available"
        return 2.0, details  # neutral

    details["available"] = True
    maha_planet = active_dasha.get("maha", "")
    antar_planet = active_dasha.get("antar", "")
    details["mahadasha"] = maha_planet
    details["antardasha"] = antar_planet
    details["maha_end"] = str(active_dasha.get("maha_end", ""))
    details["antar_end"] = str(active_dasha.get("antar_end", ""))

    h10_lord = _lord_of_house(10, natal)

    quality_factors = []

    # ── Mahadasha planet relevance to career ──
    if maha_planet == h10_lord:
        score += 2.0
        quality_factors.append(f"{maha_planet} major period is 10th lord — peak career activation")
    elif maha_planet in _CAREER_SIGNIFICATORS:
        score += 1.0
        quality_factors.append(f"{maha_planet} major period is a natural career indicator planet")

    maha_house = _get_house_no(maha_planet, natal) if maha_planet else None

    if maha_house in (KENDRA | TRIKONA):
        score += 0.5
        quality_factors.append(f"{maha_planet} placed in H{maha_house} (angular/fortunate house)")
    elif maha_house in UPACHAYA:
        # Upachaya dashas grow over time — mildly positive
        score += 0.25
        quality_factors.append(f"{maha_planet} placed in H{maha_house} (growth house — grows through effort)")

    # Dusthana penalty — softer for Rahu/Ketu
    if maha_house and maha_house in DUSTHANA:
        if maha_planet in ("Rahu", "Ketu"):
            # Rahu in 6th = victory over enemies; Rahu in 12th = foreign career potential
            if maha_house == 6:
                score += 0.25
                quality_factors.append(f"{maha_planet} in H6 — competitive success, overcoming rivals")
            elif maha_house == 12:
                # Foreign career / MNC / abroad assignments — not purely negative
                score -= 0.15
                quality_factors.append(f"{maha_planet} in H12 — foreign career / abroad connections possible, but some isolation")
            else:
                score -= 0.25
                quality_factors.append(f"{maha_planet} in H{maha_house} — some obstacles in career period")
        else:
            score -= 0.5
            quality_factors.append(f"{maha_planet} in H{maha_house} (difficult house) — career challenges")

    # Rahu/Ketu as MD: also evaluate their dispositor (sign lord)
    if maha_planet in ("Rahu", "Ketu"):
        p_data = safe_get(natal, "planets", maha_planet, default={})
        rashi = str(p_data.get("rashi") or "") if isinstance(p_data, dict) else ""
        dispositor = SIGN_LORDS.get(rashi, "")
        if dispositor:
            disp_str = _planet_strength(dispositor, natal)
            if disp_str >= 60:
                score += 0.5
                quality_factors.append(f"{maha_planet}'s dispositor {dispositor} is strong ({round(disp_str)}%) — supports career results")
            elif disp_str < 35:
                score -= 0.25
                quality_factors.append(f"{maha_planet}'s dispositor {dispositor} is weak — muted career results")

    # ── Antardasha planet relevance ──
    if antar_planet == h10_lord:
        score += 1.0
        quality_factors.append(f"{antar_planet} sub-period is 10th lord — career sub-period active")
    elif antar_planet in _CAREER_SIGNIFICATORS:
        score += 0.5
        quality_factors.append(f"{antar_planet} sub-period is a career indicator planet")

    # Afflicted MD lord?
    if maha_planet and maha_planet not in ("Rahu", "Ketu") and is_afflicted_active(maha_planet, natal):
        score -= 0.5
        quality_factors.append(f"{maha_planet} is negatively affected — obstacles in career period")

    # ── BAV (Bhinnashtakavarga) of MD lord in H10 sign ──
    # Per-planet bindu count in the 10th house sign gives granular
    # insight into how strongly this planet's dasha activates career.
    if maha_planet and maha_planet not in ("Rahu", "Ketu"):
        try:
            av_data = natal.get("ashtakavarga") or {}
            bav = av_data.get("BAV") or {}
            sav_list = av_data.get("SAV") or []
            h10_sign_name = _sign_of_house(10, natal)
            h10_sign_idx = SIGN_INDEX.get(h10_sign_name)
            if h10_sign_idx is not None and maha_planet in bav:
                md_bav_in_h10 = bav[maha_planet][h10_sign_idx]
                details["md_bav_in_h10"] = md_bav_in_h10
                if md_bav_in_h10 >= 5:
                    score += 0.5
                    quality_factors.append(
                        f"{maha_planet} has {md_bav_in_h10} ashtakavarga strength points in H10 sign — strong career activation"
                    )
                elif md_bav_in_h10 <= 2:
                    score -= 0.25
                    quality_factors.append(
                        f"{maha_planet} has only {md_bav_in_h10} ashtakavarga strength points in H10 sign — weak career signal"
                    )
        except Exception:
            pass

    # ── Determine quality label ──
    if score >= 4.0:
        career_quality = "Highly Favorable"
    elif score >= 3.0:
        career_quality = "Favorable"
    elif score >= 2.0:
        career_quality = "Neutral"
    elif score >= 1.0:
        career_quality = "Mildly Challenging"
    else:
        career_quality = "Challenging"

    details["quality"] = career_quality
    details["reason"] = "; ".join(quality_factors) if quality_factors else "No strong career activation in current period"

    score = max(0, min(_MAX_DASHA, score))
    return score, details


# ---------------------------------------------------------------------------
# BUSINESS vs. SERVICE Scorer (independent verdict)
# ---------------------------------------------------------------------------

def _score_business_vs_service(natal: dict, d10: dict) -> Dict[str, Any]:
    """Differential scoring: does the chart favour business or service?

    Returns verdict, confidence, individual scores, and key reasoning factors.

    Business indicators:
      - Strong 7th lord (partnerships/trade)
      - Mercury is Amatyakaraka or strong in H7/H10
      - Rahu in H1/H7/H10 (unconventional, entrepreneurial)
      - Mars in kendra own/exalted (initiative, enterprise)
      - 7th house SAV > 6th house SAV
      - Jupiter strong (finance, consulting)
      - Venus in kendra (creative enterprise)

    Service indicators:
      - Saturn in kendra or 10th lord or aspecting H10
      - Sun in H10 or as 10th lord (government/institutional)
      - Strong 6th house / 6th lord (service, competition)
      - Moon as Amatyakaraka (public service, nurturing)
      - Saturn aspects 10th house
      - 6th house SAV > 7th house SAV
    """
    biz_score = 0.0
    svc_score = 0.0
    factors: List[str] = []

    h10_lord = _lord_of_house(10, natal)
    h6_lord = _lord_of_house(6, natal)
    h7_lord = _lord_of_house(7, natal)
    h6_sav = _house_sav(6, natal)
    h7_sav = _house_sav(7, natal)
    h10_sav = _house_sav(10, natal)

    amk = _get_amatyakaraka(natal)
    amk_planet = amk.get("planet", "")

    saturn_house = _get_house_no("Saturn", natal)
    sun_house = _get_house_no("Sun", natal)
    merc_house = _get_house_no("Mercury", natal)
    mars_house = _get_house_no("Mars", natal)
    rahu_house = _get_house_no("Rahu", natal)
    jupiter_house = _get_house_no("Jupiter", natal)
    venus_house = _get_house_no("Venus", natal)

    # ── Business Indicators ──

    # 7th lord strength (partnerships/trade)
    h7_lord_str = _planet_strength(h7_lord, natal)
    if h7_lord_str >= 60:
        biz_score += 10
        factors.append(f"Strong 7th lord ({h7_lord}) favours business partnerships")
    elif h7_lord_str >= 40:
        biz_score += 5

    # Mercury as Amatyakaraka or in commerce houses
    if amk_planet == "Mercury":
        biz_score += 12
        factors.append("Mercury as Amatyakaraka (career indicator planet) — strong business/commerce inclination")
    if merc_house in (7, 10, 11):
        biz_score += 6
        factors.append(f"Mercury in H{merc_house} — commercial/trade aptitude")

    # Rahu in 1/7/10 — entrepreneurial, unconventional
    if rahu_house in (1, 7, 10):
        biz_score += 8
        factors.append(f"Rahu in H{rahu_house} — entrepreneurial, risk-taking nature")

    # Mars in kendra with strength — initiative, enterprise
    mars_str = _planet_strength("Mars", natal)
    mars_dig = _get_dignity_label("Mars", natal)
    if mars_house in KENDRA and mars_str >= 55:
        biz_score += 6
        factors.append(f"Strong Mars in angular house H{mars_house} — initiative and enterprise")
    if "own" in mars_dig.lower() or "exalted" in mars_dig.lower():
        biz_score += 3

    # 7th house SAV > 6th house SAV
    if h7_sav > h6_sav and h7_sav >= _SAV_GOOD:
        biz_score += 5
        factors.append(f"H7 combined strength ({h7_sav}) > H6 combined strength ({h6_sav}) — trade over service")

    # Jupiter strong — finance, consulting (can be business)
    jupiter_str = _planet_strength("Jupiter", natal)
    if jupiter_house in (1, 2, 5, 9, 11) and jupiter_str >= 55:
        biz_score += 4
        factors.append("Strong Jupiter in wealth/fortunate house — finance/consulting potential")

    # Venus in kendra — creative enterprise
    if venus_house in KENDRA:
        venus_str = _planet_strength("Venus", natal)
        if venus_str >= 50:
            biz_score += 4
            factors.append("Venus in angular house — creative/luxury business potential")

    # ── Service Indicators ──

    # Saturn as 10th lord or in 10th
    if h10_lord == "Saturn":
        svc_score += 12
        factors.append("Saturn is 10th lord — natural service/structured career orientation")
    if saturn_house == 10:
        svc_score += 8
        factors.append("Saturn in 10th house — disciplined service career")
    elif saturn_house in (1, 6, 7):
        svc_score += 5
        factors.append(f"Saturn in H{saturn_house} — service/discipline emphasis")

    # Sun as 10th lord or in 10th — government/institutional
    if h10_lord == "Sun":
        svc_score += 10
        factors.append("Sun is 10th lord — government/administrative career")
    if sun_house == 10:
        svc_score += 8
        factors.append("Sun in 10th — authority in institutional/service role")

    # Strong 6th house / 6th lord
    h6_lord_str = _planet_strength(h6_lord, natal)
    if h6_sav >= _SAV_STRONG:
        svc_score += 6
        factors.append(f"Strong 6th house (combined strength={h6_sav}) — competitive service aptitude")
    elif h6_sav >= _SAV_GOOD:
        svc_score += 3

    if h6_lord_str >= 60:
        svc_score += 4
        factors.append(f"Strong 6th lord ({h6_lord}) — service sector strength")

    # Moon as Amatyakaraka — public service, nurturing
    if amk_planet == "Moon":
        svc_score += 10
        factors.append("Moon as Amatyakaraka (career indicator planet) — public service/nurturing career")

    # Saturn aspects on H10 (via drishti)
    sat_aspects = get_received_aspects("Saturn", natal.get("planets", {}))
    # Saturn has special aspects on 3rd, 7th, 10th from itself
    if saturn_house:
        h10_from_sat = ((10 - saturn_house) % 12)
        if h10_from_sat == 0:
            h10_from_sat = 12
        if h10_from_sat in (3, 7, 10):
            svc_score += 5
            factors.append("Saturn influences 10th house — structured/service career")

    # 6th house SAV > 7th
    if h6_sav > h7_sav and h6_sav >= _SAV_GOOD:
        svc_score += 5
        factors.append(f"H6 combined strength ({h6_sav}) > H7 combined strength ({h7_sav}) — service over trade")

    # ── D10 contribution ──
    if d10 and d10.get("strengths"):
        d10_merc_str = safe_get(d10, "strengths", "Mercury", "strength", default=0)
        d10_sat_str = safe_get(d10, "strengths", "Saturn", "strength", default=0)
        try:
            d10_merc_str = float(d10_merc_str)
            d10_sat_str = float(d10_sat_str)
        except (TypeError, ValueError):
            d10_merc_str = 0.0
            d10_sat_str = 0.0

        if d10_merc_str > d10_sat_str + 15:
            biz_score += 5
            factors.append("D10 (career divisional chart) Mercury stronger than Saturn — business confirmation")
        elif d10_sat_str > d10_merc_str + 15:
            svc_score += 5
            factors.append("D10 (career divisional chart) Saturn stronger than Mercury — service confirmation")

    # ── Compute verdict ──
    diff = biz_score - svc_score
    if diff > 25:
        verdict = "Strong Business Orientation"
        confidence = "High"
    elif diff > 10:
        verdict = "Business Leaning"
        confidence = "Moderate"
    elif diff > -10:
        verdict = "Both Business & Service Possible"
        confidence = "Low"
    elif diff > -25:
        verdict = "Service Leaning"
        confidence = "Moderate"
    else:
        verdict = "Strong Service Orientation"
        confidence = "High"

    # Tie-breaker by Amatyakaraka identity
    if abs(diff) <= 10 and amk_planet:
        if amk_planet in ("Mercury", "Venus", "Rahu"):
            verdict = "Business Leaning (Amatyakaraka tie-break)"
            confidence = "Moderate"
            factors.append(f"Amatyakaraka (career indicator planet) {amk_planet} breaks tie towards business")
        elif amk_planet in ("Saturn", "Sun", "Moon"):
            verdict = "Service Leaning (Amatyakaraka tie-break)"
            confidence = "Moderate"
            factors.append(f"Amatyakaraka (career indicator planet) {amk_planet} breaks tie towards service")

    return {
        "verdict": verdict,
        "confidence": confidence,
        "business_score": round(biz_score, 1),
        "service_score": round(svc_score, 1),
        "differential": round(diff, 1),
        "key_factors": factors,
    }


# ---------------------------------------------------------------------------
# Profession domain inference
# ---------------------------------------------------------------------------

def _infer_profession_domains(natal: dict, d10: dict) -> List[str]:
    """Infer likely profession domains from D1 and D10."""
    domains: Dict[str, float] = {}

    def _add(domain: str, weight: float = 1.0):
        domains[domain] = domains.get(domain, 0) + weight

    # From 10th lord planet
    h10_lord = _lord_of_house(10, natal)
    for d in _PLANET_DOMAINS.get(h10_lord, []):
        _add(d, 2.0)

    # From 10th house sign
    h10_sign = _sign_of_house(10, natal)
    for d in _SIGN_DOMAINS.get(h10_sign, []):
        _add(d, 1.5)

    # From Amatyakaraka planet
    amk = _get_amatyakaraka(natal)
    amk_planet = amk.get("planet", "")
    if amk_planet:
        for d in _PLANET_DOMAINS.get(amk_planet, []):
            _add(d, 1.5)

    # From planets in 10th house
    h10_planets = get_planets_in_house(10, natal.get("houses", {}))
    for p in h10_planets:
        for d in _PLANET_DOMAINS.get(p, []):
            _add(d, 1.0)

    # From strong/exalted planets aspecting 10th house — their domains become relevant
    h10_data = natal.get("houses", {}).get("H10", {})
    h10_drishti = h10_data.get("drishti_incoming") or []
    for drst in h10_drishti:
        if not isinstance(drst, dict):
            continue
        ap = drst.get("from_planet", "")
        if ap:
            p_data = (natal.get("planets") or {}).get(ap) or {}
            # Planets aspecting H10 contribute domains (weight by strength)
            p_str = float(((natal.get("strengths") or {}).get(ap) or {}).get("strength", 0))
            if p_str >= 60 or (isinstance(p_data, dict) and p_data.get("is_exalted")):
                w = 1.5 if (isinstance(p_data, dict) and p_data.get("is_exalted")) else 0.75
                for d in _PLANET_DOMAINS.get(ap, []):
                    _add(d, w)

    # Exalted/strong planets always contribute their domains (even if not 10th-related)
    for planet_name in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        p_data = (natal.get("planets") or {}).get(planet_name) or {}
        if isinstance(p_data, dict) and p_data.get("is_exalted"):
            for d in _PLANET_DOMAINS.get(planet_name, []):
                _add(d, 1.0)  # exalted planets always influence career domains

    # D10 lagna sign contribution
    if d10 and d10.get("houses"):
        d10_h1 = d10["houses"].get("H1", {})
        d10_lagna_sign = d10_h1.get("sign") or d10_h1.get("rashi") or ""
        for d in _SIGN_DOMAINS.get(d10_lagna_sign, []):
            _add(d, 1.0)

    # D10 10th sign contribution
    if d10 and d10.get("houses"):
        d10_h10 = d10["houses"].get("H10", {})
        d10_h10_sign = d10_h10.get("sign") or d10_h10.get("rashi") or ""
        for d in _SIGN_DOMAINS.get(d10_h10_sign, []):
            _add(d, 1.0)

    # Karakamsa Lagna — Atmakaraka's D9 sign (BPHS Ch.33)
    # The sign where AK sits in Navamsa reveals the soul's career direction.
    _KARAKAMSA_DOMAINS: Dict[str, List[str]] = {
        "Aries":       ["Military", "Engineering", "Sports", "Surgery", "Firefighting"],
        "Taurus":      ["Arts", "Fashion", "Luxury Goods", "Finance", "Agriculture"],
        "Gemini":      ["Writing", "Commerce", "IT/Technology", "Teaching", "Media"],
        "Cancer":       ["Nursing", "Hospitality", "Public Relations", "Social Work", "Shipping"],
        "Leo":         ["Government", "Politics", "Administration", "Leadership", "Entertainment"],
        "Virgo":       ["Accounting", "Data Analytics", "Medicine", "Research", "Mathematics"],
        "Libra":       ["Law", "Diplomacy", "Arts", "Fashion", "Consulting"],
        "Scorpio":     ["Research", "Occult Sciences", "Medicine", "Investigation", "Insurance"],
        "Sagittarius": ["Teaching", "Religion", "Law", "Finance", "Consulting"],
        "Capricorn":   ["Manufacturing", "Construction", "Mining", "Government", "Administration"],
        "Aquarius":    ["Technology", "Aviation", "Research", "Social Reform", "Unconventional Fields"],
        "Pisces":      ["Spirituality", "Hospitality", "Shipping", "Medicine", "Arts"],
    }
    try:
        karakas = natal.get("karakas") or {}
        ak = karakas.get("Atmakaraka") or {}
        ak_planet = ak.get("planet", "") if isinstance(ak, dict) else ""
        if ak_planet:
            # Get AK's D9 sign from d9 data or compute from longitude
            d9_data = natal.get("d9") or {}
            d9_planets = d9_data.get("planets") or {}
            ak_d9 = d9_planets.get(ak_planet) or {}
            karakamsa_sign = ak_d9.get("rashi") or ak_d9.get("sign") or ""
            if not karakamsa_sign:
                # Fallback: compute Navamsa sign from longitude
                ak_p = (natal.get("planets") or {}).get(ak_planet) or {}
                ak_lon = float(ak_p.get("longitude") or 0)
                if ak_lon > 0:
                    pada = int((ak_lon % 30) / 3.3333333) % 9
                    sign_idx = int(ak_lon / 30)
                    # Navamsa starting sign by element
                    element = sign_idx % 4
                    nav_start = [0, 3, 6, 9][element]  # Fire=Aries, Earth=Cap, Air=Libra, Water=Cancer
                    nav_idx  = (nav_start + pada) % 12
                    karakamsa_sign = ZODIAC_SIGNS[nav_idx]
            if karakamsa_sign and karakamsa_sign in _KARAKAMSA_DOMAINS:
                for kd in _KARAKAMSA_DOMAINS[karakamsa_sign]:
                    _add(kd, 1.5)
    except Exception:
        pass

    # Sort by weight and return top domains
    sorted_domains = sorted(domains.items(), key=lambda x: x[1], reverse=True)

    # Exalted Mercury boost: if Mercury is exalted, weight its analytical domains higher
    merc_data = safe_get(natal, "planets", "Mercury", default={})
    if isinstance(merc_data, dict) and merc_data.get("is_exalted"):
        for d_name in ("Mathematics", "Data Analytics", "Accounting", "Analysis"):
            if d_name in domains:
                domains[d_name] = domains.get(d_name, 0) + 2.0
        sorted_domains = sorted(domains.items(), key=lambda x: x[1], reverse=True)

    return [d for d, _ in sorted_domains[:8]]


# ---------------------------------------------------------------------------
# Career Archetype Classifier
# ---------------------------------------------------------------------------

_ARCHETYPE_LATE_BLOOMER = "Late Bloomer — Parakrama Yoga (effort-through-obstacles combination)"
_ARCHETYPE_BORN_ACHIEVER = "Born Achiever — Rajayoga Prapta (attained powerful success combination)"
_ARCHETYPE_HIDDEN_POWERS = "Hidden Powers — Viparita Dharma (hidden-strength through adversity)"
_ARCHETYPE_SUSTAINED_CLIMBER = "Sustained Climber — Growth House Pattern"
_ARCHETYPE_WARRIOR = "Warrior Achiever — Ruchaka Yoga (Mars exceptional power)"
_ARCHETYPE_INTELLECTUAL = "Intellectual Leader — Mercury-Jupiter (Budha-Brihaspati)"
_ARCHETYPE_PUBLIC_SERVANT = "Public Figure — Mass Appeal"
_ARCHETYPE_BALANCED = "Balanced Path — Standard Destiny"


def _classify_career_archetype(
    natal: dict,
    d1_details: Dict[str, Any],
    overall_score: float,
) -> Dict[str, Any]:
    """Classify the career archetype based on natal yoga configuration.

    Returns a dict with:
      archetype:    str  — named pattern (one of _ARCHETYPE_* constants)
      tag:          str  — short 3-word tag ("Late Bloomer", "Born Achiever" etc.)
      explanation:  str  — 2-3 sentence human explanation of what this means
      key_signals:  list — bullet points of the yogas/placements that drive this
      score_context: str — calibration note explaining what the score means for this archetype
    """
    yogas_det = d1_details.get("career_yogas", {})
    inline_yogas = yogas_det.get("inline_yogas", [])
    inline_names = [y.get("name", "").lower() for y in inline_yogas]

    nbr_count       = sum(1 for n in inline_names if "neecha_bhanga" in n)
    viparita_count  = sum(1 for n in inline_names if "viparita_raja" in n)
    yoga_karaka_ct  = sum(1 for n in inline_names if "yoga_karaka" in n)
    pmp_count       = yogas_det.get("pancha_mahapurusha_count", 0)
    raja_count      = yogas_det.get("raja_yoga_count", 0)
    ruchaka_found   = any("ruchaka" in n for n in inline_names)
    bhadra_found    = d1_details.get("mercury", {}).get("bhadra_yoga", False)
    hamsa_found     = any("hamsa" in n for n in inline_names)

    # Count upachaya planets
    upachaya_planets = [
        p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
        if _get_house_no(p, natal) in UPACHAYA
    ]

    # 12th/8th house cluster (hidden powers)
    dusthana_cluster = sum(
        1 for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
        if _get_house_no(p, natal) in (8, 12)
    )

    # 10th lord dignity
    h10_lord = _lord_of_house(10, natal)
    h10_lord_dig = _get_dignity_label(h10_lord, natal).lower()
    sun_house = _get_house_no("Sun", natal)
    moon_house = _get_house_no("Moon", natal)
    jupiter_house = _get_house_no("Jupiter", natal)

    # Gajakesari check from inline yogas
    gaja_found = any("gajakesari" in n for n in inline_names)

    key_signals: List[str] = []
    archetype = _ARCHETYPE_BALANCED
    tag = "Balanced Path"
    explanation = ""
    score_context = ""

    # ── Priority 1: Born Achiever ─────────────────────────────────────────────
    # 10th lord exalted, or Sun/Jupiter/Venus in own kendra, or multiple PMPs,
    # and high overall score
    if (("exalted" in h10_lord_dig or "own" in h10_lord_dig or "mooltrikona" in h10_lord_dig)
            and sun_house == 10 or overall_score >= 65 and pmp_count >= 2):
        archetype = _ARCHETYPE_BORN_ACHIEVER
        tag = "Born Achiever"
        explanation = (
            "This chart has strong natal gifts — key planets are well-placed from birth, "
            "not requiring extraordinary struggle to express career success. "
            "The person shows talent and recognizable capability early in life, and career "
            "advancement tends to come through merit, visibility, and the right opportunities. "
        )
        score_context = (
            f"A score of {round(overall_score, 1)} reflects genuine natal strength. "
            "Born Achiever charts deliver results earlier and more consistently than "
            "average-to-challenging charts — the high score is an accurate reflection "
            "of natural career gifts."
        )
        if "exalted" in h10_lord_dig:
            key_signals.append(f"10th lord {h10_lord} is at peak strength (exalted) — peak natal career power")
        if pmp_count >= 2:
            key_signals.append(f"{pmp_count} Pancha Mahapurusha Yogas (exceptional planetary power patterns) — rare combination of planetary power")
        if sun_house == 10:
            key_signals.append("Sun in 10th with directional strength (Dig Bala) — natural authority and leadership from birth")

    # ── Priority 2: Late Bloomer — Parakrama ─────────────────────────────────
    # NBR + Yoga Karaka OR Viparita RY + score below 60 + key planets in dusthana
    elif (nbr_count >= 1 or yoga_karaka_ct >= 1) and (viparita_count >= 1 or dusthana_cluster >= 2):
        archetype = _ARCHETYPE_LATE_BLOOMER
        tag = "Late Bloomer"
        explanation = (
            "This is a Parakrama (effort-through-obstacles) chart. The apparent weaknesses "
            "in the chart — debilitated planets, placements in the 8th or 12th house — are "
            "actually the source of power, not the obstacle to it. "
            "Neech Bhanga Rajayoga (cancelled weakness) converts weakness into extraordinary drive; "
            "Viparita Raja Yoga (hidden-strength success combination) converts difficult house energy into career ascendancy. "
            "The person rises steeply but late, typically peaking in their second half of life."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} in a Late Bloomer chart does NOT mean "
            "a mediocre career — it means the path to success requires sustained effort "
            "and comes with a longer build-up phase. Many historically exceptional careers "
            "score in the 40–55 range. The yogas in this chart override the raw score "
            "and deliver exceptional results when triggered by the right dasha period."
        )
        if nbr_count:
            key_signals.append(f"Neech Bhanga Rajayoga (cancelled weakness) ({nbr_count}x) — weakness converted to royal power")
        if yoga_karaka_ct:
            key_signals.append("Yogakaraka (most beneficial planet) present — single planet rules both angular house and fortunate house, "
                                "the most powerful single-planet support for this chart")
        if viparita_count:
            key_signals.append(f"Viparita Raja Yoga (hidden-strength success combination) ({viparita_count}x) — difficult house lords flourishing "
                                "in their own houses bring rise through hidden forces")
        if dusthana_cluster >= 2:
            key_signals.append(f"{dusthana_cluster} planets in 8th/12th — power accumulates in the "
                                "invisible realm before manifesting publicly")

    # ── Priority 3: Hidden Powers — Viparita Dharma ──────────────────────────
    elif viparita_count >= 2 or (viparita_count >= 1 and dusthana_cluster >= 3):
        archetype = _ARCHETYPE_HIDDEN_POWERS
        tag = "Hidden Powers"
        explanation = (
            "The chart's power source is deliberately hidden. Multiple Viparita Raja Yogas "
            "indicate a native whose career strength flows from mastery of challenging "
            "circumstances — loss, opposition, isolation, or working behind the scenes. "
            "When these yogas activate (usually in the planetary period of the difficult house lord), "
            "the person achieves results that surprise everyone, including themselves."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} understates this chart's potential. "
            "Hidden Powers charts consistently outperform their raw scores because "
            "their key yogas (Viparita Raja) only fully activate during specific dasha periods "
            "— they are time-locked rather than continuously visible."
        )
        for n, label, h in [(viparita_count, "Viparita Raja Yoga", "H8/H12")]:
            if n:
                key_signals.append(f"{n}× Viparita Raja Yoga (hidden-strength success combination) — mastery of {h} forces")
        if dusthana_cluster:
            key_signals.append(f"{dusthana_cluster} planets in difficult houses (6th, 8th, 12th) — power hidden in plain sight")

    # ── Priority 4: Warrior Achiever ─────────────────────────────────────────
    elif ruchaka_found or (
        _get_house_no("Mars", natal) in KENDRA
        and "own" in _get_dignity_label("Mars", natal).lower()
    ):
        archetype = _ARCHETYPE_WARRIOR
        tag = "Warrior Achiever"
        explanation = (
            "Ruchaka Yoga (Pancha Mahapurusha — exceptional planetary power pattern) gives exceptional Mars energy: "
            "courage, decisiveness, physical vitality, and competitive drive. "
            "The person achieves through direct action, competition, and the ability "
            "to overcome obstacles by force of will. Best suited for fields requiring "
            "leadership, initiative, and the willingness to fight for results."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} with Ruchaka Yoga means the raw numerical "
            "strength is backed by one of the most powerful Pancha Mahapurusha Yogas (exceptional planetary power patterns) — "
            "Mars in its own/peak-strength sign in an angular house. The planetary period of Mars will be a "
            "transformative career-defining period regardless of the baseline score."
        )
        key_signals.append("Ruchaka Yoga (exceptional Mars power) — Mars in angular house in own/peak-strength sign: warrior-king energy")

    # ── Priority 5: Intellectual Leader ──────────────────────────────────────
    elif bhadra_found or hamsa_found or (
        _get_house_no("Mercury", natal) in (1, 4, 7, 10)
        and "exalted" in _get_dignity_label("Mercury", natal).lower()
    ):
        archetype = _ARCHETYPE_INTELLECTUAL
        tag = "Intellectual Leader"
        explanation = (
            "Bhadra or Hamsa Yoga (Pancha Mahapurusha — exceptional planetary power pattern) places Mercury or Jupiter in an angular house "
            "in their own or peak-strength sign — one of the classical markers of exceptional "
            "intelligence, scholarship, and professional achievement through knowledge. "
            "The person rises through expertise, communication mastery, teaching, finance, "
            "or intellectual domains rather than through brute-force ambition."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} anchored by Bhadra/Hamsa Yoga reflects a "
            "chart where mental excellence is the primary career weapon. Intellectual Leaders "
            "often achieve more than their planetary raw scores suggest because their domain "
            "expertise becomes recognized progressively over time."
        )
        if bhadra_found:
            key_signals.append("Bhadra Yoga (Mercury exceptional power) — Mercury in angular house in own/peak-strength sign: master of knowledge and communication")
        if hamsa_found:
            key_signals.append("Hamsa Yoga (Jupiter exceptional power) — Jupiter in angular house in own/peak-strength sign: wisdom and spiritual authority in career")

    # ── Priority 6: Public Figure ─────────────────────────────────────────────
    elif gaja_found and (moon_house in (1, 4, 7, 10) or jupiter_house in (1, 4, 7, 10)):
        archetype = _ARCHETYPE_PUBLIC_SERVANT
        tag = "Public Figure"
        explanation = (
            "Gajakesari Yoga (Jupiter in angular house from Moon) is the classic yoga for public "
            "recognition, fame, and mass appeal. This person's career naturally involves "
            "large numbers of people — whether as a public figure, leader, educator, or "
            "institutional head. The Moon-Jupiter combination gives emotional intelligence "
            "and the ability to command public trust."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} with Gajakesari Yoga indicates a chart "
            "whose public impact exceeds what the numerical score alone suggests. "
            "Career visibility and mass-scale recognition are a natural feature of this pattern."
        )
        key_signals.append("Gajakesari Yoga (Jupiter-Moon wisdom combination) — Jupiter in angular house from Moon: fame, wisdom, public recognition")

    # ── Priority 7: Sustained Climber ────────────────────────────────────────
    elif len(upachaya_planets) >= 3:
        archetype = _ARCHETYPE_SUSTAINED_CLIMBER
        tag = "Sustained Climber"
        explanation = (
            "With multiple planets in growth houses (3rd, 6th, 10th, 11th), this chart follows "
            "the growth house pattern — career strength accumulates progressively with age. "
            "There is no single dramatic breakthrough; instead, sustained effort across "
            "years compound into outstanding results. "
            "Success after 40 typically surpasses what was achieved before 40."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} in a Sustained Climber chart is a "
            "reliable baseline — the actual career trajectory is likely to exceed this "
            "score as growth-house planets gain strength over the person's lifespan. "
            "Evaluate this chart again at age 45+ for the full picture."
        )
        key_signals.append(f"{len(upachaya_planets)} planets in growth houses (3rd,6th,10th,11th) "
                           f"({', '.join(upachaya_planets)}) — progressive career growth")

    # ── Default: Balanced Path ────────────────────────────────────────────────
    else:
        archetype = _ARCHETYPE_BALANCED
        tag = "Balanced Path"
        explanation = (
            "This chart has a balanced career profile without a single dominant yoga "
            "driving a specific pattern. Career success is achievable through consistent "
            "effort, taking advantage of favorable planetary periods, and choosing fields "
            "aligned with the strongest planets in the chart."
        )
        score_context = (
            f"A score of {round(overall_score, 1)} is a direct reflection of the chart's "
            "natal career strength — approximately proportional to real-world career ease. "
            "Focus on optimizing the timing (favorable planetary periods) and domains listed."
        )

    return {
        "archetype": archetype,
        "tag": tag,
        "explanation": explanation,
        "key_signals": key_signals,
        "score_context": score_context,
    }


# ---------------------------------------------------------------------------
# Peak Career Period Analyzer
# ---------------------------------------------------------------------------

def _build_peak_period(
    natal: dict,
    d1_details: Dict[str, Any],
) -> Dict[str, Any]:
    """Identify the peak career dasha windows and breakthrough conditions.

    Looks at the vimshottari mahadasha sequence to find the nearest upcoming
    mahadasha of a career-positive planet (Yoga Karaka, exalted 10th lord, AMK).

    Returns:
      career_planets:       list — the planet(s) identified as career triggers
      peak_windows:         list — dicts {planet, start, end, reason}
      upcoming_peak:        dict — nearest future career-positive mahadasha
      breakthrough_conditions: list — what needs to be true for career to peak
    """
    yogas_det = d1_details.get("career_yogas", {})
    inline_yogas = yogas_det.get("inline_yogas", [])
    inline_names_map = {y.get("name", "").lower(): y for y in inline_yogas}

    h10_lord = _lord_of_house(10, natal)
    amk_planet = _get_amatyakaraka(natal).get("planet", "")

    # Identify career-positive planets in priority order
    career_triggers: List[Dict[str, str]] = []

    # Yoga Karaka (single planet ruling kendra + trine) — top priority
    for iy in inline_yogas:
        if "yoga_karaka" in iy.get("name", "").lower():
            yk_planet = iy.get("name", "").replace("Yoga_Karaka_", "").strip()
            if yk_planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
                career_triggers.append({
                    "planet": yk_planet,
                    "reason": "Yogakaraka (most beneficial planet) — rules both angular house and fortunate house; most powerful single-planet activation",
                    "priority": "primary",
                })

    # Exalted 10th lord
    h10_lord_dig = _get_dignity_label(h10_lord, natal).lower()
    if "exalted" in h10_lord_dig or "own" in h10_lord_dig:
        if not any(t["planet"] == h10_lord for t in career_triggers):
            career_triggers.append({
                "planet": h10_lord,
                "reason": f"10th lord {h10_lord} in {h10_lord_dig.title()} sign — career house ruler at full strength",
                "priority": "primary",
            })

    # NBR planets (converted debilitation)
    for iy in inline_yogas:
        if "neecha_bhanga" in iy.get("name", "").lower():
            nbr_planet = iy.get("name", "").replace("Neecha_Bhanga_Rajayoga_", "").strip()
            if nbr_planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
                if not any(t["planet"] == nbr_planet for t in career_triggers):
                    career_triggers.append({
                        "planet": nbr_planet,
                        "reason": f"{nbr_planet} Neech Bhanga Rajayoga (cancelled weakness) — planetary period converts apparent weakness into career surge",
                        "priority": "secondary",
                    })

    # Amatyakaraka if in kendra/trine
    if amk_planet and not any(t["planet"] == amk_planet for t in career_triggers):
        amk_h = _get_house_no(amk_planet, natal)
        if amk_h in (KENDRA | TRIKONA) or amk_h == 11:
            career_triggers.append({
                "planet": amk_planet,
                "reason": f"Amatyakaraka (career indicator planet) {amk_planet} in H{amk_h} — Jaimini career indicator in power position",
                "priority": "secondary",
            })

    # Viparita Raja Yoga planets (dusthana lords)
    for h_d in [6, 8, 12]:
        for iy in inline_yogas:
            iy_name = iy.get("name", "").lower()
            if "viparita" in iy_name:
                # Extract the lord from the description
                desc = iy.get("desc", "")
                for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
                    if p in desc and not any(t["planet"] == p for t in career_triggers):
                        career_triggers.append({
                            "planet": p,
                            "reason": f"Viparita Raja Yoga (hidden-strength success combination) lord ({p}) — planetary period activates rise through mastery of obstacles",
                            "priority": "secondary",
                        })
                        break

    # Scan vimshottari for upcoming windows of career-trigger planets
    vim = natal.get("vimshottari") or {}
    mahadasha_list = vim.get("mahadasha", []) if isinstance(vim, dict) else []

    today = _date_type.today()
    peak_windows: List[Dict[str, Any]] = []
    upcoming_peak: Optional[Dict[str, Any]] = None

    trigger_planets = {t["planet"] for t in career_triggers}
    trigger_map = {t["planet"]: t for t in career_triggers}

    def _best_antar(antardashas, maha_planet):
        """Pick best antardasha within a mahadasha for career peak.
        Priority: (1) same planet as maha, (2) another career trigger, (3) earliest upcoming.
        """
        best = None
        best_score = -1
        for ad in (antardashas or []):
            if not isinstance(ad, dict):
                continue
            try:
                as_ = _date_type.fromisoformat(str(ad["start"])[:10])
                ae_ = _date_type.fromisoformat(str(ad["end"])[:10])
            except Exception:
                continue
            if ae_ < today:
                continue  # already past
            apl = ad.get("planet", "")
            sc = 0
            if apl == maha_planet:      sc += 3   # same planet (e.g. Jupiter/Jupiter)
            elif apl in trigger_planets: sc += 2   # another career trigger
            if as_ <= today <= ae_:     sc += 1   # currently active
            # tiebreak: prefer earlier
            if sc > best_score or (sc == best_score and best and as_ < _date_type.fromisoformat(best["start"])):
                best_score = sc
                best = {"planet": apl, "start": str(as_), "end": str(ae_)}
        return best

    for md in mahadasha_list:
        if not isinstance(md, dict):
            continue
        planet = md.get("planet", "")
        if planet not in trigger_planets:
            continue
        try:
            md_start = _date_type.fromisoformat(str(md["start"])[:10])
            md_end   = _date_type.fromisoformat(str(md["end"])[:10])
        except Exception:
            continue

        # is this period current or upcoming?
        if md_end < today:
            continue  # already passed

        # Drill into antardasha for a sharper window
        best_antar = _best_antar(md.get("antardasha") or [], planet)

        peak_start = best_antar["start"] if best_antar else str(md_start)
        peak_end   = best_antar["end"]   if best_antar else str(md_end)
        peak_antar = best_antar["planet"] if best_antar else None
        peak_is_active = (
            _date_type.fromisoformat(peak_start) <= today <= _date_type.fromisoformat(peak_end)
        )

        window = {
            "planet": planet,
            "antardasha": peak_antar,
            "start": peak_start,
            "end":   peak_end,
            "mahadasha_span": {"start": str(md_start), "end": str(md_end)},
            "is_active": peak_is_active,
            "reason": trigger_map[planet]["reason"],
            "priority": trigger_map[planet]["priority"],
        }
        peak_windows.append(window)
        if upcoming_peak is None:
            upcoming_peak = window

    # Breakthrough conditions — what needs to align for the best results
    breakthrough_conditions: List[str] = []
    if upcoming_peak:
        p = upcoming_peak["planet"]
        p_antar = upcoming_peak.get("antardasha")
        p_house = _get_house_no(p, natal)
        p_dig = _get_dignity_label(p, natal).lower()
        dasha_label = (
            f"{p}/{p_antar} major period/sub-period" if p_antar and p_antar != p
            else f"{p}/{p} (own sub-period)" if p_antar == p
            else f"{p} major planetary period"
        )
        if upcoming_peak["is_active"]:
            breakthrough_conditions.append(
                f"You are currently IN the {dasha_label} — this is an active peak window for career"
            )
        else:
            breakthrough_conditions.append(
                f"Career peak window: {dasha_label} "
                f"({upcoming_peak['start'][:7]} to {upcoming_peak['end'][:7]}). "
                f"Prepare 2-3 years in advance."
            )
        if "yoga_karaka" in trigger_map.get(p, {}).get("reason", "").lower():
            breakthrough_conditions.append(
                f"As Yogakaraka (most beneficial planet), {p}'s planetary period doesn't just improve career — it transforms it. "
                "Expect promotions, public recognition, or major position changes during this period."
            )
        if p_house in (11,):
            breakthrough_conditions.append(
                f"{p} in H11 during its own planetary period = income multiplication, large networks, mass-scale achievement"
            )
        if "neecha_bhanga" in trigger_map.get(p, {}).get("reason", "").lower():
            breakthrough_conditions.append(
                f"During {p} major planetary period, the Neech Bhanga (cancelled weakness) energy fully activates — what looked like a "
                "weakness in youth becomes the defining strength of the career"
            )

    return {
        "career_trigger_planets": [t["planet"] for t in career_triggers],
        "peak_windows": peak_windows,
        "upcoming_peak": upcoming_peak,
        "breakthrough_conditions": breakthrough_conditions,
    }


# ---------------------------------------------------------------------------
# Narrative Builder
# ---------------------------------------------------------------------------

def _build_narrative(
    overall_score: float,
    d1_details: Dict[str, Any],
    d10_details: Dict[str, Any],
    bvs: Dict[str, Any],
    dasha_details: Dict[str, Any],
    profession_domains: List[str],
    archetype_data: Optional[Dict[str, Any]] = None,
    peak_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build human-readable career narrative from scored components."""
    strengths: List[str] = []
    challenges: List[str] = []
    remedies_hint: List[str] = []

    # --- Strengths ---
    h10 = d1_details.get("tenth_house", {})
    lord_dig = h10.get("lord_dignity", "neutral")
    if lord_dig == "exalted":
        strengths.append(
            f"10th lord {h10.get('lord', '?')} is at peak strength (exalted) — exceptional career potential "
            f"(strength {h10.get('lord_strength', 0):.0f}%)"
        )
    elif h10.get("lord_strength", 0) >= 65:
        strengths.append(
            f"Strong 10th lord ({h10.get('lord', '?')}) in {lord_dig} "
            f"dignity indicates natural career prominence"
        )
    if h10.get("lord_in_artha_house"):
        strengths.append(
            f"10th lord in house {h10.get('lord_house', '?')} (wealth/gains house) — "
            f"career directly supports financial growth"
        )
    if h10.get("benefic_lord"):
        strengths.append(
            f"10th lord is a natural supportive planet — grace, diplomacy, and recognition in career"
        )
    if h10.get("benefics_in_10th"):
        strengths.append(
            f"Supportive planet(s) {', '.join(h10['benefics_in_10th'])} in 10th house "
            f"bring grace and recognition in profession"
        )

    # H10 aspects from drishti_incoming
    h10_aspects = h10.get("h10_aspects", [])
    for asp_text in h10_aspects[:3]:
        strengths.append(asp_text)

    sun = d1_details.get("sun", {})
    if sun.get("dig_bala"):
        strengths.append("Sun in 10th house (directional strength) — strong leadership and authority in career")
    elif sun.get("in_upachaya"):
        strengths.append(
            f"Sun in growth house (H{sun.get('house', '?')}) — "
            f"tough planet energy channelled into competitive growth"
        )
    elif sun.get("strength", 0) >= 65:
        strengths.append("Strong Sun supports authority and governmental/leadership roles")

    sat = d1_details.get("saturn", {})
    if sat.get("in_upachaya"):
        strengths.append("Saturn in growth house — perseverance and growth through effort")
    elif sat.get("aspects_h10"):
        strengths.append("Saturn influences the 10th house — structured, enduring career discipline")
    elif sat.get("strength", 0) >= 65:
        strengths.append("Strong Saturn provides discipline and longevity in career")

    merc = d1_details.get("mercury", {})
    if merc.get("bhadra_yoga"):
        strengths.append(
            "Bhadra Yoga (Pancha Mahapurusha — exceptional planetary power pattern) — Mercury at peak strength/own-sign in angular house: "
            "exceptional intellect, communication mastery, and commercial success"
        )
    elif merc.get("in_commerce_house"):
        strengths.append("Mercury in commerce house — excellent for trade, business, and communication")
    elif merc.get("in_kendra"):
        strengths.append(
            f"Mercury in angular house (H{merc.get('house', '?')}) — "
            f"solid intellectual foundation for profession"
        )

    amk = d1_details.get("amatyakaraka", {})
    amk_house = amk.get("house")
    if amk_house == 11:
        strengths.append(
            f"Amatyakaraka / career indicator planet ({amk.get('planet', '?')}) in 11th house of gains — "
            f"career aspirations translate into tangible income"
        )
    elif amk_house in (1, 2, 10):
        strengths.append(
            f"Amatyakaraka / career indicator planet ({amk.get('planet', '?')}) in H{amk_house} — "
            f"well-placed Jaimini career indicator"
        )
    elif amk.get("strength", 0) >= 65:
        strengths.append(
            f"Strong Amatyakaraka / career indicator planet ({amk.get('planet', '?')}) — Jaimini career indicator "
            f"well-placed for professional success"
        )

    yogas = d1_details.get("career_yogas", {})
    inline_yogas = yogas.get("inline_yogas", [])
    if inline_yogas:
        for iy in inline_yogas[:4]:
            yoga_name = iy.get("yoga") or iy.get("name", "Career Yoga")
            yoga_desc = iy.get("detail") or iy.get("desc") or iy.get("description") or "career-enhancing yoga"
            strengths.append(f"{yoga_name}: {yoga_desc}")
    if yogas.get("raja_yoga_count", 0) > 0 and not any("Raja" in s for s in strengths):
        strengths.append(f"{yogas['raja_yoga_count']} Raja Yoga(s) (powerful success combination) detected — kingly success and recognition")
    if yogas.get("pancha_mahapurusha_count", 0) > 0 and not any("Mahapurusha" in s for s in strengths):
        strengths.append("Pancha Mahapurusha Yoga (exceptional planetary power pattern) — exceptional planetary power for worldly achievement")
    if yogas.get("amala_yoga"):
        strengths.append("Amala Yoga — fame and unblemished reputation in career")

    if d10_details.get("available") and d10_details.get("lagna_lord_strength", 0) >= 60:
        strengths.append("D10 (career divisional chart) validates career strength — strong D10 lagna lord")

    bvs_verdict = bvs.get("verdict", "")
    if "Business" in bvs_verdict:
        strengths.append(f"Chart supports business/entrepreneurship — {bvs_verdict}")
    elif "Service" in bvs_verdict:
        strengths.append(f"Chart supports structured career/service — {bvs_verdict}")

    # --- Challenges ---
    if h10.get("lord_afflicted"):
        challenges.append("10th lord is negatively affected — career obstacles likely, focused effort needed")
    if h10.get("lord_combust"):
        challenges.append("10th lord too close to Sun (weakened) — initial career recognition may be delayed")
    if h10.get("malefics_in_10th"):
        non_dig = [p for p in h10['malefics_in_10th'] if p not in ("Sun", "Mars")]
        if non_dig:
            challenges.append(
                f"Tough planet(s) {', '.join(non_dig)} in 10th house — career friction or controversy"
            )

    if sun.get("afflicted"):
        challenges.append("Negatively affected Sun — authority issues, problems with superiors")
    if sat.get("afflicted"):
        challenges.append("Negatively affected Saturn — delays, obstacles in career growth")
    if sat.get("combust"):
        challenges.append("Saturn too close to Sun (weakened) — discipline and career longevity diminished")
    if merc.get("combust"):
        challenges.append("Mercury too close to Sun (weakened) — business acumen slightly clouded, communication issues")
    if merc.get("afflicted"):
        challenges.append("Negatively affected Mercury — decision-making challenges in professional matters")

    # New factor narratives
    if h10.get("papakartari_h10"):
        challenges.append("Papakartari Yoga (hemmed by tough planets on both sides) on H10 — career house hemmed by tough planets, requires extra effort")
    if h10.get("shubhakartari_h10"):
        strengths.append("Shubhakartari Yoga (protected by supportive planets on both sides) on H10 — career house protected by supportive planets")
    gw_lord = h10.get("lord_graha_yuddha")
    if gw_lord and "lost" in str(gw_lord):
        challenges.append(f"10th lord {gw_lord} — planetary war weakens career signification")
    elif gw_lord and "won" in str(gw_lord):
        strengths.append(f"10th lord {gw_lord} — victory in planetary war doubles career strength")
    if h10.get("a10_strong") is True:
        strengths.append("A10 / Rajya Pada (public image indicator for career) strong — public perception of career is excellent")
    elif h10.get("a10_strong") is False:
        challenges.append("A10 / Rajya Pada (public image indicator for career) weak — public image may not match career efforts")
    if h10.get("h10_stellium") == "benefic":
        strengths.append("Supportive planet cluster (3+ planets) in H10 — concentrated positive career energy")
    elif h10.get("h10_stellium") == "malefic":
        challenges.append("Tough planet cluster (3+ planets) in H10 — intense but turbulent career energy")
    if amk.get("combust"):
        challenges.append(f"Amatyakaraka / career indicator planet ({amk.get('planet', '?')}) too close to Sun (weakened) — career indicator weakened")
    amk_gw = amk.get("graha_yuddha")
    if amk_gw and "lost" in str(amk_gw):
        challenges.append(f"Amatyakaraka (career indicator planet) {amk_gw} — two planets too close (weakening both) reduces career capacity")

    dasha_q = dasha_details.get("quality", "")
    if dasha_q == "Challenging":
        challenges.append(
            f"Current dasha period ({dasha_details.get('mahadasha', '?')}/{dasha_details.get('antardasha', '?')}) "
            f"is challenging for career — patience required"
        )
    elif dasha_q == "Mildly Challenging":
        challenges.append(
            f"Current dasha period ({dasha_details.get('mahadasha', '?')}/{dasha_details.get('antardasha', '?')}) "
            f"has some friction — stay consistent"
        )

    # --- Remedies Hints ---
    if h10.get("lord_afflicted") or h10.get("lord_combust"):
        lord = h10.get("lord", "")
        if lord:
            remedies_hint.append(f"Strengthen {lord} through gemstone/prayer for 10th lord")

    if sun.get("afflicted") or (sun.get("strength", 100) < 40):
        remedies_hint.append("Strengthen Sun — Ruby gemstone, Sun prayer (Surya mantra), Sunday fasting")

    if sat.get("afflicted"):
        remedies_hint.append("Honor/strengthen Saturn through ritual — Blue Sapphire (after testing), Saturn prayer (Shani mantra), Saturday charity")

    if merc.get("combust") or merc.get("afflicted"):
        remedies_hint.append("Strengthen Mercury — Emerald, Mercury prayer (Budh mantra), Wednesday fasting")

    if dasha_q == "Challenging":
        remedies_hint.append("Perform remedies for current major planetary period lord to ease career period")

    if not remedies_hint:
        remedies_hint.append("No major career challenges — maintain good actions and professional ethics")

    # --- Summary ---
    label = _label_for_score(overall_score)
    domain_str = ", ".join(profession_domains[:5]) if profession_domains else "Varied fields"

    # Incorporate archetype tag into summary when available
    archetype_tag = (archetype_data or {}).get("tag", "")
    summary = (
        f"Career Strength: {label} (Score: {round(overall_score, 1)}/100). "
        + (f"Career Pattern: {archetype_tag}. " if archetype_tag else "")
        + f"The chart indicates potential in: {domain_str}. "
    )
    if "Business" in bvs_verdict:
        summary += "The person has a stronger inclination towards business and entrepreneurship. "
    elif "Service" in bvs_verdict:
        summary += "The person is better suited for structured career/service roles. "
    else:
        summary += "Both business and service paths are viable — choose based on interest and timing. "

    if dasha_q in ("Highly Favorable", "Favorable"):
        summary += f"The current planetary period is {dasha_q.lower()} for career advancement."
    elif dasha_q == "Challenging":
        summary += "The current planetary period is challenging — focus on consolidation rather than expansion."
    else:
        summary += "The current planetary period is neutral — steady effort will yield results."

    # --- Peak period summary sentence ---
    upcoming = (peak_data or {}).get("upcoming_peak")
    if upcoming:
        p_planet = upcoming["planet"]
        p_start  = upcoming["start"][:7]
        p_end    = upcoming["end"][:7]
        if upcoming.get("is_active"):
            summary += (
                f" Currently IN the {p_planet} major planetary period peak career window (until {p_end}) — "
                f"this is a defining period for career advancement."
            )
        else:
            summary += (
                f" Next career peak window: {p_planet} major planetary period from {p_start} to {p_end}."
            )

    return {
        "summary": summary,
        "strengths": strengths,
        "challenges": challenges,
        "remedies_hint": remedies_hint,
        # ── New contextual fields ──────────────────────────────────────────
        "career_archetype":          (archetype_data or {}).get("archetype", ""),
        "archetype_tag":             (archetype_data or {}).get("tag", ""),
        "archetype_explanation":     (archetype_data or {}).get("explanation", ""),
        "archetype_key_signals":     (archetype_data or {}).get("key_signals", []),
        "score_context":             (archetype_data or {}).get("score_context", ""),
        "peak_period": {
            "career_trigger_planets":    (peak_data or {}).get("career_trigger_planets", []),
            "upcoming_peak":             (peak_data or {}).get("upcoming_peak"),
            "peak_windows":              (peak_data or {}).get("peak_windows", []),
            "breakthrough_conditions":   (peak_data or {}).get("breakthrough_conditions", []),
        },
    }


# ---------------------------------------------------------------------------
# D10 confirms D1?
# ---------------------------------------------------------------------------

def _d10_confirms_d1(d1_score: float, d10_details: Dict[str, Any]) -> bool:
    """Check if D10 chart confirms D1 career indications."""
    if not d10_details.get("available"):
        return False
    d10_ll = d10_details.get("lagna_lord_strength", 0)
    d10_h10_ll = d10_details.get("tenth_house_lord_strength", 0)
    # D10 confirms if both D10 lagna lord and D10 10th lord are reasonably strong
    return (d10_ll >= 45 or d10_h10_ll >= 45) and d1_score >= 10


# ---------------------------------------------------------------------------
# PUBLIC API: generate_career_report (pure function)
# ---------------------------------------------------------------------------

def generate_career_report(
    natal: dict,
    d10: dict,
    ref_date: Optional[_date_type] = None,
) -> Dict[str, Any]:
    """Generate a comprehensive Vedic career report from D1 natal + D10 Dashamsha.

    Parameters
    ----------
    natal : dict
        Full D1 chart document (planets, houses, strengths, yogas, karakas,
        arudha_padas, vimshottari, dignity_resolved, afflictions_resolved).
    d10 : dict
        Full D10 chart document (planets, houses, strengths, yogas).
    ref_date : date, optional
        Reference date for dasha timing (defaults to today).

    Returns
    -------
    dict
        Structured career report with overall_score, career_strength label,
        profession_domains, business_vs_service verdict, d1_analysis,
        d10_analysis, dasha_timing, and narrative.
    """
    if ref_date is None:
        ref_date = _date_type.today()

    # Score each module
    m1_score, m1_detail = _score_tenth_house(natal)
    m2_score, m2_detail = _score_d10(d10)
    m3_score, m3_detail = _score_sun(natal)
    m4_score, m4_detail = _score_saturn(natal)
    m5_score, m5_detail = _score_mercury(natal)
    m6_score, m6_detail = _score_amatyakaraka(natal)
    m7_score, m7_detail = _score_career_yogas(natal, d10)
    m8_score, m8_detail = _score_support_houses(natal)
    m9_score, m9_detail = _score_dasha(natal)

    overall_score = (
        m1_score + m2_score + m3_score + m4_score + m5_score
        + m6_score + m7_score + m8_score + m9_score
    )

    # ── Synergy bonus: well-rounded charts get extra credit ──
    # When multiple independent modules score above 60% of their max,
    # it indicates genuine career strength across dimensions — not a fluke.
    _module_ratios = [
        (m1_score, _MAX_TENTH_HOUSE),
        (m2_score, _MAX_D10_VALIDATION),
        (m3_score, _MAX_SUN),
        (m4_score, _MAX_SATURN),
        (m5_score, _MAX_MERCURY),
        (m6_score, _MAX_AMATYAKARAKA),
        (m7_score, _MAX_CAREER_YOGAS),
        (m8_score, _MAX_SUPPORT_HOUSES),
    ]
    strong_modules = sum(1 for s, mx in _module_ratios if mx > 0 and s / mx >= 0.55)
    if strong_modules >= 6:
        overall_score += 5.0  # exceptional breadth
    elif strong_modules >= 5:
        overall_score += 3.0  # very well-rounded
    elif strong_modules >= 4:
        overall_score += 1.5  # decent breadth

    overall_score = max(0, min(100, overall_score))

    # Business vs. Service (independent scoring)
    bvs = _score_business_vs_service(natal, d10)

    # Profession domains
    profession_domains = _infer_profession_domains(natal, d10)

    # D1 analysis details
    d1_analysis = {
        "tenth_house": m1_detail,
        "sun": m3_detail,
        "saturn": m4_detail,
        "mercury": m5_detail,
        "amatyakaraka": m6_detail,
        "career_yogas": m7_detail,
        "support_houses": m8_detail,
        "a10_rajya_pada": _get_a10(natal),
    }

    # D10 analysis details
    d10_analysis = m2_detail
    d10_analysis["d10_confirms_d1"] = _d10_confirms_d1(m1_score, m2_detail)

    # Career archetype classification + peak period analysis
    archetype_data = _classify_career_archetype(natal, d1_analysis, overall_score)
    peak_data      = _build_peak_period(natal, d1_analysis)

    # Narrative
    narrative = _build_narrative(
        overall_score, d1_analysis, d10_analysis, bvs, m9_detail, profession_domains,
        archetype_data=archetype_data,
        peak_data=peak_data,
    )

    # Module breakdown
    module_breakdown = {
        "tenth_house":      {"score": round(m1_score, 1), "max": _MAX_TENTH_HOUSE},
        "d10_validation":   {"score": round(m2_score, 1), "max": _MAX_D10_VALIDATION},
        "sun_authority":    {"score": round(m3_score, 1), "max": _MAX_SUN},
        "saturn_discipline":{"score": round(m4_score, 1), "max": _MAX_SATURN},
        "mercury_intellect":{"score": round(m5_score, 1), "max": _MAX_MERCURY},
        "amatyakaraka":     {"score": round(m6_score, 1), "max": _MAX_AMATYAKARAKA},
        "career_yogas":     {"score": round(m7_score, 1), "max": _MAX_CAREER_YOGAS},
        "support_houses":   {"score": round(m8_score, 1), "max": _MAX_SUPPORT_HOUSES},
        "dasha_timing":     {"score": round(m9_score, 1), "max": _MAX_DASHA},
    }

    # LLM-ready context block
    llm_context = {
        "score": round(overall_score, 1),
        "label": _label_for_score(overall_score),
        "career_archetype": archetype_data.get("archetype", ""),
        "archetype_tag": archetype_data.get("tag", ""),
        "score_context": archetype_data.get("score_context", ""),
        "business_vs_service": bvs["verdict"],
        "top_domains": profession_domains[:5],
        "d10_confirms": d10_analysis.get("d10_confirms_d1", False),
        "dasha_quality": m9_detail.get("quality", "Unknown"),
        "strengths": narrative["strengths"][:5],
        "challenges": narrative["challenges"][:5],
        "archetype_key_signals": archetype_data.get("key_signals", []),
        "upcoming_peak": peak_data.get("upcoming_peak"),
        "breakthrough_conditions": peak_data.get("breakthrough_conditions", [])[:3],
    }

    return {
        "score": round(overall_score, 1),
        "max_score": 100,
        "overall_score": round(overall_score, 1),
        "career_strength": _label_for_score(overall_score),
        "profession_domains": profession_domains,
        "business_vs_service": bvs,
        "module_breakdown": module_breakdown,
        "d1_analysis": d1_analysis,
        "d10_analysis": d10_analysis,
        "dasha_timing": m9_detail,
        "narrative": narrative,
        "llm_context": llm_context,
    }
