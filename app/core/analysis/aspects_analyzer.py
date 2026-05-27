"""
aspects_analyzer.py
-------------------
Calculates planetary aspects (drishti) as per Vedic rules.

Classical Parashara graha drishti is **sign-to-sign**: a planet in sign X
unconditionally aspects every planet in the target sign(s), regardless of
exact degree position within those signs.  This file implements that rule.

``strength`` (0.0–1.0) reflects degree closeness within the aspected sign:
  1.0 = the forward arc matches the ideal aspect angle exactly
  0.0 = the target planet is a full 30° (one sign) away from exact

Aspect rules (Parashara BPHS):
  All planets : 7th  (6 signs  / 180°)
  Mars        : 4th  (3 signs  /  90°),  7th, 8th  (7 signs / 210°)
  Jupiter     : 5th  (4 signs  / 120°),  7th, 9th  (8 signs / 240°)
  Saturn      : 3rd  (2 signs  /  60°),  7th, 10th (9 signs / 270°)
  Rahu / Ketu : 5th  (4 signs  / 120°),  7th, 9th  (8 signs / 240°)
"""

# Classical Vedic aspect degrees (forward arc from aspecting planet).
_ASPECT_DEGREES = {
    "Sun":     [180],
    "Moon":    [180],
    "Mercury": [180],
    "Venus":   [180],
    "Mars":    [90, 180, 210],
    "Jupiter": [120, 180, 240],
    "Saturn":  [60, 180, 270],
    "Rahu":    [120, 180, 240],
    "Ketu":    [120, 180, 240],
}

# Sign-distance (number of signs forward) for each aspect angle.
# This is the canonical Vedic definition: drishti is a sign-count relationship.
_ASPECT_SIGN_DISTANCES = {
    60:  2,   # 3rd aspect  (Saturn)
    90:  3,   # 4th aspect  (Mars)
    120: 4,   # 5th aspect  (Jupiter, Rahu, Ketu)
    180: 6,   # 7th aspect  (all planets)
    210: 7,   # 8th aspect  (Mars)
    240: 8,   # 9th aspect  (Jupiter, Rahu, Ketu)
    270: 9,   # 10th aspect (Saturn)
}

_DEFAULT_ORB = 8  # kept for backward-compatibility with callers; not used internally

from app.core.analysis.astrology_constants import SIGN_NAMES as _ZODIAC_NAMES


