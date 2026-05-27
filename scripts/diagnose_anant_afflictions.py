"""
Diagnose what affliction_resolver and aspects_analyzer are doing for Anant's chart.
Shows: raw planet positions → aspects found → afflictions resolved → score deltas.
"""
import sys, os, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
logging.basicConfig(level=logging.WARNING)

from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.analysis.aspects_analyzer import find_aspects, enrich_planets_with_drishti, add_house_to_drishti
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
from app.core.analysis.affliction_resolver import (
    enrich_natal_with_afflictions,
    resolve_mars_venus, resolve_rahu_on_planet, resolve_angarak,
    resolve_ketu_on_planet, resolve_malefics_in_house, resolve_papakartari,
    resolve_combustion, resolve_weak_planet, resolve_h12_temptation,
    check_protective_aspects, check_house_protection,
    _get_house, _get_strength, _planet_in_own_or_exalt,
)

KID = "699b73a61aab59f217e67458"

print("=" * 70)
print("ANANT AFFLICTION + ASPECT DIAGNOSTIC")
print("=" * 70)

natal = _fetch_d1(KID)
d9    = _fetch_d9(KID, natal)

# ── 1. Planet overview ──────────────────────────────────────────────────────
planets = natal.get("planets", {})
houses  = natal.get("houses", {})
print("\n[1] PLANET POSITIONS")
print(f"  {'Planet':10s} {'Sign':12s} {'House':5s} {'Lon':7s} {'Str':6s} {'Own/Exalt':10s} {'Retro':5s} {'Combust':7s}")
for p in ["Sun","Moon","Mars","Mercury","Jupiter","Venus","Saturn","Rahu","Ketu"]:
    pd = planets.get(p, {})
    rashi = pd.get("rashi", "?")
    lon   = pd.get("longitude", 0)
    house = pd.get("house", "?")
    retro = pd.get("retro") or pd.get("is_retrograde")
    combust = pd.get("is_combust", False)
    # compute strength from natal
    str_val = float(((natal.get("strengths") or {}).get(p) or {}).get("strength", 0) or 0)
    own_exalt = _planet_in_own_or_exalt(p, natal)
    print(f"  {p:10s} {rashi:12s} H{str(house):4s} {lon:7.2f} {str_val:6.1f} {'YES' if own_exalt else '-':10s} {'R' if retro else '-':5s} {'C' if combust else '-':7s}")

# ── 2. Enrich with aspects (as stored in DB) ────────────────────────────────
print("\n[2] ASPECTS FOUND (sign-to-sign, stored in DB)")
stored_aspects_found = False
for p, pd in planets.items():
    recv = pd.get("drishti_received") or []
    cast = pd.get("drishti_cast") or []
    if recv or cast:
        stored_aspects_found = True
        break

if stored_aspects_found:
    print("  Aspects already stored in DB planets. Showing drishti_received:")
    for p in ["Venus","Moon","Mars","Jupiter","Saturn","Rahu","Ketu"]:
        pd = planets.get(p, {})
        recv = pd.get("drishti_received") or []
        if recv:
            aspectors = [f"{r['from_planet']}({r['angle']:.0f}°,str={r['strength']:.2f})" for r in recv]
            print(f"  {p:10s} ← {', '.join(aspectors)}")
        else:
            print(f"  {p:10s} ← (none)")
else:
    # Recompute if not stored
    print("  No stored aspects — recomputing from planet longitudes...")
    aspects = find_aspects(planets)
    planets = enrich_planets_with_drishti(planets, aspects)
    planets = add_house_to_drishti(planets, houses)
    natal["planets"] = planets
    for p in ["Venus","Moon","Mars","Jupiter","Saturn","Rahu","Ketu"]:
        pd = planets.get(p, {})
        recv = pd.get("drishti_received") or []
        if recv:
            aspectors = [f"{r['from_planet']}({r['angle']:.0f}°)" for r in recv]
            print(f"  {p:10s} ← {', '.join(aspectors)}")

# ── 3. Enrich with dignity first ──────────────────────────────────────────
enrich_natal_with_dignity(natal)

