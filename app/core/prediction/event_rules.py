"""
event_rules.py
--------------
Maps transit day scores + natal house strengths → event likelihood per life domain.

Design
------
Each life domain is governed by a set of natal houses and ruling planets.
For each domain we compute a *domain score* (0-100) by:

  1. Averaging the natal house strength scores for houses governing that domain.
  2. Weighting by the transit score of the ruling planet(s) for that domain.
  3. Applying a planet-specific multiplier when the ruling transit planet is in a
     high-SAV sign (already encoded in the transit_planet score).

Combined domain score → likelihood label + interpretatipn text.

Public API
----------
    map_scores_to_events(natal_house_strengths, transit_day_score)
        → EventForecast dict

    generate_forecast(natal_house_strengths, transit_day_score, natal_planets)
        → enriched EventForecast dict with interpretation text

Reuses:
    strength_calculator.NATURAL_BENEFICS / NATURAL_MALEFICS  (classification)
    No re-computation; all scores are consumed from upstream outputs.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Life-domain definitions
# Houses are 1-based; the order within a list = importance weight
# ---------------------------------------------------------------------------

DOMAINS: Dict[str, Dict[str, Any]] = {
    "career_status": {
        "label":        "Career & Status",
        "houses":       [10, 2, 6, 1],
        "planets":      ["Sun", "Saturn", "Mars", "Mercury"],
        "description":  "Professional achievements, public recognition, authority",
    },
    "wealth_finances": {
        "label":        "Wealth & Finances",
        "houses":       [2, 11, 5, 9],
        "planets":      ["Jupiter", "Venus", "Mercury"],
        "description":  "Income, savings, investments, sudden gains",
    },
    "relationships_marriage": {
        "label":        "Relationships & Marriage",
        "houses":       [7, 5, 2, 11],
        "planets":      ["Venus", "Jupiter", "Moon"],
        "description":  "Partnership, romance, spouse, social bonds",
    },
    "health_vitality": {
        "label":        "Health & Vitality",
        "houses":       [1, 6, 8, 12],
        "planets":      ["Sun", "Mars", "Saturn", "Moon"],
        "description":  "Physical health, immunity, recovery, chronic conditions",
        "invert_dusthana": True,   # high 8/12 strength → chronic, not healthy
    },
    "education_knowledge": {
        "label":        "Education & Knowledge",
        "houses":       [5, 9, 4, 3],
        "planets":      ["Jupiter", "Mercury", "Moon"],
        "description":  "Learning, higher education, wisdom, spiritual growth",
    },
    "family_domestic": {
        "label":        "Family & Home",
        "houses":       [4, 2, 7, 12],
        "planets":      ["Moon", "Venus", "Jupiter"],
        "description":  "Home environment, parents, domestic harmony",
    },
    "travel_foreign": {
        "label":        "Travel & Foreign Affairs",
        "houses":       [9, 12, 3, 7],
        "planets":      ["Jupiter", "Rahu", "Saturn"],
        "description":  "Journeys, relocation, foreign contacts and living abroad",
    },
    "spirituality_moksha": {
        "label":        "Spirituality & Liberation",
        "houses":       [12, 9, 8, 1],
        "planets":      ["Jupiter", "Ketu", "Saturn"],
        "description":  "Spiritual practices, enlightenment, detachment",
    },
    "children_creativity": {
        "label":        "Children & Creativity",
        "houses":       [5, 3, 11, 9],
        "planets":      ["Jupiter", "Venus", "Moon", "Sun"],
        "description":  "Progeny, artistic expression, speculation, sports",
    },
    "enemies_obstacles": {
        "label":        "Obstacles & Conflicts",
        "houses":       [6, 8, 12],
        "planets":      ["Saturn", "Mars", "Rahu", "Ketu"],
        "description":  "Litigation, debts, hidden enemies, chronic challenges",
        "negate": True,  # high score here = more obstacles
    },
}

# House weights: first house for a domain gets full weight, then decay
_HOUSE_WEIGHTS = [1.0, 0.7, 0.5, 0.35]

# ---------------------------------------------------------------------------
# Score thresholds
# ---------------------------------------------------------------------------

def _score_label(score: float, negate: bool = False) -> str:
    if negate:
        score = 100 - score
    if score >= 72:
        return "High"
    if score >= 55:
        return "Moderate-High"
    if score >= 42:
        return "Moderate"
    if score >= 28:
        return "Low-Moderate"
    return "Low"


def _likelihood_text(domain_key: str, score: float, transit_planet: Optional[str]) -> str:
    """Generate a short interpretive sentence for a domain."""
    cfg      = DOMAINS[domain_key]
    negate   = cfg.get("negate", False)
    label    = cfg["label"]
    lbl      = _score_label(score, negate)
    planet_s = f" ({transit_planet} active in transit)" if transit_planet else ""

    if negate:
        # for enemies/obstacles domain, high score = more trouble
        if lbl in ("High", "Moderate-High"):
            return f"{label}: Elevated obstacles or conflicts possible{planet_s}. Stay cautious."
        elif lbl in ("Moderate",):
            return f"{label}: Some friction may arise{planet_s}. Manageable with care."
        else:
            return f"{label}: Obstacles are subdued{planet_s}. A relatively smooth period."
    else:
        if lbl in ("High", "Moderate-High"):
            return f"{label}: Strong indications for positive outcomes{planet_s}."
        elif lbl in ("Moderate",):
            return f"{label}: Moderate support; outcomes depend on effort{planet_s}."
        else:
            return f"{label}: Limited planetary support{planet_s}. Better to wait or prepare."


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

def map_scores_to_events(
    natal_house_strengths: Dict[str, Any],
    transit_day_score: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Combine natal house strengths + one transit DayScore into per-domain event scores.

    Parameters
    ----------
    natal_house_strengths : output of `calc_house_strengths` — dict keyed H1..H12
    transit_day_score     : one DayScore from `transit_scorer.score_transit_day`

    Returns
    -------
    EventForecast dict:
        date, overall_transit_score, overall_label, domains: {domain_key: DomainResult}
    """
    transit_planet_scores: dict = transit_day_score.get("transit_planets", {})
    overall_transit      = transit_day_score.get("overall_score", 50.0)

    domain_results: Dict[str, Any] = {}

    for d_key, cfg in DOMAINS.items():
        houses_list = cfg["houses"]
        ruling_planets = cfg["planets"]

        # --- Natal house contribution ---
        natal_h_scores: List[float] = []
        for wt, h_no in zip(_HOUSE_WEIGHTS, houses_list):
            hk = f"H{h_no}"
            hs = natal_house_strengths.get(hk)
            if isinstance(hs, dict):
                natal_h_scores.append(float(hs.get("strength", 50)) * wt)
            elif isinstance(hs, (int, float)):
                natal_h_scores.append(float(hs) * wt)

        natal_avg = (sum(natal_h_scores) / sum(_HOUSE_WEIGHTS[:len(natal_h_scores)])) \
            if natal_h_scores else 50.0

        # --- Transit ruling planet contribution ---
        planet_transit_scores: List[float] = []
        best_planet: Optional[str] = None
        best_score  = -1.0
        for rp in ruling_planets:
            ps = transit_planet_scores.get(rp, {})
            if isinstance(ps, dict):
                sc = float(ps.get("score", 50.0))
                planet_transit_scores.append(sc)
                if sc > best_score:
                    best_score  = sc
                    best_planet = rp

        planet_avg = (sum(planet_transit_scores) / len(planet_transit_scores)) \
            if planet_transit_scores else overall_transit

        # --- Combined domain score (60% natal house, 40% transit planet) ---
        domain_score = round(0.60 * natal_avg + 0.40 * planet_avg, 1)
        domain_score = max(0.0, min(100.0, domain_score))

        negate = cfg.get("negate", False)
        domain_results[d_key] = {
            "label":              cfg["label"],
            "score":              domain_score,
            "likelihood":         _score_label(domain_score, negate),
            "natal_house_avg":    round(natal_avg, 1),
            "transit_planet_avg": round(planet_avg, 1),
            "key_transit_planet": best_planet,
            "interpretation":     _likelihood_text(d_key, domain_score, best_planet),
        }

    # Sort domains descending by score (excluding negated domains for ranking)
    ranked = sorted(
        domain_results.items(),
        key=lambda kv: kv[1]["score"] * (-1 if DOMAINS[kv[0]].get("negate") else 1),
        reverse=True,
    )

    return {
        "date":                   transit_day_score.get("date"),
        "overall_transit_score":  overall_transit,
        "overall_label":          transit_day_score.get("label", "Neutral"),
        "active_dasha":           transit_day_score.get("active_dasha"),
        "domains":                dict(ranked),
        "top_domains":            [k for k, _ in ranked[:3]],
    }


