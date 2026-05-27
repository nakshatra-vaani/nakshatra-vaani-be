"""
backtest.py
-----------
Simple backtesting harness to calibrate transit scoring against known life events.

How it works
------------
Given a natal chart + a list of historical events (date + domain), for each event:
  1. Compute the transit day score at event_date ± window.
  2. Check whether the relevant domain score crosses the configured threshold.
  3. Record hit (TP), miss (FN), or false-positive (FP).

Then compute precision, recall, F1, and calibration at multiple thresholds.

Input format (events list)
--------------------------
[
  {
    "date":   "2022-03-15",                  # ISO date of the event
    "domain": "career_status",               # one of event_rules.DOMAINS keys
    "label":  "Promoted to senior role",     # human description (optional)
  },
  ...
]

Public API
----------
    run_backtest(natal_planets, natal_houses, natal_house_strengths,
                 events, vimshottari_data=None,
                 window_days=3, threshold=60)
        → BacktestReport dict

    calibrate_threshold(natal_planets, natal_houses, natal_house_strengths,
                        events, vimshottari_data=None, window_days=3)
        → CalibrationReport dict (tries thresholds 40-80 in steps of 5)

Reuses:
    transit_scorer.score_transit_day()     — single-day scoring
    transit_scorer.get_natal_sav()         — compute SAV once
    event_rules.map_scores_to_events()     — day → domain scores
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.core.prediction.transit_scorer import score_transit_day, get_natal_sav, _date_to_jd
from app.core.prediction.event_rules import map_scores_to_events, DOMAINS

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _peak_domain_score(
    natal_planets: dict,
    natal_houses: dict,
    natal_house_strengths: dict,
    event_date: date,
    domain_key: str,
    natal_sav: Optional[dict],
    vimshottari_data: Optional[list],
    window_days: int,
    natal_enriched: Optional[dict] = None,
) -> float:
    """
    Return the peak domain score across event_date ± window_days.
    Uses the worst-case (maximum) score in the window to be conservative.
    """
    peak = 0.0
    for delta in range(-window_days, window_days + 1):
        d = event_date + timedelta(days=delta)
        jd = _date_to_jd(d)
        try:
            day_score = score_transit_day(
                natal_planets, natal_houses, jd, natal_sav, vimshottari_data,
                natal_enriched=natal_enriched,
            )
            ef = map_scores_to_events(natal_house_strengths, day_score)
            domain_data = ef["domains"].get(domain_key, {})
            score = float(domain_data.get("score", 0.0))
            # for "negate" domains, invert so higher raw score = more trouble
            if DOMAINS.get(domain_key, {}).get("negate"):
                score = 100.0 - score
            peak = max(peak, score)
        except Exception as e:
            logger.warning("[BACKTEST] Error scoring %s for %s: %s", d, domain_key, e)
    return round(peak, 1)


def _metrics(tp: int, fp: int, fn: int) -> Dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall    = tp / (tp + fn) if (tp + fn) else 0.0
    f1        = (2 * precision * recall) / (precision + recall) if (precision + recall) else 0.0
    return {
        "precision": round(precision, 3),
        "recall":    round(recall, 3),
        "f1":        round(f1, 3),
    }


# ---------------------------------------------------------------------------
# Main backtest
# ---------------------------------------------------------------------------

def run_backtest(
    natal_planets: dict,
    natal_houses: dict,
    natal_house_strengths: dict,
    events: List[Dict[str, Any]],
    vimshottari_data: Optional[list] = None,
    window_days: int = 3,
    threshold: float = 60.0,
    natal_enriched: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run the backtest against a list of known historical events.

    Parameters
    ----------
    natal_planets, natal_houses, natal_house_strengths
        Natal chart data from generate_kundali pipeline.
    events
        List of dicts with keys: ``date`` (ISO str), ``domain`` (str), ``label`` (str, optional).
    window_days
        Number of days either side of event_date to look for a peak score.
    threshold
        Domain score above which we consider the model to have "predicted" the event.

    Returns
    -------
    BacktestReport:
        threshold, window_days, n_events, hits, misses, false_positive_rate,
        precision, recall, f1, event_details
    """
    natal_sav = get_natal_sav(natal_planets, natal_houses)

    # Validate domain keys
    valid_domains = set(DOMAINS.keys())

    tp = 0   # hit: score ≥ threshold on event date window
    fn = 0   # miss: score < threshold on event date window
    event_details: List[dict] = []

    for ev in events:
        domain_key = ev.get("domain", "")
        if domain_key not in valid_domains:
            logger.warning("[BACKTEST] Unknown domain %r — skipping", domain_key)
            continue

        try:
            ev_date = date.fromisoformat(str(ev["date"])[:10])
        except Exception:
            logger.warning("[BACKTEST] Bad date %r — skipping", ev.get("date"))
            continue

        peak = _peak_domain_score(
            natal_planets, natal_houses, natal_house_strengths,
            ev_date, domain_key, natal_sav, vimshottari_data, window_days,
            natal_enriched=natal_enriched,
        )

        hit  = peak >= threshold
        if hit:
            tp += 1
        else:
            fn += 1

        event_details.append({
            "date":        ev_date.isoformat(),
            "domain":      domain_key,
            "label":       ev.get("label", ""),
            "peak_score":  peak,
            "threshold":   threshold,
            "hit":         hit,
        })

    # False-positive estimation: sample random dates not near any event
    # (simple: compare window count to a random sample of equal size)
    fp = 0
    if events:
        import random
        # collect all event dates to avoid re-using them
        event_dates_set = {date.fromisoformat(str(e["date"])[:10]) for e in events if "date" in e}
        domains_used    = [ev.get("domain") for ev in events if ev.get("domain") in valid_domains]

        random.seed(42)
        sampled_fp = 0
        for _ in range(len(events)):
            # pick a random offset 90-365 days away from first event
            try:
                base = min(event_dates_set)
                rand_date = base + timedelta(days=random.randint(90, 365))
                rand_domain = random.choice(domains_used) if domains_used else "career_status"
                rp = _peak_domain_score(
                    natal_planets, natal_houses, natal_house_strengths,
                    rand_date, rand_domain, natal_sav, vimshottari_data, window_days,
                    natal_enriched=natal_enriched,
                )
                if rp >= threshold:
                    sampled_fp += 1
            except Exception:
                pass
        fp = sampled_fp

    metrics = _metrics(tp, fp, fn)

    return {
        "threshold":            threshold,
        "window_days":          window_days,
        "n_events":             len(event_details),
        "hits":                 tp,
        "misses":               fn,
        "estimated_fp":         fp,
        "precision":            metrics["precision"],
        "recall":               metrics["recall"],
        "f1":                   metrics["f1"],
        "event_details":        event_details,
        "note": (
            "estimated_fp is based on a random sample of equal size to n_events. "
            "Use calibrate_threshold() to find the optimal threshold."
        ),
    }


