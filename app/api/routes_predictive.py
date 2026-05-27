"""Predictive endpoints: transit_score, forecast, backtest, yogini_dasha, chara_dasha, varshaphal, ashtottari_dasha, sade_sati, panchanga, muhurta."""
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status

from app.models.input_models import TransitInput, ForecastInput, BacktestInput, KundaliInput, VarshaphalInput, MuhurtaInput
from app.core.services.transit_service import (
    generate_transit_score,
    generate_forecast_range,
    generate_backtest,
)
from app.core.services.kundali_service import _d1_base
from app.utils.logger import get_logger

router = APIRouter(tags=["Predictive"])
logger = get_logger(__name__)


@router.post("/transit_score",
             response_model=None,
             response_description="Score a single transit date against natal chart",
             status_code=status.HTTP_200_OK)
async def transit_score(data: TransitInput) -> Dict[str, Any]:
    """
    Score how favourable a specific calendar date is for a natal chart.

    Combines SAV bindu support, transit planet dignity/strength,
    transit-natal aspect quality, and Vimshottari dasha alignment.
    Returns an overall score (0-100), per-planet breakdown, and
    per-domain event likelihood.
    """
    try:
        result = generate_transit_score(data)
        logger.info(f"Transit score for {data.name} on {data.transit_date}")
        return result
    except ValueError as e:
        logger.error(f"Transit score validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error computing transit score: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing transit score")


@router.post("/forecast",
             response_model=None,
             response_description="Multi-day event forecast across all life domains",
             status_code=status.HTTP_200_OK)
async def forecast(data: ForecastInput) -> Dict[str, Any]:
    """
    Score every N days between start_date and end_date.

    Returns daily transit scores, per-domain aggregated forecast,
    best/worst days in the window, and top 3 active domains.
    Use step_days=7 for a weekly summary over several months.
    """
    try:
        result = generate_forecast_range(data)
        logger.info(f"Forecast for {data.name} {data.start_date} - {data.end_date}")
        return result
    except ValueError as e:
        logger.error(f"Forecast validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error generating forecast: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating forecast")


@router.post("/backtest",
             response_model=None,
             response_description="Backtest transit scoring against known historical events",
             status_code=status.HTTP_200_OK)
async def backtest(data: BacktestInput) -> Dict[str, Any]:
    """
    Validate the transit scoring model against known life events.

    Returns precision, recall, F1, and — when calibrate=true —
    the full calibration curve with the recommended optimal threshold.
    """
    try:
        result = generate_backtest(data)
        logger.info(f"Backtest for {data.name} with {len(data.events)} events")
        return result
    except ValueError as e:
        logger.error(f"Backtest validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error running backtest: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error running backtest")


# ── Yogini Dasha ──────────────────────────────────────────────────────────────

@router.post("/yogini_dasha",
             response_model=None,
             response_description="Compute Yogini Dasha timeline for a natal chart",
             status_code=status.HTTP_200_OK)
async def yogini_dasha(data: KundaliInput) -> Dict[str, Any]:
    """
    Compute the Yogini Dasha timeline (8-planet, 36-year cycle).

    Requires either ``kundali_id`` or full birth data.
    Returns Maha + Antardasha periods for 108 years from birth.
    """
    try:
        from app.core.services._base import fetch_dashas
        kundali_id = getattr(data, "kundali_id", None)
        if kundali_id:
            stored = fetch_dashas(str(kundali_id))
            if stored and "yogini_dasha" in stored and stored["yogini_dasha"]:
                res = stored["yogini_dasha"]
                # In case the stored dasha is a list, wrap it, but usually it's a dict.
                if isinstance(res, dict):
                    logger.info(f"Fetched stored Yogini dasha from DB for kundali_id={kundali_id}")
                    return res

        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        from app.core.calculators.time_converter import to_julian_day
        from datetime import datetime

        geo, jd, planets, houses, meta = _d1_base(data)
        moon = planets.get("Moon", {})
        moon_lon = moon.get("longitude", 0)

        dob_str = meta.get("dob") or getattr(data, "dob", None)
        tob_str = meta.get("time") or getattr(data, "time", None)
        if dob_str and tob_str:
            birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
        else:
            birth_dt = datetime(2000, 1, 1)

        result = generate_yogini_dasha(moon_lon, birth_dt, total_years=108)
        result["meta"] = {"name": meta.get("name"), "dob": str(dob_str)}
        logger.info(f"Computed Yogini dasha for {meta.get('name')}")
        return result
    except ValueError as e:
        logger.error(f"Yogini dasha validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing yogini dasha: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Yogini Dasha")


