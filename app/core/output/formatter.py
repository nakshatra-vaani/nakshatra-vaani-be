def build_output(
    data, geo, jd, planets, houses, strengths, aspects, yogas, summary, lagna,
    karakas=None, house_strengths=None, rashi_drishti=None,
    # Phase 10-13 optional keys (dashas now stored in DB; remedies have own API)
    general_yogas=None, arudha_padas=None,
    # Phase 14 — new analysis modules
    special_lagnas=None, upagrahas=None, vimsopaka_bala=None,
    bhrigu_bindu=None, argala=None, avasthas=None, kp_data=None,
):
    """Build final KundaliOutput with all details.

    Note: vimshottari, yogini_dasha, chara_dasha are no longer embedded here —
    they are persisted in the astro_dashas collection and fetched via dedicated
    endpoints.  Remedies are handled by the /remedies API.
    """

    # normalize lagna to dict safely
    if hasattr(lagna, "dict"):
        lagna_out = lagna.dict()
    elif hasattr(lagna, "model_dump"):
        lagna_out = lagna.model_dump()
    elif isinstance(lagna, dict):
        lagna_out = lagna
    else:
        lagna_out = {}

    return {
        "meta": {
            "name": getattr(data, "name", None),
            "dob": str(getattr(data, "dob", None)),
            "time": str(getattr(data, "time", None)),
            "place": geo.get("place"),
            "lat": geo.get("lat"),
            "lon": geo.get("lon"),
            "julian_day": jd,
            "gender": getattr(data, "gender", "M") or "M",
        },
        "planets": planets,
        "houses": houses,
        "strengths": strengths,
        "yogas": yogas,
        "summary": summary,
        "lagna": lagna_out,
        "karakas": karakas or {},
        "house_strengths": house_strengths or {},
        "rashi_drishti": rashi_drishti or [],
        # Phase 10-13 integrated modules
        "general_yogas": general_yogas or {},
        "arudha_padas": arudha_padas or {},
        # Phase 14 — advanced analysis modules
        "special_lagnas": special_lagnas or {},
        "upagrahas": upagrahas or {},
        "vimsopaka_bala": vimsopaka_bala or {},
        "bhrigu_bindu": bhrigu_bindu or {},
        "argala": argala or {},
        "avasthas": avasthas or {},
        "kp_data": kp_data or {},
    }
