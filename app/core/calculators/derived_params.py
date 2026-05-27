import json
import os
import logging

logger = logging.getLogger(__name__)

# Use absolute paths relative to this file
_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))

def _load_json(filename):
    path = os.path.join(_DATA_DIR, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning("Could not load %s: %s", filename, e)
        return {}

# Load once at module level
_EXALT_DATA = _load_json("exaltation.json")
_NAKSHATRA_DATA = _load_json("nakshatras.json")

SIGN_NAMES = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

# Classical mean daily motion (°/day) used to normalise Chesta Bala.
# Chesta Bala ("motion strength") rewards planets moving faster than mean;
# retrograde motion is also treated as vigorous (Vakri = energised in Parashara).
MEAN_SPEEDS = {
    "Sun":     0.9856,
    "Moon":    13.1764,
    "Mercury": 1.3833,
    "Venus":   1.2000,
    "Mars":    0.5240,
    "Jupiter": 0.0831,
    "Saturn":  0.0335,
    "Rahu":    0.0529,   # always retrograde; use absolute mean speed
    "Ketu":    0.0529,
}

COMBUST_ORBS = {
    "Sun": 0,
    "Mercury": 14.0,
    "Venus": 10.0,
    "Mars": 17.0,
    "Jupiter": 11.0,
    "Saturn": 15.0,
    "Moon": 12.0,
    "Rahu": 0,
    "Ketu": 0
}

def add_details(planets):
    """Attach Rashi, degree within sign, Nakshatra index and name, and combust status."""
    sun_lon = None
    sun_data = planets.get("Sun")
    if isinstance(sun_data, dict):
        sun_lon = sun_data.get("longitude", 0.0)

    for p, v in planets.items():
        if not isinstance(v, dict):
            continue

        deg = float(v.get("longitude", 0.0)) % 360.0
        v["longitude"] = deg  # normalize in-place

        rashi_index = int(deg // 30)
        v["rashi_index"] = rashi_index
        v["rashi"] = SIGN_NAMES[rashi_index]
        v["degree_in_sign"] = round(deg % 30, 4)

        # Nakshatra: use precise boundary from nakshatras.json
        nak_index = None
        nak_name = "Unknown"
        nak_lord = "Unknown"
        for k, nak in _NAKSHATRA_DATA.items():
            s = float(nak.get("start_deg", 0))
            e = float(nak.get("end_deg", 360))
            if s <= deg < e or (e == 360.0 and deg >= s):
                nak_index = int(k)
                nak_name = nak.get("name", "Unknown")
                nak_lord = nak.get("lord", "Unknown")
                break
        v["nakshatra_index"] = nak_index or (int(deg / 13.3333) + 1)
        v["nakshatra"] = nak_name
        v["nakshatra_lord"] = nak_lord

        # Exaltation / Debilitation
        sign = v["rashi"]
        ex_info = _EXALT_DATA.get(p, {})

        exalt_signs = ex_info.get("exaltation", [])
        if isinstance(exalt_signs, str):
            exalt_signs = [exalt_signs]
        v["is_exalted"] = sign in exalt_signs

        debil_signs = ex_info.get("debilitation", [])
        if isinstance(debil_signs, str):
            debil_signs = [debil_signs]
        v["is_debilitated"] = sign in debil_signs

        # Combustion — boolean flag + continuous severity (0=not combust, 1=exact conjunction)
        orb = COMBUST_ORBS.get(p, 0)
        if p != "Sun" and orb > 0 and sun_lon is not None:
            diff = abs(deg - sun_lon)
            if diff > 180:
                diff = 360 - diff
            v["is_combust"] = diff <= orb
            # severity: 1.0 at exact conjunct, 0.0 at the orb boundary, 0.0 beyond
            v["combust_severity"] = round(max(0.0, 1.0 - diff / orb), 4) if diff <= orb else 0.0
        else:
            v["is_combust"] = False
            v["combust_severity"] = 0.0

        # Chesta Bala — speed-based strength (0-100).
        # Ratio of actual speed to mean speed, capped at 1.0.
        # Retrograde adds a +0.30 bonus (Vakri planets are energised in Parashara).
        # Rahu/Ketu always retrograde — use stored speed magnitude directly.
        raw_speed = v.get("speed", 0.0)
        mean = MEAN_SPEEDS.get(p, 1.0)
        speed_ratio = abs(raw_speed) / mean if mean > 0 else 0.5
        # retrograde bonus (Vakri = vigorous)
        if v.get("retro", False) and p not in ("Rahu", "Ketu"):
            speed_ratio = min(1.0, speed_ratio + 0.30)
        v["chesta_bala"] = round(min(speed_ratio, 1.0) * 100, 1)

    return planets
