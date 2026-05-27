"""
Diagnostic script — deep-dive into why the synastry simulator scores are
low (~40-46%) when the blueprint says 90%+.

Traces:
  1. What filters fire on the synthetic chart?
  2. Layer-by-layer breakdown
  3. What's missing from the synthetic chart that a real chart has?
"""
import json, sys, os
sys.path.insert(0, '.')
os.environ.setdefault("EPHE_PATH", "ephe")

from datetime import date
from app.core.calculators.planet_calculator import calculate_planets
from app.core.calculators.derived_params import add_details
from app.core.calculators.house_calculator import calculate_houses
from app.core.charts.d9_generator import generate_d9_from_d1
from app.core.reports.matching.matching import generate_matching_report
from app.core.reports.matching.filters import run_filters
from app.core.soulmate.synastry_simulator import _build_synthetic_chart
from app.core.soulmate.ephemeris_search import _date_to_jd
from bson import ObjectId
from app.core.services import db_client

# --- Fetch Anant's real chart ---
kundali_id = "699b73a61aab59f217e67458"
natal_a = db_client.find_one("astro_kundalis", {"_id": ObjectId(kundali_id)})

# --- Build synthetic for top match: 2003-04-15, 12:00 UT, Delhi geo ---
jd = _date_to_jd(date(2003, 4, 15), 12.0)
geo = {"lat": 28.6, "lon": 77.2}

natal_b, d9_b = _build_synthetic_chart(jd, geo)

print("=== SYNTHETIC CHART B ===")
print("Planets:")
for p_name, p_data in natal_b.get("planets", {}).items():
    print(f"  {p_name:10s}  rashi={p_data.get('rashi','?'):14s}  house={p_data.get('house','?')}  nak={p_data.get('nakshatra','?')}")

print("\nHouses:")
for h, hdata in sorted(natal_b.get("houses", {}).items()):
    if isinstance(hdata, dict):
        print(f"  {h}: sign={hdata.get('sign','?')}")

print("\nStrengths:", "PRESENT" if natal_b.get("strengths") else "MISSING")
print("Karakas:", "PRESENT" if natal_b.get("karakas") else "MISSING")
print("Ashtakavarga:", "PRESENT" if natal_b.get("ashtakavarga") else "MISSING")
print("Vimshottari:", "PRESENT" if natal_b.get("vimshottari") else "MISSING")
print("Active Dasha:", "PRESENT" if natal_b.get("active_dasha") else "MISSING")

# --- Check filters ---
print("\n=== FILTER CHECK ===")
filter_result = run_filters(natal_a, natal_b)
print(f"Passed: {filter_result['passed']}")
print(f"Failed filters: {filter_result.get('failed_filters', [])}")
for fkey, fdet in filter_result.get("details", {}).items():
    print(f"  {fkey}: passed={fdet['passed']}  reason={fdet.get('reason','')}")

# --- Full matching ---
print("\n=== FULL MATCHING REPORT ===")
d9_a = None  # deliberately no D9 for A to match what simulator does
report = generate_matching_report(natal_a, natal_b, d9_a=d9_a, d9_b=d9_b)
print(f"Percentage: {report['percentage']}%")
print(f"Verdict: {report['verdict']}")
for layer in report.get("layers", []):
    print(f"  {layer.get('layer', layer.get('layer_key','?')):45s}  "
          f"score={layer.get('score',0):5.1f}  weight={layer.get('weight',0)}")

# --- Now check what happens with MORE data on synthetic chart ---
# Add ashtakavarga, vimshottari, active_dasha to synthetic
print("\n=== WHAT'S ACTUALLY COMPARED ===")

# Check Moon nakshatras (Nadi dosh check)
moon_a = natal_a.get("planets",{}).get("Moon",{})
moon_b = natal_b.get("planets",{}).get("Moon",{})
print(f"Moon A: rashi={moon_a.get('rashi')} nak={moon_a.get('nakshatra')} nak_idx={moon_a.get('nakshatra_index')}")
print(f"Moon B: rashi={moon_b.get('rashi')} nak={moon_b.get('nakshatra')} nak_idx={moon_b.get('nakshatra_index')}")

# Check Mars for manglik
mars_a = natal_a.get("planets",{}).get("Mars",{})
mars_b = natal_b.get("planets",{}).get("Mars",{})
print(f"Mars A: house={mars_a.get('house')}")
print(f"Mars B: house={mars_b.get('house')}")

# Lagna
h1_a = natal_a.get("houses",{}).get("H1",{})
h1_b = natal_b.get("houses",{}).get("H1",{})
print(f"Lagna A: {h1_a.get('sign','?')}")
print(f"Lagna B: {h1_b.get('sign','?')}")
