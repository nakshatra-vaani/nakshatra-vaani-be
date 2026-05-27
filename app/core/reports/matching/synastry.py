"""
matching/synastry.py
--------------------
Cross-chart synastry engine — the analytical backbone for all 7 compatibility layers.

Overlays one person's planets onto the other's house system, detects cross-chart
graha drishti and rashi drishti, finds planet-on-planet conjunctions, and evaluates
the benefic/malefic impact of each planet in the partner's houses.

All functions are pure (no DB dependency) and work on the pre-computed natal dicts.

Classical sources: BPHS (Parashara), Saravali (Kalyana Varma), Phaladeepika (Mantreswara).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from .config import (
    ZODIAC_SIGNS, SIGN_INDEX, SIGN_LORDS,
    PLANET_OWN_SIGNS, PLANET_EXALTATION, PLANET_DEBILITATION,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES, UPACHAYA_HOUSES,
    ASPECT_SIGN_DISTANCES, RASHI_DRISHTI_TABLE,
    SIGN_ELEMENT, ELEMENT_COMPAT, FRIENDSHIPS,
)
from app.core.analysis.dignity_resolver import get_resolved_dignity
from app.core.analysis.affliction_resolver import aff_mult


# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _sign_index(sign_name: str) -> int:
    """Return 0-based zodiac index for a sign name; -1 if unknown."""
    return SIGN_INDEX.get(sign_name, -1)


def _sign_from_longitude(lng: float) -> str:
    """Return sign name from sidereal longitude."""
    idx = int(lng // 30) % 12
    return ZODIAC_SIGNS[idx]


def _house_of_longitude(lng: float, house_cusps: Dict[str, float]) -> int:
    """Determine which house a longitude falls in (Whole-Sign System).

    In WSS the cusp of H1 defines the starting sign; each subsequent
    sign maps to the next house.
    """
    if not house_cusps:
        return 0
    h1_sign_idx = -1
    h1_data = house_cusps.get("H1")
    if isinstance(h1_data, dict):
        h1_sign = h1_data.get("sign", "")
        h1_sign_idx = _sign_index(h1_sign)
    if h1_sign_idx < 0:
        return 0
    planet_sign_idx = int(lng // 30) % 12
    return ((planet_sign_idx - h1_sign_idx) % 12) + 1


def _planet_dignity(planet_name: str, sign: str) -> str:
    """Return classical dignity of a planet in a given sign."""
    if PLANET_EXALTATION.get(planet_name) == sign:
        return "exalted"
    if PLANET_DEBILITATION.get(planet_name) == sign:
        return "debilitated"
    if sign in PLANET_OWN_SIGNS.get(planet_name, []):
        return "own"
    # Check friendship via data
    lord = SIGN_LORDS.get(sign)
    if lord and planet_name in FRIENDSHIPS.get(lord, {}).get("friends", []):
        return "friend"
    if lord and planet_name in FRIENDSHIPS.get(lord, {}).get("enemies", []):
        return "enemy"
    return "neutral"


def _is_benefic_impact(planet: str, dignity: str) -> bool:
    """Determine whether a planet's impact in a house is benefic.

    Benefic = natural benefic in good dignity, or natural malefic in debilitation
    (weakened malefic = less harmful).  Nuanced scoring is done per-layer.
    """
    if planet in NATURAL_BENEFICS:
        return dignity not in ("debilitated", "enemy")
    # Natural malefic in good dignity is still malefic (except in upachaya houses)
    return False


def _get_planet_rashi_index(planet_data: dict) -> int:
    """Extract 0-based rashi index from a planet data dict."""
    ri = planet_data.get("rashi_index")
    if ri is not None:
        return int(ri)
    rashi = planet_data.get("rashi", "")
    return _sign_index(rashi)


def _get_planet_house(planet_data: dict) -> Optional[int]:
    """Get 1-based house number from planet data."""
    h = planet_data.get("house")
    return int(h) if h is not None else None


def _house_lord(house_no: int, houses: dict) -> Optional[str]:
    """Return the lord of a given house number."""
    hk = f"H{house_no}"
    hd = houses.get(hk, {})
    if isinstance(hd, dict):
        return hd.get("lord")
    return None


def _lord_house(lord: str, planets: dict) -> Optional[int]:
    """Return the house number occupied by the given planet (lord)."""
    pd = planets.get(lord, {})
    if isinstance(pd, dict):
        h = pd.get("house")
        return int(h) if h is not None else None
    return None


def _planets_in_house(house_no: int, houses: dict) -> List[str]:
    """Return list of planets in a given house."""
    hk = f"H{house_no}"
    hd = houses.get(hk, {})
    return list(hd.get("planets", [])) if isinstance(hd, dict) else []


# ═══════════════════════════════════════════════════════════════════════════════
# Core Synastry Functions
# ═══════════════════════════════════════════════════════════════════════════════

def overlay_planets_in_houses(
    planets_a: Dict[str, dict],
    houses_b: Dict[str, dict],
    natal_a: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Place each of A's planets into B's house system.

    Returns a map::

        {
          "Sun": {
            "longitude": 123.45,
            "house_in_partner": 5,
            "sign": "Leo",
            "dignity_in_partner": "own",
            "effective_dignity": "own",
            "is_benefic_impact": True,
            "is_nbr": False,
          },
          ...
        }

    Uses Whole-Sign System: B's H1 sign defines the reference; each subsequent
    sign maps to the next house.

    When *natal_a* is provided, includes resolved dignity information
    (NBR, vargottama, exchange, protection status) from the dignity_resolver.
    """
    result: Dict[str, Dict[str, Any]] = {}

    for pname, pdata in planets_a.items():
        if not isinstance(pdata, dict) or "longitude" not in pdata:
            continue
        lng = float(pdata["longitude"])
        sign = _sign_from_longitude(lng)
        house = _house_of_longitude(lng, houses_b)
        dignity = _planet_dignity(pname, sign)

        # Get resolved natal dignity (from the source chart, not partner context)
        resolved = get_resolved_dignity(pname, natal_a) if natal_a else {}
        eff_dig = resolved.get("effective_dignity", dignity) if resolved else dignity
        is_nbr = resolved.get("is_nbr", False) if resolved else False
        is_vargottama = resolved.get("is_vargottama", False) if resolved else False
        is_protected = resolved.get("is_protected", False) if resolved else False

        is_yoga_amplified = resolved.get("is_yoga_amplified", False) if resolved else False
        is_moolatrikona = resolved.get("is_moolatrikona", False) if resolved else False

        result[pname] = {
            "longitude": lng,
            "house_in_partner": house,
            "sign": sign,
            "dignity_in_partner": dignity,
            "effective_dignity": eff_dig,
            "is_benefic_impact": _is_benefic_impact(pname, eff_dig if eff_dig in
                ("exalted", "own", "friend", "enemy", "debilitated", "neutral") else dignity),
            "is_nbr": is_nbr,
            "is_vargottama": is_vargottama,
            "is_protected": is_protected,
            "is_yoga_amplified": is_yoga_amplified,
            "is_moolatrikona": is_moolatrikona,
            "retro": pdata.get("retro", False),
            "original_house": _get_planet_house(pdata),
        }
    return result


