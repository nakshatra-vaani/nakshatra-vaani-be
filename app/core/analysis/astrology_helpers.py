"""
astrology_helpers.py
--------------------
Centralized helper functions for astrology analysis.
"""

from typing import Any, Dict, List, Optional, Set
from app.core.services.helpers.chart_utils import get_planet_house, get_received_aspects
from app.core.analysis.astrology_constants import PLANET_OWN_SIGNS

def get_planet_data(planet: str, natal: dict) -> dict:
    """Safely return planet data dict from natal."""
    return (natal.get("planets") or {}).get(planet) or {}

def get_planet_rashi(planet: str, natal: dict) -> str:
    """Return rashi name of a planet."""
    return get_planet_data(planet, natal).get("rashi", "")

def get_house_no(planet: str, natal: dict) -> Optional[int]:
    """Get 1-based house number of a planet."""
    return get_planet_house(
        planet,
        natal.get("houses") or {},
        natal.get("house_strengths") or {}
    )

def house_from(base_h: int, target_h: int) -> int:
    """Vedic house count (1-based inclusive, wrapping)."""
    if base_h is None or target_h is None:
        return 0
    return (target_h - base_h) % 12 + 1

def is_conjunct(p1: str, p2: str, natal: dict) -> bool:
    """True if p1 and p2 occupy the same house."""
    h1 = get_house_no(p1, natal)
    h2 = get_house_no(p2, natal)
    return h1 is not None and h2 is not None and h1 == h2

def receives_aspect(target: str, aspector: str, natal: dict) -> bool:
    """True if `target` receives drishti from `aspector`."""
    received = get_received_aspects(target, natal.get("planets") or {})
    return aspector in received

def is_aspected_or_conjunct(target: str, aspector: str, natal: dict) -> bool:
    """True if `aspector` aspects or conjuncts `target`."""
    return is_conjunct(target, aspector, natal) or receives_aspect(target, aspector, natal)

def get_strength(planet: str, natal: dict) -> float:
    """Get pre-computed shadbala (0-100) from natal dict."""
    return float(((natal.get("strengths") or {}).get(planet) or {}).get("strength", 0) or 0)

def is_planet_strong(planet: str, natal: dict) -> bool:
    """Planet is strong: exalted, own sign, or strength >= 60."""
    pdata = get_planet_data(planet, natal)
    rashi = pdata.get("rashi") or ""
    s = get_strength(planet, natal)
    return (
        s >= 60
        or bool(pdata.get("is_exalted"))
        or rashi in PLANET_OWN_SIGNS.get(planet, set())
    )

def get_house_aspectors(house_no: int, natal: dict) -> Set[str]:
    """Return planets that aspect the given house."""
    aspectors: Set[str] = set()
    hk = f"H{house_no}"
    for source in ["house_strengths", "houses"]:
        h_data = (natal.get(source) or {}).get(hk) or {}
        if isinstance(h_data, dict):
            incoming = h_data.get("drishti_incoming") or []
            for entry in incoming:
                if isinstance(entry, dict):
                    src = entry.get("from_planet") or entry.get("from") or ""
                    if src: aspectors.add(src)
                elif isinstance(entry, str):
                    aspectors.add(entry)
    return aspectors

def get_planets_in_house_list(house_no: int, natal: dict) -> List[str]:
    """Return planets occupying the given house."""
    hk = f"H{house_no}"
    h_data = (natal.get("houses") or {}).get(hk) or {}
    return list(h_data.get("planets", []) or [])
