"""
_base.py
--------
Shared DB-persistence utilities used by all service modules.

Exports
-------
_save_result(kind, meta, payload)  → Optional[str]
    Insert a flat document to ``astro_{kind}s`` collection.
    Mirrors the identical helper that previously lived in kundali_service.

_find_kundali_id(meta)             → Optional[str]
    Look up an existing D1 kundali by dob/place/julian_day.

persist_report(chart_type, kundali_id, natal_meta, report, _logger) → None
    High-level helper that builds the standard meta dict, calls _save_result,
    and tags ``report["meta"]["_id"]`` with the returned insert id.
    Designed for use by marriage_service and loyalty_service wrappers.
"""

from __future__ import annotations

import logging
from datetime import date as _date_type
from typing import Any, Dict, Optional

from app.core.services import db_client
from bson import ObjectId
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Core persistence
# ---------------------------------------------------------------------------

def _save_result(kind: str, meta: dict, payload: dict, kundali_id: Optional[str] = None) -> Optional[str]:
    """
    Persist service outputs to MongoDB as a flat, LLM-friendly document.

    Document shape::

        {
          "kundali_id": "<parent D1 _id>",   # top-level — not inside meta
          "meta": { "chart_type": "D9", "name": ..., "dob": ... },
          "planets":       { ... },
          "houses":        { ... },
          ...
        }

    ``kundali_id`` / ``d1_id`` are stripped from ``meta`` and stored once
    at the document root so that every child document can be found with
    a simple ``{"kundali_id": "<id>"}`` query across all collections.
    Non-fatal on error (logs and returns None).
    """
    try:
        collection = f"astro_{kind}s"
        # Resolve the canonical parent reference (explicit arg wins)
        parent_ref = kundali_id or meta.get("d1_id") or meta.get("kundali_id")
        # Strip linking fields from meta — they live at the top level
        clean_meta = {k: v for k, v in meta.items() if k not in ("kundali_id", "d1_id")}
        doc: Dict[str, Any] = {"meta": clean_meta}
        if parent_ref:
            doc["kundali_id"] = parent_ref
        doc.update({k: v for k, v in payload.items() if k != "meta"})
        inserted_id = db_client.insert_document(collection, doc)
        logger.debug("Saved %s result id=%s", kind, inserted_id)
        return inserted_id
    except Exception:
        logger.exception("Failed to save %s result to DB", kind)
        return None


def _find_kundali_id(meta: dict) -> Optional[str]:
    """Try to find an existing Kundali (D1) document matching the provided meta.

    Matching keys: ``dob``, ``place`` and optionally ``julian_day`` when available.
    Returns the stringified ObjectId if found, otherwise None.
    """
    try:
        # Build a simple query on the saved kundali collection
        q: Dict[str, Any] = {}
        if meta.get("dob"):
            q["meta.dob"] = meta.get("dob")
        if meta.get("place"):
            q["meta.place"] = meta.get("place")
        if meta.get("julian_day"):
            q["meta.julian_day"] = meta.get("julian_day")

        if not q:
            return None

        found = db_client.find_one("astro_kundalis", q)
        if not found:
            return None
        # _id may be an ObjectId — convert to str
        _id = found.get("_id")
        return str(_id) if _id is not None else None
    except Exception:
        logger.exception("Error while looking up existing kundali in DB")
        return None



def fetch_d1(kundali_id: str) -> Dict[str, Any]:
    """Fetch a D1 natal chart by MongoDB _id (or slug).
    
    Returns the flat document. Raises ValueError if not found.
    """
    try:
        obj = ObjectId(kundali_id)
        d1 = db_client.find_one("astro_kundalis", {"_id": obj})
    except Exception:
        d1 = db_client.find_one("astro_kundalis", {"meta.kundali_id": kundali_id})
    
    if not d1:
        raise ValueError(f"No natal kundali found for id {kundali_id}")

    # Enrich with stored dashas from astro_dashas if available
    try:
        dashas = fetch_dashas(str(d1.get("_id") or kundali_id))
        if dashas:
            for k in ["vimshottari", "yogini_dasha", "chara_dasha"]:
                if k in dashas:
                    d1[k] = dashas[k]
    except Exception:
        logger.exception("Failed to enrich D1 with stored dashas")

    return d1


