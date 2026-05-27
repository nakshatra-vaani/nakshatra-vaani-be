def make_summary(planets, strengths, yogas, general_yogas=None, yogini_dasha=None):
    """Make 1-line summaries per planet, with optional Phase 10-13 enrichment.

    Note: remedies_snapshot removed — use the dedicated /remedies API endpoint.
    """
    out = {}
    for p, v in planets.items():
        if not isinstance(v, dict):
            continue
        s = strengths.get(p, {}).get("label", "unknown") if isinstance(strengths, dict) else "unknown"
        out[p] = f"{p} at {v.get('longitude', '?')}° - {s} influence."

    # Yoga summary — handle both old list[str] and new dict formats
    if isinstance(yogas, list):
        out["yogas"] = ", ".join(yogas) if yogas else "No major yogas."
    elif isinstance(yogas, dict):
        yoga_list = yogas.get("yogas", [])
        if isinstance(yoga_list, list) and yoga_list:
            names = [y.get("name", "") for y in yoga_list if isinstance(y, dict)]
            out["yogas"] = ", ".join(names[:15]) if names else "No major yogas."
        else:
            out["yogas"] = "No major yogas."
    else:
        out["yogas"] = "No major yogas."

    # General yogas category breakdown (Phase 10)
    if general_yogas and isinstance(general_yogas, dict):
        gs = general_yogas.get("summary", {})
        total = gs.get("total", 0)
        pos = gs.get("positive_count", 0)
        neg = gs.get("negative_count", 0)
        neu = gs.get("neutral_count", 0)
        if total:
            out["yoga_overview"] = f"{total} yogas detected: {pos} positive, {neg} negative, {neu} neutral."

    # Current Yogini dasha period (Phase 10b)
    if yogini_dasha and isinstance(yogini_dasha, dict):
        periods = yogini_dasha.get("yogini_dasha", [])
        if periods:
            current = periods[0]
            out["yogini_period"] = (
                f"Current Yogini: {current.get('yogini', '?')} "
                f"({current.get('planet', '?')}) until {current.get('end', '?')}."
            )

    return out
