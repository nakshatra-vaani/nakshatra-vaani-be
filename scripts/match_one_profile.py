"""Quick one-off: match best soulmate profile against Anant's kundali."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import _build_synthetic_chart
from app.core.reports.matching import generate_matching_report
from app.core.calculators.time_converter import to_julian_day

# ── Anant's kundali ──
ANANT_ID = "699b73a61aab59f217e67458"
natal_a = _fetch_d1(ANANT_ID)
d9_a = _fetch_d9(ANANT_ID, natal_a)
if "active_dasha" not in natal_a:
    natal_a["active_dasha"] = extract_active_dasha(natal_a)

meta = natal_a.get("meta", {})
print(f"User: {meta.get('name','?')}  DOB: {meta.get('dob','?')}  TOB: {meta.get('tob','?')}")
moon_a = natal_a.get("planets", {}).get("Moon", {})
print(f"Moon: {moon_a.get('rashi','?')}  Lagna: {natal_a.get('lagna',{}).get('sign','?')}")

# ── Best soulmate profile (from last pipeline run) ──
profile_dob = "2007-12-21"
profile_tob = "00:30"
profile_lat = 27.50
profile_lon = 77.67
profile_city = "Noida"

print(f"\nPartner Profile:")
print(f"  DOB:  {profile_dob}")
print(f"  TOB:  {profile_tob}")
print(f"  City: {profile_city}  (lat={profile_lat}, lon={profile_lon})")

# ── Build synthetic chart from exact profile params ──
geo = {"lat": profile_lat, "lon": profile_lon, "timezone_offset": 5.5}
jd, _ = to_julian_day(profile_dob, profile_tob, geo)
natal_b, d9_b = _build_synthetic_chart(jd, {"lat": profile_lat, "lon": profile_lon})

moon_b = natal_b.get("planets", {}).get("Moon", {})
h1 = natal_b.get("houses", {}).get("H1", {})
print(f"  Moon: {moon_b.get('rashi','?')}  Lagna: {h1.get('sign','?')}")

karakas_b = natal_b.get("karakas", {})
ak_b = karakas_b.get("Atmakaraka", {}).get("planet", "?")
dk_b = karakas_b.get("Darakaraka", {}).get("planet", "?")
print(f"  AK: {ak_b}  DK: {dk_b}")
print(f"  Strengths computed: {bool(natal_b.get('strengths'))}")
print(f"  Vimshottari: {bool(natal_b.get('vimshottari'))}")

# ── Run REAL matching engine ──
report = generate_matching_report(
    natal_a, natal_b,
    d9_a=d9_a, d9_b=d9_b,
    selected_filters=["nadi", "manglik", "bhakut"],
)

print(f"\n{'='*60}")
print(f"  MATCHING RESULT")
print(f"{'='*60}")
print(f"  Score:   {report['percentage']}%")
print(f"  Verdict: {report['verdict']}")

print(f"\n  Layer Breakdown:")
for layer in report.get("layers", []):
    name = layer.get("layer", layer.get("layer_key", "?"))
    score = layer.get("score", 0)
    weight = layer.get("weight", 0)
    pct = layer.get("percentage", 0)
    print(f"    {name:42s}  {score:5.1f}/100  (weight={weight}%)")

# Show top factors per layer
print(f"\n  Top Factors (per layer):")
for layer in report.get("layers", []):
    lname = layer.get("layer", layer.get("layer_key", "?"))
    factors = layer.get("factors", [])
    if factors:
        print(f"\n    {lname}:")
        for fac in factors:
            fname = fac.get("name", "?")
            fscore = fac.get("score", 0)
            fmax = fac.get("max", 0)
            detail = fac.get("detail", "")
            print(f"      {fname:38s}  {fscore:5.1f}/{fmax:<5.1f}  {detail[:80]}")

# Filters
filters = report.get("filters", {})
print(f"\n  Filters passed: {filters.get('passed', '?')}")
for f in filters.get("results", []):
    status = "PASS" if f.get("passed") else "FAIL"
    print(f"    {f.get('filter','?'):20s}: {status}  {f.get('detail','')}")

print(f"\n{'='*60}")
