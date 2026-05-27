import json
import os
import logging
from typing import Dict, List, Any
from app.models.output_models import LagnaDetails

logger = logging.getLogger(__name__)

# load nakshatra data from file (fallback to inline minimal list)
_NAKSHATRA_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "nakshatras.json")

def _load_nakshatras():
    try:
        with open(os.path.abspath(_NAKSHATRA_FILE), "r", encoding="utf-8") as f:
            data = json.load(f)
        # normalize into list of tuples (start, end, name, lord, index)
        out = []
        for key in sorted(data, key=lambda k: int(k)):
            item = data[key]
            start = float(item.get("start_deg", 0.0))
            end = float(item.get("end_deg", 0.0))
            name = item.get("name", "")
            lord = item.get("lord", "")
            out.append((start, end, name, lord))
        return out
    except Exception:
        # fallback hardcoded (minimal)
        step = 360.0 / 27.0
        names = [
            "Ashwini","Bharani","Krittika","Rohini","Mrigashira","Ardra","Punarvasu","Pushya","Ashlesha",
            "Magha","Purva Phalguni","Uttara Phalguni","Hasta","Chitra","Swati","Vishakha","Anuradha",
            "Jyeshtha","Moola","Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta","Shatabhisha",
            "Purva Bhadrapada","Uttara Bhadrapada","Revati"
        ]
        lords = ["Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury",
                 "Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn",
                 "Mercury","Ketu","Venus","Sun","Moon","Mars","Rahu","Jupiter","Saturn","Mercury"]
        out = []
        for i in range(27):
            s = i * step
            e = (i + 1) * step
            out.append((s, e, names[i], lords[i]))
        return out

NAKSHATRAS = _load_nakshatras()

ZODIAC_SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury",
    "Cancer": "Moon", "Leo": "Sun", "Virgo": "Mercury",
    "Libra": "Venus", "Scorpio": "Mars", "Sagittarius": "Jupiter",
    "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter"
}

def get_nakshatra_details(degree: float) -> tuple:
    """Get nakshatra name, index (1-based), and lord from degree"""
    normalized_degree = float(degree) % 360.0
    # Handle exact 360 -> 0
    if normalized_degree == 360.0:
        normalized_degree = 0.0
    for idx, (start, end, name, lord) in enumerate(NAKSHATRAS, start=1):
        # include start, exclude end except for final segment where end == 360
        if start <= normalized_degree < end or (end == 360 and normalized_degree >= start):
            return (name, idx, lord)
    # fallback to first nakshatra (shouldn't happen)
    return (NAKSHATRAS[0][2], 1, NAKSHATRAS[0][3])


def calculate_lagna_details(
    ascendant_data: Dict[str, Any],
    houses: Dict[str, Any],
    planets_in_lagna: List[str]
) -> LagnaDetails:
    """Calculate complete lagna details"""
    
    # defensive extraction of ascendant degree
    deg = None
    if isinstance(ascendant_data, dict):
        for k in ("degree", "longitude", "lon", "long", "asc_deg", "ascendant"):
            if k in ascendant_data:
                try:
                    deg = float(ascendant_data[k])
                    break
                except Exception:
                    continue

    # fallback: try houses["Ascendant"] or houses.get("H1")
    if deg is None and isinstance(houses, dict):
        # common keys
        for key in ("Ascendant", "Lagna", "Asc", "H1"):
            h = houses.get(key)
            if isinstance(h, dict):
                for k in ("degree", "lon", "longitude", "long"):
                    if k in h:
                        try:
                            deg = float(h[k])
                            break
                        except Exception:
                            continue
            if deg is not None:
                break

    if deg is None:
        # final safe default
        deg = 0.0

    # compute sign and nakshatra details
    sign_index0 = int((deg % 360.0) // 30)  # 0-based
    sign_index = sign_index0 + 1  # 1-based
    sign = ZODIAC_SIGNS[sign_index0]
    lord = SIGN_LORDS.get(sign)
    degree_in_sign = (deg % 30.0)

    nak_name, nak_index, nak_lord = get_nakshatra_details(deg)

    # planets in lagna: prefer provided list, else try ascendant_data or house H1
    plist = planets_in_lagna or []
    if not plist and isinstance(ascendant_data, dict):
        plist = ascendant_data.get("planets") or ascendant_data.get("planet_list") or []
    if not plist and isinstance(houses, dict) and "H1" in houses:
        h1 = houses.get("H1", {})
        if isinstance(h1, dict):
            plist = h1.get("planets") or []

    lagna = LagnaDetails(
        degree=float(deg),
        sign=sign,
        sign_index=int(sign_index),
        lord=lord or "",
        nakshatra=nak_name,
        nakshatra_index=int(nak_index),
        nakshatra_lord=nak_lord,
        degree_in_sign=float(degree_in_sign),
        planets_in_lagna=list(plist),
    )

    return lagna
