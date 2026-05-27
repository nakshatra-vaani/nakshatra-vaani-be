"""
soulmate/partner_blueprint.py
------------------------------
Stage 2 — Ideal Partner Planetary Blueprint Generator.

Applies contrapositive logic: from the user's Relationship DNA (what they
need), derive the ideal planetary configuration their partner SHOULD have.

Output is a structured set of planet-level constraints + weights used by
the ephemeris search engine (Stage 4) to find real-world DOB windows.

Classical sources: BPHS, Jaimini Sutras, Phaladeepika.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from .config import (
    ZODIAC_SIGNS, SIGN_ELEMENT, SIGN_QUALITY, SIGN_LORDS,
    ELEMENT_COMPAT, ELEMENT_SIGNS, SIGN_INDEX,
    PLANET_EXALTATION, PLANET_DEBILITATION, PLANET_OWN_SIGNS,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    DNA_NEED_WEIGHT_WEAK, DNA_NEED_WEIGHT_NEUTRAL, DNA_NEED_WEIGHT_STRONG,
    BLUEPRINT_WEIGHTS, IDEAL_LAGNA_MAX_SIGNS,
    DK_AGE_SKEW, SEVENTH_LORD_AGE_SKEW,
    MOON_ARCHETYPE, VENUS_ARCHETYPE,
    sign_to_element,
)

# Import nakshatra reference data from matching config for Koota scoring
from app.core.reports.matching.config import (
    NAKSHATRA_GANA, NAKSHATRA_YONI, YONI_ENEMIES,
    TARA_AUSPICIOUS, FRIENDSHIPS as MATCHING_FRIENDSHIPS,
)

_log = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# Core helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _compatible_elements(element: str, threshold: float = 0.7) -> List[str]:
    """Return elements scoring ≥ threshold compatibility with the given element."""
    compat = ELEMENT_COMPAT.get(element, {})
    return sorted([e for e, score in compat.items() if score >= threshold])


def _compatible_signs(element: str, threshold: float = 0.7) -> List[str]:
    """Return all zodiac signs whose element is compatible with the given element."""
    good_elements = _compatible_elements(element, threshold)
    signs: List[str] = []
    for e in good_elements:
        signs.extend(ELEMENT_SIGNS.get(e, []))
    return signs


def _best_signs_for_planet(planet: str) -> List[str]:
    """Signs where the planet is strong: exalted + own signs."""
    strong: List[str] = []
    ex = PLANET_EXALTATION.get(planet)
    if ex:
        strong.append(ex)
    strong.extend(PLANET_OWN_SIGNS.get(planet, []))
    return strong


# Bhakut Dosh offsets that cause deal-breaker rejection in the matching engine
_BHAKUT_BAD_OFFSETS: Set[int] = {1, 5, 7, 11}  # 6-8 ({5,7}) + 2-12 ({1,11})


def _filter_bhakut_safe_signs(
    candidate_signs: List[str],
    user_moon_sign: str,
) -> List[str]:
    """De-prioritise (but keep) signs that form Bhakut Dosh with the user's Moon.

    The matching engine's Bhakut filter rejects pairs whose Moon signs
    have offsets in {1, 5, 7, 11} (2-12 or 6-8 patterns) unless the sign
    lords are mutual friends.

    Instead of removing bad-offset signs entirely (which could eliminate
    the true global-maximum partner), we move them to the END of the list
    so they are explored only after the safe signs.  This preserves the
    full search space while still prioritising safe combinations.

    Signs whose lords are mutual friends are kept in their original
    position (matching engine has the same exception).
    """
    user_idx = SIGN_INDEX.get(user_moon_sign)
    if user_idx is None:
        return candidate_signs  # can't filter, return as-is

    user_lord = SIGN_LORDS.get(user_moon_sign, "")

    safe: List[str] = []
    deprioritised: List[str] = []
    for sign in candidate_signs:
        idx = SIGN_INDEX.get(sign)
        if idx is None:
            safe.append(sign)
            continue
        offset_fwd = (idx - user_idx) % 12
        offset_bwd = (user_idx - idx) % 12
        if offset_fwd in _BHAKUT_BAD_OFFSETS or offset_bwd in _BHAKUT_BAD_OFFSETS:
            # Check lord-friendship exception
            cand_lord = SIGN_LORDS.get(sign, "")
            if user_lord and cand_lord and user_lord == cand_lord:
                safe.append(sign)  # same lord → always friendly
                continue
            # Check mutual friendship via BPHS table
            try:
                from app.core.reports.matching.config import are_lords_friends
                if are_lords_friends(user_lord, cand_lord):
                    safe.append(sign)
                    continue
            except ImportError:
                pass
            # No exception → de-prioritise (was: skip entirely)
            _log.debug("Bhakut soft-filter: de-prioritising %s (offset %d from %s)", sign, offset_fwd, user_moon_sign)
            deprioritised.append(sign)
            continue
        safe.append(sign)

    # Return safe first, then de-prioritised — nothing is lost
    return safe + deprioritised


def _need_weight(strength: float) -> float:
    """Convert user's planet strength to a need-weight for that constraint."""
    if strength < 40:
        return DNA_NEED_WEIGHT_WEAK     # 0.90 — user badly needs this
    elif strength > 70:
        return DNA_NEED_WEIGHT_STRONG   # 0.40 — user self-sufficient
    return DNA_NEED_WEIGHT_NEUTRAL      # 0.60


# ═══════════════════════════════════════════════════════════════════════════════
# Nakshatra-level ideal partner selection
# ═══════════════════════════════════════════════════════════════════════════════
# Scoring each of 27 nakshatras for Gana Koota, Tara Koota, Yoni Koota,
# and Nakshatra Lord compatibility — the four Moon-nakshatra-dependent
# factors in the matching engine (Emotional + Intimacy layers).
#
# Total possible points: Gana(15) + Tara(12) + Yoni(18) + NakLord(10) = 55 pts

_GANA_COMPAT_BP = {
    ("Deva", "Deva"):         1.0,
    ("Deva", "Manushya"):     0.65,
    ("Deva", "Rakshasa"):     0.1,
    ("Manushya", "Deva"):     0.65,
    ("Manushya", "Manushya"): 1.0,
    ("Manushya", "Rakshasa"): 0.4,
    ("Rakshasa", "Deva"):     0.1,
    ("Rakshasa", "Manushya"): 0.4,
    ("Rakshasa", "Rakshasa"): 1.0,
}

