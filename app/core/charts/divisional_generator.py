from __future__ import annotations
import logging
from typing import Dict, Any

from app.utils.constants import DIVISIONAL_CHARTS, ZODIAC_SIGNS
from app.utils.chart_helpers import (
    compute_divisional_longitude,
    make_planet_entry,
    extract_ascendant_degree,
    create_divisional_planets,
    create_whole_sign_cusps,
    create_divisional_output,
)
from app.core.calculators import derived_params
from app.core.analysis import aspects_analyzer, strength_calculator, yoga_detector
from app.core.calculators.house_calculator import build_house_structure

logger = logging.getLogger(__name__)

def generate_divisional_chart(chart_id: str, d1_planets: Dict[str, Any], d1_houses: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate a divisional chart dynamically based on its configuration in DIVISIONAL_CHARTS.
    Replaces 19 individual d*_generator files.
    """
    if chart_id not in DIVISIONAL_CHARTS:
        raise ValueError(f"Unknown divisional chart ID: {chart_id}")
        
    config = DIVISIONAL_CHARTS[chart_id]
    logger.debug("[%s] Starting generation from D1 planets/houses", chart_id)
    
    # 1) Create divisional planets
    div_planets = create_divisional_planets(
        d1_planets,
        divisor=config["div"],
        offsets=config.get("offsets"),
        special_rule=config.get("special_rule")
    )
    
    # 2) Extract and convert ascendant
    asc_deg = extract_ascendant_degree(d1_houses, d1_planets)
    div_asc = compute_divisional_longitude(
        asc_deg,
        divisor=config["div"],
        offsets=config.get("offsets"),
        special_rule=config.get("special_rule")
    )
    logger.debug("[%s] Ascendant D1=%.4f° -> %s=%.4f°", chart_id, asc_deg, chart_id, div_asc)
    
    # 3) Enrich planet details
    try:
        div_planets = derived_params.add_details(div_planets)
    except Exception:
        logger.exception("[%s] derived_params.add_details failed", chart_id)
        
    # 4) Find aspects
    try:
        div_aspects = aspects_analyzer.find_aspects(div_planets)
    except Exception:
        logger.exception("[%s] aspects_analyzer.find_aspects failed", chart_id)
        div_aspects = []
        
    # 5) Build houses (Whole Sign)
    div_cusps = create_whole_sign_cusps(div_asc)
    try:
        div_houses = build_house_structure(
            cusps=div_cusps,
            asc=div_asc,
            planets=div_planets,
            aspects=div_aspects,
            use_whole_sign=True,
        )
        logger.info("[%s] Houses built. Asc=%.4f° (%s)", chart_id, div_asc, ZODIAC_SIGNS[int(div_asc // 30) % 12])
    except Exception:
        logger.exception("[%s] build_house_structure failed", chart_id)
        div_houses = {}
        
    # 6) Calculate strengths
    try:
        div_strengths = strength_calculator.calc_strength(div_planets, div_houses, aspects=div_aspects)
        div_house_strengths = strength_calculator.calc_house_strengths(div_planets, div_houses, aspects=div_aspects)
    except Exception:
        logger.exception("[%s] strength_calculator failed", chart_id)
        div_strengths = {}
        div_house_strengths = {}
        
    # 7) Detect yogas
    try:
        _h1 = div_houses.get("H1", {})
        _lagna = _h1.get("sign") or _h1.get("rashi") or "Aries"
        div_yogas = yoga_detector.detect_general_yogas(
            div_planets, {"houses": div_houses}, div_strengths, _lagna
        )
    except Exception:
        try:
            div_yogas = yoga_detector.detect_yogas(div_planets, div_houses)
        except Exception:
            logger.exception("[%s] yoga_detector failed", chart_id)
            div_yogas = []
            
    # 8) Create summary
    try:
        div_summary = derived_params.make_summary(div_planets, div_strengths, div_yogas) if hasattr(derived_params, "make_summary") else {}
    except Exception:
        div_summary = {}
        
    return {
        "planets": div_planets,
        "houses": div_houses,
        "strengths": div_strengths,
        "aspects": div_aspects,
        "yogas": div_yogas,
        "summary": div_summary,
        "house_strengths": div_house_strengths,
        "meta": {
            "derived_from": "D1",
            "chart": f"{chart_id} {config.get('name', '')}".strip(),
            "ascendant_degree": round(div_asc, 6),
        }
    }