# ── 4. Affliction resolution (before it's cached) ──────────────────────────
print("\n[3] AFFLICTION RESOLUTION (per affliction type)")
print(f"  {'Affliction':30s} {'Afflicted':9s} {'Cancelled':9s} {'Multiplier':10s} Reasons")
print(f"  {'-'*30} {'-'*9} {'-'*9} {'-'*10} -------")

checks = [
    ("mars_venus",          lambda: resolve_mars_venus(natal)),
    ("rahu_on_Venus",       lambda: resolve_rahu_on_planet("Venus", natal)),
    ("rahu_on_Moon",        lambda: resolve_rahu_on_planet("Moon", natal)),
    ("rahu_on_Jupiter",     lambda: resolve_rahu_on_planet("Jupiter", natal)),
    ("rahu_on_Mars",        lambda: resolve_rahu_on_planet("Mars", natal)),
    ("angarak (Mars+Rahu)", lambda: resolve_angarak(natal)),
    ("ketu_on_Venus",       lambda: resolve_ketu_on_planet("Venus", natal)),
    ("ketu_on_Moon",        lambda: resolve_ketu_on_planet("Moon", natal)),
    ("malefics_H7",         lambda: resolve_malefics_in_house(7, natal, d9)),
    ("papakartari_H7",      lambda: resolve_papakartari(7, natal)),
    ("combust_Venus",       lambda: resolve_combustion("Venus", natal)),
    ("combust_Moon",        lambda: resolve_combustion("Moon", natal)),
    ("combust_Mars",        lambda: resolve_combustion("Mars", natal)),
    ("combust_Jupiter",     lambda: resolve_combustion("Jupiter", natal)),
    ("combust_Mercury",     lambda: resolve_combustion("Mercury", natal)),
    ("weak_Venus",          lambda: resolve_weak_planet("Venus", natal)),
    ("weak_Moon",           lambda: resolve_weak_planet("Moon", natal)),
    ("weak_Jupiter",        lambda: resolve_weak_planet("Jupiter", natal)),
    ("h12_temptation",      lambda: resolve_h12_temptation(natal)),
]

active_afflictions = []
for name, fn in checks:
    r = fn()
    afflicted   = r.get("afflicted", False)
    cancelled   = r.get("cancelled", False)
    multiplier  = r.get("multiplier", 1.0)
    reasons     = "; ".join(r.get("reasons", []))
    if afflicted:
        active_afflictions.append((name, cancelled, multiplier, reasons))
    flag = "YES" if afflicted else "-"
    canc = ("YES" if cancelled else "partial" if multiplier < 1.0 else "no") if afflicted else "-"
    mult = f"{multiplier:.2f}" if afflicted else "-"
    print(f"  {name:30s} {flag:9s} {canc:9s} {mult:10s} {reasons if afflicted else ''}")

# ── 5. Net impact summary ───────────────────────────────────────────────────
print(f"\n[4] NET IMPACT SUMMARY")
if not active_afflictions:
    print("  No active afflictions detected — neither module changes any score for Anant.")
else:
    print(f"  {len(active_afflictions)} active affliction(s) found:")
    for name, cancelled, mult, reasons in active_afflictions:
        effect = "FULLY CANCELLED (no penalty)" if cancelled else f"REDUCED to {mult:.0%} of original penalty" if mult < 1.0 else "FULL PENALTY (no mitigation)"
        print(f"  ● {name:30s} → {effect}")
        if reasons:
            print(f"    Reasons: {reasons}")

# ── 6. Protective aspects on key planets ────────────────────────────────────
print(f"\n[5] PROTECTIVE ASPECTS ON KEY PLANETS")
for p in ["Venus", "Moon", "Mars", "Jupiter"]:
    prot = check_protective_aspects(p, natal)
    print(f"  {p:10s}: {prot['protection_strength']:8s} | "
          f"Jup={prot['jupiter_protects']} Sat={prot['saturn_disciplines']} | "
          f"benefic_count={prot['benefic_count']} | protectors={prot['protectors']}")

# ── 7. H7 protection ────────────────────────────────────────────────────────
print(f"\n[6] H7 HOUSE PROTECTION (marriage house)")
h7_prot = check_house_protection(7, natal)
print(f"  Jupiter={h7_prot['jupiter_protects']} Venus={h7_prot['venus_graces']} "
      f"LordStrong={h7_prot['lord_strong']} benefics={h7_prot['benefic_aspects']} "
      f"strength={h7_prot['protection_strength']}")

