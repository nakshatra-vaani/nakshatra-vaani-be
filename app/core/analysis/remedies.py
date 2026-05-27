"""
remedies.py
-----------
Deep Vedic Astrology remedies engine.

Sources: BPHS Ch. 34 (functional benefics/malefics), Ch. 83-89 (gemstones),
         Lal Kitab, Mantreshwara (Phaladeepika), Jataka Parijata.

This engine performs the following before making any suggestion:

  1.  Determines lagna sign from H1 and computes lagna lord.
  2.  Computes each planet's house ownership (which houses it rules).
  3.  Classifies each planet's functional nature for this lagna:
        lagna_lord | yogakaraka | trikona_lord | kendra_lord |
        maraka | malefic | neutral | nodes
  4.  Identifies the current Vimshottari Mahadasha + Antardasha lord.
  5.  Assesses each planet's affliction (debilitation, combustion, dusthana
        placement, malefic conjunction, papakartari, weak shadbala).
  6.  Assigns gem wearing type per classical gem-wearing rules:
        permanent   -- lagna lord, yogakaraka, afflicted trikona lords (5/9)
        dasha_only  -- neutral planets, kendra lords, nodes when in active dasha
        conditional -- marakas (2nd/7th lords) only during their own dasha
        avoid       -- pure functional malefics (6th/8th lords without override)
        optional    -- un-afflicted trikona lords or neutral planets outside dasha
  7.  Detects gem conflicts (e.g., Ruby + Blue Sapphire must NEVER be combined).
  8.  Prioritises: current dasha planet > lagna lord > yogakaraka >
                   afflicted trikona lord > afflicted kendra lord.

Public API:
  generate_remedies(planets, strengths, natal=None, vimshottari=None) -> Dict
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple
from datetime import date as _date_type

from app.core.analysis.astrology_constants import (
    SIGN_LORDS as _SIGN_LORDS, KENDRA_HOUSES as _KENDRAS, 
    TRINE_HOUSES as _TRIKONAS, DUSTHANA_HOUSES as _DUSTHANA, MARAKA_HOUSES as _MARAKAS,
    WEAK_THRESHOLD as _WEAK_THRESHOLD, VERY_WEAK_THRESHOLD as _VERY_WEAK_THRESHOLD
)
from app.core.analysis.astrology_helpers import get_house_no as _get_planet_house

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Remedy database per planet (BPHS Ch. 83-89 / Lal Kitab)
# ---------------------------------------------------------------------------
_REMEDY_DB: Dict[str, Dict[str, Any]] = {
    "Sun": {
        "gemstone": {"primary": "Ruby (Manik)", "alternative": "Garnet, Red Spinel"},
        "metal": "Gold / Copper",
        "mantra": {"beej": "Om Hraam Hreem Hraum Sah Suryaya Namah",
                   "stotra": "Aditya Hridayam Stotram", "count": 7000},
        "charity": "Donate wheat, jaggery, red cloth, copper on Sunday",
        "fasting": "Sunday (Ravivar Vrat)",
        "colour": "Red, Orange, Saffron",
        "deity": "Lord Surya / Lord Rama",
        "behavioural": "Rise at sunrise, offer Arghya (water) to Sun, respect father and authority figures",
        "yantra": "Surya Yantra",
    },
    "Moon": {
        "gemstone": {"primary": "Pearl (Moti)", "alternative": "Moonstone"},
        "metal": "Silver",
        "mantra": {"beej": "Om Shraam Shreem Shraum Sah Chandraya Namah",
                   "stotra": "Chandra Kavacham", "count": 11000},
        "charity": "Donate rice, white cloth, silver, milk on Monday",
        "fasting": "Monday (Somvar Vrat)",
        "colour": "White, Silver, Cream",
        "deity": "Lord Shiva / Goddess Parvati",
        "behavioural": "Drink water from silver vessel, serve mother, practice meditation",
        "yantra": "Chandra Yantra",
    },
    "Mars": {
        "gemstone": {"primary": "Red Coral (Moonga)", "alternative": "Carnelian"},
        "metal": "Copper",
        "mantra": {"beej": "Om Kraam Kreem Kraum Sah Bhaumaya Namah",
                   "stotra": "Mangala Chandika Stotram", "count": 10000},
        "charity": "Donate red lentils (masoor), jaggery, red cloth on Tuesday",
        "fasting": "Tuesday (Mangalvar Vrat)",
        "colour": "Red, Scarlet, Coral",
        "deity": "Lord Hanuman / Lord Kartikeya",
        "behavioural": "Practice physical discipline, avoid aggression, serve younger siblings",
        "yantra": "Mangal Yantra",
    },
    "Mercury": {
        "gemstone": {"primary": "Emerald (Panna)", "alternative": "Green Tourmaline, Peridot"},
        "metal": "Bronze / Brass",
        "mantra": {"beej": "Om Braam Breem Braum Sah Budhaya Namah",
                   "stotra": "Budha Ashtottara Shatanamavali", "count": 9000},
        "charity": "Donate green moong dal, green cloth, books on Wednesday",
        "fasting": "Wednesday (Budhvar Vrat)",
        "colour": "Green",
        "deity": "Lord Vishnu / Lord Ganesha",
        "behavioural": "Feed green vegetables, practice clear communication, support education",
        "yantra": "Budha Yantra",
    },
    "Jupiter": {
        "gemstone": {"primary": "Yellow Sapphire (Pukhraj)", "alternative": "Citrine, Yellow Topaz"},
        "metal": "Gold",
        "mantra": {"beej": "Om Graam Greem Graum Sah Gurave Namah",
                   "stotra": "Guru Ashtottara / Brihaspati Stotram", "count": 19000},
        "charity": "Donate turmeric, yellow cloth, bananas, chana dal on Thursday",
        "fasting": "Thursday (Guruvar Vrat)",
        "colour": "Yellow, Golden",
        "deity": "Lord Brihaspati / Lord Dakshinamurthy",
        "behavioural": "Respect teachers and elders, study scriptures, practice generosity",
        "yantra": "Guru Yantra",
    },
    "Venus": {
        "gemstone": {"primary": "Diamond (Heera)", "alternative": "White Sapphire, Zircon"},
        "metal": "Silver / Platinum",
        "mantra": {"beej": "Om Draam Dreem Draum Sah Shukraya Namah",
                   "stotra": "Shukra Kavacham", "count": 16000},
        "charity": "Donate white rice, white clothes, ghee, perfume on Friday",
        "fasting": "Friday (Shukravar Vrat)",
        "colour": "White, Pastel, Pink",
        "deity": "Goddess Lakshmi / Goddess Saraswati",
        "behavioural": "Respect spouse and women, cultivate artistic pursuits, avoid excessive luxury",
        "yantra": "Shukra Yantra",
    },
    "Saturn": {
        "gemstone": {"primary": "Blue Sapphire (Neelam)", "alternative": "Amethyst, Iolite"},
        "metal": "Iron / Steel",
        "mantra": {"beej": "Om Praam Preem Praum Sah Shanaischaraya Namah",
                   "stotra": "Shani Chalisa / Dasharatha Shani Stotram", "count": 23000},
        "charity": "Donate black sesame (til), mustard oil, black cloth, iron on Saturday",
        "fasting": "Saturday (Shanivar Vrat)",
        "colour": "Black, Dark Blue, Navy",
        "deity": "Lord Shani / Lord Hanuman / Lord Ayyappa",
        "behavioural": "Serve the poor and elderly, practice patience, avoid dishonesty and laziness",
        "yantra": "Shani Yantra",
    },
    "Rahu": {
        "gemstone": {"primary": "Hessonite Garnet (Gomed)", "alternative": "Orange Zircon"},
        "metal": "Lead (mixed metal alloy -- Ashtadhatu)",
        "mantra": {"beej": "Om Bhraam Bhreem Bhraum Sah Rahave Namah",
                   "stotra": "Rahu Kavacham", "count": 18000},
        "charity": "Donate black blanket, mustard seeds, coconut, sesame oil on Saturday",
        "fasting": "Saturday (some traditions: Wednesday night)",
        "colour": "Smoky Grey, Dark Brown",
        "deity": "Goddess Durga / Lord Bhairava",
        "behavioural": "Avoid deceit and shortcuts, practice Kala Sarpa shanti, feed birds",
        "yantra": "Rahu Yantra",
    },
    "Ketu": {
        "gemstone": {"primary": "Cat's Eye (Lahsuniya)", "alternative": "Tiger's Eye"},
        "metal": "Mixed metals (Ashtadhatu)",
        "mantra": {"beej": "Om Sraam Sreem Sraum Sah Ketave Namah",
                   "stotra": "Ketu Kavacham", "count": 17000},
        "charity": "Donate grey/brown blanket, sesame seeds, two-coloured items on Tuesday/Saturday",
        "fasting": "Tuesday or Saturday",
        "colour": "Grey, Brown, Multicoloured",
        "deity": "Lord Ganesha / Lord Matsya",
        "behavioural": "Practice detachment, serve animals (especially dogs), meditation and spiritual practice",
        "yantra": "Ketu Yantra",
    },
}

# ---------------------------------------------------------------------------
# Gem conflict pairs  (BPHS + Ratna Pariksha)
# Each tuple: (gem_a, gem_b, reason)
# ---------------------------------------------------------------------------
_GEM_CONFLICTS: List[Tuple[str, str, str]] = [
    ("Ruby (Manik)",        "Blue Sapphire (Neelam)",        "Sun & Saturn are sworn enemies"),
    ("Ruby (Manik)",        "Diamond (Heera)",                "Sun & Venus are enemies"),
    ("Ruby (Manik)",        "Hessonite Garnet (Gomed)",       "Sun & Rahu are enemies"),
    ("Ruby (Manik)",        "Cat's Eye (Lahsuniya)",          "Sun & Ketu are enemies"),
    ("Pearl (Moti)",        "Blue Sapphire (Neelam)",         "Moon & Saturn are enemies"),
    ("Pearl (Moti)",        "Hessonite Garnet (Gomed)",       "Moon & Rahu are enemies"),
    ("Pearl (Moti)",        "Cat's Eye (Lahsuniya)",          "Moon & Ketu are enemies"),
    ("Red Coral (Moonga)",  "Emerald (Panna)",                "Mars & Mercury are enemies"),
    ("Red Coral (Moonga)",  "Blue Sapphire (Neelam)",         "Mars & Saturn are enemies"),
    ("Red Coral (Moonga)",  "Diamond (Heera)",                "Mars & Venus are enemies"),
    ("Yellow Sapphire (Pukhraj)", "Diamond (Heera)",          "Jupiter & Venus are natural enemies for many lagnas"),
    ("Hessonite Garnet (Gomed)", "Cat's Eye (Lahsuniya)",     "Rahu & Ketu are axis opposites -- amplify confusion"),
]



# ===========================================================================
# House / lordship helpers
# ===========================================================================

def _get_sign_of_house(houses: dict, house_num: int) -> Optional[str]:
    h_data = houses.get(f"H{house_num}", {})
    if isinstance(h_data, dict):
        return h_data.get("sign") or h_data.get("rashi")
    return None


def _get_house_lord(houses: dict, house_num: int) -> Optional[str]:
    sign = _get_sign_of_house(houses, house_num)
    return _SIGN_LORDS.get(sign) if sign else None


def _get_houses_owned(planet: str, houses: dict) -> List[int]:
    """Return list of house numbers (1-12) owned by *planet* in this chart."""
    if planet in ("Rahu", "Ketu"):
        return []
    return [h for h in range(1, 13) if _get_house_lord(houses, h) == planet]


def _get_lagna_sign(natal: dict) -> str:
    houses = natal.get("houses", {})
    h1 = houses.get("H1", {})
    if isinstance(h1, dict):
        return h1.get("sign") or h1.get("rashi") or "Aries"
    return "Aries"


# ===========================================================================
# Functional nature classifier  (BPHS Ch. 34 --  computed from lordship)
# ===========================================================================

def _classify_functional_nature(planet: str, houses: dict) -> str:
    """
    Classify a planet's functional nature based on house lordship for this chart.

    Returns one of:
      lagna_lord   -- rules the 1st house (always strengthened regardless of other)
      yogakaraka   -- simultaneously rules a pure kendra (4/7/10) AND pure
                      trikona (5/9) with no dusthana contamination: most auspicious
      trikona_lord -- rules 5th or 9th without 6th/8th lordship override
      kendra_lord  -- rules 4th/10th (neutral-positive; 7th alone = maraka)
      maraka       -- 2nd or 7th lord with no trikona redemption
      malefic      -- 6th or 8th lord without trikona/lagna override
      neutral      -- 3rd/11th/12th lord or mixed lordship
      nodes        -- Rahu / Ketu (shadow planets; no house lordship per BPHS)
    """
    if planet in ("Rahu", "Ketu"):
        return "nodes"

    owned = _get_houses_owned(planet, houses)
    if not owned:
        return "neutral"

    owns_set = set(owned)
    is_lagna = 1 in owns_set
    if is_lagna:
        return "lagna_lord"

    pure_kendra   = owns_set & {4, 7, 10}
    pure_trikona  = owns_set & {5, 9}
    pure_dusthana = owns_set & {6, 8, 12}

    # Yogakaraka: non-dusthana kendra AND non-dusthana trikona ownership together
    clean_kendra  = pure_kendra  - _DUSTHANA
    clean_trikona = pure_trikona - _DUSTHANA
    if clean_kendra and clean_trikona:
        return "yogakaraka"

    # Trikona lord (5/9) with no 6th/8th contamination
    if pure_trikona:
        if not (owns_set & {6, 8}):
            return "trikona_lord"

    # 6th lord (worst dusthana) without trikona relief -> malefic
    if 6 in owns_set and not pure_trikona and not is_lagna:
        return "malefic"

    # 8th lord without trikona relief -> malefic
    if 8 in owns_set and not pure_trikona and not is_lagna:
        return "malefic"

    # 7th lord alone (maraka) -- no trikona relief
    if 7 in owns_set and not pure_trikona and not is_lagna:
        if owns_set <= {2, 7}:
            return "maraka"

    # 2nd lord (mild maraka) without trikona
    if 2 in owns_set and not pure_trikona and not is_lagna:
        if owns_set <= {2, 3, 6, 11}:
            return "maraka"

    # Kendra lords (4th, 10th) -- generically neutral-positive
    if owns_set & {4, 10} and not pure_dusthana:
        return "kendra_lord"

    return "neutral"


def _get_functional_role_label(
    planet: str, nature: str, owned_houses: List[int]
) -> str:
    houses_str = "+".join(f"H{h}" for h in sorted(owned_houses)) if owned_houses else "N/A"
    labels = {
        "lagna_lord":   f"Lagna Lord ({houses_str})",
        "yogakaraka":   f"Yogakaraka -- rules {houses_str} (kendra+trikona simultaneously)",
        "trikona_lord": f"Trikona Lord ({houses_str})",
        "kendra_lord":  f"Kendra Lord ({houses_str})",
        "maraka":       f"Maraka Lord ({houses_str}) -- conditional",
        "malefic":      f"Functional Malefic ({houses_str}) -- avoid gem",
        "neutral":      f"Neutral Lordship ({houses_str})",
        "nodes":        "Shadow planet (Rahu/Ketu -- no house lordship in BPHS)",
    }
    return labels.get(nature, f"Lordship: {houses_str}")


# ===========================================================================
# Dasha helpers
# ===========================================================================

def _get_current_dasha(vimshottari: Optional[dict]) -> Dict[str, str]:
    """
    Return {"maha": str, "antar": str, "pratyar": str} for today.
    Falls back to empty strings if data is missing.
    """
    if not vimshottari or not isinstance(vimshottari, dict):
        return {"maha": "", "antar": "", "pratyar": ""}
    try:
        from app.core.prediction.transit_scorer import _find_active_dasha
        mahadasha_list = vimshottari.get("mahadasha", [])
        active = _find_active_dasha(mahadasha_list, _date_type.today())
        return {
            "maha":    active.get("maha", ""),
            "antar":   active.get("antar", ""),
            "pratyar": active.get("pratyar", ""),
        }
    except Exception as exc:
        logger.debug("[REMEDIES] dasha lookup failed: %s", exc)
        return {"maha": "", "antar": "", "pratyar": ""}


def _dasha_date_range(planet: str, vimshottari: Optional[dict]) -> Optional[str]:
    """Find the next or current Mahadasha window for *planet*. Returns 'YYYY-YYYY' or None."""
    if not vimshottari:
        return None
    for md in vimshottari.get("mahadasha", []):
        if md.get("planet") == planet:
            start = str(md.get("start", ""))[:4]
            end   = str(md.get("end",   ""))[:4]
            if start and end:
                return f"{start}-{end}"
    return None


# ===========================================================================
# Deep affliction assessment
# ===========================================================================

_CLASSICAL_MALEFICS = frozenset({"Mars", "Saturn", "Rahu", "Ketu", "Sun"})


def _assess_affliction(
    planet: str,
    planets: dict,
    strengths: dict,
    natal: dict,
) -> Dict[str, Any]:
    """
    Multi-factor classical affliction assessment.

    Checks: debilitation, combustion, shadbala weakness, dusthana placement,
    retrograde in dusthana, malefic conjunction, papakartari yoga.
    """
    p_data = planets.get(planet, {})
    if not isinstance(p_data, dict):
        return {"needs_remedy": False, "severity": "none", "reasons": [], "strength": 50.0, "severity_score": 0, "house": None}

    # Strength extraction
    strength = 50.0
    raw = strengths.get(planet)
    if isinstance(raw, dict):
        strength = float(raw.get("strength", raw.get("total", 50)) or 50)
    elif isinstance(raw, (int, float)):
        strength = float(raw)

    reasons: List[str] = []
    score = 0

    # 1. Debilitation (neecha)
    if p_data.get("is_debilitated") or p_data.get("debilitated"):
        reasons.append("debilitated (neecha)")
        score += 4

    # 2. Combustion (not applicable to Rahu/Ketu)
    if planet not in ("Rahu", "Ketu"):
        if p_data.get("is_combust") or p_data.get("combust"):
            reasons.append("combust (within 6 deg of Sun)")
            score += 3

    # 3. Shadbala
    if strength <= _VERY_WEAK_THRESHOLD:
        reasons.append(f"very weak shadbala ({strength:.0f}/100)")
        score += 3
    elif strength <= _WEAK_THRESHOLD:
        reasons.append(f"weak shadbala ({strength:.0f}/100)")
        score += 1

    # 4. Dusthana placement (6/8/12)
    planet_house = _get_planet_house(planet, natal)
    if planet_house in (6, 8, 12):
        reasons.append(f"placed in H{planet_house} (dusthana)")
        score += 2
        if p_data.get("retro") or p_data.get("is_retro"):
            reasons.append("retrograde in dusthana")
            score += 1

    # 5. Malefic conjunction (same rashi)
    p_rashi = p_data.get("rashi") or p_data.get("sign")
    if p_rashi and planet not in _CLASSICAL_MALEFICS:
        afflictors = [
            m for m in _CLASSICAL_MALEFICS - {planet}
            if isinstance(planets.get(m), dict)
            and (planets[m].get("rashi") or planets[m].get("sign")) == p_rashi
        ]
        if afflictors:
            reasons.append(f"conjunct malefic(s): {', '.join(afflictors)}")
            score += len(afflictors)

    # 6. Papakartari yoga (malefics flanking planet's house on both sides)
    if planet_house:
        houses_data = natal.get("houses", {})
        prev_key = f"H{((planet_house - 2) % 12) + 1}"
        next_key = f"H{(planet_house % 12) + 1}"

        def _has_malefic_in_house(h_key: str) -> bool:
            hd = houses_data.get(h_key, {})
            ps = (hd.get("planets") or []) if isinstance(hd, dict) else []
            return any(p in _CLASSICAL_MALEFICS for p in ps)

        if _has_malefic_in_house(prev_key) and _has_malefic_in_house(next_key):
            reasons.append("papakartari yoga (hemmed by malefics)")
            score += 2

    severity = "severe" if score >= 6 else "moderate" if score >= 3 else "mild" if score >= 1 else "none"

    return {
        "needs_remedy":   score >= 1,
        "severity":       severity,
        "severity_score": score,
        "reasons":        reasons,
        "strength":       round(strength, 1),
        "house":          planet_house,
    }


# ===========================================================================
# Gem wearing type determination
# ===========================================================================

def _gem_wearing_type(
    planet: str,
    nature: str,
    affliction: Dict[str, Any],
    is_maha: bool,
    is_antar: bool,
) -> Tuple[str, str]:
    """
    Returns (wearing_type, wearing_note).
    wearing_type: "permanent" | "dasha_only" | "conditional" | "avoid" | "optional"
    """
    is_afflicted = affliction.get("needs_remedy", False)
    severity     = affliction.get("severity", "none")
    is_active    = is_maha or is_antar

    if nature == "lagna_lord":
        return (
            "permanent",
            "Lagna lord gem -- always safe to wear. Strengthens self, health, vitality "
            "and general fortune regardless of dasha.",
        )

    if nature == "yogakaraka":
        return (
            "permanent",
            "Yogakaraka gem -- the single most auspicious gem for this lagna. "
            "Wear permanently; brings career, prosperity and overall success.",
        )

    if nature == "trikona_lord":
        if is_afflicted:
            return (
                "permanent",
                f"5th/9th lord gem -- afflicted ({severity}). Permanent wearing "
                "strengthens dharma, fortune, intelligence and past-life merit (Purva Punya).",
            )
        return (
            "optional",
            "5th/9th lord gem -- not currently afflicted. Wearing during its dasha "
            "provides additional boost; permanent wearing is also safe.",
        )

    if nature == "kendra_lord":
        if is_active:
            return (
                "dasha_only",
                "Kendra lord gem -- wear during its active Mahadasha/Antardasha "
                "for enhanced career, relationships and stability results.",
            )
        if is_afflicted:
            return (
                "dasha_only",
                f"Kendra lord gem -- afflicted ({severity}). Wear only during "
                "its Mahadasha or Antardasha period.",
            )
        return (
            "optional",
            "Kendra lord gem -- not in active dasha and not severely afflicted. "
            "Consult a Jyotishi before wearing.",
        )

    if nature == "malefic":
        if is_active:
            return (
                "conditional",
                "Functional malefic gem -- rules a dusthana (6th/8th lord). During "
                "its dasha it can be temporarily appeased. Use alternative remedies "
                "(mantra, yantra, charity) wherever possible instead of the gem.",
            )
        return (
            "avoid",
            "Functional malefic gem -- this planet rules the 6th or 8th house for "
            "this lagna. Wearing its gem permanently amplifies enmity, debt, or "
            "obstacles. Use mantra and charity instead.",
        )

    if nature == "maraka":
        if is_active:
            return (
                "conditional",
                "Maraka lord gem -- rules 2nd/7th house. Wear ONLY during its active "
                "Mahadasha or Antardasha. Remove immediately after that period ends.",
            )
        return (
            "avoid",
            "Maraka lord gem -- 2nd/7th house lord. Wearing outside its dasha is "
            "potentially harmful. Do NOT wear permanently.",
        )

    if nature == "nodes":
        if is_active and is_afflicted:
            return (
                "dasha_only",
                "Shadow planet gem -- wear only during its active Mahadasha/Antardasha "
                f"(current affliction: {severity}). Remove once the dasha ends.",
            )
        if is_active:
            return (
                "dasha_only",
                "Shadow planet gem -- wear during its current active dasha. "
                "Rahu/Ketu gems are powerful; expert guidance recommended.",
            )
        return (
            "avoid",
            "Shadow planet gem -- Rahu/Ketu stones are potent and can backfire "
            "outside their Mahadasha/Antardasha. Avoid unless in their dasha.",
        )

    # neutral
    if is_active and is_afflicted:
        return (
            "dasha_only",
            f"Planet active in dasha and afflicted ({severity}). Wearing its gem "
            "during this period helps mitigate difficulties.",
        )
    if is_active:
        return (
            "dasha_only",
            "Wear during active Mahadasha/Antardasha for enhanced results.",
        )
    return (
        "optional",
        "Planet is neither a key functional lord nor in active dasha. "
        "Wearing is optional; consult a Jyotishi first.",
    )


# ===========================================================================
# Gem conflict checker
# ===========================================================================

def _check_gem_conflicts(gem_recommendations: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """
    Detect conflicting gem pairs in the recommended set.
    Only considers gems with wearing_type in (permanent, dasha_only, conditional, optional).
    """
    active_types = {"permanent", "dasha_only", "conditional", "optional"}
    active_gems  = {
        r["gem"]
        for r in gem_recommendations
        if r.get("wearing_type") in active_types
    }
    warnings: List[Dict[str, str]] = []
    for gem_a, gem_b, reason in _GEM_CONFLICTS:
        if gem_a in active_gems and gem_b in active_gems:
            warnings.append({
                "gem_1":  gem_a,
                "gem_2":  gem_b,
                "reason": reason,
                "advice": (
                    f"Do NOT wear {gem_a} and {gem_b} simultaneously. "
                    f"{reason}. Choose the gem of the higher-priority planet."
                ),
            })
    return warnings


# ===========================================================================
# Priority scoring algorithm
# ===========================================================================

def _priority_score(
    nature: str,
    affliction: Dict[str, Any],
    wearing_type: str,
    is_maha: bool,
    is_antar: bool,
) -> int:
    """
    Returns a numeric priority (higher = more urgent).

    Base:          lagna_lord=25 | yogakaraka=22 | trikona_lord=18 |
                   kendra_lord=12 | nodes=8 | neutral/maraka/malefic=5
    Dasha bonus:   +30 (maha) / +20 (antar)
    Affliction:    +15 severe / +8 moderate / +3 mild
    Skip entirely: avoid (0) | optional without dasha (0)
    """
    if wearing_type == "avoid":
        return 0
    if wearing_type == "optional" and not (is_maha or is_antar):
        return 0

    base = {
        "lagna_lord":   25,
        "yogakaraka":   22,
        "trikona_lord": 18,
        "kendra_lord":  12,
        "maraka":        6,
        "malefic":       4,
        "nodes":         8,
        "neutral":       5,
    }.get(nature, 5)

    dasha_bonus = 30 if is_maha else (20 if is_antar else 0)
    aff_bonus   = {"severe": 15, "moderate": 8, "mild": 3}.get(
        affliction.get("severity", "none"), 0
    )

    return base + dasha_bonus + aff_bonus


# ===========================================================================
# Non-gem remedy builder  (mantras / charity / fasting -- always safe)
# ===========================================================================

def _build_non_gem_remedies(planet: str, affliction: Dict[str, Any]) -> Dict[str, Any]:
    db     = _REMEDY_DB.get(planet, {})
    m_db   = db.get("mantra", {})
    count  = m_db.get("count", 0)
    severe = affliction.get("severity") == "severe"

    result: Dict[str, Any] = {
        "mantra":       m_db.get("beej", ""),
        "stotra":       m_db.get("stotra", ""),
        "mantra_count": count * 2 if severe else count,
        "charity":      db.get("charity", ""),
        "fasting":      db.get("fasting", ""),
        "yantra":       db.get("yantra", ""),
        "colour":       db.get("colour", ""),
        "deity":        db.get("deity", ""),
        "metal":        db.get("metal", ""),
        "behavioural":  db.get("behavioural", ""),
    }
    if severe:
        result["shanti_puja"] = f"{planet} Graha Shanti Puja (108 ahutis homa) strongly recommended"
    return result


# ===========================================================================
# Public API
# ===========================================================================

def generate_remedies(
    planets: dict,
    strengths: dict,
    natal: Optional[dict] = None,
    vimshottari: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Generate deep, personalised, prioritised Vedic astrology remedies.

    Args:
        planets:     Planet data dict  {name: {rashi, longitude, is_debilitated, ...}}
        strengths:   Strength dict     {name: {strength: int, label: str, ...}}
        natal:       Natal context dict (must contain "houses"); "planets" key optional
        vimshottari: Vimshottari dasha data {"mahadasha": [...]} for dasha awareness

    Returns:
        {
          lagna_sign, lagna_lord, yogakaraka,
          current_dasha: {maha, antar, pratyar},
          gem_recommendations: [
            {planet, gem, gem_alt, wearing_type, wearing_note, functional_role,
             priority, rank, afflicted, affliction_severity, affliction_reasons,
             strength, is_maha_dasha, is_antar_dasha, other_remedies?}
          ],
          gem_conflicts: [{gem_1, gem_2, reason, advice}],
          priority_remedies: [top-5 actionable items],
          general_advice: [str],
          summary: {total_afflicted, severe_count, moderate_count, mild_count,
                    lagna_sign, lagna_lord, yogakaraka, current_maha, current_antar}
        }
    """
    natal  = natal  or {}
    houses = natal.get("houses", {})

    # 1. Lagna & lagna lord
    lagna_sign = _get_lagna_sign(natal)
    lagna_lord = _SIGN_LORDS.get(lagna_sign, "")

    # 2. House lordship map
    ALL_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
    house_lordship: Dict[str, List[int]] = {p: _get_houses_owned(p, houses) for p in ALL_PLANETS}

    # 3. Functional nature (computed from chart lordship, not hardcoded lookup)
    functional: Dict[str, str] = {p: _classify_functional_nature(p, houses) for p in ALL_PLANETS}
    yogakaraka = next((p for p in ALL_PLANETS if functional[p] == "yogakaraka"), "")

    # 4. Current dasha
    current_dasha = _get_current_dasha(vimshottari)
    maha_planet   = current_dasha.get("maha", "")
    antar_planet  = current_dasha.get("antar", "")

    # 5. Affliction assessment
    afflictions: Dict[str, Dict[str, Any]] = {
        p: _assess_affliction(p, planets, strengths, natal) for p in ALL_PLANETS
    }

    # 6. Build gem recommendations
    gem_recs: List[Dict[str, Any]] = []
    for planet in ALL_PLANETS:
        db       = _REMEDY_DB.get(planet, {})
        g_info   = db.get("gemstone", {})
        nature   = functional[planet]
        aff      = afflictions[planet]
        is_maha  = planet == maha_planet
        is_antar = planet == antar_planet

        wearing_type, wearing_note = _gem_wearing_type(planet, nature, aff, is_maha, is_antar)

        # Append dasha window when advice is dasha-time-bound
        if wearing_type in ("dasha_only", "conditional") and vimshottari:
            window = _dasha_date_range(planet, vimshottari)
            if window:
                wearing_note += f" Mahadasha window: {window}."

        priority   = _priority_score(nature, aff, wearing_type, is_maha, is_antar)
        role_label = _get_functional_role_label(planet, nature, house_lordship[planet])

        rec: Dict[str, Any] = {
            "planet":               planet,
            "gem":                  g_info.get("primary", ""),
            "gem_alt":              g_info.get("alternative", ""),
            "wearing_type":         wearing_type,
            "wearing_note":         wearing_note,
            "functional_role":      role_label,
            "priority":             priority,
            "afflicted":            aff.get("needs_remedy", False),
            "affliction_severity":  aff.get("severity", "none"),
            "affliction_reasons":   aff.get("reasons", []),
            "strength":             aff.get("strength", 50.0),
            "house":                aff.get("house"),
            "is_maha_dasha":        is_maha,
            "is_antar_dasha":       is_antar,
        }
        # Non-gem remedies only for afflicted or dasha-active planets
        if aff.get("needs_remedy") or is_maha or is_antar:
            rec["other_remedies"] = _build_non_gem_remedies(planet, aff)

        gem_recs.append(rec)

    # Drop gems with zero priority (avoid + optional-outside-dasha)
    gem_recs = [r for r in gem_recs if r["priority"] > 0]

    # Sort: primary key = priority desc; secondary = afflicted desc
    gem_recs.sort(key=lambda r: (r["priority"], r["afflicted"]), reverse=True)
    for rank, rec in enumerate(gem_recs, start=1):
        rec["rank"] = rank

    # 7. Conflict detection
    conflicts = _check_gem_conflicts(gem_recs)

    # 8. Summary stats
    severe_count   = sum(1 for a in afflictions.values() if a["severity"] == "severe")
    moderate_count = sum(1 for a in afflictions.values() if a["severity"] == "moderate")
    mild_count     = sum(1 for a in afflictions.values() if a["severity"] == "mild")

    # 9. General advice
    advice: List[str] = [
        "Perform Navagraha Puja periodically for general planetary harmony.",
        "Mantra, charity and fasting remedies are ALWAYS safe without expert confirmation.",
        "Gemstones directly amplify planetary energy -- always verify with a qualified Jyotishi before wearing.",
        "Give charity specifically on the planet's weekday (see fasting field) for targeted relief.",
        "Chant Maha Mrityunjaya Mantra daily (Om Tryambakam...) for overall protection.",
    ]
    if severe_count >= 2:
        advice.insert(0, f"{severe_count} severe afflictions found -- Graha Shanti Puja (all 9 planets) strongly recommended.")
    if any(afflictions[p]["severity"] in ("severe", "moderate") for p in ("Rahu", "Ketu")):
        advice.append("Rahu/Ketu afflicted -- Kala Sarpa / Sarpa Dosha Shanti Puja advisable.")
    if afflictions.get("Saturn", {}).get("severity") == "severe":
        advice.append("Severe Saturn affliction -- analyse Sade Sati or Ashtama Shani phase.")
    if maha_planet:
        advice.append(
            f"Currently running {maha_planet} Mahadasha"
            + (f" / {antar_planet} Antardasha" if antar_planet else "")
            + ". Prioritise that planet's remedies for immediate relief."
        )

    # 10. Priority remedies (top 5, excluding 'avoid')
    priority_remedies = [
        {
            "rank":             r["rank"],
            "planet":           r["planet"],
            "severity":         r["affliction_severity"],
            "wearing_type":     r["wearing_type"],
            "gem":              r["gem"],
            "gem_alt":          r["gem_alt"],
            "wearing_note":     r["wearing_note"],
            "functional_role":  r["functional_role"],
            "is_maha_dasha":    r["is_maha_dasha"],
            "is_antar_dasha":   r["is_antar_dasha"],
            "mantra":   (r.get("other_remedies") or {}).get("mantra", ""),
            "charity":  (r.get("other_remedies") or {}).get("charity", ""),
            "fasting":  (r.get("other_remedies") or {}).get("fasting", ""),
            "shanti_puja": (r.get("other_remedies") or {}).get("shanti_puja", ""),
        }
        for r in gem_recs
        if r["wearing_type"] != "avoid" and r["priority"] > 0
    ][:5]

    return {
        "lagna_sign":          lagna_sign,
        "lagna_lord":          lagna_lord,
        "yogakaraka":          yogakaraka,
        "current_dasha":       current_dasha,
        "gem_recommendations": gem_recs,
        "gem_conflicts":       conflicts,
        "priority_remedies":   priority_remedies,
        "general_advice":      advice,
        # Backward-compat key: sorted list of afflicted planet dicts
        "afflicted_planets": sorted(
            [{"planet": p, **aff} for p, aff in afflictions.items() if aff["needs_remedy"]],
            key=lambda x: x["severity_score"],
            reverse=True,
        ),
        "summary": {
            "total_afflicted": severe_count + moderate_count + mild_count,
            "severe_count":    severe_count,
            "moderate_count":  moderate_count,
            "mild_count":      mild_count,
            "lagna_sign":      lagna_sign,
            "lagna_lord":      lagna_lord,
            "yogakaraka":      yogakaraka,
            "current_maha":    maha_planet,
            "current_antar":   antar_planet,
        },
    }
