"""
matching/filters.py
-------------------
Deal-breaker filter layer for Kundali Matching.

These are non-negotiable Vedic checks that reject a match outright if any
single filter fails.  The service layer calls ``run_filters()`` before
proceeding to the 7 compatibility layers.

Active filters (per user selection):
  1. Nadi Dosh       — same nadi group = immediate rejection (with exceptions)
  2. Manglik Mismatch— one active manglik + other non-manglik = rejection
  3. Marriage Score   — either individual score < 50 = rejection
  4. Bhakut Dosh     — Moon signs in 6-8 or 2-12 offset = rejection (with exception)

Classical sources: BPHS, Muhurta Chintamani, Saravali, Jataka Parijata.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.reports._constants import (
    compute_kuja_dosha, analyze_nadi, analyze_bhakut,
)
from .config import (
    NADI_MAP,
    BHAKUT_SEVERE_OFFSETS_6_8, BHAKUT_SEVERE_OFFSETS_2_12, BHAKUT_MODERATE_OFFSETS_5_9,
    SIGN_INDEX, SIGN_LORDS, ZODIAC_SIGNS,
    are_lords_friends,
)
from app.core.analysis.affliction_resolver import is_afflicted_active




# ═══════════════════════════════════════════════════════════════════════════════
# Filter 2 — Manglik Mismatch
# ═══════════════════════════════════════════════════════════════════════════════

def _check_manglik_mismatch(natal_a: dict, natal_b: dict) -> Dict[str, Any]:
    """Check if one person is manglik (uncancelled) while the other is not.

    This is considered a serious mismatch in Vedic tradition as the Mars energy
    of the manglik partner can cause harm (health/longevity) to the non-manglik.

    Pass conditions:
      - Both are manglik (Mars energies balance)
      - Both are non-manglik
      - One or both have cancelled manglik dosha
    """
    planets_a = natal_a.get("planets", {})
    planets_b = natal_b.get("planets", {})
    lagna_a = (natal_a.get("lagna") or {}).get("sign") or \
              (natal_a.get("houses") or {}).get("H1", {}).get("sign")
    lagna_b = (natal_b.get("lagna") or {}).get("sign") or \
              (natal_b.get("houses") or {}).get("H1", {}).get("sign")

    kuja_a = compute_kuja_dosha(planets_a, lagna_a)
    kuja_b = compute_kuja_dosha(planets_b, lagna_b)

    # Resolver override: the affliction resolver's 10-condition BPHS check
    # supersedes the local 6-condition check when enrichment is available.
    # Guard: only override when the resolver could detect Mars's house
    # (mars_house != None), otherwise the resolver result is unreliable.
    _ar_a = (natal_a.get("afflictions_resolved") or {}).get("mangal_dosha", {})
    if _ar_a.get("mars_house") is not None:
        if kuja_a["present"] and not kuja_a["cancelled"] and not is_afflicted_active("mangal_dosha", natal_a):
            kuja_a["cancelled"] = True
            kuja_a["cancel_reasons"].append("resolver_10_condition_BPHS")
    _ar_b = (natal_b.get("afflictions_resolved") or {}).get("mangal_dosha", {})
    if _ar_b.get("mars_house") is not None:
        if kuja_b["present"] and not kuja_b["cancelled"] and not is_afflicted_active("mangal_dosha", natal_b):
            kuja_b["cancelled"] = True
            kuja_b["cancel_reasons"].append("resolver_10_condition_BPHS")

    manglik_a = kuja_a["present"] and not kuja_a["cancelled"]
    manglik_b = kuja_b["present"] and not kuja_b["cancelled"]

    # Mismatch = one active manglik, other completely non-manglik
    mismatch = (manglik_a and not kuja_b["present"]) or \
               (manglik_b and not kuja_a["present"])

    passed = not mismatch

    if mismatch:
        reason = "Manglik MISMATCH — one partner is active manglik, other is non-manglik"
    elif manglik_a and manglik_b:
        reason = "Both partners are manglik — energies balanced"
    elif kuja_a["present"] and kuja_a["cancelled"] and not kuja_b["present"]:
        reason = "Person A has cancelled manglik — acceptable"
    elif kuja_b["present"] and kuja_b["cancelled"] and not kuja_a["present"]:
        reason = "Person B has cancelled manglik — acceptable"
    else:
        reason = "No manglik issue"

    return {
        "filter": "Manglik Mismatch",
        "passed": passed,
        "manglik_a": {
            "present": kuja_a["present"],
            "cancelled": kuja_a["cancelled"],
            "mars_house": kuja_a["mars_house"],
            "cancel_reasons": kuja_a["cancel_reasons"],
        },
        "manglik_b": {
            "present": kuja_b["present"],
            "cancelled": kuja_b["cancelled"],
            "mars_house": kuja_b["mars_house"],
            "cancel_reasons": kuja_b["cancel_reasons"],
        },
        "reason": reason,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Filter 3 — Individual Marriage Score < 50
# ═══════════════════════════════════════════════════════════════════════════════

def _check_marriage_scores(
    marriage_report_a: dict,
    marriage_report_b: dict,
) -> Dict[str, Any]:
    """Reject match if either individual's overall marriage summary score < 50.

    Only the top-level summary score (out of 100) is checked — individual
    module / part scores are NOT evaluated here.

    If a marriage report is missing or has no summary, that person's check
    is **skipped** (treated as pass) because the absence of a report does
    not indicate incompatibility — it simply means the report hasn't been
    generated yet.
    """
    summary_a = marriage_report_a.get("summary") or {}
    summary_b = marriage_report_b.get("summary") or {}

    # Treat absent/empty summaries as "not available" rather than 0
    has_score_a = "score" in summary_a
    has_score_b = "score" in summary_b
    score_a = float(summary_a.get("score", 0)) if has_score_a else None
    score_b = float(summary_b.get("score", 0)) if has_score_b else None

    reasons: List[str] = []
    passed = True

    if score_a is not None and score_a < 50:
        reasons.append(f"Person A overall marriage score ({score_a:.1f}) below 50")
        passed = False
    if score_b is not None and score_b < 50:
        reasons.append(f"Person B overall marriage score ({score_b:.1f}) below 50")
        passed = False

    # Build display scores — None when report unavailable
    display_a = score_a if score_a is not None else "N/A"
    display_b = score_b if score_b is not None else "N/A"

    if not reasons:
        if not has_score_a or not has_score_b:
            reason = (f"Score check passed (A={display_a}, B={display_b}; "
                      "unavailable reports skipped)")
        else:
            reason = "Both overall scores adequate"
    else:
        reason = " | ".join(reasons)

    return {
        "filter": "Marriage Score Threshold",
        "passed": passed,
        "score_a": score_a if score_a is not None else 0,
        "score_b": score_b if score_b is not None else 0,
        "reason": reason,
    }




# ═══════════════════════════════════════════════════════════════════════════════
# Master Filter Runner
# ═══════════════════════════════════════════════════════════════════════════════

def run_filters(
    natal_a: Dict[str, Any],
    natal_b: Dict[str, Any],
    *,
    marriage_report_a: Optional[Dict[str, Any]] = None,
    marriage_report_b: Optional[Dict[str, Any]] = None,
    selected: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Execute deal-breaker filters and return aggregate result.

    Parameters
    ----------
    selected : Optional list of filter keys to run.  None → all four.
               Valid keys: ``"nadi"``, ``"manglik"``, ``"score"``, ``"bhakut"``.

    Returns::

        {
          "passed": bool,
          "failed_filters": [str, ...],
          "details": {
            "nadi":    {...},
            "manglik": {...},
            "score":   {...},
            "bhakut":  {...},
          }
        }
    """
    _ALL_KEYS = {"nadi", "manglik", "score", "bhakut"}
    active = set(selected) & _ALL_KEYS if selected else _ALL_KEYS

    details: Dict[str, Dict[str, Any]] = {}

    if "nadi" in active:
        moon_a = (natal_a.get("planets") or {}).get("Moon", {})
        moon_b = (natal_b.get("planets") or {}).get("Moon", {})
        res = analyze_nadi(
            moon_a.get("nakshatra_index", 0),
            moon_b.get("nakshatra_index", 0),
            rashi_a=moon_a.get("rashi", ""),
            rashi_b=moon_b.get("rashi", ""),
            nak_name_a=moon_a.get("nakshatra", ""),
            nak_name_b=moon_b.get("nakshatra", ""),
        )
        passed = (not res["dosh_present"]) or res["cancelled"]
        details["nadi"] = {
            "filter": "Nadi Dosh",
            "passed": passed,
            **res,
            "reason": "No Nadi Dosh" if not res["dosh_present"] else ("Nadi Dosh CANCELLED: " + "; ".join(res["exceptions"])) if res["cancelled"] else f"Nadi Dosh ACTIVE — both have {res['nadi_a']} nadi"
        }

    if "manglik" in active:
        details["manglik"] = _check_manglik_mismatch(natal_a, natal_b)

    if "score" in active:
        details["score"] = _check_marriage_scores(
            marriage_report_a or {}, marriage_report_b or {},
        )

    if "bhakut" in active:
        moon_a = (natal_a.get("planets") or {}).get("Moon", {})
        moon_b = (natal_b.get("planets") or {}).get("Moon", {})
        res = analyze_bhakut(moon_a.get("rashi", ""), moon_b.get("rashi", ""))
        passed = (res["dosh_type"] is None) or res["is_cancelled"]
        details["bhakut"] = {
            "filter": "Bhakut Dosh",
            "passed": passed,
            **res,
            "reason": "No Bhakut Dosh" if not res["dosh_type"] else f"Bhakut Dosh ({res['dosh_type']}) CANCELLED" if res["is_cancelled"] else f"Bhakut Dosh ({res['dosh_type']}) ACTIVE"
        }

    failed = [d["filter"] for d in details.values() if not d.get("passed", True)]

    return {
        "passed": len(failed) == 0,
        "failed_filters": failed,
        "details": details,
    }