def find_aspects(planets, orb=_DEFAULT_ORB):
    """
    Return a list of aspect dicts using classical sign-based Vedic detection.

    A planet in sign X unconditionally aspects every planet in the target sign
    ``(sign_X + sign_distance) % 12``.  When the target sign is empty, one entry
    is still emitted with ``"to": None`` so that every planet's full drishti
    footprint is always visible.

    Each dict contains:
        from, to (planet name or None), to_sign, angle, type, strength (0–1)

    Parameters
    ----------
    planets : dict  — {planet_name: {"longitude": float, ...}, ...}
    orb     : float — unused (kept for backward compatibility)
    """
    # Sign → list of planet names (for quick occupancy lookups)
    sign_to_planets: dict = {}
    for pname, pdata in planets.items():
        if "longitude" in pdata:
            sidx = int(float(pdata["longitude"]) // 30) % 12
            sign_to_planets.setdefault(sidx, []).append(pname)

    aspects = []

    for p1, v1 in planets.items():
        if "longitude" not in v1:
            continue
        long1 = float(v1["longitude"])
        source_sign = int(long1 // 30) % 12
        asp_degrees = _ASPECT_DEGREES.get(p1, [180])

        for asp_deg in asp_degrees:
            sign_dist = _ASPECT_SIGN_DISTANCES.get(asp_deg)
            if sign_dist is None:
                continue

            expected_sign = (source_sign + sign_dist) % 12
            target_sign_name = _ZODIAC_NAMES[expected_sign]

            # All planets occupying the target sign (excluding self)
            targets = [p for p in sign_to_planets.get(expected_sign, []) if p != p1]

            if targets:
                for p2 in targets:
                    long2 = float(planets[p2]["longitude"])
                    raw_fwd = (long2 - long1) % 360
                    deviation = abs(raw_fwd - asp_deg)
                    if deviation > 180:
                        deviation = 360 - deviation
                    strength = round(max(0.0, 1.0 - deviation / 30.0), 3)
                    aspects.append({
                        "from":     p1,
                        "to":       p2,
                        "to_sign":  target_sign_name,
                        "angle":    round(raw_fwd, 1),
                        "type":     f"{asp_deg}\u00b0 aspect",
                        "strength": strength,
                    })
            else:
                # Target sign is empty — still record the drishti on the sign
                aspects.append({
                    "from":     p1,
                    "to":       None,
                    "to_sign":  target_sign_name,
                    "angle":    asp_deg,   # ideal forward arc (no target planet to measure from)
                    "type":     f"{asp_deg}\u00b0 aspect",
                    "strength": 1.0,       # full drishti on the sign
                })

    return aspects


# ---------------------------------------------------------------------------
# Rashi Drishti (Sign-to-Sign aspects) — Parashara BPHS
# ---------------------------------------------------------------------------
# Classifications (0-based sign index):
#   Chara  (Movable) : 0 Aries, 3 Cancer, 6 Libra, 9 Capricorn
#   Sthira (Fixed)   : 1 Taurus, 4 Leo, 7 Scorpio, 10 Aquarius
#   Dwiswabhava(Dual): 2 Gemini, 5 Virgo, 8 Sagittarius, 11 Pisces
#
# Rule — Parashara:
#   Chara signs aspect all Sthira signs EXCEPT the immediately adjacent next one.
#   Sthira signs aspect all Chara signs EXCEPT the immediately adjacent preceding one.
#   Dwiswabhava signs aspect all other Dwiswabhava signs (all mutual).
#   All Rashi Drishti is mutual.

# _ZODIAC_NAMES is defined in the constants section above; reference it here.
_ZODIAC_NAMES_RASHI = _ZODIAC_NAMES  # alias kept so the rest of this section is unchanged
_SIGN_TYPE = {
    0:"Chara", 3:"Chara", 6:"Chara", 9:"Chara",
    1:"Sthira", 4:"Sthira", 7:"Sthira", 10:"Sthira",
    2:"Dwiswabhava", 5:"Dwiswabhava", 8:"Dwiswabhava", 11:"Dwiswabhava",
}
# Pre-computed aspect targets per sign index (0-based)
_RASHI_DRISHTI_TABLE = {
    0:  [4, 7, 10],   # Aries    → Leo, Scorpio, Aquarius
    3:  [1, 7, 10],   # Cancer   → Taurus, Scorpio, Aquarius
    6:  [1, 4, 10],   # Libra    → Taurus, Leo, Aquarius
    9:  [1, 4,  7],   # Capricorn→ Taurus, Leo, Scorpio
    1:  [3, 6,  9],   # Taurus   → Cancer, Libra, Capricorn
    4:  [0, 6,  9],   # Leo      → Aries, Libra, Capricorn
    7:  [0, 3,  9],   # Scorpio  → Aries, Cancer, Capricorn
    10: [0, 3,  6],   # Aquarius → Aries, Cancer, Libra
    2:  [5, 8, 11],   # Gemini   → Virgo, Sagittarius, Pisces
    5:  [2, 8, 11],   # Virgo    → Gemini, Sagittarius, Pisces
    8:  [2, 5, 11],   # Sagittarius→ Gemini, Virgo, Pisces
    11: [2, 5,  8],   # Pisces   → Gemini, Virgo, Sagittarius
}


def find_rashi_drishti(planet_rashis: dict) -> list:
    """
    Compute classical Parashara Rashi Drishti (sign-to-sign aspects).

    Parameters
    ----------
    planet_rashis : dict  — {planet_name: rashi_name, ...}

    Returns
    -------
    List of dicts::

        {
          "from_planet"  : str,   # aspecting planet
          "from_rashi"   : str,   # sign it occupies
          "to_rashi"     : str,   # aspected sign
          "to_planets"   : list,  # planets in the aspected sign ([] if empty)
          "sign_type"    : str,   # "Chara", "Sthira", or "Dwiswabhava"
          "mutual"       : True,  # always True for Rashi Drishti
        }

    Notes
    -----
    Rashi Drishti is always mutual; every entry has a corresponding reverse entry.
    This differs from Graha Drishti where only specific planets have special aspects.
    """
    # Build reverse map: rashi_name → list of planets in that sign
    rashi_to_planets: dict = {}
    for planet, rashi in planet_rashis.items():
        rashi_to_planets.setdefault(rashi, []).append(planet)

    result = []
    seen: set = set()  # avoid duplicates for mutual aspects

    for planet, from_rashi in planet_rashis.items():
        # find sign index
        try:
            from_idx = _ZODIAC_NAMES_RASHI.index(from_rashi)
        except ValueError:
            continue

        for to_idx in _RASHI_DRISHTI_TABLE.get(from_idx, []):
            to_rashi = _ZODIAC_NAMES_RASHI[to_idx]
            pair = (min(from_rashi, to_rashi), max(from_rashi, to_rashi))
            result.append({
                "from_planet": planet,
                "from_rashi":  from_rashi,
                "to_rashi":    to_rashi,
                "to_planets":  rashi_to_planets.get(to_rashi, []),
                "sign_type":   _SIGN_TYPE.get(from_idx, "Unknown"),
                "mutual":      True,
            })

    return result


def enrich_planets_with_drishti(planets: dict, aspects: list) -> dict:
    """
    Add ``drishti_received`` and ``drishti_cast`` to every planet dict.

    drishti_received — aspects cast ON this planet (planet-to-planet only).
    drishti_cast     — all aspects this planet casts, including to empty signs
                       (``to_planet`` is None when the target sign is empty).
                       ``to_house`` is populated later by ``add_house_to_drishti``.
    """
    for pname, pdata in planets.items():
        if not isinstance(pdata, dict):
            continue
        # Received: only entries where this planet is the explicit target
        pdata["drishti_received"] = [
            {
                "from_planet": a["from"],
                "angle":       a["angle"],
                "type":        a["type"],
                "strength":    a.get("strength", 1.0),
            }
            for a in aspects if a.get("to") == pname
        ]
        # Cast: all aspects from this planet (to planets AND to empty signs)
        pdata["drishti_cast"] = [
            {
                "to_planet": a["to"],        # planet name, or None for empty sign
                "to_sign":   a.get("to_sign"),
                "angle":     a["angle"],
                "type":      a["type"],
                "strength":  a.get("strength", 1.0),
            }
            for a in aspects if a.get("from") == pname
        ]
    return planets


def add_house_to_drishti(planets: dict, houses: dict) -> dict:
    """
    Populate ``to_house`` in every ``drishti_cast`` entry.

    Must be called **after** the house structure has been computed so that
    the sign→house mapping is available.  Works in-place on ``planets``.
    """
    sign_to_house: dict = {}
    for hkey, hdata in houses.items():
        if isinstance(hdata, dict) and hkey.startswith("H") and hkey[1:].isdigit():
            sign = hdata.get("sign")
            if sign:
                sign_to_house[sign] = int(hkey[1:])

    for pdata in planets.values():
        if not isinstance(pdata, dict):
            continue
        for entry in pdata.get("drishti_cast", []):
            to_sign = entry.get("to_sign")
            if to_sign and to_sign in sign_to_house:
                entry["to_house"] = sign_to_house[to_sign]
    return planets


def find_house_drishti(planet_house_map):
    """
    Calculate house-level drishti (aspects) based on Vedic rules.
    
    Vedic Drishti Rules:
    - Sun/Moon/Mercury/Venus: 7th house only
    - Mars: 4th, 7th, 8th houses
    - Jupiter: 5th, 7th, 9th houses
    - Saturn: 3rd, 7th, 10th houses
    - Rahu/Ketu: 5th, 7th, 9th houses
    
    Input: planet_house_map = {"Sun": 1, "Moon": 1, "Jupiter": 2, ...}
    Output: list of drishti entries with "from_planet", "from_house", "to_house", "angle"
    """
    
    # Define which houses each planet aspects relative to its own house
    # Distance is counted FROM the planet's own house
    # For example, Jupiter's "5th aspect" is 4 houses away, "7th aspect" is 9 away, "9th aspect" is 8 away
    # Sun in H2 → aspects H9 (7)
    # Jupiter in H2 → aspects H6 (4), H11 (9), H10 (8)
    drishti_rules = {
        "Sun": [7],              # 7th house (7 away)
        "Moon": [7],             # 7th house (7 away)
        "Mercury": [7],          # 7th house (7 away)
        "Venus": [7],            # 7th house (7 away)
        "Mars": [4, 7, 8],       # 4th (3), 7th (7), 8th (8)
        "Jupiter": [5, 7, 9],    # 5th (4), 9th (8), 7th (9)
        "Saturn": [3, 7, 10],    # 3rd (2), 7th (7), 10th (10)
        "Rahu": [5, 7, 9],       # 5th (4), 9th (8), 7th (9)
        "Ketu": [5, 7, 9],       # 5th (4), 9th (8), 7th (9)
    }
    
    drishti_list = []
    
    for planet, from_house in planet_house_map.items():
        aspect_distances = drishti_rules.get(planet, [7])  # default: 7th
        
        for distance in aspect_distances:
            # Calculate target house using formula: own_house + drishti - 1
            # Example: H1 + 7th drishti = 1 + 7 - 1 = H7
            to_house = ((from_house + distance - 2) % 12) + 1
            drishti_list.append({
                "from_planet": planet,
                "from_house": from_house,
                "to_house": to_house,
                "angle": distance  # Store relative distance
            })
    
    return drishti_list

