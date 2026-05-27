"""
Simple Chara Karaka calculator.

Expect kundali as dict mapping planet names to longitudes (degrees 0-360).
Example kundali:
{
    "Sun": 123.45,
    "Moon": 210.0,
    "Mars": 305.25,
    ...
}

Functions:
- calculate_chara_karakas(kundali, include_nodes=False) -> dict of karaka -> info
- calculate_karakas_for_kundalis(kundalis, include_nodes=False) -> dict of id->karaka mapping
"""
import math

KARAKA_ORDER = [
    "Atmakaraka",
    "Amatyakaraka",
    "Bhratrukaraka",
    "Matrukaraka",
    "Putrakaraka",
    "Gnatikaraka",
    "Darakaraka",
]

DEFAULT_PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]


def _deg_in_sign(longitude_deg):
    """Return degree inside the sign (0-30)."""
    # normalize to 0-360 first, then modulo 30
    lon = float(longitude_deg) % 360.0
    return lon % 30.0


def _extract_longitude(value):
    """
    Accepts:
      - numeric (int/float)
      - dict-like with keys 'longitude', 'lon', 'long'
    Returns float longitude or raises ValueError.
    """
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        for k in ("longitude", "lon", "long"):
            if k in value:
                try:
                    return float(value[k])
                except (TypeError, ValueError):
                    raise ValueError("invalid longitude value")
    # attempt to convert string
    try:
        return float(value)
    except Exception:
        raise ValueError("cannot extract longitude")


def calculate_chara_karakas(kundali, include_nodes=False):
    """
    Calculate Chara Karakas for a single kundali.

    kundali: dict mapping planet name -> longitude (float) OR -> dict containing 'longitude'
    include_nodes: if True, includes 'Rahu' and 'Ketu' in the ranking.

    Returns: dict {karaka_name: {planet, deg_in_sign, longitude, rank}}
    """
    planets = list(DEFAULT_PLANETS)
    if include_nodes:
        planets += ["Rahu", "Ketu"]

    entries = []
    for p in planets:
        if p in kundali:
            try:
                lon_raw = kundali[p]
                lon = _extract_longitude(lon_raw) % 360.0
            except (TypeError, ValueError):
                continue
            if not math.isfinite(lon):
                continue
            deg_sign = lon % 30.0
            entries.append((p, deg_sign, lon))

    if not entries:
        return {}

    # Higher degree-in-sign = higher karaka (Atmakaraka = highest)
    # tie-breaker: use absolute longitude as second key for deterministic ordering
    entries.sort(key=lambda e: (e[1], e[2]), reverse=True)

    result = {}
    for i, (planet, deg_in_sign, longitude) in enumerate(entries):
        karaka = KARAKA_ORDER[i] if i < len(KARAKA_ORDER) else f"ExtraKaraka{ i - len(KARAKA_ORDER) + 1 }"
        result[karaka] = {
            "planet": planet,
            "deg_in_sign": deg_in_sign,
            "longitude": longitude,
            "rank": i + 1,
        }
    return result


def calculate_karakas_for_kundalis(kundalis, include_nodes=False):
    """
    Calculate karakas for multiple kundalis.

    kundalis can be:
      - list of kundali dicts -> returned mapping uses integer indices as keys
      - dict mapping id -> kundali dict -> returned mapping preserves ids
    """
    out = {}
    if isinstance(kundalis, dict):
        for key, k in kundalis.items():
            out[key] = calculate_chara_karakas(k, include_nodes=include_nodes)
    elif isinstance(kundalis, list):
        for idx, k in enumerate(kundalis):
            out[idx] = calculate_chara_karakas(k, include_nodes=include_nodes)
    else:
        raise TypeError("kundalis must be a list or dict of kundali dicts")
    return out