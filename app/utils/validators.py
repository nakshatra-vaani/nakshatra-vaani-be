"""
validators.py
-------------
Shared validation helpers used across input models and service layers.

Functions here are pure (no DB, no network) so they can be used in both
Pydantic field validators and imperative service-layer guard clauses.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Date / time
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def is_valid_date(value: str) -> bool:
    """Return True if ``value`` is a valid YYYY-MM-DD date string."""
    if not _DATE_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def is_valid_time(value: str) -> bool:
    """Return True if ``value`` is a valid HH:MM 24-hour time string."""
    if not _TIME_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%H:%M")
        return True
    except ValueError:
        return False


def require_date(value: str, field: str = "date") -> str:
    """Raise ``ValueError`` if ``value`` is not a valid YYYY-MM-DD date."""
    if not is_valid_date(value):
        raise ValueError(f"{field} must be a valid YYYY-MM-DD date, got: {value!r}")
    return value


def require_time(value: str, field: str = "time") -> str:
    """Raise ``ValueError`` if ``value`` is not a valid HH:MM time string."""
    if not is_valid_time(value):
        raise ValueError(f"{field} must be a valid HH:MM 24-hour time, got: {value!r}")
    return value


# ---------------------------------------------------------------------------
# Kundali ID
# ---------------------------------------------------------------------------

def is_valid_kundali_id(value: Any) -> bool:
    """Return True if ``value`` looks like a MongoDB ObjectId hex string or a non-empty slug."""
    if not isinstance(value, str) or not value.strip():
        return False
    # 24-char hex ObjectId
    if re.fullmatch(r"[0-9a-fA-F]{24}", value):
        return True
    # allow any non-empty alphanumeric slug (e.g. "user_123")
    return bool(re.fullmatch(r"[\w\-]+", value))


def require_kundali_id(value: str) -> str:
    """Raise ``ValueError`` if ``value`` is not a valid kundali id."""
    if not is_valid_kundali_id(value):
        raise ValueError(f"kundali_id must be a 24-char ObjectId or a non-empty slug, got: {value!r}")
    return value


# ---------------------------------------------------------------------------
# Numeric ranges
# ---------------------------------------------------------------------------

def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    """Clamp ``value`` to [lo, hi]."""
    return max(lo, min(hi, value))


def require_range(value: float, lo: float, hi: float, field: str = "value") -> float:
    """Raise ``ValueError`` if ``value`` is outside [lo, hi]."""
    if not (lo <= value <= hi):
        raise ValueError(f"{field} must be between {lo} and {hi}, got {value}")
    return value


# ---------------------------------------------------------------------------
# Place / string
# ---------------------------------------------------------------------------

def normalize_place(place: str) -> str:
    """Strip and collapse whitespace in a place name."""
    return re.sub(r"\s+", " ", place.strip())
