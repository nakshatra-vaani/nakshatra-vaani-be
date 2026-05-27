"""Life Overview Report — Orchestrator that aggregates all sub-reports into a unified life snapshot.

This is a meta-report that:
  1. Runs all 8 domain reports (career, marriage, loyalty, health, wealth, children, education, spirituality)
  2. Computes a composite life score
  3. Identifies cross-domain themes and patterns
  4. Produces a holistic narrative
  5. Highlights timing windows across domains

The sub-reports are called as pure functions (no DB dependency here).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Domain report importers (lazy to avoid circular imports)
# ---------------------------------------------------------------------------

def _try_report(fn, *args, **kwargs) -> Optional[Dict]:
    """Safely call a report generator, returning None on failure."""
    try:
        return fn(*args, **kwargs)
    except Exception:
        return None


def _run_health(natal, d6, d27, d30):
    from app.core.reports.health import generate_health_report
    return _try_report(generate_health_report, natal, d6, d27, d30)


def _run_wealth(natal, d2):
    from app.core.reports.wealth import generate_wealth_report
    return _try_report(generate_wealth_report, natal, d2)


def _run_children(natal, d7):
    from app.core.reports.children import generate_children_report
    return _try_report(generate_children_report, natal, d7)


def _run_education(natal, d24):
    from app.core.reports.education import generate_education_report
    return _try_report(generate_education_report, natal, d24)


def _run_spirituality(natal, d20, d12):
    from app.core.reports.spirituality import generate_spirituality_report
    return _try_report(generate_spirituality_report, natal, d20, d12)


def _run_career(natal, d10):
    from app.core.reports.career import generate_career_report
    return _try_report(generate_career_report, natal, d10)


def _run_marriage(natal, d9):
    from app.core.reports.marriage import generate_marriage_report
    return _try_report(generate_marriage_report, natal, d9)


# ---------------------------------------------------------------------------
# Cross-domain theme detection
# ---------------------------------------------------------------------------

_DOMAIN_WEIGHTS: Dict[str, float] = {
    "health": 1.0,
    "wealth": 1.0,
    "career": 1.0,
    "marriage": 1.0,
    "children": 0.8,
    "education": 0.8,
    "spirituality": 0.7,
}


def _detect_themes(sub_reports: Dict[str, Dict]) -> List[Dict]:
    """Identify cross-domain patterns from sub-report scores."""
    themes: List[Dict] = []

    scores = {}
    for domain, report in sub_reports.items():
        if report:
            s = report.get("score", 0)
            mx = report.get("max_score", 100)
            scores[domain] = s / max(mx, 1) * 100

    if not scores:
        return themes

    avg = sum(scores.values()) / len(scores)

    # Strong domains (> 70%)
    strong = [d for d, s in scores.items() if s >= 70]
    if len(strong) >= 3:
        themes.append({
            "theme": "Well-Rounded Prosperity",
            "description": f"Multiple life domains strong ({', '.join(strong)}), indicating a balanced and fulfilling life.",
            "domains": strong,
        })

    # Wealth + Career synergy
    if scores.get("wealth", 0) >= 65 and scores.get("career", 0) >= 65:
        themes.append({
            "theme": "Financial-Career Synergy",
            "description": "Strong career prospects directly support wealth accumulation.",
            "domains": ["wealth", "career"],
        })

    # Spiritual + Education synergy
    if scores.get("spirituality", 0) >= 65 and scores.get("education", 0) >= 65:
        themes.append({
            "theme": "Wisdom & Learning",
            "description": "Strong educational and spiritual combination — potential for deep wisdom and understanding.",
            "domains": ["spirituality", "education"],
        })

    # Health concern affecting others
    if scores.get("health", 0) < 40:
        themes.append({
            "theme": "Health Impact on Life",
            "description": "Health challenges may affect career, finances, and relationships. Remedies are critical.",
            "domains": ["health"],
        })

    # Marriage + Children synergy
    if scores.get("marriage", 0) >= 60 and scores.get("children", 0) >= 60:
        themes.append({
            "theme": "Family Fulfillment",
            "description": "Marriage and children indicators are well-aligned for family happiness.",
            "domains": ["marriage", "children"],
        })

    # Weak domains needing attention
    weak = [d for d, s in scores.items() if s < 35]
    if weak:
        themes.append({
            "theme": "Areas Needing Attention",
            "description": f"These domains need focused remedial effort: {', '.join(weak)}.",
            "domains": weak,
        })

    return themes


# ---------------------------------------------------------------------------
# Composite score calculation
# ---------------------------------------------------------------------------

def _compute_composite(sub_reports: Dict[str, Dict]) -> Dict:
    """Weighted composite life score."""
    weighted_sum = 0.0
    weight_total = 0.0

    domain_scores = {}
    for domain, report in sub_reports.items():
        if report:
            s = report.get("score", 0)
            mx = report.get("max_score", 100)
            pct = s / max(mx, 1) * 100
            w = _DOMAIN_WEIGHTS.get(domain, 0.8)
            weighted_sum += pct * w
            weight_total += w
            domain_scores[domain] = {
                "score": s,
                "max_score": mx,
                "percentage": round(pct, 1),
                "label": report.get("label", ""),
            }

    composite = round(weighted_sum / max(weight_total, 1), 1) if weight_total else 0.0

    if composite >= 75:
        label = "Highly Favourable Life Chart"
    elif composite >= 60:
        label = "Favourable Life Chart"
    elif composite >= 45:
        label = "Moderate Life Chart"
    elif composite >= 30:
        label = "Challenging Life Chart"
    else:
        label = "Difficult Life Chart — Remedies Essential"

    return {
        "composite_score": composite,
        "label": label,
        "domain_scores": domain_scores,
    }


# ---------------------------------------------------------------------------
# Narrative
# ---------------------------------------------------------------------------

def _build_overview_narrative(composite: Dict, themes: List[Dict]) -> str:
    lines: List[str] = []
    score = composite["composite_score"]
    lines.append(f"Overall Life Assessment: {composite['label']} (composite {score}/100).")

    ds = composite.get("domain_scores", {})
    top = sorted(ds.items(), key=lambda x: x[1]["percentage"], reverse=True)
    if top:
        best = top[0]
        lines.append(f"Strongest area: {best[0].title()} ({best[1]['percentage']}%).")
    if len(top) > 1:
        weakest = top[-1]
        lines.append(f"Area needing most attention: {weakest[0].title()} ({weakest[1]['percentage']}%).")

    for t in themes[:3]:
        lines.append(f"Theme: {t['theme']} — {t['description']}")

    return " ".join(lines)


# ---------------------------------------------------------------------------
# Main public API
# ---------------------------------------------------------------------------

def generate_life_overview(
    natal: Dict[str, Any],
    d_charts: Optional[Dict[str, Dict]] = None,
) -> Dict[str, Any]:
    """Generate a life overview by running all sub-reports.

    Parameters
    ----------
    natal : dict
        D1 chart document.
    d_charts : dict, optional
        Dict of D-chart name → chart data, e.g. {"D2": {...}, "D7": {...}, ...}

    Returns
    -------
    dict with composite, domain_scores, themes, narrative, sub_reports, llm_context.
    """
    dc = d_charts or {}

    # Run all available sub-reports
    sub_reports: Dict[str, Optional[Dict]] = {}
    sub_reports["health"] = _run_health(natal, dc.get("D6"), dc.get("D27"), dc.get("D30"))
    sub_reports["wealth"] = _run_wealth(natal, dc.get("D2"))
    sub_reports["children"] = _run_children(natal, dc.get("D7"))
    sub_reports["education"] = _run_education(natal, dc.get("D24"))
    sub_reports["spirituality"] = _run_spirituality(natal, dc.get("D20"), dc.get("D12"))
    sub_reports["career"] = _run_career(natal, dc.get("D10"))
    sub_reports["marriage"] = _run_marriage(natal, dc.get("D9"))

    # Remove None entries
    available = {k: v for k, v in sub_reports.items() if v is not None}

    composite = _compute_composite(available)
    themes = _detect_themes(available)
    narrative = _build_overview_narrative(composite, themes)

    return {
        "report_type": "life_overview",
        "composite_score": composite["composite_score"],
        "composite_label": composite["label"],
        "domain_scores": composite["domain_scores"],
        "themes": themes,
        "narrative": narrative,
        "sub_reports_available": list(available.keys()),
        "sub_reports": available,
        "llm_context": {
            "composite_score": composite["composite_score"],
            "composite_label": composite["label"],
            "domain_scores": {k: v["percentage"] for k, v in composite["domain_scores"].items()},
            "themes": [t["theme"] for t in themes],
        },
    }
