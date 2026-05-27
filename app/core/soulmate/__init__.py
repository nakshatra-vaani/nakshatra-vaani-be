"""
soulmate — Reverse-Engineered Soul Partner Discovery Algorithm.

Six-stage pipeline:
  1. Relationship DNA extraction
  2. Ideal partner blueprint generation
  3. Ephemeris-based DOB range search
  4. Synastry simulation against top candidates
  5. Dasha timing & age filtering
  6. Geographic probability estimation

Public API:
    from app.core.soulmate.orchestrator import generate_soul_partner_report
"""

from .orchestrator import generate_soul_partner_report  # noqa: F401

__all__ = ["generate_soul_partner_report"]
