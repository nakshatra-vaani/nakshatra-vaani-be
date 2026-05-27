"""
transit_service.py
------------------
Predictive services: transit scoring, forecast range, and backtest.
"""
import logging
from bson import ObjectId
from app.core.calculators import time_converter
from app.core.analysis import strength_calculator, aspects_analyzer, vimshottari
from app.core.analysis.ashtakavarga import compute_ashtakavarga
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
from app.core.charts import generate_d9_from_d1
from app.core.prediction.transit_scorer import (
    score_transit_day,
    score_transit_range,
    get_natal_sav,
    _date_to_jd,
)
from app.core.prediction.event_rules import map_scores_to_events, generate_forecast
from app.core.prediction.backtest import run_backtest, calibrate_threshold
from app.core.services._base import _save_result, _find_kundali_id, get_enriched_natal, fetch_divisional
from app.core.services.kundali_service import _d1_base

logger = logging.getLogger(__name__)



def _natal_base_full(data):
    """Return (geo, jd, planets, houses, h_str, vim_data, natal_sav, natal_enriched, source_meta).

    The returned ``natal_enriched`` dict contains:
      - ``planets`` / ``houses``  — D1 data
      - ``d9``                    — Navamsa planet signs (for vargottama)
      - ``dignity_resolved``      — resolver output (neecha-bhanga, dig bala, etc.)
    """
    kundali_id = (
        getattr(data, "kundali_id", None)
        if hasattr(data, "kundali_id") else (data if isinstance(data, str) else None)
    )

    if kundali_id:
        natal, d1_raw_id = get_enriched_natal(kundali_id)
        geo = {
            "place": natal.get("meta", {}).get("place"),
            "lat":   natal.get("meta", {}).get("lat"),
            "lon":   natal.get("meta", {}).get("lon"),
        }
        jd = natal.get("meta", {}).get("julian_day")
        planets = natal.get("planets", {})
        houses = natal.get("houses", {})
        source_meta = natal.get("meta", {})
        source_meta["_id"] = d1_raw_id
    else:
        # compute from scratch
        geo, jd, planets, houses, source_meta = _d1_base(data)
        from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
        from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
        natal = {"planets": planets, "houses": houses, "meta": source_meta}
        enrich_natal_with_dignity(natal)
        enrich_natal_with_afflictions(natal)
        d1_raw_id = None

    aspects   = aspects_analyzer.find_aspects(planets)
    h_str     = strength_calculator.calc_house_strengths(planets, houses, aspects=aspects)
    natal_sav = get_natal_sav(planets, houses)

    # D9 — fetched from DB when kundali_id available, generated on-demand otherwise
    d9_payload = fetch_divisional("d9", kundali_id or "", natal, generate_func=generate_d9_from_d1)
    d9_planets = d9_payload.get("planets", d9_payload)

    # Vimshottari
    dob_str  = (getattr(data, "dob",  None) or source_meta.get("dob")  or "")
    time_str = (getattr(data, "time", None) or source_meta.get("time") or "")
    try:
        moon_lon = float(planets.get("Moon", {}).get("longitude", 0.0))
        tz       = time_converter.to_julian_day(dob_str, time_str, geo)[1]
        vim_data = vimshottari.generate_vimshottari_from_components(
            moon_lon, dob_str, time_str, tz
        ).get("mahadasha", [])
    except Exception as e:
        logger.warning("[TRANSIT_SERVICE] vimshottari failed: %s", e)
        vim_data = []

    # Final enriched object for scorer
    natal_enriched = natal
    natal_enriched["d9"] = d9_planets

    return geo, jd, planets, houses, h_str, vim_data, natal_sav, natal_enriched, source_meta


def generate_transit_score(data):
    """
    Score a single transit date against the natal chart.
    Accepts either full birth data or just ``kundali_id`` + ``transit_date``.
    Returns a DayScore dict enriched with per-domain event likelihood.
    """
    geo, jd, planets, houses, h_str, vim_data, natal_sav, natal_enriched, source_meta = _natal_base_full(data)
    transit_jd = _date_to_jd(getattr(data, "transit_date"))

    day_score = score_transit_day(
        planets, houses, transit_jd, natal_sav, vim_data, natal_enriched=natal_enriched
    )
    event_forecast = map_scores_to_events(h_str, day_score)

    meta = {
        "name":         getattr(data, "name", None) or source_meta.get("name"),
        "dob":          str(getattr(data, "dob", None) or source_meta.get("dob", "")),
        "transit_date": str(getattr(data, "transit_date")),
        "place":        geo.get("place") or source_meta.get("place"),
        "kundali_id":   getattr(data, "kundali_id", None) or source_meta.get("kundali_id"),
    }

    # Persist transit (non-blocking)
    try:
        parent_id = getattr(data, "kundali_id", None) or _find_kundali_id(meta)
        payload = {"transit_score": day_score, "event_forecast": event_forecast}
        _save_result("transit", meta, payload, kundali_id=parent_id)
        if parent_id:
            meta["kundali_id"] = parent_id
    except Exception:
        logger.exception("Error saving transit to DB")

    return {
        "meta": meta,
        "transit_score":  day_score,
        "event_forecast": event_forecast,
    }


