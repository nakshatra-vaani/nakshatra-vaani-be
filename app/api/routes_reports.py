"""Report endpoints: loyalty, marriage, career, health, wealth, children, education, spirituality, life_overview, general_yogas, arudha_padas, remedies, chart_image, full_report_pdf, /health."""
import os
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse, Response

from app.models.input_models import DivisionalChartInput, ChartImageInput, FullReportInput
from app.core.services.marriage_service import generate_marriage_report_for_kundali
from app.core.services.loyalty_service import generate_loyalty_report_for_kundali
from app.core.services.career_service import generate_career_report_for_kundali
from app.core.services.health_service import generate_health_report_for_kundali
from app.core.services.wealth_service import generate_wealth_report_for_kundali
from app.core.services.children_service import generate_children_report_for_kundali
from app.core.services.education_service import generate_education_report_for_kundali
from app.core.services.spirituality_service import generate_spirituality_report_for_kundali
from app.core.services.life_overview_service import generate_life_overview_for_kundali
from app.core.services.kundali_service import _load_d1_from_db
from app.utils.logger import get_logger
from app.config import Config

router = APIRouter(tags=["Reports"])
logger = get_logger(__name__)

# KundaliIdInput alias kept for clarity at usage sites
KundaliIdInput = DivisionalChartInput


# ── Health ────────────────────────────────────────────────────────────────────

@router.get("/health",
            response_model=None,
            response_description="Service health check",
            status_code=status.HTTP_200_OK)
async def health() -> Dict[str, Any]:
    """Return current health of the service and its dependencies."""
    checks: Dict[str, str] = {}

    # Ephemeris files
    checks["ephe"] = "ok" if os.path.isdir(Config.SWISS_EPHE_PATH) else "missing"

    # MongoDB
    try:
        from app.core.services import db_client as _db_client
        if _db_client._client is not None:
            _db_client._client.admin.command("ping")
            checks["db"] = "ok"
        else:
            checks["db"] = "unavailable (no client)"
    except Exception as exc:
        checks["db"] = f"unavailable ({exc})"

    overall = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    http_status = status.HTTP_200_OK if overall == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse({"status": overall, "checks": checks}, status_code=http_status)


# ── Report routes ─────────────────────────────────────────────────────────────

