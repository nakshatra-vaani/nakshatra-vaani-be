"""Trace Anant's romantic loyalty dimension step by step."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity, get_resolved_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions, aff_mult
from app.core.services.helpers.chart_utils import (
    get_planet_house, is_combust, get_received_aspects
)

KID = "699b73a61aab59f217e67458"
natal = _fetch_d1(KID)
d9 = _fetch_d9(KID, natal)
enrich_natal_with_dignity(natal)
enrich_natal_with_afflictions(natal, d9)

planets = natal.get("planets", {})
houses = natal.get("houses", {})
house_str = natal.get("house_strengths", {})

def _gph(p):
    return get_planet_house(p, houses, house_str)

def _ra(p):
    return get_received_aspects(p, planets)

vd = planets.get("Venus", {})
md = planets.get("Mars", {})
vrash = vd.get("rashi", "")
vhse = _gph("Venus")
mars_h = _gph("Mars")
vstr = (natal.get("strengths", {}).get("Venus", {}).get("strength", 0)
        if natal.get("strengths") else 0)
mstr = (natal.get("strengths", {}).get("Mars", {}).get("strength", 0)
        if natal.get("strengths") else 0)
vrcvd = _ra("Venus")
mrcvd = _ra("Mars")
rahu_h = _gph("Rahu")
jup_h = _gph("Jupiter")
ketu_h = _gph("Ketu")

print("=" * 65)
print("  ANANT ROMANTIC LOYALTY — STEP-BY-STEP TRACE")
print("=" * 65)
print(f"  Venus: house={vhse}, rashi={vrash}, strength={vstr}")
print(f"  Venus debilitated: {vd.get('is_debilitated')}")
print(f"  Venus exalted: {vd.get('is_exalted')}")
print(f"  Mars: house={mars_h}, combust={is_combust('Mars', planets)}")
print(f"  Jupiter: house={jup_h}")
print(f"  Rahu: house={rahu_h}")
print(f"  Ketu: house={ketu_h}")
print(f"  Venus drishti received: {vrcvd}")
print(f"  Mars drishti received: {mrcvd}")

# Trace
score = 12
print(f"\n  Base score: {score}")

# 1. Venus own/exalt or debilitated
v_own_exalt = bool(vd.get("is_exalted")) or vrash in ("Taurus", "Libra")
print(f"\n  [1] Venus own/exalt: {v_own_exalt}")
if v_own_exalt:
    print(f"      +6 (venus_own_exalt)")
    score += 6
elif vd.get("is_debilitated"):
    dr = get_resolved_dignity("Venus", natal)
    print(f"      Venus debilitated — checking NBRY")
    print(f"      Dignity result: is_nbr={dr.get('is_nbr')}, nbr_strength={dr.get('nbr_strength')}")
    print(f"        is_vargottama={dr.get('is_vargottama')}, is_exchange={dr.get('is_exchange')}, is_retro_reversed={dr.get('is_retro_reversed')}")
    if dr and dr.get("is_nbr"):
        if dr.get("nbr_strength", 0) >= 3:
            delta = 5  # venus_nbr(4) + 1
            print(f"      Strong NBRY (nbr_str >= 3): +{delta}")
        else:
            delta = 4  # venus_nbr
            print(f"      Partial NBRY: +{delta}")
        score += delta
    elif dr and (dr.get("is_vargottama") or dr.get("is_exchange") or dr.get("is_retro_reversed")):
        delta = 3  # venus_nbr - 1
        print(f"      Other cancellation (vargottama/exchange/retro): +{delta}")
        score += delta
    else:
        delta = -3  # plain debil
        print(f"      Plain debilitated, no rescue: {delta}")
        score += delta
print(f"      Score after Venus dignity: {score}")

# 2. Jupiter aspects Venus
jup_conj_venus = vhse is not None and vhse == jup_h
jupiter_asp_venus = jup_conj_venus or ("Jupiter" in [e.get("from_planet","") if isinstance(e,dict) else e for e in vrcvd])
print(f"\n  [2] Jupiter aspects/conjuncts Venus: {jupiter_asp_venus} (conj={jup_conj_venus})")
if jup_conj_venus:
    print(f"      +4 (jupiter_asp_venus)")
    # score += 4
elif jupiter_asp_venus:
    print(f"      +4 orb-scaled (jupiter_asp_venus)")
print(f"      Score after Jupiter-Venus: {score}")

# 3. Venus in fixed/dual sign
FIXED = {"Taurus", "Leo", "Scorpio", "Aquarius"}
DUAL = {"Gemini", "Virgo", "Sagittarius", "Pisces"}
print(f"\n  [3] Venus sign type: rashi={vrash}, fixed={vrash in FIXED}, dual={vrash in DUAL}")
if vrash in FIXED:
    score += 3
    print(f"      +3 (venus_fixed_sign)")
elif vrash in DUAL:
    score += -4
    print(f"      -4 (venus_dual_sign)")
print(f"      Score after sign type: {score}")

# 4. Saturn aspects Venus
sat_asp_v = "Saturn" in [e.get("from_planet","") if isinstance(e,dict) else e for e in vrcvd]
print(f"\n  [4] Saturn aspects Venus: {sat_asp_v}")
if sat_asp_v:
    print(f"      +2 orb-scaled")
print(f"      Score after Sat-Venus: {score}")

# 5. Rahu on Venus
rahu_conj_v = vhse is not None and vhse == rahu_h
rahu_asp_v = "Rahu" in [e.get("from_planet","") if isinstance(e,dict) else e for e in vrcvd]
rv_m = aff_mult("rahu_on_Venus", natal)
print(f"\n  [5] Rahu-Venus: conj={rahu_conj_v}, asp={rahu_asp_v}, aff_mult={rv_m}")

# Get Rahu asp strength on Venus
from app.core.reports.loyalty import _asp_strength, _orb_adj
rahu_str = _asp_strength("Rahu", "Venus", planets)
print(f"      Rahu→Venus asp_strength: {rahu_str}")
if rahu_conj_v:
    raw = -7
    adj = int(round(raw * rv_m))
    print(f"      Rahu conjunct: {raw} * {rv_m} = {adj}")
    score += adj
elif rahu_asp_v:
    orb_val = _orb_adj(-7, rahu_str)
    adj = int(round(orb_val * rv_m))
    print(f"      Rahu aspects: _orb_adj(-7, {rahu_str}) = {orb_val}, * {rv_m} = {adj}")
    score += adj
print(f"      Score after Rahu-Venus: {score}")

# 6. Mars conjuncts Venus
mars_conj_v = vhse is not None and vhse == mars_h
print(f"\n  [6] Mars conjuncts Venus: {mars_conj_v}")
print(f"      Score after Mars-Venus: {score}")

# 7. Ketu on Venus
ketu_conj_v = vhse is not None and vhse == ketu_h
ketu_asp_v = "Ketu" in [e.get("from_planet","") if isinstance(e,dict) else e for e in vrcvd]
print(f"\n  [7] Ketu-Venus: conj={ketu_conj_v}, asp={ketu_asp_v}")
print(f"      Score after Ketu-Venus: {score}")

# 8. Mars-Rahu conjunction
mars_rahu = mars_h is not None and mars_h == rahu_h
print(f"\n  [8] Mars-Rahu conjunction: {mars_rahu}")
print(f"      Score after Mars-Rahu: {score}")

# 9. Mars combust
mc = is_combust("Mars", planets)
mc_m = aff_mult("combust_Mars", natal)
print(f"\n  [9] Mars combust: {mc}, aff_mult={mc_m}")
if mc:
    raw = -3
    adj = int(round(raw * mc_m))
    print(f"      Mars combust: {raw} * {mc_m} = {adj}")
    score += adj
print(f"      Score after Mars combust: {score}")

# 10. Saturn aspects Mars
sat_asp_m = "Saturn" in [e.get("from_planet","") if isinstance(e,dict) else e for e in mrcvd]
sat_m_str = _asp_strength("Saturn", "Mars", planets)
print(f"\n  [10] Saturn aspects Mars: {sat_asp_m}, asp_strength={sat_m_str}")
if sat_asp_m:
    adj = _orb_adj(3, sat_m_str)
    print(f"       _orb_adj(3, {sat_m_str}) = {adj}")
    score += adj
print(f"       Score after Saturn-Mars: {score}")

# 11. Sign dignity of Venus
from app.core.reports.loyalty import _sign_dignity
dig = _sign_dignity("Venus", vrash)
print(f"\n  [11] Venus sign dignity in {vrash}: {dig}")
if dig > 0:
    score += 2
    print(f"       +2 (sign_dignity_bonus)")
elif dig < 0:
    score += -2
    print(f"       -2 (sign_dignity_pen)")
print(f"       Score after sign dignity: {score}")

# Final clamp
final = max(0, min(25, score))
print(f"\n  FINAL SCORE (clamped 0-25): {final}")
print("=" * 65)