# H7 occupants and lord
h7 = (natal.get("houses") or {}).get("H7", {})
print(f"  H7 sign={h7.get('sign','?')} lord={h7.get('lord','?')} occupants={h7.get('planets',[])}")

# ── 8. Compute score deltas in loyalty ──────────────────────────────────────
print(f"\n[7] LOYALTY SCORE — WITH vs WITHOUT affliction_resolver")
try:
    import copy
    import unittest.mock as mock
    from app.core.reports.loyalty import generate_loyalty_report
    import app.core.reports.loyalty as _loyalty_mod

    natal_clean = _fetch_d1(KID)
    d9_clean    = _fetch_d9(KID, natal_clean)

    # --- BASELINE: aff_mult always returns 1.0 (no cancellation at all) ---
    with mock.patch.object(_loyalty_mod, "aff_mult", return_value=1.0):
        score_without = generate_loyalty_report(copy.deepcopy(natal_clean), navamsa=d9_clean)

    # --- REAL: affliction_resolver active ---
    score_with = generate_loyalty_report(copy.deepcopy(natal_clean), navamsa=d9_clean)

    sw = score_without.get("summary", score_without)
    sc = score_with.get("summary", score_with)

    print(f"  Without: overall={sw.get('overall_score','?')}  "
          f"cheating_risk={sw.get('cheating_risk_pct','?')}  "
          f"behavioral_loyalty={sw.get('behavioral_loyalty_pct','?')}")
    print(f"  With:    overall={sc.get('overall_score','?')}  "
          f"cheating_risk={sc.get('cheating_risk_pct','?')}  "
          f"behavioral_loyalty={sc.get('behavioral_loyalty_pct','?')}")

    # Dimension-level comparison
    dims_without = sw.get("dimensions") or []
    dims_with    = sc.get("dimensions") or []
    # Guard: skip if items are strings not dicts
    if dims_without and dims_with and isinstance(dims_without[0], dict) and isinstance(dims_with[0], dict):
        print(f"\n  Dimension-level comparison:")
        print(f"  {'Dimension':35s} {'No-cancel':9s} {'With-cancel':11s} {'Delta':8s}")
        for dw, dc in zip(dims_without, dims_with):
            k = dw.get("key", "?")
            v_before = float(dw.get("score", 0) or 0)
            v_after  = float(dc.get("score", 0) or 0)
            delta    = v_after - v_before
            flag     = " ◄ CHANGED" if delta != 0 else ""
            print(f"  {k:35s} {v_before:9.1f} {v_after:11.1f} {delta:+8.1f}{flag}")

    delta_overall = float(sc.get('overall_score',0)) - float(sw.get('overall_score',0))
    delta_cheat   = float(sc.get('cheating_risk_pct',0)) - float(sw.get('cheating_risk_pct',0))
    print(f"\n  DELTA: overall={delta_overall:+.1f}  cheating_risk={delta_cheat:+.1f}")
    if delta_overall == 0 and delta_cheat == 0:
        print("  → affliction_resolver has ZERO net effect on loyalty scores for Anant")
    else:
        print("  → affliction_resolver IS changing scores for Anant (see deltas above)")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"  Could not compute loyalty delta: {e}")

# ── [8] DIGNITY RESOLVER — per-planet output ─────────────────────────────
print("\n" + "=" * 70)
print("[8] DIGNITY RESOLVER — per-planet results")
print("=" * 70)