def cross_chart_aspects(
    planets_a: Dict[str, dict],
    planets_b: Dict[str, dict],
) -> List[Dict[str, Any]]:
    """Detect all graha drishti from A's planets to B's planets.

    Uses classical Parashara sign-based aspects: a planet in sign X aspects
    every planet in sign (X + distance) % 12.

    Returns list of::

        {
          "from_planet": str,    "from_chart": "A",
          "to_planet": str,      "to_chart": "B",
          "aspect_type": "180° aspect",
          "sign_distance": int,  "is_mutual": bool,
          "from_sign": str,      "to_sign": str,
        }
    """
    # Build sign-index → planet list for chart B
    sign_to_planets_b: Dict[int, List[str]] = {}
    for pname, pdata in planets_b.items():
        if isinstance(pdata, dict) and "longitude" in pdata:
            sidx = int(float(pdata["longitude"]) // 30) % 12
            sign_to_planets_b.setdefault(sidx, []).append(pname)

    # Build reverse map for mutual detection (B→A)
    sign_to_planets_a: Dict[int, List[str]] = {}
    for pname, pdata in planets_a.items():
        if isinstance(pdata, dict) and "longitude" in pdata:
            sidx = int(float(pdata["longitude"]) // 30) % 12
            sign_to_planets_a.setdefault(sidx, []).append(pname)

    aspects: List[Dict[str, Any]] = []
    seen_pairs: Set[frozenset] = set()

    for p1, v1 in planets_a.items():
        if not isinstance(v1, dict) or "longitude" not in v1:
            continue
        lng1 = float(v1["longitude"])
        src_sign = int(lng1 // 30) % 12
        distances = ASPECT_SIGN_DISTANCES.get(p1, [6])

        for dist in distances:
            tgt_sign = (src_sign + dist) % 12
            targets = sign_to_planets_b.get(tgt_sign, [])
            for p2 in targets:
                pair = frozenset({("A", p1), ("B", p2)})
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)

                # Check if B's planet also aspects back to A's planet
                lng2 = float(planets_b[p2]["longitude"])
                p2_sign = int(lng2 // 30) % 12
                p2_distances = ASPECT_SIGN_DISTANCES.get(p2, [6])
                is_mutual = any(
                    (p2_sign + d) % 12 == src_sign for d in p2_distances
                )

                angle = dist * 30
                aspects.append({
                    "from_planet": p1, "from_chart": "A",
                    "to_planet": p2, "to_chart": "B",
                    "aspect_type": f"{angle}° aspect",
                    "sign_distance": dist,
                    "is_mutual": is_mutual,
                    "from_sign": ZODIAC_SIGNS[src_sign],
                    "to_sign": ZODIAC_SIGNS[tgt_sign],
                })

    return aspects


def cross_rashi_drishti(
    planets_a: Dict[str, dict],
    planets_b: Dict[str, dict],
) -> List[Dict[str, Any]]:
    """Find rashi drishti (sign-to-sign aspects) between two charts.

    Rashi drishti is always mutual. Chara→Sthira (excluding adjacent),
    Sthira→Chara (excluding adjacent), Dual→all other Duals.

    Returns list of::

        {
          "planet_a": str, "sign_a": str,
          "planet_b": str, "sign_b": str,
          "mutual": True,
        }
    """
    results: List[Dict[str, Any]] = []
    seen: Set[frozenset] = set()

    for pa, va in planets_a.items():
        if not isinstance(va, dict) or "longitude" not in va:
            continue
        sign_a_idx = int(float(va["longitude"]) // 30) % 12
        target_signs = RASHI_DRISHTI_TABLE.get(sign_a_idx, [])

        for pb, vb in planets_b.items():
            if not isinstance(vb, dict) or "longitude" not in vb:
                continue
            sign_b_idx = int(float(vb["longitude"]) // 30) % 12

            if sign_b_idx in target_signs:
                pair = frozenset({("A", pa), ("B", pb)})
                if pair not in seen:
                    seen.add(pair)
                    results.append({
                        "planet_a": pa,
                        "sign_a": ZODIAC_SIGNS[sign_a_idx],
                        "planet_b": pb,
                        "sign_b": ZODIAC_SIGNS[sign_b_idx],
                        "mutual": True,
                    })

    return results


def planet_conjunctions(
    planets_a: Dict[str, dict],
    planets_b: Dict[str, dict],
    orb_degrees: float = 10.0,
) -> List[Dict[str, Any]]:
    """Find same-sign conjunctions between two charts within an orb.

    A conjunction occurs when a planet from A and a planet from B occupy
    the same sign and are within *orb_degrees* of each other.

    Returns list of::

        {
          "planet_a": str, "planet_b": str,
          "sign": str, "orb": float,
          "tight": bool,  # orb <= 5°
        }
    """
    results: List[Dict[str, Any]] = []
    for pa, va in planets_a.items():
        if not isinstance(va, dict) or "longitude" not in va:
            continue
        lng_a = float(va["longitude"])
        sign_a = int(lng_a // 30) % 12

        for pb, vb in planets_b.items():
            if not isinstance(vb, dict) or "longitude" not in vb:
                continue
            lng_b = float(vb["longitude"])
            sign_b = int(lng_b // 30) % 12

            if sign_a != sign_b:
                continue

            diff = abs(lng_a - lng_b)
            if diff > 180:
                diff = 360 - diff

            if diff <= orb_degrees:
                results.append({
                    "planet_a": pa,
                    "planet_b": pb,
                    "sign": ZODIAC_SIGNS[sign_a],
                    "orb": round(diff, 2),
                    "tight": diff <= 5.0,
                })

    return results


def evaluate_planet_impact(
    planet_name: str,
    planet_data: dict,
    target_house: int,
    target_houses: dict,
    natal: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assess the impact of one person's planet in the partner's house.

    When *natal* is provided, uses resolved dignity from the dignity_resolver
    so that NBR-cancelled debilitation doesn't penalise the score.
    """
    lng = float(planet_data.get("longitude", 0))
    sign = _sign_from_longitude(lng)
    raw_dignity = _planet_dignity(planet_name, sign)
    retro = planet_data.get("retro", False)

    # Use effective dignity from resolver when available
    resolved = get_resolved_dignity(planet_name, natal) if natal else {}
    eff_dig = resolved.get("effective_dignity", raw_dignity) if resolved else raw_dignity
    is_nbr = resolved.get("is_nbr", False) if resolved else False

    # Map effective dignity back to standard categories for scoring
    if eff_dig in ("exalted", "own", "friend", "enemy", "debilitated", "neutral"):
        dignity = eff_dig
    elif "nbr" in str(eff_dig) or "reversed" in str(eff_dig) or "exchange" in str(eff_dig):
        dignity = "neutral"  # Cancelled debilitation → treat as neutral
    elif "protected" in str(eff_dig):
        dignity = "enemy"  # Still weak, but not as bad as debilitated
    else:
        dignity = raw_dignity

    # Base nature
    nature = "benefic" if planet_name in NATURAL_BENEFICS else "malefic"

    # Impact score: -1.0 (very harmful) to +1.0 (very beneficial)
    score = 0.0

    if nature == "benefic":
        score += 0.5
        if dignity in ("exalted", "own"):
            score += 0.3
        elif dignity == "friend":
            score += 0.1
        elif dignity == "debilitated":
            score -= 0.3
        elif dignity == "enemy":
            score -= 0.2
    else:
        score -= 0.3
        if dignity in ("exalted", "own"):
            # Strong malefic = more powerful harm (except in upachaya)
            if target_house in UPACHAYA_HOUSES:
                score += 0.4  # malefics do well in upachaya
            else:
                score -= 0.2
        elif dignity == "debilitated":
            score += 0.2  # weakened malefic = less harm
        elif dignity == "enemy":
            score -= 0.2

    # NBR bonus for benefic: cancelled debilitation is a special case
    if is_nbr and nature == "benefic" and raw_dignity == "debilitated":
        score += 0.3  # Recover the penalty + slight positive (transformed strength)

    # House context bonus
    if target_house in KENDRA_HOUSES or target_house in TRINE_HOUSES:
        score += 0.1
    elif target_house in DUSTHANA_HOUSES:
        score -= 0.1

    # Retrograde intensification
    if retro:
        score *= 1.15

    score = max(-1.0, min(1.0, score))

    desc_parts = [f"{planet_name} ({nature})"]
    desc_parts.append(f"in partner's H{target_house}")
    desc_parts.append(f"dignity: {dignity}")
    if is_nbr:
        desc_parts.append("NBR cancellation active")
    if retro:
        desc_parts.append("retrograde (intensified)")

    return {
        "planet": planet_name,
        "house": target_house,
        "nature": nature,
        "dignity": dignity,
        "raw_dignity": raw_dignity,
        "is_nbr": is_nbr,
        "impact_score": round(score, 3),
        "description": " | ".join(desc_parts),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# High-level synastry builder
# ═══════════════════════════════════════════════════════════════════════════════

def build_synastry(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
) -> Dict[str, Any]:
    """Build a complete bidirectional synastry analysis between two charts.

    Returns::

        {
          "overlay_a_in_b": {...},  # A's planets in B's houses
          "overlay_b_in_a": {...},  # B's planets in A's houses
          "graha_aspects": [...],   # cross-chart graha drishti
          "rashi_aspects": [...],   # cross-chart rashi drishti
          "conjunctions": [...],    # same-sign conjunctions within orb
          "impact_a_on_b": [...],   # impact evaluation of A's planets on B
          "impact_b_on_a": [...],   # impact evaluation of B's planets on A
        }
    """
    planets_a = natal_a.get("planets", {})
    planets_b = natal_b.get("planets", {})
    houses_a = natal_a.get("houses", {})
    houses_b = natal_b.get("houses", {})

    # Overlays — pass natal for dignity resolution
    overlay_ab = overlay_planets_in_houses(planets_a, houses_b, natal_a=natal_a)
    overlay_ba = overlay_planets_in_houses(planets_b, houses_a, natal_a=natal_b)

    # Cross-chart aspects — bidirectional: A→B and B→A
    graha_asp_ab = cross_chart_aspects(planets_a, planets_b)
    graha_asp_ba = cross_chart_aspects(planets_b, planets_a)
    # Merge B→A into A→B, marking B→A entries with swapped chart labels
    seen_pairs = {frozenset({(a.get('from_chart','A'), a.get('from_planet','')),
                             (a.get('to_chart','B'), a.get('to_planet',''))})
                  for a in graha_asp_ab}
    for asp in graha_asp_ba:
        # B→A entries come back with from_chart='A', to_chart='B' (wrong)
        # Swap labels: the "from" is really B, "to" is really A
        relabeled = {**asp,
                     "from_chart": "B", "to_chart": "A",
                     "from_planet": asp["from_planet"],
                     "to_planet": asp["to_planet"]}
        pair = frozenset({("B", asp["from_planet"]), ("A", asp["to_planet"])})
        if pair not in seen_pairs:
            seen_pairs.add(pair)
            graha_asp_ab.append(relabeled)
    graha_asp = graha_asp_ab
    rashi_asp = cross_rashi_drishti(planets_a, planets_b)

    # Conjunctions
    conj = planet_conjunctions(planets_a, planets_b)

    # Impact evaluations
    impact_ab = []
    for pname, pinfo in overlay_ab.items():
        h = pinfo.get("house_in_partner", 0)
        if h > 0:
            pdata = planets_a.get(pname, {})
            impact_ab.append(evaluate_planet_impact(pname, pdata, h, houses_b, natal=natal_a))

    impact_ba = []
    for pname, pinfo in overlay_ba.items():
        h = pinfo.get("house_in_partner", 0)
        if h > 0:
            pdata = planets_b.get(pname, {})
            impact_ba.append(evaluate_planet_impact(pname, pdata, h, houses_a, natal=natal_b))

    return {
        "overlay_a_in_b": overlay_ab,
        "overlay_b_in_a": overlay_ba,
        "graha_aspects": graha_asp,
        "rashi_aspects": rashi_asp,
        "conjunctions": conj,
        "impact_a_on_b": impact_ab,
        "impact_b_on_a": impact_ba,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Convenience query helpers (used by layer modules)
# ═══════════════════════════════════════════════════════════════════════════════

def find_aspect_between(
    planet_a: str,
    planet_b: str,
    graha_aspects: List[dict],
) -> Optional[Dict[str, Any]]:
    """Find a specific cross-chart graha aspect between two named planets."""
    for asp in graha_aspects:
        if (asp.get("from_planet") == planet_a and asp.get("to_planet") == planet_b) or \
           (asp.get("from_planet") == planet_b and asp.get("to_planet") == planet_a):
            return asp
    return None


def has_conjunction(
    planet_a: str,
    planet_b: str,
    conjunctions: List[dict],
) -> Optional[Dict[str, Any]]:
    """Check if two named planets have a cross-chart conjunction."""
    for c in conjunctions:
        if (c.get("planet_a") == planet_a and c.get("planet_b") == planet_b) or \
           (c.get("planet_a") == planet_b and c.get("planet_b") == planet_a):
            return c
    return None


def impact_on_house(
    house_no: int,
    impacts: List[dict],
) -> List[Dict[str, Any]]:
    """Filter impact entries for a specific house number."""
    return [imp for imp in impacts if imp.get("house") == house_no]


def get_overlay_house(
    planet: str,
    overlay: Dict[str, dict],
) -> Optional[int]:
    """Get the house number a planet falls in via an overlay dict."""
    info = overlay.get(planet, {})
    return info.get("house_in_partner")


def cross_planet_in_house(
    planet: str,
    target_house: int,
    overlay: Dict[str, dict],
) -> bool:
    """Check if a specific planet falls in a specific partner house."""
    return get_overlay_house(planet, overlay) == target_house


def count_benefics_in_house(house_no: int, overlay: Dict[str, dict]) -> int:
    """Count how many natural benefics from one chart fall in a partner's house."""
    count = 0
    for pname, pinfo in overlay.items():
        if pinfo.get("house_in_partner") == house_no and pname in NATURAL_BENEFICS:
            count += 1
    return count


def count_malefics_in_house(house_no: int, overlay: Dict[str, dict]) -> int:
    """Count how many natural malefics from one chart fall in a partner's house."""
    count = 0
    for pname, pinfo in overlay.items():
        if pinfo.get("house_in_partner") == house_no and pname in NATURAL_MALEFICS:
            count += 1
    return count


def lord_of_house(house_no: int, natal: dict) -> Optional[str]:
    """Return the lord of a specific house in a natal chart."""
    return _house_lord(house_no, natal.get("houses", {}))


def house_of_lord(lord: str, natal: dict) -> Optional[int]:
    """Return the house occupied by a specific planet-lord."""
    return _lord_house(lord, natal.get("planets", {}))


def get_strength(planet: str, natal: dict) -> float:
    """Return the shadbala strength (0-100) of a planet from the natal chart."""
    strengths = natal.get("strengths", {})
    pd = strengths.get(planet, {})
    if isinstance(pd, dict):
        return float(pd.get("strength", 0))
    return 0.0


def get_house_strength(house_no: int, natal: dict) -> float:
    """Return the strength of a house from the natal chart."""
    hs = natal.get("house_strengths", {})
    hd = hs.get(f"H{house_no}", {})
    if isinstance(hd, dict):
        return float(hd.get("strength", 0))
    return 0.0
