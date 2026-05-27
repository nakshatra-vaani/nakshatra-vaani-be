"""
chart_helpers.py
---------------
Shared utility functions for chart generation.
Consolidates reusable logic from all divisional chart generators.
"""

from typing import Dict, Any, Optional, List
from app.utils.constants import ZODIAC_SIGNS


# ─────────────────────────────────────────────────────────────────────────────
# Core Divisional Chart Computation
# ─────────────────────────────────────────────────────────────────────────────

def compute_divisional_longitude(
    longitude: float,
    divisor: int,
    offsets: Optional[List[int]] = None,
    special_rule: Optional[str] = None
) -> float:
    """
    Compute the divisional longitude using the given divisor and offsets.
    
    This unified function handles all divisional chart calculations:
    - D2 (Hora): divisor=2, special_rule="hora_odd_even"
    - D3 (Drekkana): divisor=3, offsets=[0, 4, 8]
    - D9 (Navamsa): divisor=9, offsets=None
    - etc.
    
    Args:
        longitude: The original longitude in D1 (0-360°)
        divisor: Number of divisions per sign (e.g., 2 for Hora, 3 for Drekkana)
        offsets: Optional list of sign offsets for each division
        special_rule: Optional special handling rule (e.g., "hora_odd_even")
    
    Returns:
        Computed divisional longitude (0-360°)
    """
    long = float(longitude) % 360.0
    sign = int(long // 30)
    deg_in_sign = long % 30.0
    
    slot = 30.0 / divisor
    div_idx = int(deg_in_sign // slot)
    
    # Safety: clamp div_idx to valid range
    if div_idx >= divisor:
        div_idx = divisor - 1
    
    deg_within_div = deg_in_sign - (div_idx * slot)
    
    # Compute new sign
    if special_rule == "hora_odd_even":
        # D2 Hora special rule:
        # Odd signs (0-based even index): Leo(4) then Cancer(3)
        # Even signs (0-based odd index): Cancer(3) then Leo(4)
        if sign % 2 == 0:  # Traditional odd sign
            d_sign = 4 if div_idx == 0 else 3
        else:  # Traditional even sign
            d_sign = 3 if div_idx == 0 else 4
    elif special_rule == "trimshamsha":
        # D30 Trimshamsha (Parashara — unequal divisions)
        _MASC_BOUNDS = [(0, 5, 0), (5, 10, 10), (10, 18, 8), (18, 25, 2), (25, 30, 6)]
        _FEM_BOUNDS  = [(0, 5, 1), (5, 12, 5), (12, 20, 11), (20, 25, 9), (25, 30, 7)]
        bounds = _MASC_BOUNDS if sign % 2 == 0 else _FEM_BOUNDS
        
        d_sign = 0
        segment_size = 1.0
        seg_start = 0.0
        for (lo, hi, dest) in bounds:
            if lo <= deg_in_sign < hi:
                d_sign = dest
                segment_size = hi - lo
                seg_start = lo
                break
        else:
            d_sign = bounds[-1][2]
            segment_size = bounds[-1][1] - bounds[-1][0]
            seg_start = bounds[-1][0]
            
        deg_within_div = deg_in_sign - seg_start
        # Scale within the 30° of the destination sign
        return round(((d_sign * 30.0) + (deg_within_div / segment_size) * 30.0) % 360.0, 8)
    elif special_rule == "shashthamsha":
        start_sign = 0 if sign % 2 == 0 else 6
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "panchamsha":
        d_sign = (sign + div_idx) % 12 if sign % 2 == 0 else (sign + 6 + div_idx) % 12
    elif special_rule == "ashtamsha":
        start_sign = 0 if sign % 2 == 0 else 3
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "ekadashamsha":
        d_sign = (sign + div_idx) % 12 if sign % 2 == 0 else (sign + 10 + div_idx) % 12
    elif special_rule == "shodashamsha":
        start_sign = (sign % 3) * 4
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "vimshamsha":
        mod = sign % 3
        start_sign = 0 if mod == 0 else (8 if mod == 1 else 4)
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "siddhamsha":
        start_sign = 4 if sign % 2 == 0 else 3
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "bhamsha":
        start_sign = (sign % 4) * 3
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "khavedamsha":
        start_sign = 0 if sign % 2 == 0 else 6
        d_sign = (start_sign + div_idx) % 12
    elif special_rule == "akshavedamsha":
        start_sign = (sign % 3) * 4
        d_sign = (start_sign + div_idx) % 12
    elif offsets:
        d_sign = (sign + offsets[div_idx]) % 12
    else:
        # Default linear progression
        d_sign = (sign + div_idx) % 12
    
    # Compute new degree within the divisional sign
    d_deg = deg_within_div * divisor
    d_long = (d_sign * 30.0) + d_deg
    
    return round(d_long % 360.0, 8)


# ─────────────────────────────────────────────────────────────────────────────
# Planet Entry Creation
# ─────────────────────────────────────────────────────────────────────────────

def make_planet_entry(
    longitude: float,
    signs: List[str] = None
) -> Dict[str, Any]:
    """
    Create a planet entry dictionary from a longitude.
    
    This replaces the duplicated _make_planet_entry() in all chart files.
    
    Args:
        longitude: Planet longitude in degrees (0-360)
        signs: List of zodiac signs (defaults to ZODIAC_SIGNS)
    
    Returns:
        Dict with longitude, rashi_index, rashi, degree_in_sign
    """
    if signs is None:
        signs = ZODIAC_SIGNS
    
    long = float(longitude) % 360.0
    sign_index = int(long // 30) % 12
    
    return {
        "longitude": round(long, 10),
        "rashi_index": sign_index,
        "rashi": signs[sign_index],
        "degree_in_sign": round(long % 30.0, 8),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Ascendant Extraction
# ─────────────────────────────────────────────────────────────────────────────

def extract_ascendant_degree(
    d_houses: Dict[str, Any],
    d_planets: Dict[str, Any],
    fallback_planet: str = "Moon"
) -> float:
    """
    Extract ascendant degree from houses dict, with fallback to planet.
    
    This replaces duplicated ascendant extraction logic in all chart files.
    
    Args:
        d_houses: Dictionary of houses from the chart
        d_planets: Dictionary of planets
        fallback_planet: Planet to use if ascendant not found (default: Moon)
    
    Returns:
        Ascendant degree as float, defaults to 0.0 on any error
    """
    asc_deg = None
    
    if d_houses:
        # Try to get from houses dictionary
        asc_data = d_houses.get("Ascendant") or d_houses.get("H1")
        if isinstance(asc_data, dict):
            asc_deg = asc_data.get("degree")
    
    # Fallback to specified planet
    if asc_deg is None and d_planets:
        planet_data = d_planets.get(fallback_planet, {})
        asc_deg = planet_data.get("longitude")
    
    if asc_deg is None:
        asc_deg = 0.0
    
    # Convert to float with error handling
    try:
        return float(asc_deg)
    except (ValueError, TypeError):
        return 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Divisional Planet Dictionary Creation
# ─────────────────────────────────────────────────────────────────────────────

def create_divisional_planets(
    d1_planets: Dict[str, Any],
    divisor: int,
    offsets: Optional[List[int]] = None,
    special_rule: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convert D1 planets to divisional chart planets.
    
    Args:
        d1_planets: Dictionary of D1 planets
        divisor: Division factor (2 for D2, 3 for D3, etc.)
        offsets: Optional sign offsets
        special_rule: Optional special handling rule
    
    Returns:
        Dictionary of divisional planets with enriched data
    """
    div_planets = {}
    
    for pname, pdata in (d1_planets or {}).items():
        try:
            lon = float(pdata.get("longitude", 0.0))
        except (ValueError, TypeError):
            lon = 0.0
        
        # Compute divisional longitude
        d_long = compute_divisional_longitude(
            lon,
            divisor=divisor,
            offsets=offsets,
            special_rule=special_rule
        )
        
        # Create planet entry
        div_planets[pname] = make_planet_entry(d_long)
    
    return div_planets


# ─────────────────────────────────────────────────────────────────────────────
# House Cusp Creation (Whole Sign)
# ─────────────────────────────────────────────────────────────────────────────

def create_whole_sign_cusps(asc_degree: float, num_houses: int = 12) -> List[float]:
    """
    Create whole-sign house cusps from ascendant.
    
    Each house is one sign (30°).
    
    Args:
        asc_degree: Ascendant degree (0-360)
        num_houses: Number of houses (default: 12)
    
    Returns:
        List of house cusps in degrees
    """
    return [(asc_degree + i * 30.0) % 360.0 for i in range(num_houses)]


# ─────────────────────────────────────────────────────────────────────────────
# Divisional Chart Output Template
# ─────────────────────────────────────────────────────────────────────────────

def create_divisional_output(
    chart_name: str,
    source_meta: Dict[str, Any],
    geo: Dict[str, Any],
    jd: float,
    div_planets: Dict[str, Any],
    div_houses: Dict[str, Any],
    strengths: Dict[str, Any],
    aspects: List[Any] = None,
    house_strengths: Dict[str, Any] = None,
    yogas: List[str] = None,
    summary: Dict[str, str] = None,
    lagna: Dict[str, Any] = None,
) -> Dict[str, Any]:
    """
    Create a standardized divisional chart output dictionary.
    
    Args:
        chart_name: Name of the chart (e.g., "D9", "D7")
        source_meta: Original D1 metadata
        geo: Geolocation dict {place, lat, lon}
        jd: Julian day
        div_planets: Divisional planets
        div_houses: Divisional houses
        strengths: Planet strengths
        aspects: Optional aspects list
        house_strengths: Optional house strengths
        yogas: Optional yoga list
        summary: Optional summary dict
        lagna: Optional lagna details
    
    Returns:
        Standardized output dictionary
    """
    output = {
        "meta": {
            **source_meta,
            "chart": chart_name,
            "julian_day": jd,
            "place": geo.get("place"),
            "lat": geo.get("lat"),
            "lon": geo.get("lon"),
        },
        "planets": div_planets or {},
        "houses": div_houses or {},
        "strengths": strengths or {},
        "aspects": aspects or [],
    }
    
    if house_strengths:
        output["house_strengths"] = house_strengths
    if yogas:
        output["yogas"] = yogas
    if summary:
        output["summary"] = summary
    if lagna:
        output["lagna"] = lagna
    
    return output
