"""
reports/kundali.py
------------------
Pure computation pipeline for D1 kundali chart generation and divisional chart output.

Has **no database dependency** — callers supply input data and receive results.

Public API
----------
build_kundali(data) -> (result_dict, meta_dict)
    Run the full 13-step D1 computation pipeline.  Returns a tuple:
      - result_dict : the complete structured chart output (same shape as API response)
      - meta_dict   : provenance fields suitable for DB storage

_build_divisional_output(chart_kind, source_meta, geo, jd, chart_dict) -> dict
    Shared output wrapper for all divisional charts (D7, D9, D10, D12, D60).

For the DB-backed wrappers (fetch + persist) see:
    app.core.services.kundali_service
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from app.core.calculators import (
    geo_handler,
    time_converter,
    planet_calculator,
    house_calculator,
    derived_params,
)
from app.core.analysis import (
    strength_calculator,
    aspects_analyzer,
    yoga_detector,
    karakas,
    vimshottari,
)
from app.core.analysis import arudha_padas as _arudha_mod
from app.core.analysis import yogini_dasha as _yogini_mod
from app.core.analysis import chara_dasha as _chara_mod
# Phase 14 — new analysis modules
from app.core.analysis import special_lagnas as _special_lagnas_mod
from app.core.analysis import upagrahas as _upagrahas_mod
from app.core.analysis import vimsopaka_bala as _vimsopaka_mod
from app.core.analysis import bhrigu_bindu as _bhrigu_mod
from app.core.analysis import argala as _argala_mod
from app.core.analysis import avasthas as _avasthas_mod
from app.core.analysis import kp_system as _kp_mod
from app.core.output import summary_generator, formatter
from app.core.calculators.lagna_calculator import calculate_lagna_details

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Divisional chart output helper (pure)
# ---------------------------------------------------------------------------

def _build_divisional_output(
    chart_kind: str,
    source_meta: dict,
    geo: dict,
    jd: float,
    chart_dict: dict,
) -> dict:
    """Common output wrapper for all divisional charts.

    Builds a flat, LLM-friendly document with ``meta`` as a nested provenance
    sub-dict and all chart data at the top level.  ``chart_type`` in meta
    identifies which divisional chart this document represents.
    """
    meta = {
        "chart_type": chart_kind.upper(),
        "name":       source_meta.get("name"),
        "dob":        source_meta.get("dob"),
        "time":       source_meta.get("time"),
        "place":      geo.get("place")      or source_meta.get("place"),
        "lat":        geo.get("lat")        or source_meta.get("lat"),
        "lon":        geo.get("lon")        or source_meta.get("lon"),
        "julian_day": jd                    or source_meta.get("julian_day"),
    }
    return {
        "meta":            meta,
        "planets":         chart_dict.get("planets",        {}),
        "houses":          chart_dict.get("houses",         {}),
        "strengths":       chart_dict.get("strengths",      {}),
        "yogas":           chart_dict.get("yogas",          []),
        "summary":         chart_dict.get("summary",        {}),
        "house_strengths": chart_dict.get("house_strengths", {}),
    }


# ---------------------------------------------------------------------------
# D1 computation pipeline (pure)
# ---------------------------------------------------------------------------

def build_kundali(data) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Run the full D1 computation pipeline with no DB operations.

    Parameters
    ----------
    data:
        A ``KundaliInput``-compatible object with at minimum:
        ``place``, ``dob``, ``time``.  Optional: ``name``.

    Returns
    -------
    (result_dict, meta_dict)
        ``result_dict`` — full structured chart output (planets, houses,
        strengths, yogas, lagna, vimshottari, rashi_drishti, karakas, …)
        ``meta_dict``   — provenance dict with chart_type, name, dob, time,
        place, lat, lon, julian_day — ready for ``_save_result``.
    """
    # 1. Geographic coordinates
    geo = geo_handler.get_location(data.place)

    # 2. Time -> Julian Day
    jd, tz = time_converter.to_julian_day(data.dob, data.time, geo)

    # 3. Planetary calculations (sidereal Lahiri)
    planets = planet_calculator.calculate_planets(jd)

    # 4. Derived parameters (rashi, nakshatra, exaltation, combust)
    planets = derived_params.add_details(planets)

    # 5. Chara Karakas (after derived so planet dicts are fully enriched)
    karakas_data = karakas.calculate_chara_karakas(planets, include_nodes=False)

    # 6. Aspects (Graha Drishti)
    aspects = aspects_analyzer.find_aspects(planets)
    planets = aspects_analyzer.enrich_planets_with_drishti(planets, aspects)

    # 6b. Rashi Drishti (sign-to-sign, Parashara BPHS)
    planet_rashis = {
        p: v.get("rashi")
        for p, v in planets.items()
        if isinstance(v, dict) and v.get("rashi")
    }
    rashi_drishti = aspects_analyzer.find_rashi_drishti(planet_rashis)

    # 7. House calculations
    houses  = house_calculator.calculate_houses(jd, geo, planets, aspects)
    planets = aspects_analyzer.add_house_to_drishti(planets, houses)

    # 8. Planet strength evaluation
    strengths = strength_calculator.calc_strength(planets, houses, aspects=aspects)

    # 9. House strengths
    house_strengths = strength_calculator.calc_house_strengths(planets, houses, aspects=aspects)

    # 10. Yoga detection (legacy flat list kept for backward compat)
    yogas = yoga_detector.detect_yogas(planets, houses)

    # 10b. General Yogas (80+ categorised — Phase 10 upgrade)
    general_yogas = {}
    try:
        h1 = houses.get("H1", {})
        _lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        general_yogas = yoga_detector.detect_general_yogas(
            planets, {"houses": houses}, strengths, _lagna_sign
        )
    except Exception as _gy_err:
        logger.warning("[GENERAL_YOGAS] Failed: %s", _gy_err)

    # 11. Lagna details
    ascendant_data   = houses.get("H1", {})
    planets_in_lagna = ascendant_data.get("planets", []) if isinstance(ascendant_data, dict) else []
    lagna = calculate_lagna_details(
        ascendant_data=ascendant_data,
        houses=houses,
        planets_in_lagna=planets_in_lagna,
    )

    # 12. Textual summary (deferred to step 17b after all modules computed)
    summary = {}  # placeholder; built below after Phase 10-13 modules

    # 13. Vimshottari dasha
    try:
        moon_lon = float(planets.get("Moon", {}).get("longitude", 0.0))
    except Exception:
        moon_lon = 0.0

    try:
        vimshottari_data = vimshottari.generate_vimshottari_from_components(
            moon_lon,
            getattr(data, "dob"),
            getattr(data, "time"),
            tz,
        )
        logger.info("[VIMSHOTTARI] Generated %d mahadashas", len(vimshottari_data.get("mahadasha", [])))
    except Exception as e:
        logger.error("[VIMSHOTTARI] Failed: %s", e, exc_info=True)
        vimshottari_data = {"mahadasha": []}

    # 14. Yogini Dasha (Phase 10b)
    yogini_data = {}
    try:
        from datetime import datetime as _dt
        _dob = getattr(data, "dob")
        _tob = getattr(data, "time")
        _birth_dt = _dt.combine(_dob, _tob) if not isinstance(_dob, str) else _dt.strptime(f"{_dob} {_tob}", "%Y-%m-%d %H:%M")
        yogini_data = _yogini_mod.generate_yogini_dasha(moon_lon, _birth_dt)
        logger.info("[YOGINI] Generated %d periods", len(yogini_data.get("yogini_dasha", [])))
    except Exception as _ye:
        logger.warning("[YOGINI] Failed: %s", _ye)

    # 15. Chara Dasha — Jaimini (Phase 11b)
    chara_data = {}
    try:
        chara_data = _chara_mod.generate_chara_dasha_from_kundali(
            {"houses": houses}, planets, _birth_dt
        )
        logger.info("[CHARA] Generated %d periods", len(chara_data.get("chara_dasha", [])))
    except Exception as _ce:
        logger.warning("[CHARA] Failed: %s", _ce)

    # 16. Arudha Padas — Jaimini (Phase 11a)
    arudha_data = {}
    try:
        arudha_data = _arudha_mod.compute_arudha_padas(houses, planets)
    except Exception as _ae:
        logger.warning("[ARUDHA] Failed: %s", _ae)

    # 17. Remedies removed — use the dedicated /remedies API endpoint instead.

    # -----------------------------------------------------------------------
    # Phase 14 — Advanced Analysis Modules
    # -----------------------------------------------------------------------

    # 14a. Special Lagnas (Hora, Ghati, Sree, Indu, Varnada, Pranapada)
    special_lagnas_data = {}
    try:
        special_lagnas_data = _special_lagnas_mod.compute_special_lagnas(jd, geo, planets, houses)
    except Exception as _sl_err:
        logger.warning("[SPECIAL_LAGNAS] Failed: %s", _sl_err)

    # 14b. Upagrahas (Gulika, Dhooma, Vyatipata, etc.)
    upagrahas_data = {}
    try:
        upagrahas_data = _upagrahas_mod.compute_upagrahas(jd, geo, planets)
    except Exception as _ug_err:
        logger.warning("[UPAGRAHAS] Failed: %s", _ug_err)

    # 14c. Bhrigu Bindu (Moon-Rahu midpoint)
    bhrigu_data = {}
    try:
        bhrigu_data = _bhrigu_mod.compute_bhrigu_bindu(planets, houses)
    except Exception as _bb_err:
        logger.warning("[BHRIGU_BINDU] Failed: %s", _bb_err)

    # 14d. Argala (Jaimini planetary interventions)
    argala_data = {}
    try:
        argala_data = _argala_mod.compute_argala(planets, houses)
    except Exception as _ar_err:
        logger.warning("[ARGALA] Failed: %s", _ar_err)

    # 14e. Planetary Avasthas (Balaadi, Jagradaadi, Deeptaadi, Lajjitaadi)
    avasthas_data = {}
    try:
        avasthas_data = _avasthas_mod.compute_avasthas(planets, houses)
    except Exception as _av_err:
        logger.warning("[AVASTHAS] Failed: %s", _av_err)

    # 14f. KP (Krishnamurti Paddhati) analysis
    kp_data = {}
    try:
        kp_data = _kp_mod.compute_kp_chart(planets, houses, jd=jd, geo=geo)
    except Exception as _kp_err:
        logger.warning("[KP] Failed: %s", _kp_err)

    # 14g. Vimsopaka Bala (computed with available divisional charts)
    vimsopaka_data = {}
    try:
        # We compute a minimal set of divisional charts for Vimsopaka
        from app.core.charts import (
            generate_d2_from_d1, generate_d3_from_d1, generate_d7_from_d1,
            generate_d9_from_d1, generate_d12_from_d1, generate_d30_from_d1,
            generate_d60_from_d1,
        )
        _div_charts = {}
        for _dk, _dfn in [
            ("D2", generate_d2_from_d1), ("D3", generate_d3_from_d1),
            ("D7", generate_d7_from_d1), ("D9", generate_d9_from_d1),
            ("D12", generate_d12_from_d1), ("D30", generate_d30_from_d1),
            ("D60", generate_d60_from_d1),
        ]:
            try:
                _div_charts[_dk] = _dfn(planets, houses)
            except Exception:
                pass
        vimsopaka_data = _vimsopaka_mod.compute_vimsopaka_bala(planets, houses, _div_charts)
    except Exception as _vb_err:
        logger.warning("[VIMSOPAKA] Failed: %s", _vb_err)

    # 17b. Textual summary (now enriched with Phase 10-14 data)
    summary = summary_generator.make_summary(
        planets, strengths, yogas,
        general_yogas=general_yogas,
        yogini_dasha=yogini_data,
    )

    # 18. Build final output dict (dashas excluded — stored separately in DB)
    result = formatter.build_output(
        data, geo, jd, planets, houses, strengths,
        aspects, yogas, summary, lagna,
        karakas=karakas_data,
        house_strengths=house_strengths,
        rashi_drishti=rashi_drishti,
        general_yogas=general_yogas,
        arudha_padas=arudha_data,
        # Phase 14 modules
        special_lagnas=special_lagnas_data,
        upagrahas=upagrahas_data,
        vimsopaka_bala=vimsopaka_data,
        bhrigu_bindu=bhrigu_data,
        argala=argala_data,
        avasthas=avasthas_data,
        kp_data=kp_data,
    )

    # Collect all dasha systems to be persisted separately in astro_dashas collection
    dasha_dict = {
        "vimshottari": vimshottari_data,
        "yogini_dasha": yogini_data,
        "chara_dasha": chara_data,
    }

    meta: Dict[str, Any] = {
        "chart_type": "D1",
        "name":       getattr(data, "name", None),
        "dob":        str(getattr(data, "dob",  None)),
        "time":       str(getattr(data, "time", None)),
        "place":      geo.get("place"),
        "lat":        geo.get("lat"),
        "lon":        geo.get("lon"),
        "julian_day": jd,
        "gender":     getattr(data, "gender", "M") or "M",
    }

    return result, meta, dasha_dict
