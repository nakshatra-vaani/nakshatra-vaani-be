import swisseph as swe
import json
import logging
import os
from app.config import Config
from app.core.analysis.aspects_analyzer import find_aspects, find_house_drishti

# ---------------------------------------------------------------------
# 🌟 Initialize Swiss Ephemeris
# ---------------------------------------------------------------------
swe.set_ephe_path(Config.SWISS_EPHE_PATH)
try:
    swe.set_sid_mode(swe.SIDM_LAHIRI)
except Exception:
    pass

logger = logging.getLogger(__name__)

_SIGNS_ORDER = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

try:
    _signs_file = os.path.join(os.path.dirname(__file__), "..", "..", "data", "signs.json")
    with open(_signs_file, "r", encoding="utf-8") as f:
        _SIGNS_DATA = json.load(f)
except Exception:
    _SIGNS_DATA = {}


def _sign_from_degree(deg):
    """Return sign name and index for a given degree (0–360)."""
    deg = deg % 360
    idx = int(deg // 30)
    return _SIGNS_ORDER[idx], idx


# ---------------------------------------------------------------------
# 🏠 Build House Structure
# ---------------------------------------------------------------------
def build_house_structure(cusps, asc, planets, aspects=None, use_whole_sign=True):
    """Build house structure using Whole Sign or cusp-based system."""
    houses = {}
    planet_house = {}

    if use_whole_sign:
        # WHOLE SIGN SYSTEM (AstroSage compatible)
        asc_sign_idx = int((asc % 360) // 30)
        for i in range(12):
            sign_idx = (asc_sign_idx + i) % 12
            sign_name = _SIGNS_ORDER[sign_idx]
            lord = _SIGNS_DATA.get(sign_name, {}).get("lord")

            houses[f"H{i+1}"] = {
                "degree": sign_idx * 30,
                "sign": sign_name,
                "lord": lord,
                "planets": [],
                "drishti_incoming": [],
                "drishti_outgoing": []
            }

        # Override actual ascendant degree
        houses["H1"]["degree"] = round(asc, 2)

        # Assign planets by sign
        for pname, pdata in planets.items():
            lon = pdata.get("longitude")
            if lon is None:
                continue
            planet_sign_idx = int((lon % 360) // 30)
            house_num = ((planet_sign_idx - asc_sign_idx) % 12) + 1
            houses[f"H{house_num}"]["planets"].append(pname)
            planet_house[pname] = house_num

    else:
        # CUSP-BASED SYSTEM (Sripati, Placidus, etc.)
        def _in_house(lon, start, end):
            lon, start, end = lon % 360, start % 360, end % 360
            if start < end:
                return start <= lon < end
            return lon >= start or lon < end

        for i in range(12):
            start = cusps[i]
            sign, idx = _sign_from_degree(start)
            lord = _SIGNS_DATA.get(sign, {}).get("lord")
            houses[f"H{i+1}"] = {
                "degree": round(start, 2),
                "sign": sign,
                "lord": lord,
                "planets": [],
                "drishti_incoming": [],
                "drishti_outgoing": []
            }

        for pname, pdata in planets.items():
            lon = pdata.get("longitude")
            if lon is None:
                continue
            for i in range(12):
                if _in_house(lon, cusps[i], cusps[(i + 1) % 12]):
                    houses[f"H{i+1}"]["planets"].append(pname)
                    planet_house[pname] = i + 1
                    break

    # Add Drishti information
    try:
        drishtis = find_house_drishti(planet_house)
    except Exception as e:
        logger.warning(f"Drishti calculation failed: {e}")
        drishtis = []

    for d in drishtis:
        f_p, f_h, t_h, ang = d["from_planet"], d["from_house"], d["to_house"], d["angle"]
        f_key, t_key = f"H{f_h}", f"H{t_h}"
        if f_key not in houses or t_key not in houses:
            continue

        houses[f_key]["drishti_outgoing"].append({
            "to_house": t_h,
            "to_rashi": houses[t_key]["sign"],
            "from_planet": f_p,
            "aspect_angle": ang
        })
        houses[t_key]["drishti_incoming"].append({
            "from_planet": f_p,
            "from_house": f_h,
            "rashi_from": houses[f_key]["sign"],
            "aspect_angle": ang
        })

    return houses


# ---------------------------------------------------------------------
# 🧭 Calculate Houses (Fixed Lahiri Sidereal)
# ---------------------------------------------------------------------
def calculate_houses(jd, geo, planets=None, aspects=None):
    """
    Compute 12 houses + ascendant using consistent sidereal frame (Lahiri).

    Config.HOUSE_SYSTEM options:
      - 'W' = Whole Sign (Vedic standard, AstroSage)
      - 'S' = Sripati
      - 'P' = Placidus
      - etc.
    """
    lat, lon = geo["lat"], geo["lon"]
    system = getattr(Config, "HOUSE_SYSTEM", "W").upper()

    logger.info(f"[HOUSE_CALC] System={system}, JD={jd:.6f}")

    # ✅ Use Swiss Ephemeris sidereal mode directly — no manual ayanamsa subtraction
    flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL
    cusps, ascmc = swe.houses_ex(jd, lat, lon, system.encode(), flags)
    asc_deg = float(ascmc[0]) % 360

    # For debugging only
    try:
        ayanamsa = swe.get_ayanamsa(jd)
        logger.debug(f"[HOUSE_CALC] Ayanamsa (Lahiri): {ayanamsa:.4f}° | Asc: {asc_deg:.2f}°")
    except Exception:
        pass

    use_whole_sign = (system == "W")
    if use_whole_sign:
        asc_sign, asc_idx = _sign_from_degree(asc_deg)
        logger.info(f"  Rising sign: {asc_sign} ({asc_deg % 30:.2f}° in sign)")
        cusps = [((asc_idx + i) % 12) * 30 for i in range(12)]

    # Log cusps for verification
    for i, cusp in enumerate(cusps):
        sign, _ = _sign_from_degree(cusp)
        logger.debug(f"  H{i+1:2d}: {cusp:7.2f}° ({sign})")

    # Build full house structure if planets provided
    if planets:
        if aspects is None:
            try:
                aspects = find_aspects(planets)
            except Exception:
                aspects = []
        return build_house_structure(cusps, asc_deg, planets, aspects, use_whole_sign)

    # Otherwise return minimal mapping
    res = {f"H{i+1}": round(c, 2) for i, c in enumerate(cusps)}
    res["Ascendant"] = round(asc_deg, 2)
    return res


# ---------------------------------------------------------------------
# 🧪 Diagnostic Comparison (Optional)
# ---------------------------------------------------------------------
def diagnose_chart(jd, geo, planets):
    """Compare Whole Sign vs Sripati houses for debugging."""
    print("\n" + "=" * 80)
    print("HOUSE SYSTEM COMPARISON")
    print("=" * 80)

    original_system = getattr(Config, "HOUSE_SYSTEM", "W")

    Config.HOUSE_SYSTEM = "W"
    houses_ws = calculate_houses(jd, geo, planets)

    Config.HOUSE_SYSTEM = "S"
    houses_sr = calculate_houses(jd, geo, planets)

    Config.HOUSE_SYSTEM = original_system

    print(f"\n{'House':<6} {'Whole Sign (W)':<35} {'Sripati (S)':<35}")
    print("-" * 80)
    for i in range(1, 13):
        hkey = f"H{i}"
        ws = houses_ws.get(hkey, {})
        sr = houses_sr.get(hkey, {})
        ws_info = f"{ws.get('degree', 0):6.2f}° {ws.get('sign', 'N/A'):10s} {', '.join(ws.get('planets', []))}"
        sr_info = f"{sr.get('degree', 0):6.2f}° {sr.get('sign', 'N/A'):10s} {', '.join(sr.get('planets', []))}"
        print(f"{hkey:<6} {ws_info:<35} {sr_info:<35}")

    print("\n" + "=" * 80)
    print(f"Current Config.HOUSE_SYSTEM = '{original_system}'")
    print("Set to 'W' for AstroSage compatibility.")
    print("=" * 80 + "\n")