def get_enriched_natal(kundali_id: str) -> tuple[Dict[str, Any], Optional[str]]:
    """Fetch natal chart and enrich with dignity/afflictions.
    
    Returns (enriched_natal, d1_raw_id).
    """
    natal = fetch_d1(kundali_id)
    d1_raw_id = str(natal["_id"]) if natal.get("_id") is not None else None
    
    enrich_natal_with_dignity(natal)
    enrich_natal_with_afflictions(natal)
    
    return natal, d1_raw_id


def fetch_divisional(
    chart_type: str, 
    kundali_id: str, 
    natal: Dict[str, Any],
    generate_func: Optional[callable] = None
) -> Dict[str, Any]:
    """Fetch a divisional chart from DB or generate on-demand.
    
    Lookup order:
      1. astro_{chart_type}s collection by meta.kundali_id
      2. On-demand generation using generate_func
    """
    collection = f"astro_{chart_type.lower()}s"
    
    # Standard lookup pattern used in services
    try:
        try:
            obj = ObjectId(kundali_id)
        except Exception:
            obj = None
        
        doc = None
        if obj is not None:
            doc = db_client.find_one(collection, {"meta.kundali_id": obj})
            if not doc:
                # Also try kundali_id at root level (some services use this)
                doc = db_client.find_one(collection, {"kundali_id": str(obj)})
        
        if not doc:
            doc = db_client.find_one(collection, {"meta.kundali_id": kundali_id})
        
        if doc:
            return doc
    except Exception:
        logger.debug("DB lookup failed for %s with kundali_id=%s", collection, kundali_id)

    # On-demand fallback
    if generate_func:
        try:
            return generate_func(
                natal.get("planets", {}),
                natal.get("houses", {})
            )
        except Exception:
            logger.exception("On-demand %s generation failed for kundali_id=%s", chart_type, kundali_id)
    
    return {}


# ---------------------------------------------------------------------------
# High-level report persist helper (marriage / loyalty pattern)
# ---------------------------------------------------------------------------

def persist_report(
    chart_type: str,
    kundali_id: str,
    natal_meta: dict,
    report: Dict[str, Any],
    _logger: logging.Logger,
    d1_id: Optional[str] = None,
) -> None:
    """Build standard meta, persist ``report`` to ``astro_{chart_type}s``, and tag
    ``report["meta"]["_id"]`` with the inserted document id.

    ``kundali_id`` (the D1 ``_id``) is stored at **document root** level, not
    inside ``meta``, so all child documents are queryable via ``{"kundali_id": ...}``.

    Non-fatal: exceptions are logged via ``_logger`` but never propagated.
    """
    try:
        meta = {
            "chart_type": chart_type,
            "name":       natal_meta.get("name"),
            "dob":        natal_meta.get("dob"),
            "place":      natal_meta.get("place"),
            "scored_on":  str(_date_type.today()),
        }
        parent_ref = d1_id or kundali_id
        inserted_id = _save_result(chart_type, meta, report, kundali_id=parent_ref)
        report["meta"] = meta
        report["meta"]["_id"] = str(inserted_id) if inserted_id else None
        # Also expose kundali_id at the response top level so callers see it
        report["kundali_id"] = parent_ref
        _logger.debug(
            "Saved %s report id=%s for kundali_id=%s", chart_type, inserted_id, kundali_id
        )
    except Exception:
        _logger.exception(
            "Failed to save %s report to DB for kundali_id=%s", chart_type, kundali_id
        )


def fetch_dashas(kundali_id: str) -> Optional[Dict[str, Any]]:
    """Fetch stored dasha data for a kundali_id from the astro_dashas collection.

    Returns the dasha document or None if not found/error.
    """
    try:
        try:
            _id = ObjectId(kundali_id)
        except Exception:
            _id = None

        doc = None
        if _id is not None:
            doc = db_client.find_one("astro_dashas", {"kundali_id": _id})

        if not doc:
            doc = db_client.find_one("astro_dashas", {"kundali_id": kundali_id})

        return doc
    except Exception:
        logger.exception("Failed to fetch dashas for kundali_id=%s", kundali_id)
        return None

