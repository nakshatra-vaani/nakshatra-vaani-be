"""
Precise factor diagnostic — matches brute force scoring conditions.
Fixes: calls _ensure_current_mahadasha() like the actual pipeline.
"""
import sys, os, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.WARNING)

from datetime import date
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import (
    _build_synthetic_chart, _run_matching_safe, _ensure_current_mahadasha
)
from app.core.soulmate.ephemeris_search import _date_to_jd

kid = "699b73a61aab59f217e67458"
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)
if "active_dasha" not in natal:
    natal["active_dasha"] = extract_active_dasha(natal)

# CRITICAL: match what brute force does
_ensure_current_mahadasha(natal)

print("=== USER CHART DASHA DATA ===")
vim = natal.get("vimshottari", {})
cm = vim.get("current_mahadasha", {})
print(f"  current_mahadasha: {cm}")
print(f"  active_dasha: {natal.get('active_dasha', {})}")

# Check user D9 Rahu/Ketu
d9_planets = d9.get("planets", {}) if d9 else {}
d9_rahu = d9_planets.get("Rahu", {})
d9_ketu = d9_planets.get("Ketu", {})
print(f"  D9 Rahu: {d9_rahu}")
print(f"  D9 Ketu: {d9_ketu}")

# Top candidate: 2005-04-25 hour=11
test_date = date(2005, 4, 25)
test_hour = 11.0
test_geo = {"lat": 27.5, "lon": 77.67}

jd = _date_to_jd(test_date, test_hour)
nb, d9b = _build_synthetic_chart(jd, test_geo)

print("\n=== SYNTHETIC CHART DASHA DATA ===")
vim_b = nb.get("vimshottari", {})
cm_b = vim_b.get("current_mahadasha", {})
print(f"  current_mahadasha: {cm_b}")
print(f"  active_dasha: {nb.get('active_dasha', {})}")

# Check synthetic D9 Rahu/Ketu
d9b_planets = d9b.get("planets", {}) if d9b else {}
d9b_rahu = d9b_planets.get("Rahu", {})
d9b_ketu = d9b_planets.get("Ketu", {})
print(f"  D9 Rahu: {d9b_rahu}")
print(f"  D9 Ketu: {d9b_ketu}")

# Check full D9 structure
print(f"\n=== SYNTHETIC D9 STRUCTURE ===")
if d9b:
    print(f"  Keys: {list(d9b.keys())}")
    if "houses" in d9b:
        print(f"  Houses keys: {list(d9b['houses'].keys())[:5]}...")
    else:
        print(f"  NO HOUSES in D9!")
    if "planets" in d9b:
        for pname, pdata in d9b["planets"].items():
            if isinstance(pdata, dict):
                print(f"    {pname}: sign={pdata.get('sign','?')} rashi={pdata.get('rashi','?')} house={pdata.get('house','?')}")
else:
    print("  D9 is EMPTY!")

# Now run matching with properly prepared data
mr = _run_matching_safe(natal, nb, d9, d9b)
overall_pct = mr.get("percentage", 0)
verdict = mr.get("verdict", "?")

print(f"\n{'='*80}")
print(f"DATE: {test_date}  HOUR: {test_hour}  GEO: {test_geo}")
print(f"OVERALL: {overall_pct}%  VERDICT: {verdict}")
print(f"{'='*80}")

# Show all layers with factors
for layer in mr.get("layers", []):
    lname = layer.get("layer", "?")
    lkey = layer.get("layer_key", "?")
    lpct = layer.get("percentage", 0)
    lweight = layer.get("weight", 0)
    status = "WEAK" if lpct < 60 else ("OK" if lpct < 75 else "STRONG")
    
    print(f"\n--- {lname} ({lkey}) --- {lpct}%  Weight: {lweight}  [{status}]")
    
    for f in layer.get("factors", []):
        fname = f.get("name", "?")
        fscore = f.get("score", 0)
        fmax = f.get("max", 0)
        fpct = round(fscore/fmax*100, 1) if fmax > 0 else 0
        detail = f.get("detail", "")
        flag = " **GAP**" if fpct < 40 else (" *low*" if fpct < 60 else "")
        print(f"  {fname:45s} {fscore:5.1f}/{fmax:4.0f} ({fpct:5.1f}%){flag}")
        if detail and fpct < 50:
            dstr = str(detail)[:120]
            print(f"    -> {dstr}")