@router.post("/loyalty_report",
             response_model=None,
             response_description="Generate loyalty/fidelity report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def loyalty_report(body: KundaliIdInput) -> Dict[str, Any]:
    """
    Produce a loyalty/fidelity score for an individual natal chart.

    Evaluates 9 components using BPHS, Mantreswara, and modern principles.
    Returns score (0-100), label, breakdown, active dasha context,
    and an ``llm_context`` block ready for LLM prompting.
    """
    try:
        result = generate_loyalty_report_for_kundali(body.kundali_id)
        logger.info(f"Generated loyalty report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Loyalty report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating loyalty report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating loyalty report")


@router.post("/marriage_report",
             response_model=None,
             response_description="Generate marriage report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def marriage_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a marriage report by fetching natal and D9 from DB using ``kundali_id``.

    Gender is read automatically from the saved kundali document (``meta.gender``).
    Re-generate the kundali with ``gender='F'`` if needed.
    """
    try:
        result = generate_marriage_report_for_kundali(body.kundali_id)
        logger.info(f"Generated marriage report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Marriage report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating marriage report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating marriage report")


# ── Career Report ─────────────────────────────────────────────────────────────

@router.post("/career_report",
             response_model=None,
             response_description="Generate comprehensive career report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def career_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic career report by analysing D1 natal and D10 Dashamsha charts.

    Evaluates 9 modules (10th house, D10 confirmation, Sun, Saturn, Mercury,
    Amatyakaraka, career yogas, support houses, dasha timing) and returns:
    - Overall career score (0-100) with strength label
    - Business vs. Service verdict with confidence
    - Profession domain inference
    - Module-by-module breakdown
    - D1 and D10 analysis details
    - Narrative with strengths, challenges, and remedy hints
    - LLM-ready context block
    """
    try:
        result = generate_career_report_for_kundali(body.kundali_id)
        logger.info(f"Generated career report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Career report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating career report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating career report")


# ── Health Report ─────────────────────────────────────────────────────────────

@router.post("/health_report",
             response_model=None,
             response_description="Generate health report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def health_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic health report analysing D1, D6, D27, D30 charts.

    Evaluates 10 modules (6th/8th house, Lagna, Moon, Sun, Mars, Saturn,
    D6/D27/D30 validation) and returns health score, vulnerable body areas,
    health yogas, and narrative.
    """
    try:
        result = generate_health_report_for_kundali(body.kundali_id)
        logger.info(f"Generated health report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Health report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating health report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating health report")


# ── Wealth Report ─────────────────────────────────────────────────────────────

@router.post("/wealth_report",
             response_model=None,
             response_description="Generate wealth report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def wealth_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic wealth report analysing D1 and D2 Hora charts.

    Evaluates 10 modules (2nd/11th house, Jupiter, Venus, fortune lords,
    Dhana yogas, D2 validation) and returns wealth score, Dhana yogas, narrative.
    """
    try:
        result = generate_wealth_report_for_kundali(body.kundali_id)
        logger.info(f"Generated wealth report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Wealth report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating wealth report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating wealth report")


# ── Children Report ───────────────────────────────────────────────────────────

@router.post("/children_report",
             response_model=None,
             response_description="Generate children/progeny report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def children_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic children report analysing D1 and D7 Saptamsha charts.

    Evaluates 10 modules (5th house, Jupiter, 9th house, Moon, fertility,
    D7 validation, Putra yogas) and returns progeny score and narrative.
    """
    try:
        result = generate_children_report_for_kundali(body.kundali_id)
        logger.info(f"Generated children report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Children report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating children report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating children report")


# ── Education Report ──────────────────────────────────────────────────────────

@router.post("/education_report",
             response_model=None,
             response_description="Generate education report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def education_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic education report analysing D1 and D24 Chaturvimshamsha charts.

    Evaluates 10 modules (4th/5th house, Mercury, Jupiter, 2nd/9th house,
    D24 validation, Saraswati/Vidya yogas) and returns academic score and narrative.
    """
    try:
        result = generate_education_report_for_kundali(body.kundali_id)
        logger.info(f"Generated education report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Education report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating education report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating education report")


# ── Spirituality Report ──────────────────────────────────────────────────────

@router.post("/spirituality_report",
             response_model=None,
             response_description="Generate spirituality report for a saved kundali",
             status_code=status.HTTP_200_OK)
async def spirituality_report(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a Vedic spirituality report analysing D1, D20 Vimshamsha, D12 Dwadashamsha.

    Evaluates 10 modules (9th/12th house, Jupiter/Ketu, 5th house,
    Moksha/Pravrajya yogas, D20/D12 validation) and returns spiritual score and narrative.
    """
    try:
        result = generate_spirituality_report_for_kundali(body.kundali_id)
        logger.info(f"Generated spirituality report for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Spirituality report validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating spirituality report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating spirituality report")


# ── Life Overview ─────────────────────────────────────────────────────────────

@router.post("/life_overview",
             response_model=None,
             response_description="Generate unified life overview aggregating all domain reports",
             status_code=status.HTTP_200_OK)
async def life_overview(body: KundaliIdInput) -> Dict[str, Any]:
    """Produce a life overview by running all domain reports (career, marriage,
    health, wealth, children, education, spirituality) and computing a composite score.

    Returns composite life score, per-domain scores, cross-domain themes, and narrative.
    """
    try:
        result = generate_life_overview_for_kundali(body.kundali_id)
        logger.info(f"Generated life overview for kundali {body.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"Life overview validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating life overview: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating life overview")


# ── Helper: load D1 chart data ────────────────────────────────────────────────

def _load_kundali(kundali_id: str):
    """Load D1 chart data from DB. Returns (planets, houses, strengths, meta) or raises ValueError."""
    loaded = _load_d1_from_db(kundali_id)
    if not loaded:
        raise ValueError(f"No D1 kundali found for kundali_id={kundali_id}")
    geo, jd, planets, houses, meta = loaded
    # Recompute strengths
    from app.core.analysis.strength_calculator import calc_strength
    strengths = calc_strength(planets, houses)
    return planets, houses, strengths, meta


def _load_full_kundali_doc(kundali_id: str) -> dict:
    """Load the full persisted kundali document from DB.

    Returns the raw document dict (with all Phase 10-13 keys if available).
    Raises ValueError if not found.
    """
    from bson import ObjectId
    from app.core.services import db_client
    from app.core.services._base import fetch_dashas
    try:
        _id = ObjectId(kundali_id)
    except Exception:
        _id = kundali_id

    doc = None
    try:
        doc = db_client.find_one("astro_kundalis", {"_id": _id})
    except Exception:
        pass
    if not doc:
        doc = db_client.find_one("astro_kundalis", {"meta.kundali_id": kundali_id}) or \
              db_client.find_one("astro_kundalis", {"_id": kundali_id})
    if not doc:
        raise ValueError(f"No D1 kundali found for kundali_id={kundali_id}")

    # Enrich with stored dashas if available
    try:
        dashas = fetch_dashas(str(doc.get("_id") or kundali_id))
        if dashas:
            for k in ["vimshottari", "yogini_dasha", "chara_dasha"]:
                if k in dashas:
                    doc[k] = dashas[k]
    except Exception:
        logger.exception("Failed to enrich full kundali doc with stored dashas")

    return doc


# ── General Yogas ─────────────────────────────────────────────────────────────

@router.post("/general_yogas",
             response_model=None,
             response_description="Comprehensive yoga detection (80+ classical yogas)",
             status_code=status.HTTP_200_OK)
async def general_yogas(body: KundaliIdInput) -> Dict[str, Any]:
    """
    Detect 80+ classical Vedic yogas from a saved D1 kundali.

    Returns categorized list of positive/negative/neutral yogas with
    strength indicators and summary counts.
    """
    try:
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets, houses, strengths, meta = _load_kundali(body.kundali_id)
        h1 = houses.get("H1", {})
        lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, lagna_sign)
        result["meta"] = {"kundali_id": body.kundali_id, "name": meta.get("name")}
        logger.info(f"General yogas for kundali {body.kundali_id}: {result.get('summary', {}).get('total', 0)} found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error detecting general yogas: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error detecting general yogas")


# ── Arudha Padas ──────────────────────────────────────────────────────────────

@router.post("/arudha_padas",
             response_model=None,
             response_description="Compute all 12 Arudha Padas (Jaimini)",
             status_code=status.HTTP_200_OK)
async def arudha_padas(body: KundaliIdInput) -> Dict[str, Any]:
    """
    Compute all 12 Arudha Padas (A1-A12) per Jaimini Sutras.

    Also returns enriched Upapada (A12) with marriage-relevant data.
    """
    try:
        from app.core.analysis.arudha_padas import compute_arudha_padas, compute_upapada
        planets, houses, strengths, meta = _load_kundali(body.kundali_id)
        padas = compute_arudha_padas(houses, planets)
        upapada = compute_upapada(houses, planets)
        return {
            "arudha_padas": padas,
            "upapada": upapada,
            "meta": {"kundali_id": body.kundali_id, "name": meta.get("name")},
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error computing arudha padas: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error computing Arudha Padas")


# ── Remedies ──────────────────────────────────────────────────────────────────

@router.post("/remedies",
             response_model=None,
             response_description="Classical Vedic remedies based on planetary afflictions",
             status_code=status.HTTP_200_OK)
async def remedies(body: KundaliIdInput) -> Dict[str, Any]:
    """
    Assess planetary afflictions and recommend classical Vedic remedies.

    Returns afflicted planets ranked by severity with gemstone, mantra,
    charity, fasting, and behavioural recommendations per BPHS Ch. 83-89.
    """
    try:
        from app.core.analysis.remedies import generate_remedies
        planets, houses, strengths, meta = _load_kundali(body.kundali_id)
        natal = {"planets": planets, "houses": houses}
        # Load stored vimshottari for dasha-aware gem recommendations
        vim_data = {}
        try:
            _doc = _load_full_kundali_doc(body.kundali_id)
            vim_data = _doc.get("vimshottari") or {}
        except Exception:
            pass
        result = generate_remedies(planets, strengths, natal, vimshottari=vim_data)
        result["meta"] = {"kundali_id": body.kundali_id, "name": meta.get("name")}
        logger.info(f"Remedies for kundali {body.kundali_id}: {result.get('summary', {}).get('total_afflicted', 0)} afflicted")
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating remedies: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating remedies")


# ── Chart Image (SVG) ────────────────────────────────────────────────────────

@router.post("/chart_image",
             response_model=None,
             response_description="Generate SVG chart image from a saved kundali",
             status_code=status.HTTP_200_OK)
async def chart_image(body: ChartImageInput):
    """
    Generate a South Indian or North Indian style SVG chart.

    Returns SVG as ``image/svg+xml`` response.
    """
    try:
        from app.core.output.svg_chart import generate_south_indian_svg, generate_north_indian_svg
        planets, houses, strengths, meta = _load_kundali(body.kundali_id)
        h1 = houses.get("H1", {})
        lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        chart_title = body.title or f"D1 — {meta.get('name', 'Chart')}"

        if body.style == "north_indian":
            svg = generate_north_indian_svg(planets, houses, lagna_sign, title=chart_title)
        else:
            svg = generate_south_indian_svg(planets, houses, lagna_sign, title=chart_title)

        return Response(content=svg, media_type="image/svg+xml")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating chart image: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating chart image")


# ── Full PDF Report ───────────────────────────────────────────────────────────

@router.post("/full_report_pdf",
             response_model=None,
             response_description="Generate comprehensive PDF kundali report",
             status_code=status.HTTP_200_OK)
async def full_report_pdf(body: FullReportInput):
    """
    Generate a comprehensive multi-page PDF report combining:

    - Planetary positions and houses
    - Shadbala strengths
    - 80+ yoga analysis
    - Vimshottari dasha timeline
    - Yogini dasha (optional)
    - Chara dasha (optional)
    - Arudha Padas
    - Remedies
    - Varshaphal (if target_year provided)
    - South Indian chart layout

    Returns PDF as ``application/pdf`` downloadable file.

    Pre-computed Phase 10-13 data is read from the stored kundali document
    when available; otherwise it is computed on-the-fly (backward compat for
    older DB documents).
    """
    try:
        from app.core.output.report_pdf import generate_pdf_report
        from app.core.output.summary_generator import make_summary
        from app.core.analysis.yoga_detector import detect_general_yogas
        from app.core.analysis.arudha_padas import compute_arudha_padas
        from app.core.analysis.remedies import generate_remedies
        from app.core.analysis.karakas import calculate_chara_karakas
        from datetime import datetime

        # Load full stored document (includes Phase 10-13 keys if generated after integration)
        doc = _load_full_kundali_doc(body.kundali_id)
        meta = doc.get("meta", {})
        planets = doc.get("planets", {})
        houses = doc.get("houses", {})

        # Recompute strengths (always fresh for accuracy)
        from app.core.analysis.strength_calculator import calc_strength
        strengths = calc_strength(planets, houses)

        h1 = houses.get("H1", {})
        lagna_sign = h1.get("sign") or h1.get("rashi") or "Aries"
        natal = {"planets": planets, "houses": houses}

        # Use stored karakas or recompute
        karakas = doc.get("karakas", {})
        if not karakas:
            try:
                karakas = calculate_chara_karakas(natal)
            except Exception:
                pass

        # Use stored vimshottari or recompute
        vimshottari = doc.get("vimshottari", {})
        if not vimshottari:
            try:
                from app.core.analysis.vimshottari import generate_vimshottari_dasha
                moon = planets.get("Moon", {})
                dob_str = meta.get("dob")
                tob_str = meta.get("time")
                if moon and dob_str and tob_str:
                    vimshottari = generate_vimshottari_dasha(
                        moon.get("longitude", 0), dob_str, tob_str,
                        meta.get("timezone", "Asia/Kolkata")
                    )
            except Exception:
                pass

        summary = doc.get("summary", {})
        if not summary:
            summary = make_summary(planets, strengths, doc.get("yogas", []))

        kundali_out = {
            "meta": meta,
            "planets": planets,
            "houses": houses,
            "strengths": strengths,
            "yogas": doc.get("yogas", {}),
            "summary": summary,
            "karakas": karakas,
            "vimshottari": vimshottari,
        }

        extras = {}

        # General yogas — use stored or recompute
        extras["general_yogas"] = doc.get("general_yogas") or {}
        if not extras["general_yogas"]:
            try:
                extras["general_yogas"] = detect_general_yogas(planets, natal, strengths, lagna_sign)
            except Exception:
                pass

        # Arudha padas — use stored or recompute
        extras["arudha_padas"] = doc.get("arudha_padas") or {}
        if not extras["arudha_padas"]:
            try:
                extras["arudha_padas"] = compute_arudha_padas(houses, planets)
            except Exception:
                pass

        # Remedies — use stored or recompute
        extras["remedies"] = doc.get("remedies") or {}
        if not extras["remedies"]:
            try:
                extras["remedies"] = generate_remedies(
                    planets, strengths, natal, vimshottari=vimshottari
                )
            except Exception:
                pass

        # Yogini dasha — use stored or recompute
        extras["yogini_dasha"] = doc.get("yogini_dasha") or {}
        if not extras["yogini_dasha"]:
            try:
                from app.core.analysis.yogini_dasha import generate_yogini_dasha
                moon = planets.get("Moon", {})
                dob_str = meta.get("dob")
                tob_str = meta.get("time")
                if moon and dob_str and tob_str:
                    birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
                    extras["yogini_dasha"] = generate_yogini_dasha(moon.get("longitude", 0), birth_dt)
            except Exception:
                pass

        # Chara dasha — use stored or recompute
        extras["chara_dasha"] = doc.get("chara_dasha") or {}
        if not extras["chara_dasha"]:
            try:
                from app.core.analysis.chara_dasha import generate_chara_dasha_from_kundali
                dob_str = meta.get("dob")
                tob_str = meta.get("time")
                if dob_str and tob_str:
                    birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
                    extras["chara_dasha"] = generate_chara_dasha_from_kundali(natal, planets, birth_dt)
            except Exception:
                pass

        # Varshaphal — always computed on-demand (depends on target_year)
        if body.target_year:
            try:
                from app.core.analysis.varshaphal import compute_varshaphal
                sun = planets.get("Sun", {})
                dob_str = meta.get("dob")
                tob_str = meta.get("time")
                if sun and dob_str and tob_str:
                    birth_dt = datetime.strptime(f"{dob_str} {tob_str}", "%Y-%m-%d %H:%M")
                    geo = {"lat": meta.get("lat"), "lon": meta.get("lon"), "place": meta.get("place")}
                    extras["varshaphal"] = compute_varshaphal(
                        sun.get("longitude", 0), birth_dt, body.target_year, geo
                    )
            except Exception:
                pass

        pdf_bytes = bytes(generate_pdf_report(kundali_out, extras))
        name_slug = (meta.get("name") or "chart").replace(" ", "_").lower()
        filename = f"kundali_{name_slug}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception(f"Error generating PDF report: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating PDF report")