try:
    from app.core.analysis import dignity_resolver as _dr_mod
    dr_results = natal.get("dignity_resolved", {})
    if not dr_results:
        # force-enrich (in case already enriched key is missing)
        from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
        enrich_natal_with_dignity(natal, d9_clean)
        dr_results = natal.get("dignity_resolved", {})

    PLANETS_ORDER = ["Sun","Moon","Mars","Mercury","Jupiter","Venus","Saturn","Rahu","Ketu"]
    hdr = f"  {'Planet':10s} {'Raw':20s} {'Effective':20s} {'StrMod':7s} {'NBR':5s} {'NbrStr':7s} {'Varg':5s} {'Exch':5s} {'DigB':5s} {'Retro':5s}"
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))

    active_planets = []
    for p in PLANETS_ORDER:
        d = dr_results.get(p)
        if not d:
            print(f"  {p:10s}  (no data)")
            continue
        raw   = d.get("raw_dignity", "?")
        eff   = d.get("effective_dignity", "?")
        smod  = d.get("strength_modifier", 0.0)
        is_nbr = d.get("is_nbr", False)
        nbr_s  = d.get("nbr_strength", 0)
        is_varg = d.get("is_vargottama", False)
        is_exch = d.get("is_exchange", False)
        has_dig = d.get("has_dig_bala", False)
        is_ret  = d.get("is_retro_reversed", False)

        flag = ""
        if smod != 0: flag += f"  ← mod={smod:+.1f}"
        if is_nbr:    flag += f"  NBR(s={nbr_s})"
        if is_varg:   flag += "  VARGOTTAMA"
        if is_exch:   flag += "  EXCHANGE"
        if has_dig:   flag += "  DIG_BALA"
        if is_ret:    flag += "  RETRO_REVERSED"
        if flag:
            active_planets.append(p)

        print(f"  {p:10s} {str(raw):20s} {str(eff):20s} {smod:+7.1f} {'Y' if is_nbr else 'N':5s} {nbr_s:7d} {'Y' if is_varg else 'N':5s} {'Y' if is_exch else 'N':5s} {'Y' if has_dig else 'N':5s} {'Y' if is_ret else 'N':5s}{flag}")

    # Show cancellation details for active planets
    if active_planets:
        print(f"\n  Active planets (non-zero modifier or special condition):")
        for p in active_planets:
            d = dr_results[p]
            cancels = d.get("cancellations", [])
            details = d.get("details", {})
            print(f"\n  [{p}]")
            if cancels:
                print(f"    cancellations: {cancels}")
            for dsec, dval in details.items():
                if dval:
                    print(f"    details.{dsec}: {dval}")
    else:
        print("\n  No planets with active dignity modifiers found.")
except Exception as e:
    import traceback; traceback.print_exc()
    print(f"  dignity_resolver section error: {e}")

# ── [9] DIGNITY RESOLVER IMPACT ON LOYALTY SCORES ────────────────────────
print("\n" + "=" * 70)
print("[9] DIGNITY RESOLVER — loyalty score delta")
print("=" * 70)

try:
    import unittest.mock as _mock
    import app.core.reports.loyalty as _loyalty_mod2
    import app.core.analysis.dignity_resolver as _dr_mod2

    # Make a fresh copy of natal without pre-enriched dignity
    import copy
    natal_nodgn = copy.deepcopy(natal)
    natal_nodgn.pop("dignity_resolved", None)

    # "Without dignity_resolver": patch enrich_natal_with_dignity to be a no-op
    def _noop_enrich(n, d9=None):
        pass

    with _mock.patch.object(_dr_mod2, "enrich_natal_with_dignity", side_effect=_noop_enrich):
        rw2 = _loyalty_mod2.generate_loyalty_report(natal_nodgn, navamsa=d9_clean)
    sw2 = rw2.get("summary", {})

    # "With dignity_resolver": normal run (natal already enriched)
    rc2 = _loyalty_mod2.generate_loyalty_report(natal, navamsa=d9_clean)
    sc2 = rc2.get("summary", {})

    print(f"\n  {'Metric':30s} {'No-dignity':12s} {'With-dignity':14s} {'Delta':8s}")
    print("  " + "-" * 68)
    for key in ["overall_score", "cheating_risk_pct", "loyalty_score"]:
        vw = float(sw2.get(key, 0) or 0)
        vc = float(sc2.get(key, 0) or 0)
        dlt = vc - vw
        flag = "  ◄ CHANGED" if dlt != 0 else ""
        print(f"  {key:30s} {vw:12.1f} {vc:14.1f} {dlt:+8.1f}{flag}")

    if sw2 and sc2:
        dims_w2 = sw2.get("dimensions", [])
        dims_c2 = sc2.get("dimensions", [])
        if dims_w2 and dims_c2 and isinstance(dims_w2[0], dict):
            print(f"\n  Dimension-level comparison:")
            print(f"  {'Dimension':35s} {'No-dignity':10s} {'With-dignity':14s} {'Delta':8s}")
            for dw, dc in zip(dims_w2, dims_c2):
                k  = dw.get("key", "?")
                vb = float(dw.get("score", 0) or 0)
                va = float(dc.get("score", 0) or 0)
                dl = va - vb
                flag2 = "  ◄ CHANGED" if dl != 0 else ""
                print(f"  {k:35s} {vb:10.1f} {va:14.1f} {dl:+8.1f}{flag2}")

    delta_overall2 = float(sc2.get('overall_score',0)) - float(sw2.get('overall_score',0))
    delta_cheat2   = float(sc2.get('cheating_risk_pct',0)) - float(sw2.get('cheating_risk_pct',0))
    print(f"\n  DELTA: overall={delta_overall2:+.1f}  cheating_risk={delta_cheat2:+.1f}")
    if delta_overall2 == 0 and delta_cheat2 == 0:
        print("  -> dignity_resolver has ZERO net effect on loyalty scores for Anant")
    else:
        print("  -> dignity_resolver IS changing scores for Anant (see deltas above)")
