"""
helpers/dasha_utils.py
----------------------
Convenience wrapper around ``_find_active_dasha`` for service-level wrappers.

Both ``generate_marriage_report_for_kundali`` and
``generate_loyalty_report_for_kundali`` contain the same three-line dasha
extraction block.  This module centralises it.
"""

from __future__ import annotations

from datetime import date as _date_type
from typing import Any, Dict

from app.core.prediction.transit_scorer import _find_active_dasha


def extract_active_dasha(natal: dict) -> Dict[str, Any]:
    """Derive the currently active Vimshottari dasha from the stored mahadasha list.

    Reads ``natal["vimshottari"]["mahadasha"]`` and calls ``_find_active_dasha``
    with today's date.  Returns an empty dict on any error so callers can
    always do ``active_dasha.get("maha")`` safely.
    """
    try:
        vim = natal.get("vimshottari") or {}
        mahadasha_list = vim.get("mahadasha", []) if isinstance(vim, dict) else []
        return _find_active_dasha(mahadasha_list, _date_type.today())
    except Exception:
        return {}