# ── Chara Dasha ───────────────────────────────────────────────────────────────

@router.post("/chara_dasha",
             response_model=None,
             response_description="Compute Jaimini Chara Dasha (sign-based) timeline",
             status_code=status.HTTP_200_OK)
async def chara_dasha(data: KundaliInput) -> Dict[str, Any]:
    """
    Compute the Jaimini Chara Dasha (sign-based) timeline.

    Uses whole-sign house system.  Returns 2 full cycles (~24 sign periods)
    with antardasha sub-periods.
    """
    try:
        from app.core.services._base import fetch_dashas
        kundali_id = getattr(data, "kundali_id", None)
        if kundali_id:
            stored = fetch_dashas(str(kundali_id))
            if stored and "chara_dasha" in stored and stored["chara_dasha"]:
                res = stored["chara_dasha"]
                if isinstance(res, dict):
                    logger.info(f"Fetched stored Chara dasha from DB for kundali_id={kundali_id}")
                    return res

        from app.core.analysis.chara_dasha import generate_chara_dasha_from_kundali
        from datetime import datetime

        geo, jd, planets, houses, meta = _d1_base(data)

        dob_str = meta.get("dob") or getattr(data, "dob", None)
        tob_str = meta.get("time") or getattr(data, "time", None)
        if dob_str and tob_str:
            birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
        else:
            birth_dt = datetime(2000, 1, 1)

        natal = {"planets": planets, "houses": houses}
        result = generate_chara_dasha_from_kundali(natal, planets, birth_dt)
        result["meta"] = {"name": meta.get("name"), "dob": str(dob_str)}
        logger.info(f"Computed Chara dasha for {meta.get('name')}")
        return result
    except ValueError as e:
        logger.error(f"Chara dasha validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing chara dasha: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Chara Dasha")


# ── Varshaphal (Solar Return) ─────────────────────────────────────────────────

@router.post("/varshaphal",
             response_model=None,
             response_description="Compute Varshaphal (solar return) for a target year",
             status_code=status.HTTP_200_OK)
async def varshaphal(data: VarshaphalInput) -> Dict[str, Any]:
    """
    Compute the Varshaphal (annual horoscopy / solar return chart)
    for the given ``target_year``.

    Includes solar return planetary positions, Muntha, year lord,
    Tajika yogas, and Sahams (Arabic parts).
    """
    try:
        from app.core.analysis.varshaphal import compute_varshaphal
        from datetime import datetime

        geo, jd, planets, houses, meta = _d1_base(data)
        sun = planets.get("Sun", {})
        natal_sun_lon = sun.get("longitude", 0)

        dob_str = meta.get("dob") or getattr(data, "dob", None)
        tob_str = meta.get("time") or getattr(data, "time", None)
        if dob_str and tob_str:
            birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
        else:
            birth_dt = datetime(2000, 1, 1)

        result = compute_varshaphal(natal_sun_lon, birth_dt, data.target_year, geo)
        result["meta"] = {"name": meta.get("name"), "dob": str(dob_str)}
        logger.info(f"Varshaphal for {meta.get('name')} year {data.target_year}")
        return result
    except ValueError as e:
        logger.error(f"Varshaphal validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing varshaphal: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Varshaphal")


# ── Ashtottari Dasha ──────────────────────────────────────────────────────────

@router.post("/ashtottari_dasha",
             response_model=None,
             response_description="Compute 108-year Ashtottari Dasha periods",
             status_code=status.HTTP_200_OK)
