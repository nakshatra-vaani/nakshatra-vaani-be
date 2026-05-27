"""
helpers/chart_utils.py
----------------------
Canonical chart-analysis helpers shared across service modules.

All functions are pure (no DB, no ephemeris) and work directly on the
pre-computed natal/divisional dicts that come out of the DB.

Public API
----------
safe_get(d, *keys, default=None)                  → Any
norm(val, lo, hi)                                  → float  (0-100)
get_planet_house(planet, houses, house_strengths)  → Optional[int]
get_planets_in_house(house_no, houses)             → List[str]
is_combust(planet, planets)                        → bool
get_received_aspects(planet, planets)              → List[str]
get_h7_drishti_raw(natal)                          → List[dict]
get_h7_incoming_planets(natal)                     → List[str]
get_planets_in_h6_h8(houses)                       → Tuple[Set[str], Set[str]]

Constants
---------
COMBUST_ORBS  — classical Parashara combustion orbs (degrees from Sun)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Combustion orbs per Parashara (degrees from Sun)
COMBUST_ORBS: Dict[str, float] = {
    "Moon": 12.0, "Mars": 17.0, "Mercury": 14.0,
    "Jupiter": 11.0, "Venus": 10.0, "Saturn": 15.0,
}

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def safe_get(d: Any, *keys, default: Any = None) -> Any:
    """Safely traverse a nested dict structure.

    Examples::

        safe_get(planets, "Venus", "rashi")         # → "Taurus" or None
        safe_get(planets, "Jupiter", "is_exalted", default=False)
    """
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        val = cur.get(k, default)
        if val is None:
            return default
        cur = val
    return cur


def norm(val: Optional[float], lo: float = 0.0, hi: float = 100.0) -> float:
    """Clamp *val* to [lo, hi] then normalise to 0-100.

    Returns 0.0 when *val* is None or cannot be converted to float.
    Returns *val* unchanged (after clamping) when lo == hi.
    """
    if val is None:
        return 0.0
    try:
        v = float(val)
    except Exception:
        return 0.0
    v = max(lo, min(hi, v))
    return (v - lo) / (hi - lo) * 100.0 if hi > lo else v


# ---------------------------------------------------------------------------
# House / planet location
# ---------------------------------------------------------------------------

def _planet_house_from_houses(planet: str, houses: dict) -> Optional[int]:
    """Return 1-based house number from the ``houses`` dict (preferred source)."""
    for hk, hv in (houses or {}).items():
        if not isinstance(hv, dict):
            continue
        if planet in (hv.get("planets") or []):
            try:
                return int(str(hk).lstrip("Hh"))
            except Exception:
                pass
    return None


def _planet_house_from_strengths(planet: str, house_strengths: dict) -> Optional[int]:
    """Return 1-based house number from ``house_strengths`` occupant lists."""
    for hk, hv in (house_strengths or {}).items():
        if not isinstance(hv, dict):
            continue
        occupants = hv.get("planets") or []
        # NOTE: do NOT fall back to bav dict keys — bav maps planet→bindu_count,
        # not occupants.
        if planet in occupants:
            try:
                return int(str(hk).lstrip("Hh"))
            except Exception:
                pass
    return None


def get_planet_house(
    planet: str,
    houses: dict,
    house_strengths: dict,
) -> Optional[int]:
    """Return the 1-based house number of *planet*.

    Checks ``houses`` first (richer data), then falls back to
    ``house_strengths`` occupant lists.  Returns None when not found.
    """
    h = _planet_house_from_houses(planet, houses)
    if h is None:
        h = _planet_house_from_strengths(planet, house_strengths)
    return h


def get_planets_in_house(house_no: int, houses: dict) -> List[str]:
    """Return the list of planet names occupying *house_no* (1-based)."""
    hk = f"H{house_no}"
    hv = (houses or {}).get(hk) or {}
    return list(hv.get("planets") or [])


# ---------------------------------------------------------------------------
# Combustion
# ---------------------------------------------------------------------------

def is_combust(planet: str, planets: dict) -> bool:
    """Return True if *planet* is within its classical combustion orb of the Sun.

    Checks the stored ``is_combust`` flag first (fastest path).
    Falls back to computing from longitudes when the flag is absent.
    """
    p_data = (planets or {}).get(planet) or {}
    # Stored flag takes priority
    if "is_combust" in p_data:
        return bool(p_data["is_combust"])
    orb = COMBUST_ORBS.get(planet, 0)
    if orb == 0 or planet == "Sun":
        return False
    s_data = (planets or {}).get("Sun") or {}
    try:
        diff = abs(
            float(p_data.get("longitude", 0)) - float(s_data.get("longitude", 0))
        )
        if diff > 180:
            diff = 360 - diff
        return diff <= orb
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Aspect helpers
# ---------------------------------------------------------------------------

def get_received_aspects(planet: str, planets: dict) -> List[str]:
    """Return list of planet names that send drishti to *planet*.

    Reads the ``drishti_received`` list stored on the planet's data dict.
    Handles both dict entries (``{"from_planet": "...", ...}``) and plain
    string entries.
    """
    p_data = (planets or {}).get(planet) or {}
    received = p_data.get("drishti_received") or []
    result: List[str] = []
    for entry in received:
        if isinstance(entry, dict):
            src = (
                entry.get("from_planet")
                or entry.get("from")
                or entry.get("planet")
            )
            if src:
                result.append(str(src))
        elif isinstance(entry, str):
            result.append(entry)
    return result


def get_h7_drishti_raw(natal: dict) -> List[dict]:
    """Return the raw ``drishti_incoming`` entries for H7.

    Checks ``houses.H7`` first (full house record), then ``house_strengths.H7``
    (compact record).  Returns an empty list when no incoming aspects are found.

    Bug fix: the old ``or``-chain short-circuited on any non-empty
    ``house_strengths.H7`` dict even when it contained no ``drishti_incoming``,
    so aspects stored in ``houses.H7`` were silently missed.  Now each source
    is checked independently for the presence of ``drishti_incoming``.

    Each entry is a dict that may contain ``from_planet``, ``from``,
    ``from_house``, etc.  Use :func:`get_h7_incoming_planets` when you only
    need planet names.
    """
    for source_key in ("house_strengths", "houses"):
        h7 = (natal.get(source_key) or {}).get("H7") or {}
        incoming = h7.get("drishti_incoming") if isinstance(h7, dict) else None
        if incoming:
            return list(incoming)
    return []


def get_h7_incoming_planets(natal: dict) -> List[str]:
    """Return names of planets that send drishti to H7.

    Extracts planet names from the raw entries returned by
    :func:`get_h7_drishti_raw`, handling both dict and string entries.
    """
    result: List[str] = []
    for entry in get_h7_drishti_raw(natal):
        if isinstance(entry, dict):
            src = (
                entry.get("from_planet")
                or entry.get("from")
                or entry.get("planet")
            )
            if src:
                result.append(str(src))
        elif isinstance(entry, str):
            result.append(entry)
    return result


# ---------------------------------------------------------------------------
# H6 / H8 helpers (Kartari analysis)
# ---------------------------------------------------------------------------

def get_planets_in_h6_h8(houses: dict) -> Tuple[Set[str], Set[str]]:
    """Return ``(set_of_planets_in_H6, set_of_planets_in_H8)``.

    Used for Papakartari / Shubhakartari yoga detection around H7.
    """
    def _pts(hk: str) -> Set[str]:
        h = (houses or {}).get(hk) or {}
        return set(h.get("planets") or [] if isinstance(h, dict) else [])

    return _pts("H6"), _pts("H8")
