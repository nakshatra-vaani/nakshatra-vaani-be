"""
kundali_service.py
------------------
Central orchestrator for Layer 1.
"""
import logging
from app.core.calculators import (
    geo_handler,
    time_converter,
    planet_calculator,
    house_calculator,
    derived_params,
)
from app.core.analysis import aspects_analyzer
from app.core.charts import generate_divisional_chart
# DB + shared helpers
from app.core.services import db_client
from app.core.services._base import _save_result, _find_kundali_id
from app.core.reports.kundali import build_kundali, _build_divisional_output
from bson import ObjectId

logger = logging.getLogger(__name__)




def _load_d1_from_db(kundali_id: str):
    """Load a persisted D1 kundali from the DB.

    Returns (geo, jd, planets, houses, db_meta) or None if not found.
    Documents are stored flat (no ``payload`` wrapper).
    """
    try:
        # try ObjectId lookup first
        try:
            _id = ObjectId(kundali_id)
        except Exception:
            _id = kundali_id

        doc = None
        try:
            doc = db_client.find_one("astro_kundalis", {"_id": _id})
        except Exception:
            doc = None

        # fallback: search by meta.kundali_id or by string _id
        if not doc:
            doc = db_client.find_one("astro_kundalis", {"meta.kundali_id": kundali_id}) or \
                  db_client.find_one("astro_kundalis", {"_id": kundali_id})

        if not doc:
            return None

        # Flat document structure: meta is a nested sub-dict; chart data at top level.
        db_meta = doc.get("meta") or {}
        planets = doc.get("planets", {})
        houses  = doc.get("houses", {})
        geo = {
            "place": db_meta.get("place"),
            "lat":   db_meta.get("lat"),
            "lon":   db_meta.get("lon"),
        }
        jd = db_meta.get("julian_day")
        return geo, jd, planets, houses, db_meta
    except Exception:
        logger.exception("_load_d1_from_db failed for kundali_id=%s", kundali_id)
        return None

def generate_kundali(data):
    """Main pipeline for generating Kundali details.
    Accepts KundaliInput model -> returns final structured JSON.

    Dashas (vimshottari, yogini_dasha, chara_dasha) are stored separately in
    the ``astro_dashas`` collection linked by ``kundali_id``.
    """
    result, meta, dashas = build_kundali(data)
    try:
        inserted_id = _save_result("kundali", meta, result)
        # Tag the D1 result with its own MongoDB _id so callers can reference
        # it directly when generating child charts and reports.
        result.setdefault("meta", {})
        result["meta"]["_id"] = str(inserted_id) if inserted_id else None
        meta["_id"] = result["meta"]["_id"]

        # Persist all dasha systems linked to this kundali
        if inserted_id:
            _save_dashas(str(inserted_id), dashas)
    except Exception:
        logger.exception("Error saving kundali to DB")
    return result


def _save_dashas(kundali_id: str, dashas: dict):
    """Persist all dasha systems for a kundali in the astro_dashas collection.

    Document shape::

        {
          "kundali_id": "<D1 _id>",
          "vimshottari": { ... },
          "yogini_dasha": { ... },
          "chara_dasha":  { ... },
        }

    Non-fatal — exceptions are logged but never propagated.
    """
    try:
        doc = {"kundali_id": kundali_id, **dashas}
        dasha_id = db_client.insert_document("astro_dashas", doc)
        logger.debug("Saved dashas id=%s for kundali_id=%s", dasha_id, kundali_id)
        return dasha_id
    except Exception:
        logger.exception("Error saving dashas for kundali_id=%s", kundali_id)
        return None


def generate_divisional(data, chart_id: str):
    """
    Generate any Divisional chart derived from the D1 chart.
    Accepts either the normal KundaliInput model or a ``kundali_id`` string to
    load D1 data from MongoDB. Returns a flat, LLM-friendly dict.
    """
    geo, jd, d1_planets, d1_houses, source_meta = _d1_base(data)
    chart = generate_divisional_chart(chart_id, d1_planets, d1_houses)
    output = _build_divisional_output(chart_id, source_meta, geo, jd, chart)

    # Persist (non-blocking)
    try:
        parent_id = _find_kundali_id(output["meta"])
        inserted_id = _save_result(chart_id.lower(), output["meta"], output, kundali_id=parent_id)
        output["meta"]["_id"] = str(inserted_id) if inserted_id else None
        if parent_id:
            output["kundali_id"] = parent_id
    except Exception:
        logger.exception(f"Error saving {chart_id.lower()} to DB")

    return output

def _d1_base(data):
    """Return ``(geo, jd, d1_planets, d1_houses, source_meta)``.

    When ``data`` is a bare ``kundali_id`` string, or the input model carries a
    ``kundali_id`` attribute, the D1 chart is loaded from MongoDB (flat doc).
    Otherwise it is computed from scratch using the provided input fields.
    """
    kundali_id = data if isinstance(data, str) else getattr(data, "kundali_id", None)

    if kundali_id:
        loaded = _load_d1_from_db(kundali_id)
        if loaded:
            # loaded is (geo, jd, planets, houses, db_meta)
            return loaded
        raise ValueError(f"No D1 kundali found for kundali_id={kundali_id}")

    # compute from scratch
    geo = geo_handler.get_location(data.place)
    jd, _tz = time_converter.to_julian_day(data.dob, data.time, geo)
    d1_planets = planet_calculator.calculate_planets(jd)
    d1_planets = derived_params.add_details(d1_planets)
    aspects = aspects_analyzer.find_aspects(d1_planets)
    d1_houses = house_calculator.calculate_houses(jd, geo, d1_planets, aspects)
    source_meta = {
        "name":       getattr(data, "name", None),
        "dob":        str(getattr(data, "dob", None)),
        "time":       str(getattr(data, "time", None)),
        "place":      geo.get("place"),
        "lat":        geo.get("lat"),
        "lon":        geo.get("lon"),
        "julian_day": jd,
    }
    return geo, jd, d1_planets, d1_houses, source_meta