# Yoni compat matrix (mirrors layer_intimacy.py _YONI_COMPAT)
_YONI_COMPAT_BP = {
    ("Horse", "Horse"): 4, ("Horse", "Elephant"): 2, ("Horse", "Sheep"): 2,
    ("Horse", "Serpent"): 3, ("Horse", "Dog"): 2, ("Horse", "Cat"): 2,
    ("Horse", "Rat"): 2, ("Horse", "Cow"): 1, ("Horse", "Buffalo"): 0,
    ("Horse", "Tiger"): 1, ("Horse", "Hare"): 2, ("Horse", "Monkey"): 3,
    ("Horse", "Lion"): 1, ("Horse", "Mongoose"): 2,
    ("Elephant", "Elephant"): 4, ("Elephant", "Sheep"): 3, ("Elephant", "Serpent"): 3,
    ("Elephant", "Dog"): 2, ("Elephant", "Cat"): 2, ("Elephant", "Rat"): 2,
    ("Elephant", "Cow"): 2, ("Elephant", "Buffalo"): 3, ("Elephant", "Tiger"): 1,
    ("Elephant", "Hare"): 2, ("Elephant", "Monkey"): 2, ("Elephant", "Lion"): 0,
    ("Elephant", "Mongoose"): 2,
    ("Sheep", "Sheep"): 4, ("Sheep", "Serpent"): 2, ("Sheep", "Dog"): 1,
    ("Sheep", "Cat"): 2, ("Sheep", "Rat"): 1, ("Sheep", "Cow"): 3,
    ("Sheep", "Buffalo"): 2, ("Sheep", "Tiger"): 1, ("Sheep", "Hare"): 2,
    ("Sheep", "Monkey"): 0, ("Sheep", "Lion"): 1, ("Sheep", "Mongoose"): 2,
    ("Serpent", "Serpent"): 4, ("Serpent", "Dog"): 2, ("Serpent", "Cat"): 1,
    ("Serpent", "Rat"): 1, ("Serpent", "Cow"): 1, ("Serpent", "Buffalo"): 2,
    ("Serpent", "Tiger"): 2, ("Serpent", "Hare"): 2, ("Serpent", "Monkey"): 2,
    ("Serpent", "Lion"): 2, ("Serpent", "Mongoose"): 0,
    ("Dog", "Dog"): 4, ("Dog", "Cat"): 2, ("Dog", "Rat"): 1,
    ("Dog", "Cow"): 2, ("Dog", "Buffalo"): 2, ("Dog", "Tiger"): 1,
    ("Dog", "Hare"): 0, ("Dog", "Monkey"): 2, ("Dog", "Lion"): 2,
    ("Dog", "Mongoose"): 2,
    ("Cat", "Cat"): 4, ("Cat", "Rat"): 0, ("Cat", "Cow"): 2,
    ("Cat", "Buffalo"): 2, ("Cat", "Tiger"): 2, ("Cat", "Hare"): 2,
    ("Cat", "Monkey"): 2, ("Cat", "Lion"): 2, ("Cat", "Mongoose"): 2,
    ("Rat", "Rat"): 4, ("Rat", "Cow"): 2, ("Rat", "Buffalo"): 2,
    ("Rat", "Tiger"): 2, ("Rat", "Hare"): 2, ("Rat", "Monkey"): 2,
    ("Rat", "Lion"): 2, ("Rat", "Mongoose"): 2,
    ("Cow", "Cow"): 4, ("Cow", "Buffalo"): 3, ("Cow", "Tiger"): 0,
    ("Cow", "Hare"): 2, ("Cow", "Monkey"): 2, ("Cow", "Lion"): 1,
    ("Cow", "Mongoose"): 2,
    ("Buffalo", "Buffalo"): 4, ("Buffalo", "Tiger"): 1,
    ("Buffalo", "Hare"): 2, ("Buffalo", "Monkey"): 2,
    ("Buffalo", "Lion"): 1, ("Buffalo", "Mongoose"): 2,
    ("Tiger", "Tiger"): 4, ("Tiger", "Hare"): 1,
    ("Tiger", "Monkey"): 2, ("Tiger", "Lion"): 3, ("Tiger", "Mongoose"): 2,
    ("Hare", "Hare"): 4, ("Hare", "Monkey"): 2, ("Hare", "Lion"): 2,
    ("Hare", "Mongoose"): 2,
    ("Monkey", "Monkey"): 4, ("Monkey", "Lion"): 2, ("Monkey", "Mongoose"): 2,
    ("Lion", "Lion"): 4, ("Lion", "Mongoose"): 2,
    ("Mongoose", "Mongoose"): 4,
}

# Nakshatra lord cycle (1-based nakshatra index → lord planet)
_NAK_LORD_CYCLE = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]


def _get_yoni_animal(nak_idx: int) -> str:
    """Get yoni animal from nakshatra index (1-27)."""
    entry = NAKSHATRA_YONI.get(nak_idx)
    if isinstance(entry, dict):
        return entry.get("animal", "")
    return ""


def _yoni_compat_score(y1: str, y2: str) -> int:
    """Return Yoni compatibility (0-4), handling symmetry."""
    key = (y1, y2)
    if key in _YONI_COMPAT_BP:
        return _YONI_COMPAT_BP[key]
    key_rev = (y2, y1)
    if key_rev in _YONI_COMPAT_BP:
        return _YONI_COMPAT_BP[key_rev]
    if frozenset({y1, y2}) in YONI_ENEMIES:
        return 0
    return 2  # neutral


def _nak_lord(nak_idx: int) -> str:
    """Return the nakshatra lord for a 1-based nakshatra index."""
    return _NAK_LORD_CYCLE[(nak_idx - 1) % 9]


