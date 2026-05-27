import swisseph as swe
import logging
from app.config import Config

# ---------------------------------------------------------------------
# 🌟 Initialize Swiss Ephemeris
# ---------------------------------------------------------------------
swe.set_ephe_path(Config.SWISS_EPHE_PATH)

# Enable Lahiri sidereal mode globally (official Indian standard)
try:
    swe.set_sid_mode(swe.SIDM_LAHIRI)
except Exception:
    pass

logger = logging.getLogger(__name__)

PLANETS = [
    swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS,
    swe.MARS, swe.JUPITER, swe.SATURN
]

PLANET_NAMES = {
    swe.SUN: "Sun", swe.MOON: "Moon", swe.MERCURY: "Mercury",
    swe.VENUS: "Venus", swe.MARS: "Mars", swe.JUPITER: "Jupiter",
    swe.SATURN: "Saturn"
}

# ---------------------------------------------------------------------
# 🪐 Planetary Position Calculator (Sidereal Lahiri)
# ---------------------------------------------------------------------
# @cache_result(ttl_seconds=3600)
def calculate_planets(jd):
    """
    Compute sidereal (Lahiri) planetary longitudes using Swiss Ephemeris.
    Ensures frame consistency with house calculator and AstroSage.
    """
    result = {}
    flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED

    try:
        ayanamsa = swe.get_ayanamsa(jd)
    except Exception:
        ayanamsa = 0.0

    logger.debug(f"[PLANET_CALC] JD={jd:.6f} | Ayanamsa (Lahiri)={ayanamsa:.4f}°")

    for p in PLANETS:
        name = PLANET_NAMES.get(p, str(p))
        try:
            pos, _ = swe.calc_ut(jd, p, flags)
            lon = float(pos[0]) % 360.0
            speed = float(pos[3])
            retro = speed < 0
            result[name] = {
                "longitude": lon,
                "retro": retro,
                "speed": speed,
                "is_sidereal": True,
                "ayanamsa": float(ayanamsa),
            }
        except Exception as e:
            logger.error(f"[PLANET_CALC] Failed for {name}: {e}")
            result[name] = {"longitude": 0.0, "retro": False, "speed": 0.0, "is_sidereal": True, "ayanamsa": float(ayanamsa)}

    # Lunar Nodes (Rahu / Ketu)
    try:
        pos, _ = swe.calc_ut(jd, swe.MEAN_NODE, flags)
        rahu_lon = float(pos[0]) % 360.0
        ketu_lon = (rahu_lon + 180.0) % 360.0
        # pos[3] is longitudinal speed; nodes always retrograde (negative)
        node_speed = float(pos[3]) if pos[3] != 0.0 else -0.0529
        result["Rahu"] = {"longitude": rahu_lon, "retro": True, "speed": node_speed}
        result["Ketu"] = {"longitude": ketu_lon, "retro": True, "speed": node_speed}
    except Exception as e:
        logger.error(f"[PLANET_CALC] Failed for Rahu/Ketu: {e}")
        result["Rahu"] = {"longitude": 0.0, "retro": True, "speed": -0.0529}
        result["Ketu"] = {"longitude": 180.0, "retro": True, "speed": -0.0529}

    return result
