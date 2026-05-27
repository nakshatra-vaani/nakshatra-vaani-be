"""
matching/matching.py
--------------------
Main orchestrator for the Kundali Matching engine.

Runs deal-breaker filters first, then scores all 7 compatibility layers
(each out of 100 pts internally), aggregates using priority-based weighted
averaging, and produces the final report with a 0-100 final score.

Pure computation — no DB or IO.  Called by matching_service.py.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import (
    LAYER_WEIGHTS, LAYER_PRIORITIES, LAYER_MAX_SCORE,
    VERDICT_THRESHOLDS, verdict_for_score,
)
from .synastry import build_synastry
from .filters import run_filters
from .layer_emotional import score_emotional
from .layer_romantic import score_romantic
from .layer_stability import score_stability
from .layer_intimacy import score_intimacy
from .layer_practical import score_practical
from .layer_family import score_family
from .layer_karma import score_karma

_log = logging.getLogger(__name__)

# ─── Layer dispatcher ────────────────────────────────────────────────
# Every layer now scores 0-100 internally (LAYER_MAX_SCORE = 100).
# Final score = weighted average using LAYER_WEIGHTS (sum to 100).

_LAYER_FUNCS = {
    "emotional":  score_emotional,   # P3 — Weight 18%
    "romantic":   score_romantic,     # P5 — Weight 10%
    "stability":  score_stability,   # P1 — Weight 25%
    "intimacy":   score_intimacy,    # P7 — Weight  6%
    "practical":  score_practical,   # P4 — Weight 13%
    "family":     score_family,      # P6 — Weight  8%
    "karma":      score_karma,       # P2 — Weight 20%
}

# ─── Orchestrator ────────────────────────────────────────────────────

def generate_matching_report(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    d9_a: Optional[Dict[str, Any]] = None,
    d9_b: Optional[Dict[str, Any]] = None,
    marriage_report_a: Optional[Dict[str, Any]] = None,
    marriage_report_b: Optional[Dict[str, Any]] = None,
    *,
    selected_filters: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Generate a comprehensive kundali matching report.

    Parameters
    ----------
    natal_a, natal_b : D1 chart dicts with ``planets``, ``houses``,
        ``strengths``, ``karakas``, ``ashtakavarga``, ``active_dasha``, etc.
    d9_a, d9_b       : Navamsha (D9) chart dicts — optional but improves
        stability & karma layers.
    marriage_report_a, marriage_report_b : Pre-computed individual marriage
        reports (used by filters for score check).
    selected_filters : List of filter keys to apply.  ``None`` → all filters.

    Returns
    -------
    dict with keys: ``filters``, ``layers``, ``total_score``, ``max_score``,
    ``percentage``, ``verdict``, ``summary``, ``computed_at``.
    """
    _log.info("Starting kundali matching report generation")

    # ── 0. Ensure dignity & affliction resolution is available (idempotent) ─
    for _natal in (natal_a, natal_b):
        if not _natal.get("dignity_resolved"):
            try:
                from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
                enrich_natal_with_dignity(_natal)
            except Exception:
                pass
        if not _natal.get("afflictions_resolved"):
            try:
                from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
                enrich_natal_with_afflictions(_natal)
            except Exception:
                pass

    report: Dict[str, Any] = {}

    # ── 1. Run deal-breaker filters ──────────────────────────────────
    _log.debug("Running deal-breaker filters")
    filter_result = run_filters(
        natal_a, natal_b,
        marriage_report_a=marriage_report_a,
        marriage_report_b=marriage_report_b,
        selected=selected_filters,
    )
    report["filters"] = filter_result

    if not filter_result.get("passed", False):
        # Match rejected — still compute layers for informational value
        # but flag overall verdict as "Rejected"
        _log.info("Match rejected by filters: %s", filter_result.get("failed_filters"))

    # ── 2. Build synastry engine ─────────────────────────────────────
    _log.debug("Building bidirectional synastry")
    synastry = build_synastry(natal_a, natal_b)

    # ── 3. Score each layer ──────────────────────────────────────────
    layers: List[Dict[str, Any]] = []

    # Determine which layers need D9 charts
    _D9_LAYERS = {"karma", "stability", "intimacy", "practical", "family"}

    for layer_key, score_fn in _LAYER_FUNCS.items():
        _log.debug("Scoring layer: %s", layer_key)
        try:
            if layer_key == "stability":
                result = score_fn(
                    natal_a, natal_b, d9_a, d9_b, synastry,
                    marriage_report_a or {},
                    marriage_report_b or {},
                )
            elif layer_key in _D9_LAYERS:
                result = score_fn(natal_a, natal_b, d9_a, d9_b, synastry)
            else:
                result = score_fn(natal_a, natal_b, synastry)

            # Enrich result with priority / weight metadata
            result["layer_key"] = layer_key
            result["priority"] = LAYER_PRIORITIES.get(layer_key, 99)
            result["weight"] = LAYER_WEIGHTS.get(layer_key, 0)
            result["percentage"] = round(
                (result.get("score", 0) / max(result.get("max_score", 1), 1)) * 100, 1
            )
            layers.append(result)
        except Exception:
            _log.exception("Error scoring layer %s", layer_key)
            layers.append({
                "layer": layer_key,
                "layer_key": layer_key,
                "max_score": LAYER_MAX_SCORE,
                "score": 0,
                "factors": [],
                "summary": f"Error computing {layer_key} layer",
                "error": True,
                "priority": LAYER_PRIORITIES.get(layer_key, 99),
                "weight": LAYER_WEIGHTS.get(layer_key, 0),
                "percentage": 0,
            })

    report["layers"] = sorted(layers, key=lambda l: l.get("priority", 99))

    # ── 4. Aggregate scores (priority-weighted average) ──────────────
    # Each layer scores 0-100.  Final = sum(layer_score * weight) / 100
    # where weights sum to 100.
    weighted_sum = sum(
        l.get("score", 0) * l.get("weight", 0) for l in layers
    )
    total_weights = sum(l.get("weight", 0) for l in layers) or 100
    percentage = round(weighted_sum / total_weights, 1)

    report["total_score"] = round(weighted_sum / 100, 2)   # 0-100 weighted
    report["max_score"] = LAYER_MAX_SCORE   # 100
    report["percentage"] = percentage

    # ── 5. Verdict ───────────────────────────────────────────────────
    if not filter_result.get("passed", False):
        report["verdict"] = "Rejected"
        report["verdict_reason"] = (
            "Match failed deal-breaker filter(s): "
            + ", ".join(filter_result.get("failed_filters", []))
        )
    else:
        report["verdict"] = verdict_for_score(percentage)
        report["verdict_reason"] = None

    # ── 6. Build summary ─────────────────────────────────────────────
    report["summary"] = _build_summary(report, layers, filter_result)
    report["computed_at"] = datetime.now(timezone.utc).isoformat()

    _log.info(
        "Matching report complete — weighted score: %.1f/100 verdict: %s",
        percentage, report["verdict"],
    )
    return report


