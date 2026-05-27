"""
Diagnose per-factor scoring for Anant's top match candidate.
Shows exactly which factors drag down each weak layer.
"""
import sys, os, logging, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.WARNING)

from datetime import date
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import _build_synthetic_chart, _run_matching_safe
from app.core.soulmate.ephemeris_search import _date_to_jd

kid = "699b73a61aab59f217e67458"
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)
if "active_dasha" not in natal:
    natal["active_dasha"] = extract_active_dasha(natal)

# Top candidate: 2005-04-25 hour=11 (brute force #1 at ~64%)
test_date = date(2005, 4, 25)
test_hour = 11.0
test_geo = {"lat": 27.5, "lon": 77.67}

jd = _date_to_jd(test_date, test_hour)
nb, d9b = _build_synthetic_chart(jd, test_geo)
mr = _run_matching_safe(natal, nb, d9, d9b)

overall_pct = mr.get("percentage", 0)
verdict = mr.get("verdict", "?")
print(f"\n{'='*80}")
print(f"DATE: {test_date}  HOUR: {test_hour}  GEO: {test_geo}")
print(f"OVERALL: {overall_pct}%  VERDICT: {verdict}")
print(f"{'='*80}")

# Show all layers with full factor detail
for layer in mr.get("layers", []):
    lname = layer.get("layer", "?")
    lkey = layer.get("layer_key", "?")
    lscore = layer.get("score", 0)
    lmax = layer.get("max_score", 100)
    lpct = layer.get("percentage", 0)
    lweight = layer.get("weight", 0)
    
    status = "WEAK" if lpct < 60 else ("OK" if lpct < 75 else "STRONG")
    
    print(f"\n--- {lname} (key={lkey}) --- Score: {lscore}/{lmax} = {lpct}%  Weight: {lweight}  [{status}]")
    
    for f in layer.get("factors", []):
        fname = f.get("name", "?")
        fscore = f.get("score", 0)
        fmax = f.get("max", 0)
        fpct = round(fscore/fmax*100, 1) if fmax > 0 else 0
        detail = f.get("detail", "")
        
        flag = " **GAP**" if fpct < 40 else (" *low*" if fpct < 60 else "")
        print(f"  {fname:45s} {fscore:5.1f}/{fmax:4.0f} ({fpct:5.1f}%){flag}")
        if detail and fpct < 60:
            # Truncate detail for readability
            dstr = str(detail)
            if len(dstr) > 120:
                dstr = dstr[:120] + "..."
            print(f"    -> {dstr}")

# Also check a different date (brute force #2) for comparison
print(f"\n\n{'='*80}")
print("COMPARISON: Second best date (2007-12-20 hour=19)")
print(f"{'='*80}")

test2_date = date(2007, 12, 20)
test2_hour = 19.0
jd2 = _date_to_jd(test2_date, test2_hour)
nb2, d9b2 = _build_synthetic_chart(jd2, test_geo)
mr2 = _run_matching_safe(natal, nb2, d9, d9b2)

overall_pct2 = mr2.get("percentage", 0)
print(f"OVERALL: {overall_pct2}%  VERDICT: {mr2.get('verdict', '?')}")

for layer in mr2.get("layers", []):
    lname = layer.get("layer", "?")
    lpct = layer.get("percentage", 0)
    status = "WEAK" if lpct < 60 else ("OK" if lpct < 75 else "STRONG")
    print(f"\n--- {lname} --- {lpct}% [{status}]")
    
    for f in layer.get("factors", []):
        fname = f.get("name", "?")
        fscore = f.get("score", 0)
        fmax = f.get("max", 0)
        fpct = round(fscore/fmax*100, 1) if fmax > 0 else 0
        flag = " **GAP**" if fpct < 40 else (" *low*" if fpct < 60 else "")
        if flag:  # Only show weak factors in comparison
            print(f"  {fname:45s} {fscore:5.1f}/{fmax:4.0f} ({fpct:5.1f}%){flag}")

# Check: how many distinct score values exist across ASC changes?
print(f"\n\n{'='*80}")
print("ASC SIGN ANALYSIS: Score by ASC sign for 2005-04-25")
print(f"{'='*80}")

from collections import defaultdict
asc_scores = defaultdict(list)
for h in range(24):
    jd_h = _date_to_jd(test_date, float(h))
    nb_h, d9b_h = _build_synthetic_chart(jd_h, test_geo)
    mr_h = _run_matching_safe(natal, nb_h, d9, d9b_h)
    pct_h = mr_h.get("percentage", 0)
    rej_h = "reject" in mr_h.get("verdict", "").lower()
    
    # Get ASC sign from synthetic chart
    asc_sign = "?"
    planets = nb_h.get("planets", {})
    if "ascendant" in planets:
        asc_sign = planets["ascendant"].get("sign", "?")
    elif "Ascendant" in planets:
        asc_sign = planets["Ascendant"].get("sign", "?")
    
    rej_str = " [REJECTED]" if rej_h else ""
    asc_scores[asc_sign].append((h, pct_h, rej_str))

for sign, entries in sorted(asc_scores.items(), key=lambda x: -max(e[1] for e in x[1])):
    hours = ", ".join(f"h{e[0]}={e[1]}%{e[2]}" for e in entries)
    best = max(e[1] for e in entries)
    print(f"  ASC={sign:12s} best={best:5.1f}%  ({hours})")

# Theoretical ceiling: what's the maximum possible per layer?
print(f"\n\n{'='*80}")
print("BEST LAYER SCORES EVER SEEN (across all 24 hours)")
print(f"{'='*80}")
best_layer_scores = {}
for h in range(24):
    jd_h = _date_to_jd(test_date, float(h))
    nb_h, d9b_h = _build_synthetic_chart(jd_h, test_geo)
    mr_h = _run_matching_safe(natal, nb_h, d9, d9b_h)
    rej_h = "reject" in mr_h.get("verdict", "").lower()
    if rej_h:
        continue
    for layer in mr_h.get("layers", []):
        lname = layer.get("layer", "?")
        lpct = layer.get("percentage", 0)
        if lname not in best_layer_scores or lpct > best_layer_scores[lname][0]:
            best_layer_scores[lname] = (lpct, h)

for lname, (best_pct, best_h) in sorted(best_layer_scores.items(), key=lambda x: -x[1][0]):
    print(f"  {lname:25s} best={best_pct}%  (hour={best_h})")