def generate_forecast(
    natal_house_strengths: Dict[str, Any],
    transit_day_scores: List[Dict[str, Any]],
    window_label: str = "",
) -> Dict[str, Any]:
    """
    Aggregate event forecasts across a list of DayScores (e.g. a month).

    Returns per-domain average scores + a trend summary.
    """
    if not transit_day_scores:
        return {"error": "No transit day scores provided"}

    from collections import defaultdict
    domain_totals: Dict[str, List[float]] = defaultdict(list)
    overall_scores: List[float] = []

    for day in transit_day_scores:
        ef = map_scores_to_events(natal_house_strengths, day)
        overall_scores.append(ef["overall_transit_score"])
        for d_key, dv in ef["domains"].items():
            domain_totals[d_key].append(dv["score"])

    # Aggregate
    domain_summary: Dict[str, Any] = {}
    for d_key, scores in domain_totals.items():
        avg  = round(sum(scores) / len(scores), 1)
        peak = round(max(scores), 1)
        negate = DOMAINS[d_key].get("negate", False)
        domain_summary[d_key] = {
            "label":      DOMAINS[d_key]["label"],
            "avg_score":  avg,
            "peak_score": peak,
            "likelihood": _score_label(avg, negate),
            "interpretation": _likelihood_text(d_key, avg, None),
        }

    overall_avg = round(sum(overall_scores) / len(overall_scores), 1)
    best_day    = max(transit_day_scores, key=lambda d: d.get("overall_score", 0))
    worst_day   = min(transit_day_scores, key=lambda d: d.get("overall_score", 100))

    ranked = sorted(
        domain_summary.items(),
        key=lambda kv: kv[1]["avg_score"] * (-1 if DOMAINS[kv[0]].get("negate") else 1),
        reverse=True,
    )

    return {
        "window":               window_label or f"{transit_day_scores[0]['date']} to {transit_day_scores[-1]['date']}",
        "days_analysed":        len(transit_day_scores),
        "overall_avg_score":    overall_avg,
        "best_day":             {"date": best_day["date"], "score": best_day["overall_score"], "label": best_day["label"]},
        "worst_day":            {"date": worst_day["date"], "score": worst_day["overall_score"], "label": worst_day["label"]},
        "domains":              dict(ranked),
        "top_domains":          [k for k, _ in ranked[:3]],
        "caution_domains":      [k for k, v in ranked if DOMAINS[k].get("negate") and v["avg_score"] >= 55],
    }