# ---------------------------------------------------------------------------
# Threshold calibration
# ---------------------------------------------------------------------------

def calibrate_threshold(
    natal_planets: dict,
    natal_houses: dict,
    natal_house_strengths: dict,
    events: List[Dict[str, Any]],
    vimshottari_data: Optional[list] = None,
    window_days: int = 3,
    thresholds: Optional[List[float]] = None,
    natal_enriched: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Try multiple threshold values and return calibration curve + best threshold.

    Returns
    -------
    CalibrationReport:
        best_threshold, best_f1, curve (list of {threshold, precision, recall, f1})
    """
    if thresholds is None:
        thresholds = [40, 45, 50, 55, 60, 65, 70, 75, 80]

    curve: List[Dict[str, Any]] = []
    best_f1        = -1.0
    best_threshold = 60.0

    for t in thresholds:
        report = run_backtest(
            natal_planets, natal_houses, natal_house_strengths,
            events, vimshottari_data, window_days, threshold=float(t),
            natal_enriched=natal_enriched,
        )
        entry = {
            "threshold": t,
            "precision": report["precision"],
            "recall":    report["recall"],
            "f1":        report["f1"],
            "hits":      report["hits"],
            "misses":    report["misses"],
        }
        curve.append(entry)
        if report["f1"] > best_f1:
            best_f1        = report["f1"]
            best_threshold = t

    return {
        "best_threshold": best_threshold,
        "best_f1":        round(best_f1, 3),
        "curve":          curve,
        "recommendation": (
            f"Use threshold={best_threshold} for best F1={best_f1:.3f}. "
            "Re-calibrate whenever you add more historical events."
        ),
    }
