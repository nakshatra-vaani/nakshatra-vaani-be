"""
data_loader.py
--------------
Centralized JSON data loading for astrology reference data.
Provides caching and error handling to replace scattered file loading.
"""

import json
import os
import logging
from typing import Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

# Cache for loaded JSON files
_CACHE: Dict[str, Any] = {}

# Path to data directory
DATA_DIR = Path(__file__).parent.parent / "data"


# ─────────────────────────────────────────────────────────────────────────────
# Core Loading Function
# ─────────────────────────────────────────────────────────────────────────────

def _load_json(filename: str) -> Dict[str, Any]:
    """
    Load JSON file with error handling and caching.
    
    Args:
        filename: Name of JSON file in app/data/ (e.g., "planets.json")
    
    Returns:
        Parsed JSON data as dict
    
    Raises:
        FileNotFoundError: If file not found
        json.JSONDecodeError: If JSON is invalid
    """
    # Check cache first
    if filename in _CACHE:
        return _CACHE[filename]
    
    filepath = DATA_DIR / filename
    
    if not filepath.exists():
        raise FileNotFoundError(f"Data file not found: {filepath}")
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        _CACHE[filename] = data
        logger.debug(f"Loaded and cached {filename}")
        return data
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in {filename}: {e}")
        raise
    except Exception as e:
        logger.error(f"Error loading {filename}: {e}")
        raise


# ─────────────────────────────────────────────────────────────────────────────
# Planet Data
# ─────────────────────────────────────────────────────────────────────────────

def load_planets() -> Dict[str, Any]:
    """Load planets.json with planet properties."""
    return _load_json("planets.json")


def get_planet_nature(planet: str) -> str:
    """
    Get the nature of a planet (Benefic/Malefic).
    
    Args:
        planet: Planet name (e.g., "Sun")
    
    Returns:
        Nature: "Benefic", "Malefic", or "Neutral"
    """
    try:
        planets = load_planets()
        return planets.get(planet, {}).get("nature", "Neutral")
    except Exception:
        logger.warning(f"Could not determine nature for {planet}")
        return "Neutral"


def get_planet_friends(planet: str) -> list:
    """Get friendly planets for a given planet."""
    try:
        planets = load_planets()
        return planets.get(planet, {}).get("friends", [])
    except Exception:
        return []


def get_planet_enemies(planet: str) -> list:
    """Get enemy planets for a given planet."""
    try:
        planets = load_planets()
        return planets.get(planet, {}).get("enemies", [])
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Sign Data
# ─────────────────────────────────────────────────────────────────────────────

def load_signs() -> Dict[str, Any]:
    """Load signs.json with sign properties."""
    return _load_json("signs.json")


def get_sign_lord(sign: str) -> Optional[str]:
    """
    Get the ruling planet of a sign.
    
    Args:
        sign: Sign name (e.g., "Leo")
    
    Returns:
        Planet name (e.g., "Sun") or None if not found
    """
    try:
        signs = load_signs()
        return signs.get(sign, {}).get("lord")
    except Exception:
        return None


def get_sign_element(sign: str) -> Optional[str]:
    """Get the element of a sign (Fire, Earth, Air, Water)."""
    try:
        signs = load_signs()
        return signs.get(sign, {}).get("element")
    except Exception:
        return None


def get_sign_quality(sign: str) -> Optional[str]:
    """Get the quality of a sign (Cardinal, Fixed, Dual)."""
    try:
        signs = load_signs()
        return signs.get(sign, {}).get("quality")
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Nakshatra Data
# ─────────────────────────────────────────────────────────────────────────────

def load_nakshatras() -> Dict[str, Any]:
    """Load nakshatras.json with nakshatra properties."""
    return _load_json("nakshatras.json")


def get_nakshatra_lord(nakshatra: str) -> Optional[str]:
    """Get the ruling planet of a nakshatra."""
    try:
        nakshatras = load_nakshatras()
        return nakshatras.get(nakshatra, {}).get("lord")
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Exaltation Data
# ─────────────────────────────────────────────────────────────────────────────

def load_exaltation() -> Dict[str, Any]:
    """Load exaltation.json with exaltation/debilitation data."""
    return _load_json("exaltation.json")


def get_exaltation_sign(planet: str) -> Optional[str]:
    """Get the exaltation sign for a planet."""
    try:
        exaltation = load_exaltation()
        return exaltation.get(planet, {}).get("exaltation_sign")
    except Exception:
        return None


def get_debilitation_sign(planet: str) -> Optional[str]:
    """Get the debilitation sign for a planet."""
    try:
        exaltation = load_exaltation()
        return exaltation.get(planet, {}).get("debilitation_sign")
    except Exception:
        return None


def get_exaltation_degree(planet: str) -> Optional[float]:
    """Get the exact exaltation degree for a planet."""
    try:
        exaltation = load_exaltation()
        return exaltation.get(planet, {}).get("exaltation_degree")
    except Exception:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Friendships Data
# ─────────────────────────────────────────────────────────────────────────────

def load_friendships() -> Dict[str, Any]:
    """Load friendships.json with planet friendship data."""
    return _load_json("friendships.json")


# ─────────────────────────────────────────────────────────────────────────────
# Cache Management
# ─────────────────────────────────────────────────────────────────────────────

def clear_cache() -> None:
    """Clear the data cache. Useful for testing."""
    global _CACHE
    _CACHE.clear()
    logger.info("Data cache cleared")


def get_cache_info() -> Dict[str, int]:
    """Get information about cached data."""
    return {
        "cached_files": len(_CACHE),
        "cached_keys": list(_CACHE.keys())
    }