async def ashtottari_dasha(data: KundaliInput) -> Dict[str, Any]:
    """Compute the Ashtottari Dasha system (108-year, 8-planet conditional dasha).

    Returns applicability check, Maha/Antar/Pratyantardasha periods,
    and the full period timeline.
    """
    try:
        from app.core.analysis.ashtottari_dasha import generate_ashtottari_dasha
        from datetime import datetime

        geo, jd, planets, houses, meta = _d1_base(data)
        dob_str = meta.get("dob") or getattr(data, "dob", None)
        tob_str = meta.get("time") or getattr(data, "time", None)
        if dob_str and tob_str:
            birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
        else:
            birth_dt = datetime(2000, 1, 1)

        result = generate_ashtottari_dasha(planets, birth_dt)
        result["meta"] = {"name": meta.get("name"), "dob": str(dob_str)}
        logger.info(f"Ashtottari dasha for {meta.get('name')}")
        return result
    except ValueError as e:
        logger.error(f"Ashtottari dasha error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing Ashtottari Dasha: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Ashtottari Dasha")


# ── Sade Sati ─────────────────────────────────────────────────────────────────

@router.post("/sade_sati",
             response_model=None,
             response_description="Compute full Sade Sati timeline and current status",
             status_code=status.HTTP_200_OK)
async def sade_sati(data: KundaliInput) -> Dict[str, Any]:
    """Compute the full Sade Sati timeline for 0–100 years.

    Returns all Sade Sati periods, Dhaiya/Small Panoti periods,
    current Sade Sati status with severity scoring and remedies.
    """
    try:
        from app.core.analysis.sade_sati import compute_sade_sati_timeline

        geo, jd, planets, houses, meta = _d1_base(data)
        moon = planets.get("Moon", {})
        moon_lon = moon.get("longitude", 0)
        strengths = {}
        try:
            from app.core.analysis.strength_calculator import calc_strength
            strengths = calc_strength(planets, houses)
        except Exception:
            pass

        result = compute_sade_sati_timeline(moon_lon, planets=planets, strengths=strengths)
        result["meta"] = {"name": meta.get("name"), "dob": meta.get("dob")}
        logger.info(f"Sade Sati for {meta.get('name')}")
        return result
    except ValueError as e:
        logger.error(f"Sade Sati error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing Sade Sati: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Sade Sati")


# ── Panchanga ─────────────────────────────────────────────────────────────────

@router.post("/panchanga",
             response_model=None,
             response_description="Compute Panchanga (5 limbs) for a given date/time/location",
             status_code=status.HTTP_200_OK)
async def panchanga(data: MuhurtaInput) -> Dict[str, Any]:
    """Compute the five limbs of Panchanga: Tithi, Vara, Nakshatra, Yoga, Karana.

    Also returns Rahu Kalam, Yamagandam, and Gulika Kalam times.
    """
    try:
        from app.core.analysis.panchanga import compute_panchanga
        from datetime import datetime

        dt = datetime.strptime(f"{data.date} {data.time}", "%Y-%m-%d %H:%M")
        result = compute_panchanga(dt, data.latitude, data.longitude)
        result["meta"] = {"date": data.date, "time": data.time, "lat": data.latitude, "lon": data.longitude}
        logger.info(f"Panchanga for {data.date} {data.time}")
        return result
    except ValueError as e:
        logger.error(f"Panchanga error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing Panchanga: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Panchanga")


# ── Muhurta ───────────────────────────────────────────────────────────────────

@router.post("/muhurta",
             response_model=None,
             response_description="Compute Muhurta (electional astrology) score for a date/time/activity",
             status_code=status.HTTP_200_OK)
async def muhurta(data: MuhurtaInput) -> Dict[str, Any]:
    """Score how auspicious a specific date/time is for a given activity.

    Returns Muhurta score (0-100), dimension breakdown, Panchanga details,
    and suitability label for the chosen activity type.
    """
    try:
        from app.core.analysis.muhurta import compute_muhurta
        from datetime import datetime

        dt = datetime.strptime(f"{data.date} {data.time}", "%Y-%m-%d %H:%M")
        activity = data.activity_type or "general"
        result = compute_muhurta(dt, data.latitude, data.longitude, activity)
        result["meta"] = {
            "date": data.date, "time": data.time,
            "lat": data.latitude, "lon": data.longitude,
            "activity": activity,
        }
        logger.info(f"Muhurta for {data.date} {data.time} activity={activity}")
        return result
    except ValueError as e:
        logger.error(f"Muhurta error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing Muhurta: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Muhurta")
