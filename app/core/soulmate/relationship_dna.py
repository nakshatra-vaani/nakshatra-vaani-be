"""
soulmate/relationship_dna.py
-----------------------------
Stage 1 — Relationship DNA Extraction.

Reads the user's pre-computed D1 + D9 charts and extracts a structured
psychological/karmic/relational profile describing what they NEED in a
partner.

Every dimension produces:
  - score  (0-100)  : intensity of the need
  - label  (str)    : categorical archetype
  - factors (list)  : contributing astrological factors

Classical sources: BPHS, Phaladeepika, Jaimini Sutras, Saravali.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .config import (
    SIGN_ELEMENT, SIGN_LORDS, SIGN_QUALITY,
    PLANET_EXALTATION, PLANET_DEBILITATION, PLANET_OWN_SIGNS,
    NATURAL_MALEFICS, NATURAL_BENEFICS,
    KENDRA_HOUSES, TRINE_HOUSES, DUSTHANA_HOUSES,
    MOON_ARCHETYPE, VENUS_ARCHETYPE, MARS_ARCHETYPE,
    sign_to_element, sign_from_longitude,
)
from app.core.analysis.arudha_padas import compute_upapada as _canonical_upapada

_log = logging.getLogger(__name__)

# ─── Helpers ──────────────────────────────────────────────────────────

def _safe(d: Any, *keys, default=None):
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k, default)
        if cur is None:
            return default
    return cur


def _planet_strength(natal: dict, planet: str) -> float:
    """Extract 0-100 strength from the natal dict."""
    s = _safe(natal, "strengths", planet, "strength", default=50)
    try:
        return float(s)
    except (TypeError, ValueError):
        return 50.0


def _planet_sign(natal: dict, planet: str) -> str:
    return _safe(natal, "planets", planet, "rashi", default="Aries")


def _planet_house(natal: dict, planet: str) -> int:
    h = _safe(natal, "strengths", planet, "house", default=1)
    try:
        return int(h)
    except (TypeError, ValueError):
        return 1


def _planet_longitude(natal: dict, planet: str) -> float:
    lon = _safe(natal, "planets", planet, "longitude", default=0.0)
    try:
        return float(lon)
    except (TypeError, ValueError):
        return 0.0


def _is_afflicted(natal: dict, planet: str) -> bool:
    """Check if a planet is afflicted by malefics AND affliction is NOT cancelled.

    Affliction is considered cancelled (returns False) when protective aspects
    are present per the affliction resolver — e.g., Jupiter aspecting a
    Rahu-afflicted Venus, Saturn disciplining Mars passion, etc.

    Falls back to original logic (any malefic in same house = afflicted) if
    affliction resolver is not available.
    """
    p_house = _planet_house(natal, planet)
    planets_in = set()
    houses = natal.get("houses") or {}
    hk = f"H{p_house}"
    hdata = houses.get(hk) or {}
    if isinstance(hdata, dict):
        planets_in = set(hdata.get("planets", []))
    malefics_in = planets_in & NATURAL_MALEFICS - {planet}
    if not malefics_in:
        return False  # no malefic contact at all

    # Use affliction resolver if available
    try:
        from app.core.analysis.affliction_resolver import (
            check_protective_aspects, enrich_natal_with_afflictions,
        )
        if not natal.get("afflictions_resolved"):
            enrich_natal_with_afflictions(natal)
        protection = check_protective_aspects(planet, natal)
        # If Jupiter protects or 2+ benefics protect → not considered afflicted
        if protection.get("jupiter_protects") or protection.get("benefic_count", 0) >= 2:
            return False
        # Planet in own/exalt sign resists affliction
        sign = _planet_sign(natal, planet)
        if sign in (PLANET_OWN_SIGNS.get(planet) or []):
            return False
        if PLANET_EXALTATION.get(planet) == sign:
            return False
    except Exception:
        pass  # fall through to raw check

    return True


def _is_retro(natal: dict, planet: str) -> bool:
    return bool(_safe(natal, "planets", planet, "retro", default=False))


def _planet_dignity(natal: dict, planet: str) -> str:
    """Return a planet's dignity status.

    Reads from the pre-enriched ``natal["dignities"]`` dict written by
    ``enrich_natal_with_dignity`` when available.  This gives access to
    richer resolver data (pushkara, chesta bala, moolatrikona, vargottama,
    Neecha Bhanga) that the local sign-lookup approximation cannot provide.

    Falls back to sign-based lookup when the resolver hasn't run.
    """
    # -- Fast path: resolver-enriched dignity dict --
    resolved = (natal.get("dignities") or {}).get(planet) or {}
    if resolved:
        if resolved.get("is_exalted"):
            return "exalted"
        if resolved.get("is_debilitated"):
            # Neecha Bhanga (NBR) upgrades debilitation to "neutral"
            if resolved.get("is_nbr"):
                return "neutral"
            return "debilitated"
        if resolved.get("is_own_sign"):
            return "own"
        if resolved.get("is_moolatrikona"):
            return "own"
        return "neutral"

    # -- Fallback: local sign-based computation --
    sign = _planet_sign(natal, planet)
    if PLANET_EXALTATION.get(planet) == sign:
        return "exalted"
    if PLANET_DEBILITATION.get(planet) == sign:
        return "debilitated"
    if sign in PLANET_OWN_SIGNS.get(planet, []):
        return "own"
    return "neutral"


def _house_lord(natal: dict, house_num: int) -> str:
    hk = f"H{house_num}"
    hdata = (natal.get("houses") or {}).get(hk) or {}
    sign = hdata.get("sign", "Aries") if isinstance(hdata, dict) else "Aries"
    return SIGN_LORDS.get(sign, "Mars")


def _seventh_lord(natal: dict) -> str:
    return _house_lord(natal, 7)


def _dk_planet(natal: dict) -> str:
    """Extract the Darakaraka planet from karakas."""
    karakas = natal.get("karakas") or {}
    dk_info = karakas.get("Darakaraka") or {}
    return dk_info.get("planet", "Venus")


def _upapada_sign(natal: dict) -> Optional[str]:
    """Derive Upapada Lagna sign via canonical arudha_padas module.

    Uses the proper BPHS Arudha Pada formula (Jaimini Sutras):
    count from 12th house lord to its sign, then count same distance
    from 12th house to get A12 (Upapada Lagna).
    """
    houses = natal.get("houses") or {}
    planets = natal.get("planets") or {}
    try:
        ul_data = _canonical_upapada(houses, planets)
        return ul_data.get("arudha_sign")
    except Exception:
        # Fallback: return 12th lord's sign
        lord_12 = _house_lord(natal, 12)
        return _planet_sign(natal, lord_12)


# ═══════════════════════════════════════════════════════════════════════════════
# Main extraction
# ═══════════════════════════════════════════════════════════════════════════════

def extract_relationship_dna(
    natal: Dict[str, Any],
    d9: Optional[Dict[str, Any]] = None,
    marriage_report: Optional[Dict[str, Any]] = None,
    loyalty_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Extract the Relationship DNA profile from a user's chart.

    Returns
    -------
    dict with keys for each dimension:
      emotional, romantic, commitment, dharma, karmic, upapada,
      darakaraka, dominance, loyalty, dasha_marriage_lords,
      personality_summary
    """
    d9 = d9 or {}
    _log.info("Extracting relationship DNA")

    dna: Dict[str, Any] = {}

    # ── 1. Emotional Profile (Moon) ──────────────────────────────────
    moon_str = _planet_strength(natal, "Moon")
    moon_sign = _planet_sign(natal, "Moon")
    moon_elem = sign_to_element(moon_sign)
    moon_house = _planet_house(natal, "Moon")
    moon_afflicted = _is_afflicted(natal, "Moon")
    moon_quality = SIGN_QUALITY.get(moon_sign, "Dual")

    # 4th house analysis (emotional foundation)
    h4_lord = _house_lord(natal, 4)
    h4_lord_str = _planet_strength(natal, h4_lord)

    emotional_score = moon_str * 0.4 + h4_lord_str * 0.2 + (0 if moon_afflicted else 30) + (10 if moon_quality == "Fixed" else 0)
    emotional_score = min(100, max(0, emotional_score))

    emotional_label = MOON_ARCHETYPE.get(moon_elem, "Balanced emotional nature")
    factors_emotional = [
        f"Moon in {moon_sign} ({moon_elem}) — strength {moon_str:.0f}",
        f"Moon in H{moon_house}" + (" — negatively affected by tough planets" if moon_afflicted else ""),
        f"4th lord ({h4_lord}) strength {h4_lord_str:.0f}",
    ]

    if moon_str < 40:
        emotional_label += " — emotionally vulnerable, needs a stable anchor partner"
    elif moon_str > 70:
        emotional_label += " — emotionally resilient, compatible with most Moon types"

    dna["emotional"] = {
        "score": round(emotional_score, 1),
        "label": emotional_label,
        "factors": factors_emotional,
        "moon_sign": moon_sign,
        "moon_element": moon_elem,
        "moon_strength": moon_str,
        "moon_afflicted": moon_afflicted,
    }

    # ── 2. Romantic / Sexual Profile (Venus + Mars) ──────────────────
    venus_str = _planet_strength(natal, "Venus")
    venus_sign = _planet_sign(natal, "Venus")
    venus_elem = sign_to_element(venus_sign)
    venus_house = _planet_house(natal, "Venus")
    venus_afflicted = _is_afflicted(natal, "Venus")
    venus_dignity = _planet_dignity(natal, "Venus")

    mars_str = _planet_strength(natal, "Mars")
    mars_sign = _planet_sign(natal, "Mars")
    mars_elem = sign_to_element(mars_sign)
    mars_house = _planet_house(natal, "Mars")

    romantic_score = venus_str * 0.35 + mars_str * 0.25 + (0 if venus_afflicted else 25) + (15 if venus_dignity in ("exalted", "own") else 0)
    romantic_score = min(100, max(0, romantic_score))

    romantic_label = VENUS_ARCHETYPE.get(venus_elem, "Balanced romantic nature")
    factors_romantic = [
        f"Venus in {venus_sign} ({venus_dignity}) — strength {venus_str:.0f}",
        f"Venus in H{venus_house}" + (" — negatively affected" if venus_afflicted else ""),
        f"Mars in {mars_sign} — strength {mars_str:.0f}, drive: {MARS_ARCHETYPE.get(mars_elem, 'moderate')}",
    ]

    dna["romantic"] = {
        "score": round(romantic_score, 1),
        "label": romantic_label,
        "factors": factors_romantic,
        "venus_sign": venus_sign,
        "venus_element": venus_elem,
        "venus_strength": venus_str,
        "venus_afflicted": venus_afflicted,
        "mars_sign": mars_sign,
        "mars_element": mars_elem,
        "mars_strength": mars_str,
    }

    # ── 3. Commitment / Stability Profile (Saturn + 7th house) ───────
    saturn_str = _planet_strength(natal, "Saturn")
    saturn_sign = _planet_sign(natal, "Saturn")
    saturn_house = _planet_house(natal, "Saturn")

    h7_lord = _seventh_lord(natal)
    h7_lord_str = _planet_strength(natal, h7_lord)
    h7_lord_sign = _planet_sign(natal, h7_lord)
    h7_lord_house = _planet_house(natal, h7_lord)

    commit_score = saturn_str * 0.35 + h7_lord_str * 0.35 + (20 if saturn_house in KENDRA_HOUSES else 5) + (10 if h7_lord_house in KENDRA_HOUSES | TRINE_HOUSES else 0)
    commit_score = min(100, max(0, commit_score))

    if saturn_str > 70 and h7_lord_str > 60:
        commit_label = "Deeply committed — seeks lifelong loyalty & structure"
    elif saturn_str < 40:
        commit_label = "Low Saturn — needs a partner who provides stability"
    else:
        commit_label = "Moderate commitment capacity — benefits from steady partner"

    factors_commit = [
        f"Saturn in {saturn_sign} (H{saturn_house}) — strength {saturn_str:.0f}",
        f"7th lord ({h7_lord}) in {h7_lord_sign} (H{h7_lord_house}) — strength {h7_lord_str:.0f}",
    ]

    # Marriage report integration
    marriage_score = 50.0
    if marriage_report:
        marriage_score = float(marriage_report.get("total_score", marriage_report.get("score", 50)))
        factors_commit.append(f"Individual marriage score: {marriage_score:.0f}/100")

    dna["commitment"] = {
        "score": round(commit_score, 1),
        "label": commit_label,
        "factors": factors_commit,
        "saturn_strength": saturn_str,
        "seventh_lord": h7_lord,
        "seventh_lord_strength": h7_lord_str,
        "marriage_score": marriage_score,
    }

    # ── 4. Dharma / Spiritual Profile (Jupiter + 9th house) ─────────
    jupiter_str = _planet_strength(natal, "Jupiter")
    jupiter_sign = _planet_sign(natal, "Jupiter")
    jupiter_house = _planet_house(natal, "Jupiter")
    jupiter_dignity = _planet_dignity(natal, "Jupiter")

    h9_lord = _house_lord(natal, 9)
    h9_lord_str = _planet_strength(natal, h9_lord)

    dharma_score = jupiter_str * 0.4 + h9_lord_str * 0.25 + (25 if jupiter_dignity in ("exalted", "own") else 10) + (10 if jupiter_house in KENDRA_HOUSES | TRINE_HOUSES else 0)
    dharma_score = min(100, max(0, dharma_score))

    if jupiter_str > 70:
        dharma_label = "Strong moral/spiritual alignment — seeks spiritual and moral harmony"
    elif jupiter_str < 40:
        dharma_label = "Jupiter needs support — benefits from spiritually grounded partner"
    else:
        dharma_label = "Moderate moral/spiritual purpose — open to various spiritual orientations"

    dna["dharma"] = {
        "score": round(dharma_score, 1),
        "label": dharma_label,
        "factors": [
            f"Jupiter in {jupiter_sign} ({jupiter_dignity}) H{jupiter_house} — strength {jupiter_str:.0f}",
            f"9th lord ({h9_lord}) strength {h9_lord_str:.0f}",
        ],
        "jupiter_strength": jupiter_str,
        "jupiter_sign": jupiter_sign,
    }

    # ── 5. Karmic Profile (Rahu/Ketu axis) ──────────────────────────
    rahu_sign = _planet_sign(natal, "Rahu")
    rahu_house = _planet_house(natal, "Rahu")
    ketu_sign = _planet_sign(natal, "Ketu")
    ketu_house = _planet_house(natal, "Ketu")

    karmic_intensity = 50.0
    karmic_factors = [
        f"Rahu in {rahu_sign} (H{rahu_house})",
        f"Ketu in {ketu_sign} (H{ketu_house})",
    ]

    if rahu_house == 7:
        karmic_intensity = 90.0
        karmic_factors.append("Rahu in H7 — intense obsessive attraction patterns, strong past-life spouse destiny")
    elif ketu_house == 7:
        karmic_intensity = 85.0
        karmic_factors.append("Ketu in H7 — detachment/past-life completion in relationships")
    elif rahu_house == 1:
        karmic_intensity = 70.0
        karmic_factors.append("Rahu in H1 — strong desire-driven personality, seeks transformative partner")
    elif rahu_house in (5, 11):
        karmic_intensity = 65.0
        karmic_factors.append(f"Rahu in H{rahu_house} — romantic destiny through desire axis")
    else:
        karmic_intensity = 50.0
        karmic_factors.append("Moderate destiny-related involvement in relationships")

    dna["karmic"] = {
        "score": round(karmic_intensity, 1),
        "label": "Destiny-related relationship pattern",
        "factors": karmic_factors,
        "rahu_sign": rahu_sign,
        "rahu_house": rahu_house,
        "ketu_sign": ketu_sign,
        "ketu_house": ketu_house,
    }

    # ── 6. Upapada Profile (canonical Arudha Pada derivation) ──────────
    ul_sign = _upapada_sign(natal)
    ul_element = sign_to_element(ul_sign) if ul_sign else "Fire"
    ul_quality = SIGN_QUALITY.get(ul_sign, "Dual") if ul_sign else "Dual"

    # Enrich with lord dignity from canonical compute_upapada
    ul_lord = None
    ul_lord_dignity = "neutral"
    ul_second_sign = None
    try:
        _ul_full = _canonical_upapada(natal.get("houses", {}), natal.get("planets", {}))
        ul_lord = _ul_full.get("upapada_lord")
        ul_lord_dignity = _ul_full.get("upapada_lord_dignity", "neutral")
        ul_second_sign = _ul_full.get("second_from_upapada")
    except Exception:
        pass

    ul_score = 60.0
    if ul_quality == "Fixed":
        ul_score += 15.0
    elif ul_quality == "Cardinal":
        ul_score += 5.0
    # UL lord dignity bonus
    if ul_lord_dignity == "exalted":
        ul_score += 10.0
    elif ul_lord_dignity == "own_sign":
        ul_score += 7.0
    elif ul_lord_dignity == "debilitated":
        ul_score -= 10.0

    ul_factors = [f"Marriage image point sign: {ul_sign} ({ul_element}, {ul_quality})"]
    if ul_lord:
        ul_factors.append(f"Marriage image point lord: {ul_lord} ({ul_lord_dignity})")
    if ul_second_sign:
        ul_factors.append(f"2nd from marriage image point: {ul_second_sign} — marriage sustenance indicator")

    dna["upapada"] = {
        "score": round(min(100, max(0, ul_score)), 1),
        "label": f"Marriage image point in {ul_sign} ({ul_element}) — {'stable' if ul_quality == 'Fixed' else 'dynamic'} marriage image",
        "factors": ul_factors,
        "ul_sign": ul_sign,
        "ul_element": ul_element,
        "ul_lord": ul_lord,
        "ul_lord_dignity": ul_lord_dignity,
        "second_from_ul": ul_second_sign,
    }

    # ── 7. Darakaraka Profile ────────────────────────────────────────
    dk = _dk_planet(natal)
    dk_str = _planet_strength(natal, dk)
    dk_sign = _planet_sign(natal, dk)
    dk_dignity = _planet_dignity(natal, dk)
    dk_house = _planet_house(natal, dk)

    dk_score = dk_str * 0.5 + (30 if dk_dignity in ("exalted", "own") else 10) + (10 if dk_house in KENDRA_HOUSES | TRINE_HOUSES else 0)
    dk_score = min(100, max(0, dk_score))

    dk_desc_map = {
        "Sun": "authority-oriented, dignified spouse",
        "Moon": "nurturing, emotionally attuned spouse",
        "Mars": "energetic, assertive, passionate spouse",
        "Mercury": "communicative, intellectual, youthful spouse",
        "Jupiter": "wise, spiritual, morally strong spouse",
        "Venus": "beautiful, comfort-loving, artistic spouse",
        "Saturn": "disciplined, mature, older spouse",
    }

    dna["darakaraka"] = {
        "score": round(dk_score, 1),
        "label": f"Spouse indicator planet = {dk} — signifies {dk_desc_map.get(dk, 'unique qualities in spouse')}",
        "factors": [
            f"Spouse indicator planet: {dk} in {dk_sign} ({dk_dignity}) H{dk_house}",
            f"Spouse indicator planet strength: {dk_str:.0f}/100",
        ],
        "dk_planet": dk,
        "dk_sign": dk_sign,
        "dk_strength": dk_str,
        "dk_dignity": dk_dignity,
    }

    # ── 8. Dominance Balance ─────────────────────────────────────────
    sun_str = _planet_strength(natal, "Sun")
    dominance_score = (sun_str * 0.3 + mars_str * 0.3 + saturn_str * 0.2 + moon_str * 0.2)
    receptive_score = (moon_str * 0.35 + venus_str * 0.35 + jupiter_str * 0.3)

    if dominance_score > receptive_score + 15:
        dom_label = "Dominant personality — seeks a receptive, supportive partner"
    elif receptive_score > dominance_score + 15:
        dom_label = "Receptive personality — seeks a strong, protective partner"
    else:
        dom_label = "Balanced personality — compatible with equals"

    dna["dominance"] = {
        "score": round(dominance_score, 1),
        "receptive_score": round(receptive_score, 1),
        "label": dom_label,
        "factors": [
            f"Active drive (Sun+Mars+Saturn): {dominance_score:.0f}",
            f"Receptive nature (Moon+Venus+Jupiter): {receptive_score:.0f}",
        ],
    }

    # ── 9. Loyalty Profile (from pre-computed loyalty report) ────────
    loyalty_score = 60.0
    loyalty_dims = {}
    if loyalty_report:
        loyalty_score = float(loyalty_report.get("total_score", loyalty_report.get("score", 60)))
        dims = loyalty_report.get("dimensions") or loyalty_report.get("modules") or {}
        if isinstance(dims, dict):
            loyalty_dims = {k: v.get("score", 0) if isinstance(v, dict) else v for k, v in dims.items()}
        elif isinstance(dims, list):
            for dd in dims:
                if isinstance(dd, dict) and "name" in dd:
                    loyalty_dims[dd["name"]] = dd.get("score", 0)

    dna["loyalty"] = {
        "score": round(loyalty_score, 1),
        "label": f"Loyalty index: {loyalty_score:.0f}/100",
        "factors": [f"{k}: {v}" for k, v in loyalty_dims.items()] if loyalty_dims else ["No loyalty report available"],
        "dimensions": loyalty_dims,
    }

    # ── 10. Dasha marriage-activation lords ──────────────────────────
    vimshottari = natal.get("vimshottari") or {}
    mahadashas = vimshottari.get("mahadasha") or (vimshottari if isinstance(vimshottari, list) else [])
    marriage_lords: List[str] = []

    # 7th lord, DK, Venus are marriage activation planets
    activation_set = {"Venus", h7_lord, dk}

    for md in mahadashas:
        if not isinstance(md, dict):
            continue
        if md.get("planet") in activation_set:
            marriage_lords.append(md["planet"])

    dna["dasha_marriage_lords"] = {
        "activation_planets": list(activation_set),
        "active_mahadasha_lords": marriage_lords,
        "factors": [f"Marriage activation planets: {', '.join(activation_set)}"],
    }

    # ── 11. D9 integration ───────────────────────────────────────────
    d9_7th_lord = ""
    d9_venus_sign = ""
    d9_jupiter_sign = ""
    if d9:
        d9_7th_lord = _house_lord(d9, 7)
        d9_venus_sign = _planet_sign(d9, "Venus")
        d9_jupiter_sign = _planet_sign(d9, "Jupiter")

    dna["d9_profile"] = {
        "d9_seventh_lord": d9_7th_lord,
        "d9_venus_sign": d9_venus_sign,
        "d9_jupiter_sign": d9_jupiter_sign,
        "factors": [
            f"Marriage chart 7th lord: {d9_7th_lord}" if d9_7th_lord else "D9 not available",
            f"Marriage chart Venus: {d9_venus_sign}" if d9_venus_sign else "",
            f"Marriage chart Jupiter: {d9_jupiter_sign}" if d9_jupiter_sign else "",
        ],
    }

    # ── 12. Karakamsa Lagna (AK's D9 sign — Jaimini Sutras ch. 1) ───
    # The navamsa sign of the Atmakaraka colours the soul's deepest
    # relationship orientation.  Fiery signs → passionate/leader spouse;
    # Earthy → practical/stable; Airy → intellectual; Watery → emotional.
    karakamsa_sign = ""
    karakamsa_element = ""
    karakamsa_factors: List[str] = []
    ak_planet = ""
    karakas = natal.get("karakas") or {}
    ak_info = karakas.get("Atmakaraka") or {}
    ak_planet = ak_info.get("planet", "")
    if ak_planet and d9:
        ak_d9 = (d9.get("planets") or {}).get(ak_planet) or {}
        karakamsa_sign = ak_d9.get("rashi") or ""
        if not karakamsa_sign:
            # Fallback: compute from longitude
            ak_d9_lon = ak_d9.get("longitude") or ak_d9.get("lon")
            if ak_d9_lon is not None:
                karakamsa_sign = sign_from_longitude(float(ak_d9_lon))
        if karakamsa_sign:
            karakamsa_element = sign_to_element(karakamsa_sign)
            karakamsa_factors.append(f"Soul indicator planet {ak_planet} in marriage chart {karakamsa_sign} ({karakamsa_element})")
            # Relationship orientation by element
            _KL_ORIENT = {
                "Fire": "passionate, dynamic partner who leads",
                "Earth": "practical, grounded, security-oriented partner",
                "Air": "intellectual, communicative, socially adept partner",
                "Water": "emotionally deep, intuitive, nurturing partner",
            }
            karakamsa_factors.append(f"Soul seeks: {_KL_ORIENT.get(karakamsa_element, 'balanced partner')}")

    dna["karakamsa"] = {
        "sign": karakamsa_sign,
        "element": karakamsa_element,
        "ak_planet": ak_planet,
        "factors": karakamsa_factors if karakamsa_factors else ["Soul's career direction data unavailable"],
    }

    # ── Final personality summary ────────────────────────────────────
    summary_parts = [
        dna["emotional"]["label"],
        dna["romantic"]["label"],
        dna["commitment"]["label"],
        dna["dominance"]["label"],
    ]
    dna["personality_summary"] = " | ".join(summary_parts)

    _log.info("Relationship DNA extracted: emotional=%.0f romantic=%.0f commit=%.0f dharma=%.0f karmic=%.0f",
              emotional_score, romantic_score, commit_score, dharma_score, karmic_intensity)

    return dna