except Exception as e:
    import traceback; traceback.print_exc()
    print(f"  dignity loyalty delta error: {e}")

# ── [10] COMBINED IMPACT: neither vs both ────────────────────────────────
print("\n" + "=" * 70)
print("[10] COMBINED — neither dignity+affliction  vs  both active")
print("=" * 70)

try:
    import copy, unittest.mock as _mock2
    import app.core.reports.loyalty as _lmod
    import app.core.analysis.dignity_resolver as _drmod
    import app.core.analysis.affliction_resolver as _armod

    # "Neither" baseline: dignity is no-op + aff_mult always 1.0
    natal_bare = copy.deepcopy(natal)
    natal_bare.pop("dignity_resolved", None)

    def _noop2(n, d9=None): pass

    with _mock2.patch.object(_drmod, "enrich_natal_with_dignity", side_effect=_noop2), \
         _mock2.patch.object(_lmod,  "aff_mult", return_value=1.0):
        r_neither = _lmod.generate_loyalty_report(natal_bare, navamsa=d9_clean)
    s_neither = r_neither.get("summary", {})

    # "Both active" baseline: normal run
    r_both = _lmod.generate_loyalty_report(natal, navamsa=d9_clean)
    s_both = r_both.get("summary", {})

    print(f"\n  {'Metric':30s} {'Neither':10s} {'Both active':13s} {'Delta':8s}")
    print("  " + "-" * 65)
    for key in ["overall_score", "cheating_risk_pct", "loyalty_score"]:
        vn = float(s_neither.get(key, 0) or 0)
        vb = float(s_both.get(key, 0) or 0)
        dl = vb - vn
        flag = "  ◄" if dl != 0 else ""
        print(f"  {key:30s} {vn:10.1f} {vb:13.1f} {dl:+8.1f}{flag}")

    dims_n = s_neither.get("dimensions", [])
    dims_b = s_both.get("dimensions", [])
    if dims_n and dims_b and isinstance(dims_n[0], dict):
        print(f"\n  {'Dimension':35s} {'Neither':10s} {'Both':12s} {'Delta':8s}")
        print("  " + "-" * 70)
        for dn, db in zip(dims_n, dims_b):
            k  = dn.get("key", "?")
            vn2 = float(dn.get("score", 0) or 0)
            vb2 = float(db.get("score", 0) or 0)
            dl2 = vb2 - vn2
            flag2 = "  ◄" if dl2 != 0 else ""
            print(f"  {k:35s} {vn2:10.1f} {vb2:12.1f} {dl2:+8.1f}{flag2}")

    d_ov = float(s_both.get('overall_score',0)) - float(s_neither.get('overall_score',0))
    d_cr = float(s_both.get('cheating_risk_pct',0)) - float(s_neither.get('cheating_risk_pct',0))
    print(f"\n  COMBINED DELTA: overall={d_ov:+.1f}  cheating_risk={d_cr:+.1f}")
except Exception as e:
    import traceback; traceback.print_exc()
    print(f"  combined delta error: {e}")

print("\n" + "=" * 70)
print("DONE")