# ─── Summary builder ─────────────────────────────────────────────────

def _build_summary(
    report: Dict[str, Any],
    layers: List[Dict[str, Any]],
    filter_result: Dict[str, Any],
) -> str:
    """Produce a human-readable summary paragraph."""
    parts: List[str] = []

    pct = report.get("percentage", 0)
    verdict = report.get("verdict", "Unknown")

    # Overall statement
    if verdict == "Rejected":
        failed = filter_result.get("failed_filters", [])
        parts.append(
            f"This match has been REJECTED due to critical incompatibility: "
            f"{', '.join(failed)}. The weighted compatibility score of {pct}% "
            f"is provided for informational purposes."
        )
    else:
        parts.append(f"Overall compatibility score: {pct}% — Verdict: {verdict}.")

    # Sort layers by percentage (score/100) for ranking
    scored_layers = [l for l in layers if not l.get("error")]
    sorted_layers = sorted(scored_layers, key=lambda l: l.get("percentage", 0), reverse=True)

    if sorted_layers:
        best = sorted_layers[0]
        parts.append(
            f"Strongest area: {best.get('layer', best.get('layer_key', '?'))} "
            f"({best.get('percentage', 0)}%, Priority {best.get('priority', '?')})."
        )

        if len(sorted_layers) > 1:
            weakest = sorted_layers[-1]
            wp = weakest.get("percentage", 0)
            if wp < 40:
                parts.append(
                    f"Area needing attention: "
                    f"{weakest.get('layer', weakest.get('layer_key', '?'))} "
                    f"({wp}%, Priority {weakest.get('priority', '?')})."
                )

    # Layer-level summaries for top 3
    for layer in sorted_layers[:3]:
        s = layer.get("summary", "")
        if s and s not in ("Moderate", ""):
            parts.append(s)

    return " ".join(parts)
