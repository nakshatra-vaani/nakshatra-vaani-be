"""Services package exports.

Expose `db_client` for convenience so callers can `from app.core.services import db_client`.
"""
from . import db_client  # expose submodule

__all__ = ["db_client", "kundali_service", "marriage_service", "matching_service"]