def generate_forecast_range(data):
    """
    Score a date range and return aggregated per-domain forecast.
    Accepts either full birth data or just ``kundali_id`` + date range.
    """
    geo, jd, planets, houses, h_str, vim_data, natal_sav, natal_enriched, source_meta = _natal_base_full(data)

    start_jd   = _date_to_jd(getattr(data, "start_date"))
    end_jd     = _date_to_jd(getattr(data, "end_date"))
    step_days  = int(getattr(data, "step_days", 1))

    if end_jd < start_jd:
        raise ValueError("end_date must be >= start_date")
    if end_jd - start_jd > 730:
        raise ValueError("Date range must be <= 2 years")

    day_scores = score_transit_range(
        planets, houses, start_jd, end_jd,
        natal_sav=natal_sav, vimshottari_data=vim_data, step_days=step_days,
        natal_enriched=natal_enriched,
    )
    forecast = generate_forecast(h_str, day_scores)

    meta = {
        "name":         getattr(data, "name", None) or source_meta.get("name"),
        "dob":          str(getattr(data, "dob", None) or source_meta.get("dob", "")),
        "start_date":   str(getattr(data, "start_date")),
        "end_date":     str(getattr(data, "end_date")),
        "step_days":    step_days,
        "place":        geo.get("place") or source_meta.get("place"),
        "kundali_id":   getattr(data, "kundali_id", None) or source_meta.get("kundali_id"),
    }

    result = {
        "meta": meta,
        "daily_scores": day_scores,
        "forecast":     forecast,
    }

    # Persist forecast (non-blocking)
    try:
        parent_id = getattr(data, "kundali_id", None) or _find_kundali_id(meta)
        payload = {"daily_scores": day_scores, "forecast": forecast}
        _save_result("forecast", meta, payload, kundali_id=parent_id)
        if parent_id:
            result["kundali_id"] = parent_id
    except Exception:
        logger.exception("Error saving forecast to DB")

    return result


def generate_backtest(data):
    """
    Backtest transit scoring against a list of known historical events.
    Accepts either full birth data or just ``kundali_id`` + events list.
    """
    geo, jd, planets, houses, h_str, vim_data, natal_sav, natal_enriched, source_meta = _natal_base_full(data)

    events       = [e.dict() for e in getattr(data, "events", [])]
    window_days  = int(getattr(data, "window_days", 3))
    threshold    = float(getattr(data, "threshold", 60.0))
    do_calibrate = bool(getattr(data, "calibrate", False))

    if do_calibrate:
        result = calibrate_threshold(
            planets, houses, h_str, events, vim_data, window_days,
            natal_enriched=natal_enriched,
        )
    else:
        result = run_backtest(
            planets, houses, h_str, events, vim_data, window_days, threshold,
            natal_enriched=natal_enriched,
        )

    out = {
        "meta": {
            "name":        getattr(data, "name", None) or source_meta.get("name"),
            "dob":         str(getattr(data, "dob", None) or source_meta.get("dob", "")),
            "place":       geo.get("place") or source_meta.get("place"),
            "kundali_id":  getattr(data, "kundali_id", None) or source_meta.get("kundali_id"),
            "n_events":    len(events),
            "window_days": window_days,
            "calibrate":   do_calibrate,
        },
        "result": result,
    }

    # Persist backtest (non-blocking)
    try:
        parent_id = getattr(data, "kundali_id", None) or _find_kundali_id(out.get("meta", {}))
        payload = {"events": events, "result": result}
        _save_result("backtest", out["meta"], payload, kundali_id=parent_id)
        if parent_id:
            out["kundali_id"] = parent_id
    except Exception:
        logger.exception("Error saving backtest to DB")

    return out