def compute_ideal_nakshatras(
    user_nak_idx: int,
    ideal_moon_signs: List[str],
) -> List[Dict[str, Any]]:
    """Score each of the 27 nakshatras for partner compatibility.

    Scores are based on the four nakshatra-dependent factors in the
    matching engine: Gana Koota (15pts), Tara Koota (12pts),
    Yoni Koota (18pts), Nakshatra Lord compatibility (10pts).

    Parameters
    ----------
    user_nak_idx : 1-based nakshatra index of the user's Moon
    ideal_moon_signs : Pre-filtered list of acceptable Moon signs

    Returns
    -------
    list of {nak_idx, score, max_score, gana_score, tara_score,
             yoni_score, lord_score, sign, details}
    sorted by score descending.
    """
    if not user_nak_idx or user_nak_idx < 1 or user_nak_idx > 27:
        return []

    user_gana = NAKSHATRA_GANA.get(user_nak_idx, "")
    user_yoni = _get_yoni_animal(user_nak_idx)
    user_lord = _nak_lord(user_nak_idx)

    # Which signs are acceptable? Map nakshatra to its approximate sign
    # Each sign spans 30° (2.25 nakshatras). Nak 1 starts at 0° Aries.
    acceptable_sign_indices = set()
    for s in ideal_moon_signs:
        idx = SIGN_INDEX.get(s)
        if idx is not None:
            acceptable_sign_indices.add(idx)

    results = []
    for nak_b in range(1, 28):
        # Determine which sign this nakshatra falls in (midpoint)
        nak_mid_deg = (nak_b - 1) * 13.3333 + 6.6667  # midpoint in degrees
        sign_idx = int(nak_mid_deg // 30) % 12
        sign_name = ZODIAC_SIGNS[sign_idx]

        # Filter: only include nakshatras whose sign is in ideal_moon_signs
        if acceptable_sign_indices and sign_idx not in acceptable_sign_indices:
            continue

        # 1. Gana Koota (0-15 pts)
        partner_gana = NAKSHATRA_GANA.get(nak_b, "")
        gana_compat = _GANA_COMPAT_BP.get((user_gana, partner_gana), 0.5)
        gana_score = round(gana_compat * 15.0, 2)

        # 2. Tara Koota (0-12 pts)
        dist_ab = ((nak_b - user_nak_idx) % 27) + 1
        dist_ba = ((user_nak_idx - nak_b) % 27) + 1
        tara_ab = ((dist_ab - 1) % 9) + 1
        tara_ba = ((dist_ba - 1) % 9) + 1
        ab_good = tara_ab in TARA_AUSPICIOUS
        ba_good = tara_ba in TARA_AUSPICIOUS
        if ab_good and ba_good:
            tara_score = 12.0
        elif ab_good or ba_good:
            tara_score = 7.0
        else:
            tara_score = 2.0

        # 3. Yoni Koota (0-18 pts)
        partner_yoni = _get_yoni_animal(nak_b)
        if user_yoni and partner_yoni:
            yoni_val = _yoni_compat_score(user_yoni, partner_yoni)
            yoni_score = yoni_val * 4.5  # 0→0, 1→4.5, 2→9, 3→13.5, 4→18
        else:
            yoni_score = 9.0  # neutral default

        # 4. Nakshatra Lord compatibility (0-10 pts)
        partner_lord = _nak_lord(nak_b)
        if user_lord and partner_lord:
            if user_lord == partner_lord:
                lord_score = 10.0
            elif partner_lord in MATCHING_FRIENDSHIPS.get(user_lord, {}).get("friends", []):
                lord_score = 7.5
            elif partner_lord in MATCHING_FRIENDSHIPS.get(user_lord, {}).get("neutral", []):
                lord_score = 5.0
            else:
                lord_score = 1.0
        else:
            lord_score = 5.0

        total = gana_score + tara_score + yoni_score + lord_score
        results.append({
            "nak_idx": nak_b,
            "score": round(total, 2),
            "max_score": 55.0,
            "gana_score": gana_score,
            "tara_score": tara_score,
            "yoni_score": yoni_score,
            "lord_score": lord_score,
            "sign": sign_name,
            "sign_idx": sign_idx,
        })

    # Sort by total score descending
    results.sort(key=lambda x: x["score"], reverse=True)
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Analytical Lagna Scoring
# ═══════════════════════════════════════════════════════════════════════════════
# For each of 12 possible partner lagnas, compute a weighted score based on
# overlay_a_in_b (user's planets in partner's houses) and partner's house-lord
# identities.  The lagna determines ALL 12 partner house signs (Whole Sign),
# so it is the single most impactful variable for house-dependent factors.

def _overlay_house(planet_sign_idx: int, partner_lagna_idx: int) -> int:
    """Compute which partner house a planet falls into (Whole Sign)."""
    return ((planet_sign_idx - partner_lagna_idx) % 12) + 1


def compute_ideal_lagnas(
    natal: Dict[str, Any],
    max_signs: int = IDEAL_LAGNA_MAX_SIGNS,
) -> List[Dict[str, Any]]:
    """Score all 12 possible partner lagnas by overlay quality.

    Evaluates where the user's planets land in a partner's houses for
    each candidate lagna and weights contribution from each matching layer.

    Parameters
    ----------
    natal     : User's D1 chart dict with planets, lagna, karakas
    max_signs : Maximum number of top lagnas to return

    Returns
    -------
    list of {sign, score, rank, detail} sorted by score descending.
    """
    user_planets = natal.get("planets", {})
    user_lagna_data = natal.get("lagna") or {}
    user_lagna_sign = user_lagna_data.get("sign", "")
    user_lagna_idx = SIGN_INDEX.get(user_lagna_sign, 0)
    user_lagna_lord = SIGN_LORDS.get(user_lagna_sign, "")

    # Collect user planet sign indices
    psign_idx: Dict[str, int] = {}
    for pname, pdata in user_planets.items():
        if isinstance(pdata, dict):
            rashi = pdata.get("rashi", "")
            idx = SIGN_INDEX.get(rashi)
            if idx is not None:
                psign_idx[pname] = idx

    # Derived house lords (user's chart)
    def _user_house_lord(offset: int) -> str:
        sign = ZODIAC_SIGNS[(user_lagna_idx + offset) % 12]
        return SIGN_LORDS.get(sign, "")

    h2L  = _user_house_lord(1)
    h3L  = _user_house_lord(2)
    h4L  = _user_house_lord(3)
    h5L  = _user_house_lord(4)
    h7L  = _user_house_lord(6)
    h8L  = _user_house_lord(7)
    h9L  = _user_house_lord(8)
    h10L = _user_house_lord(9)
    h11L = _user_house_lord(10)
    h12L = _user_house_lord(11)

    # DK and AK planets
    karakas = natal.get("karakas") or {}
    dk_planet = ""
    ak_planet = ""
    for k, v in karakas.items():
        if isinstance(v, dict):
            kr = v.get("karaka", "")
            if kr == "DK":
                dk_planet = k
            elif kr == "AK":
                ak_planet = k

    results = []

    for cand_lagna in ZODIAC_SIGNS:
        ci = SIGN_INDEX[cand_lagna]
        cand_lagna_lord = SIGN_LORDS.get(cand_lagna, "")
        cand_h7_sign = ZODIAC_SIGNS[(ci + 6) % 12]

        def _oh(planet: str) -> int:
            """Overlay house for planet in this candidate's chart."""
            return _overlay_house(psign_idx.get(planet, 0), ci)

        # ── Stability (weight 25%) ────────────────────────────────
        stab = 0.0

        # Factor 1: A's H7L overlay (9 max per side)
        if h7L in psign_idx:
            h = _oh(h7L)
            if h in {1, 7}:   stab += 9.0
            elif h in {4, 5, 9, 10}: stab += 6.5
            elif h in {6, 8, 12}:    stab += 0.0
            else:              stab += 3.0

        # Factor 2: A's Saturn overlay (+2.5 best, penalty for dusthana)
        if "Saturn" in psign_idx:
            h = _oh("Saturn")
            if h == 7:         stab += 2.5
            elif h in {1, 10}: stab += 2.0
            elif h in {9, 11}: stab += 1.5
            elif h in {4, 5}:  stab -= 2.0
            elif h in {6, 8, 12}: stab -= 2.0

        # Factor 5: A's DK overlay (6 max)
        if dk_planet and dk_planet in psign_idx:
            h = _oh(dk_planet)
            if h in {1, 7}:      stab += 6.0
            elif h in {4, 5, 9, 10}: stab += 4.0
            elif h not in {6, 8, 12}: stab += 2.0

        # Factor 6 partial: A's UL ≈ partner lagna (bonus if elements match)
        # UL approximation: H12 sign = partner lagna → +2
        user_h12_sign = ZODIAC_SIGNS[(user_lagna_idx + 11) % 12]
        if cand_lagna == user_h12_sign or cand_h7_sign == user_h12_sign:
            stab += 3.0

        score_stab = stab * 0.25

        # ── Karma (weight 20%) ────────────────────────────────────
        karma = 0.0

        # Factor 1: A's Rahu overlay
        if "Rahu" in psign_idx:
            h = _oh("Rahu")
            if h in {1, 7}:   karma += 4.0
            elif h in {5, 9}: karma += 3.0
            elif h in {4, 10}: karma += 2.5
            elif h in {6, 8, 12}: karma += 0.5
            else:              karma += 1.5

        # A's Ketu overlay
        if "Ketu" in psign_idx:
            h = _oh("Ketu")
            if h in {1, 7}:   karma += 3.5
            elif h in {5, 12}: karma += 2.5
            elif h in {4, 9, 10}: karma += 2.0
            else:              karma += 1.0

        # Factor 2: A's AK overlay (4 max)
        if ak_planet and ak_planet in psign_idx:
            h = _oh(ak_planet)
            if h in {1, 5, 7, 9}: karma += 4.0
            elif h in {4, 10}:     karma += 2.5

        # Factor 3: A's DK in B H{1,7} (5 max)
        if dk_planet and dk_planet in psign_idx:
            h = _oh(dk_planet)
            if h in {1, 7}:        karma += 5.0
            elif h in {4, 5, 9, 10}: karma += 3.0

        score_karma = karma * 0.20

        # ── Emotional (weight 18%) ────────────────────────────────
        emot = 0.0

        # Factor 5: A's H4L overlay (6 max)
        if h4L in psign_idx:
            h = _oh(h4L)
            if h in {1, 4, 7}: emot += 6.0
            elif h in {5, 9}:  emot += 5.0
            elif h not in {6, 8, 12}: emot += 3.0

        # Factor 6: A's Mercury overlay (3.5 max)
        if "Mercury" in psign_idx:
            h = _oh("Mercury")
            if h in {1, 3, 5, 7, 9, 11}: emot += 3.5
            elif h not in {6, 8, 12}:     emot += 1.5

        score_emot = emot * 0.18

        # ── Practical (weight 13%) ────────────────────────────────
        prac = 0.0

        # Factor 1: A's H10L overlay (5.5 max)
        if h10L in psign_idx:
            h = _oh(h10L)
            if h in {10, 1}:   prac += 5.5
            elif h in {2, 11}: prac += 5.0
            elif h in {4, 5, 7, 9}: prac += 4.0
            elif h in {6, 8, 12}: pass
            else:               prac += 2.5

        # Factor 2: A's Jupiter overlay (4.5 max)
        if "Jupiter" in psign_idx:
            h = _oh("Jupiter")
            if h in {2, 9, 11}:   prac += 4.5
            elif h in {1, 4, 5, 7, 10}: prac += 3.5
            elif h in {6, 8, 12}: prac += 0.5
            else:                  prac += 2.0

        # Factor 3: A's H2L overlay (4.5 max) + Venus in H2 (2.5)
        if h2L in psign_idx:
            h = _oh(h2L)
            if h in {2, 11, 9}:   prac += 4.5
            elif h in {1, 4, 5, 7, 10}: prac += 3.5

        if "Venus" in psign_idx:
            h = _oh("Venus")
            if h == 2: prac += 2.5

        # Factor 4: A's H11L overlay (4.5 max)
        if h11L in psign_idx:
            h = _oh(h11L)
            if h in {11, 2, 9}:   prac += 4.5
            elif h in {1, 4, 5, 7, 10}: prac += 3.5

        # Factor 6: A's Sun overlay (3.5 max)
        if "Sun" in psign_idx:
            h = _oh("Sun")
            if h in {10, 1}:  prac += 3.5
            elif h in {7, 5, 9}: prac += 2.5

        # Factor 7: A's H3L overlay (2.5 max)
        if h3L in psign_idx:
            h = _oh(h3L)
            if h in {3, 7, 1}:   prac += 2.5
            elif h in {4, 5, 9, 10}: prac += 1.5

        score_prac = prac * 0.13

        # ── Romantic (weight 10%) ─────────────────────────────────
        rom = 0.0

        # Factor 1: A's Mars in B H{5,7} + Venus in B H{1,7}
        if "Mars" in psign_idx:
            h = _oh("Mars")
            if h in {5, 7}: rom += 2.0

        if "Venus" in psign_idx:
            h = _oh("Venus")
            if h in {1, 7}: rom += 2.0

        # Factor 2: A's H7L in B H{1,7} (10 max)
        if h7L in psign_idx:
            h = _oh(h7L)
            if h in {1, 7}:   rom += 10.0
            elif h in {4, 5, 9, 10}: rom += 7.0
            elif h not in {6, 8, 12}: rom += 4.0

        # Factor 3: A's H5L in B H{1,5,7,9} (7.5 max)
        if h5L in psign_idx:
            h = _oh(h5L)
            if h in {1, 5, 7, 9}:    rom += 7.5
            elif h not in {6, 8, 12}: rom += 4.0

        # Factor 5: Lagna lord compatibility (10 max)
        if cand_lagna_lord and user_lagna_lord:
            friends = MATCHING_FRIENDSHIPS.get(user_lagna_lord, {}).get("friends", [])
            neutrals = MATCHING_FRIENDSHIPS.get(user_lagna_lord, {}).get("neutral", [])
            if cand_lagna_lord == user_lagna_lord:
                rom += 10.0
            elif cand_lagna_lord in friends:
                rom += 7.5
            elif cand_lagna_lord in neutrals:
                rom += 4.0
            else:
                rom += 1.0

        score_rom = rom * 0.10

        # ── Family (weight 8%) ────────────────────────────────────
        fam = 0.0

        # Factor 1: A's H5L in B H{5,9,1} (6 max) + Jupiter in B H5 (3)
        if h5L in psign_idx:
            h = _oh(h5L)
            if h in {5, 9, 1}:  fam += 6.0
            elif h in {4, 7, 10}: fam += 4.5
            elif h in {6, 8, 12}: fam += 0.5

        if "Jupiter" in psign_idx:
            h = _oh("Jupiter")
            if h == 5: fam += 3.0

        # Factor 2: A's Jupiter in B H{5,9,1} (4.5 max)
        if "Jupiter" in psign_idx:
            h = _oh("Jupiter")
            if h in {5, 9, 1}:   fam += 4.5
            elif h in {4, 7, 10}: fam += 3.0
            elif h in {6, 8, 12}: fam += 0.5

        # Factor 3: A's Moon/Venus in B H2 + H2L overlay
        if "Moon" in psign_idx and _oh("Moon") == 2:
            fam += 2.0
        if "Venus" in psign_idx and _oh("Venus") == 2:
            fam += 1.5
        if h2L in psign_idx:
            h = _oh(h2L)
            if h in {2, 4, 5}:   fam += 3.5
            elif h in {1, 7, 9, 10}: fam += 2.5

        # Factor 4: A's H4L in B H{4,1,7} (4.5) + Moon in H4 (2.5)
        if h4L in psign_idx:
            h = _oh(h4L)
            if h in {4, 1, 7}:   fam += 4.5
            elif h in {5, 9, 10}: fam += 3.0

        if "Moon" in psign_idx and _oh("Moon") == 4:
            fam += 2.5
        if "Venus" in psign_idx and _oh("Venus") == 4:
            fam += 1.0

        # Factor 5: A's H9L in B H{9,1,5} + Jupiter in H9
        if h9L in psign_idx:
            h = _oh(h9L)
            if h in {9, 1, 5}: fam += 2.5
        if "Jupiter" in psign_idx and _oh("Jupiter") == 9:
            fam += 1.5

        score_fam = fam * 0.08

        # ── Intimacy (weight 6%) ──────────────────────────────────
        inti = 0.0

        # Factor 1: A's H8L in B H{7,8,12} (5.5) + Venus/Mars/Moon in B H8
        if h8L in psign_idx:
            h = _oh(h8L)
            if h in {7, 8, 12}: inti += 5.5
            elif h in {1, 5}:   inti += 4.0

        if "Venus" in psign_idx and _oh("Venus") == 8:
            inti += 3.0
        if "Mars" in psign_idx and _oh("Mars") == 8:
            inti += 2.5
        if "Moon" in psign_idx and _oh("Moon") == 8:
            inti += 1.5

        # Factor 3: Venus/Mars/Moon in B H12 + H12L overlay
        if "Venus" in psign_idx and _oh("Venus") == 12:
            inti += 2.5
        if "Mars" in psign_idx and _oh("Mars") == 12:
            inti += 2.5
        if "Moon" in psign_idx and _oh("Moon") == 12:
            inti += 2.5
        if h12L in psign_idx:
            h = _oh(h12L)
            if h in {7, 8, 12}: inti += 2.0

        # Factor 5: A's Moon in B's Mars-ruled house + Mars in B H4
        mars_ruled_house_set = set()
        for ms in PLANET_OWN_SIGNS.get("Mars", []):
            ms_idx = SIGN_INDEX.get(ms)
            if ms_idx is not None:
                mars_ruled_house_set.add(((ms_idx - ci) % 12) + 1)
        if "Moon" in psign_idx and _oh("Moon") in mars_ruled_house_set:
            inti += 3.0
        if "Mars" in psign_idx and _oh("Mars") == 4:
            inti += 2.0

        # Factor 2 partial: A's Mars in B's Venus-ruled house
        venus_ruled_house_set = set()
        for vs in PLANET_OWN_SIGNS.get("Venus", []):
            vs_idx = SIGN_INDEX.get(vs)
            if vs_idx is not None:
                venus_ruled_house_set.add(((vs_idx - ci) % 12) + 1)
        if "Mars" in psign_idx and _oh("Mars") in venus_ruled_house_set:
            inti += 3.0
        if "Venus" in psign_idx:
            # A's Venus in B's Mars-ruled house
            mars_ruled = set()
            for ms in PLANET_OWN_SIGNS.get("Mars", []):
                ms_i = SIGN_INDEX.get(ms)
                if ms_i is not None:
                    mars_ruled.add(((ms_i - ci) % 12) + 1)
            if _oh("Venus") in mars_ruled:
                inti += 2.5

        score_inti = inti * 0.06

        # ── Total ─────────────────────────────────────────────────
        total = score_stab + score_karma + score_emot + score_prac + score_rom + score_fam + score_inti

        results.append({
            "sign": cand_lagna,
            "score": round(total, 3),
            "detail": {
                "stability": round(stab, 2),
                "karma": round(karma, 2),
                "emotional": round(emot, 2),
                "practical": round(prac, 2),
                "romantic": round(rom, 2),
                "family": round(fam, 2),
                "intimacy": round(inti, 2),
            },
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    top = results[:max_signs]
    _log.info(
        "Ideal lagnas: %s (top score=%.2f)",
        [r["sign"] for r in top],
        top[0]["score"] if top else 0,
    )
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# Blueprint generation
# ═══════════════════════════════════════════════════════════════════════════════

def generate_partner_blueprint(
    dna: Dict[str, Any],
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate an ideal partner planetary blueprint from the user's DNA.

    Parameters
    ----------
    dna   : Output of extract_relationship_dna()
    natal : User's D1 chart dict
    d9    : User's D9 chart dict (optional)

    Returns
    -------
    dict with:
      - planet_constraints : list of {planet, preferred_signs, avoid_signs,
                                       min_strength, weight, reason}
      - ideal_moon_signs, ideal_venus_signs, ideal_mars_signs, ideal_saturn_signs
      - ideal_lagna_elements
      - must_avoid : list of hard constraints
      - personality_profile : human-readable description
      - age_estimate : dict with likely age difference info
    """
    d9 = d9 or {}
    _log.info("Generating partner blueprint from relationship DNA")

    constraints: List[Dict[str, Any]] = []
    must_avoid: List[Dict[str, Any]] = []
    user_planets = natal.get("planets") or {}

    # ── Moon (Emotional) ─────────────────────────────────────────────
    em = dna.get("emotional", {})
    user_moon_elem = em.get("moon_element", "Fire")
    user_moon_str = em.get("moon_strength", 50)
    moon_afflicted = em.get("moon_afflicted", False)

    # Partner Moon should be in an element compatible with user's Moon
    ideal_moon_signs = _compatible_signs(user_moon_elem, 0.7)

    # ── Bhakut Dosh awareness: remove Moon signs that form 6-8 or 2-12 ──
    # The matching engine rejects pairs with these offsets (unless lord
    # friendship exception applies).  Filter NOW so the ephemeris search
    # only targets signs that can actually pass the Bhakut filter.
    user_moon_sign = (user_planets.get("Moon") or {}).get("rashi", "")
    if user_moon_sign:
        ideal_moon_signs = _filter_bhakut_safe_signs(ideal_moon_signs, user_moon_sign)

    # If user Moon is weak/afflicted → partner Moon must be STRONG and stable
    moon_min_str = 60.0 if user_moon_str < 40 or moon_afflicted else 30.0

    constraints.append({
        "planet": "Moon",
        "preferred_signs": ideal_moon_signs,
        "avoid_signs": [],
        "min_strength": moon_min_str,
        "weight": _need_weight(user_moon_str) * BLUEPRINT_WEIGHTS["moon_compat"],
        "reason": f"User Moon ({user_moon_elem}, str={user_moon_str:.0f}) {'negatively affected — ' if moon_afflicted else ''}needs compatible emotional anchor",
    })

    # ── Venus (Romantic) ─────────────────────────────────────────────
    rom = dna.get("romantic", {})
    user_venus_elem = rom.get("venus_element", "Fire")
    user_venus_str = rom.get("venus_strength", 50)
    user_venus_afflicted = rom.get("venus_afflicted", False)

    # Partner Venus should be in an element compatible with user's Mars
    # (Venus-Mars cross-chemistry is key)
    user_mars_elem = rom.get("mars_element", "Fire")
    ideal_venus_signs = _compatible_signs(user_mars_elem, 0.6)
    # Also prioritise strong Venus signs
    venus_strong = _best_signs_for_planet("Venus")
    # Merge (strong signs first, then compatible)
    ideal_venus_ranked = list(dict.fromkeys(venus_strong + ideal_venus_signs))

    # ── Venus–Mars conjunction targeting ──
    # If partner Venus is in the SAME SIGN as user's Mars, they form a
    # conjunction worth 8–14 pts (Romantic) + 9 pts (Intimacy) = up to 23 pts.
    # Prepend user's Mars sign at highest priority in Venus preferred list.
    user_mars_sign = (user_planets.get("Mars") or {}).get("rashi", "")
    if user_mars_sign and user_mars_sign not in ideal_venus_ranked[:1]:
        ideal_venus_ranked = [user_mars_sign] + [
            s for s in ideal_venus_ranked if s != user_mars_sign
        ]

    venus_avoid: List[str] = []
    if user_venus_afflicted:
        # If user Venus is afflicted, partner Venus must NOT also be afflicted
        # Avoid Rahu-conjunct Venus signs (approximation: avoid Rahu's sign)
        must_avoid.append({
            "condition": "Partner Venus closely aligned with Rahu/Mars",
            "severity": "high",
            "reason": "User Venus already negatively affected — double negative impact = relationship chaos",
        })

    constraints.append({
        "planet": "Venus",
        "preferred_signs": ideal_venus_ranked,
        "avoid_signs": venus_avoid,
        "min_strength": 55.0 if user_venus_afflicted else 30.0,
        "weight": _need_weight(user_venus_str) * BLUEPRINT_WEIGHTS["venus_mars_chem"],
        "reason": f"User Venus ({user_venus_elem}, str={user_venus_str:.0f}) — partner needs romantic compatibility",
    })

    # ── Mars (Physical Chemistry) ────────────────────────────────────
    user_mars_str = rom.get("mars_strength", 50)
    ideal_mars_signs = _compatible_signs(user_venus_elem, 0.6)
    mars_strong = _best_signs_for_planet("Mars")
    ideal_mars_ranked = list(dict.fromkeys(mars_strong + ideal_mars_signs))

    # ── Mars conjunction targeting ──
    # Partner Mars conjunct user Venus → 8–14 pts (Romantic) + 9 pts (Intimacy)
    # Partner Mars conjunct user Moon  → 6 pts (Intimacy Factor 5)
    # Prepend user's Venus sign and Moon sign for conjunction priority.
    user_venus_sign = (user_planets.get("Venus") or {}).get("rashi", "")
    if user_venus_sign and user_venus_sign not in ideal_mars_ranked[:2]:
        ideal_mars_ranked = [user_venus_sign] + [
            s for s in ideal_mars_ranked if s != user_venus_sign
        ]
    if user_moon_sign and user_moon_sign not in ideal_mars_ranked[:2]:
        ideal_mars_ranked = [user_moon_sign] + [
            s for s in ideal_mars_ranked if s != user_moon_sign
        ]

    # If user Mars is very strong, partner Mars ideally moderate (avoid
    # both partners being hyper-aggressive — Fire+Fire Mars)
    mars_avoid: List[str] = []
    if user_mars_str > 80 and user_mars_elem == "Fire":
        mars_avoid = ELEMENT_SIGNS.get("Fire", [])

    constraints.append({
        "planet": "Mars",
        "preferred_signs": ideal_mars_ranked,
        "avoid_signs": mars_avoid,
        "min_strength": 30.0,
        "weight": _need_weight(user_mars_str) * BLUEPRINT_WEIGHTS["venus_mars_chem"],
        "reason": f"User Mars ({user_mars_elem}, str={user_mars_str:.0f}) — partner Mars for physical chemistry balance",
    })

    # ── Saturn (Commitment) ──────────────────────────────────────────
    com = dna.get("commitment", {})
    user_saturn_str = com.get("saturn_strength", 50)

    ideal_saturn_signs = _best_signs_for_planet("Saturn")
    # Also add signs compatible with user's 7th lord element
    h7_lord = com.get("seventh_lord", "Venus")
    h7_lord_elem = SIGN_ELEMENT.get(
        (natal.get("planets") or {}).get(h7_lord, {}).get("rashi", "Aries"), "Fire"
    )
    ideal_saturn_signs += _compatible_signs(h7_lord_elem, 0.7)
    ideal_saturn_signs = list(dict.fromkeys(ideal_saturn_signs))

    constraints.append({
        "planet": "Saturn",
        "preferred_signs": ideal_saturn_signs,
        "avoid_signs": [PLANET_DEBILITATION.get("Saturn", "Aries")],
        "min_strength": 55.0 if user_saturn_str < 40 else 30.0,
        "weight": _need_weight(user_saturn_str) * BLUEPRINT_WEIGHTS["saturn_stability"],
        "reason": f"User Saturn (str={user_saturn_str:.0f}) — partner needs commitment capacity",
    })

    # ── Jupiter (Dharma) ─────────────────────────────────────────────
    dhr = dna.get("dharma", {})
    user_jupiter_str = dhr.get("jupiter_strength", 50)

    ideal_jupiter_signs = _best_signs_for_planet("Jupiter")
    constraints.append({
        "planet": "Jupiter",
        "preferred_signs": ideal_jupiter_signs,
        "avoid_signs": [PLANET_DEBILITATION.get("Jupiter", "Capricorn")],
        "min_strength": 50.0 if user_jupiter_str < 40 else 25.0,
        "weight": _need_weight(user_jupiter_str) * BLUEPRINT_WEIGHTS["jupiter_dharma"],
        "reason": f"User Jupiter (str={user_jupiter_str:.0f}) — partner needs spiritual alignment",
    })

    # ── Rahu/Ketu (Karmic) ───────────────────────────────────────────
    kar = dna.get("karmic", {})
    user_rahu_house = kar.get("rahu_house", 0)

    # If user has Rahu in H7 → partner should NOT also have Rahu in H7
    if user_rahu_house == 7:
        must_avoid.append({
            "condition": "Partner Rahu in H7",
            "severity": "high",
            "reason": "User already has Rahu in H7 — double obsession pattern destructive",
        })
        # Partner should have strong Jupiter for grounding
        constraints.append({
            "planet": "Jupiter",
            "preferred_signs": _best_signs_for_planet("Jupiter"),
            "avoid_signs": [],
            "min_strength": 60.0,
            "weight": 0.90 * BLUEPRINT_WEIGHTS["rahu_ketu_karma"],
            "reason": "User Rahu-H7 — partner needs strong Jupiter to ground destiny-related intensity",
        })

    # ── Rahu/Ketu Sign Targeting (Karmic Axis Alignment) ────────────
    # The Karma layer awards up to 28 pts for nodal axis overlay + alignment.
    # Best placement: partner's Rahu on user's 1-7 axis (lagna / 7th sign)
    # because then both nodes fall in kendra houses.  Axis swap (partner
    # Rahu = user Ketu) adds a further 2-pt bonus.
    user_rahu_sign = (user_planets.get("Rahu") or {}).get("rashi", "")
    user_ketu_sign = (user_planets.get("Ketu") or {}).get("rashi", "")

    # Signs where partner Rahu would achieve maximum overlay + conjunction
    ideal_rahu_signs: List[str] = []
    # Priority 1: user's lagna sign + 7th sign → Rahu/Ketu in H1+H7
    lagna_sign = (natal.get("lagna") or {}).get("sign", "")
    if lagna_sign:
        _opp = ZODIAC_SIGNS[(SIGN_INDEX.get(lagna_sign, 0) + 6) % 12]
        for s in (lagna_sign, _opp):
            if s and s not in ideal_rahu_signs:
                ideal_rahu_signs.append(s)
    # Priority 2: user Rahu sign → Rahu-Rahu conjunction (Factor 7, 6 pts)
    # Priority 3: user Ketu sign → axis swap bonus (Factor 1, 2 pts)
    for s in (user_rahu_sign, user_ketu_sign):
        if s and s not in ideal_rahu_signs:
            ideal_rahu_signs.append(s)
    # Priority 4: user H5 and H9 → trines (3 pts per direction in Factor 1)
    if lagna_sign:
        for offset in (4, 8):  # H5 and H9
            trine_sign = ZODIAC_SIGNS[(SIGN_INDEX.get(lagna_sign, 0) + offset) % 12]
            if trine_sign and trine_sign not in ideal_rahu_signs:
                ideal_rahu_signs.append(trine_sign)

    if ideal_rahu_signs:
        constraints.append({
            "planet": "Rahu",
            "preferred_signs": ideal_rahu_signs,
            "avoid_signs": [],
            "min_strength": 0.0,
            # Very low weight: Rahu is in SLOW_PLANETS, so it affects Pass-1
            # (monthly scan).  A high weight here would displace windows whose
            # Moon/Venus placements are better.  Moderate weight so it
            # contributes to Pass-1 scoring without dominating.
            "weight": 0.02,
            "reason": (
                f"Destiny-related axis alignment — partner Rahu ideally in "
                f"{', '.join(ideal_rahu_signs[:3])} for maximum Destiny layer score"
            ),
        })
        _log.info("Rahu constraint: ideal signs=%s (user Rahu=%s, Ketu=%s, lagna=%s)",
                   ideal_rahu_signs, user_rahu_sign, user_ketu_sign, lagna_sign)

    # Mercury (Communication) — lighter constraint
    constraints.append({
        "planet": "Mercury",
        "preferred_signs": _compatible_signs(user_moon_elem, 0.5),
        "avoid_signs": [],
        "min_strength": 25.0,
        "weight": DNA_NEED_WEIGHT_NEUTRAL * BLUEPRINT_WEIGHTS["mercury_comm"],
        "reason": "Communication compatibility via Mercury-Moon element alignment",
    })

    # ── Lagna (Ascendant) ────────────────────────────────────────────
    user_lagna_sign = ""
    lagna_data = natal.get("lagna") or {}
    if isinstance(lagna_data, dict):
        user_lagna_sign = lagna_data.get("sign", "")
    user_lagna_elem = sign_to_element(user_lagna_sign) if user_lagna_sign else "Fire"
    ideal_lagna_elements = _compatible_elements(user_lagna_elem, 0.7)

    # ── D9 cross-support ─────────────────────────────────────────────
    d9_profile = dna.get("d9_profile", {})
    d9_7th_lord = d9_profile.get("d9_seventh_lord", "")
    d9_requirements = {}
    if d9_7th_lord:
        d9_requirements["d9_seventh_lord_strong"] = True
        d9_requirements["d9_seventh_lord_planet"] = d9_7th_lord

    # ── Age estimate ─────────────────────────────────────────────────
    dk_info = dna.get("darakaraka", {})
    dk_planet = dk_info.get("dk_planet", "Venus")
    age_skew_dk = DK_AGE_SKEW.get(dk_planet, 0.0)
    age_skew_7th = SEVENTH_LORD_AGE_SKEW.get(h7_lord, 0.0)
    avg_skew = (age_skew_dk + age_skew_7th) / 2.0

    age_estimate = {
        "likely_age_difference": round(avg_skew, 1),
        "range_min": round(avg_skew - 3, 1),
        "range_max": round(avg_skew + 3, 1),
        "dk_contribution": age_skew_dk,
        "seventh_lord_contribution": age_skew_7th,
        "description": (
            f"Partner likely {'older by ~{:.0f} years'.format(abs(avg_skew))}" if avg_skew > 1
            else f"Partner likely {'younger by ~{:.0f} years'.format(abs(avg_skew))}" if avg_skew < -1
            else "Partner likely similar age"
        ),
    }

    # ── Personality profile (human-readable) ─────────────────────────
    profile_parts = []
    profile_parts.append(f"Ideal partner Moon: {user_moon_elem}-compatible element — {MOON_ARCHETYPE.get(user_moon_elem, '')}")
    profile_parts.append(f"Ideal partner Venus: strong, in {', '.join(ideal_venus_ranked[:3])} — romantic chemistry")
    if user_saturn_str < 40:
        profile_parts.append("Partner must provide stability (strong Saturn)")
    if user_venus_afflicted:
        profile_parts.append("Partner's Venus must be not negatively affected (no Rahu/Mars close alignment)")
    profile_parts.append(f"Spouse indicator planet suggests: {dk_info.get('label', 'N/A')}")

    # ── Collect sign-level ideal lists ───────────────────────────────
    ideal_saturn_signs_final = [c["preferred_signs"] for c in constraints if c["planet"] == "Saturn"]
    ideal_saturn_list = ideal_saturn_signs_final[0] if ideal_saturn_signs_final else []

    # ── Analytical lagna scoring ─────────────────────────────────────
    # Score all 12 partner lagnas based on overlay_a_in_b analysis across
    # all 7 matching layers.  The top N signs are used by the simulator
    # to select birth times that produce the ideal partner ascendant.
    lagna_analysis = compute_ideal_lagnas(natal)
    ideal_lagna_signs = [r["sign"] for r in lagna_analysis[:IDEAL_LAGNA_MAX_SIGNS]]
    _log.info("Ideal partner lagnas: %s", ideal_lagna_signs)

    # ── User's current Vimshottari mahadasha lord ────────────────────
    # Used by the simulator for dasha-alignment bonus on combined score.
    user_mahadasha_lord = ""
    vim_data = natal.get("vimshottari") or {}
    cm = vim_data.get("current_mahadasha")
    if isinstance(cm, dict):
        user_mahadasha_lord = cm.get("lord", "")
    elif isinstance(cm, str):
        user_mahadasha_lord = cm
    if not user_mahadasha_lord:
        # Try deriving from period list
        periods = vim_data.get("mahadasha", [])
        if periods:
            from datetime import date as _date
            today = _date.today().isoformat()
            for p in periods:
                if p.get("start", "") <= today <= p.get("end", ""):
                    user_mahadasha_lord = p.get("planet", "")
                    break

    # ── Nakshatra-level optimization ─────────────────────────────────
    # Score each nakshatra for Gana + Tara + Yoni + Nak Lord factors
    # to guide the simulator toward the highest-scoring Moon nakshatras.
    user_moon_data = (natal.get("planets") or {}).get("Moon", {})
    user_nak_idx = user_moon_data.get("nakshatra_index")
    ideal_nakshatras = []
    ideal_nak_indices = []
    if user_nak_idx:
        try:
            user_nak_idx_int = int(user_nak_idx)
            ideal_nakshatras = compute_ideal_nakshatras(user_nak_idx_int, ideal_moon_signs)
            # Keep top nakshatras (score ≥ 70% of max 55 = 38.5)
            ideal_nak_indices = [
                n["nak_idx"] for n in ideal_nakshatras
                if n["score"] >= 35.0  # ~64% of max
            ]
            if not ideal_nak_indices and ideal_nakshatras:
                # Fallback: take top 6
                ideal_nak_indices = [n["nak_idx"] for n in ideal_nakshatras[:6]]
            _log.info("Ideal nakshatras for partner Moon: %s (top score=%.1f/55)",
                      ideal_nak_indices, ideal_nakshatras[0]["score"] if ideal_nakshatras else 0)
        except (ValueError, TypeError):
            _log.debug("Could not parse user nakshatra index: %s", user_nak_idx)

    blueprint = {
        "planet_constraints": constraints,
        "ideal_moon_signs": ideal_moon_signs,
        "ideal_moon_nakshatras": ideal_nak_indices,
        "ideal_nakshatras_detail": ideal_nakshatras[:10],  # top 10 for diagnostics
        "ideal_venus_signs": ideal_venus_ranked[:8],
        "ideal_mars_signs": ideal_mars_ranked[:8],
        "ideal_saturn_signs": ideal_saturn_list[:6],
        "ideal_jupiter_signs": ideal_jupiter_signs,
        "ideal_rahu_signs": ideal_rahu_signs,
        "ideal_lagna_signs": ideal_lagna_signs,
        "ideal_lagna_analysis": lagna_analysis[:6],  # top 6 for diagnostics
        "ideal_lagna_elements": ideal_lagna_elements,
        "user_mahadasha_lord": user_mahadasha_lord,
        "must_avoid": must_avoid,
        "d9_requirements": d9_requirements,
        "age_estimate": age_estimate,
        "personality_profile": " | ".join(profile_parts),
        "blueprint_weights": BLUEPRINT_WEIGHTS,
    }

    _log.info("Partner blueprint generated: %d constraints, %d avoid rules",
              len(constraints), len(must_avoid))

    return blueprint
