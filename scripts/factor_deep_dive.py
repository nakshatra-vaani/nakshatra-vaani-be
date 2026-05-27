"""
Detailed per-factor breakdown of the top simulated match.
Computes the full synastry matching report and prints each layer's
individual factor scores.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.synastry_simulator import (
    _date_to_jd, _build_synthetic_chart,
)
from app.core.reports.matching.matching import generate_matching_report

KUNDALI_ID = "699b73a61aab59f217e67458"

# Best match from ceiling finder: 2003-04-25, hour=11, lat=19.1, lon=72.9 (Mumbai)
SIM_DATE_STR = "2003-04-25"
SIM_HOUR = 11.0
SIM_GEO = {"lat": 19.1, "lon": 72.9}

print("=" * 70)
print("FACTOR DEEP DIVE — TOP MATCH")
print(f"Date={SIM_DATE_STR}, Hour={SIM_HOUR} UT, Geo=({SIM_GEO['lat']}, {SIM_GEO['lon']})")
print("=" * 70)

# 1. User's chart
natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

# 2. Synthetic partner chart
from datetime import date
sim_date = date.fromisoformat(SIM_DATE_STR)
jd = _date_to_jd(sim_date, SIM_HOUR)
natal_b, d9_b = _build_synthetic_chart(jd, SIM_GEO)

# Print key planets of both charts
print("\n--- Chart B (synthetic partner) ---")
planets_b = natal_b.get("planets", {})
for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
    pdata = planets_b.get(p, {})
    print(f"  {p:10s}: {pdata.get('rashi', '?'):15s} {pdata.get('longitude', 0):7.2f}°  "
          f"nak={pdata.get('nakshatra_name', '?')}")
print(f"  Lagna     : {natal_b.get('lagna', {}).get('sign', '?')}")

print("\n--- Chart A (user) ---")
planets_a = natal_a.get("planets", {})
for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
    pdata = planets_a.get(p, {})
    print(f"  {p:10s}: {pdata.get('rashi', '?'):15s} {pdata.get('longitude', 0):7.2f}°  "
          f"nak={pdata.get('nakshatra_name', '?')}")

# 3. Run full matching
print("\n--- Running 7-layer matching ---")
report = generate_matching_report(natal_a, natal_b, d9_a=d9_a, d9_b=d9_b)

# 4. Print layer summaries
layers = report.get("layers", [])
total_pct = report.get("percentage", 0)
verdict = report.get("verdict", "?")

print(f"\n  Overall Matching: {total_pct:.1f}% — {verdict}")
print()

for layer in layers:
    layer_name = layer.get("layer", layer.get("name", "?"))
    layer_score = layer.get("score", 0)
    layer_weight = layer.get("weight", 0)
    layer_max = layer.get("max_score", 100)
    factors = layer.get("factors", [])
    
    print(f"  {'─' * 60}")
    print(f"  {layer_name} — {layer_score:.1f}/100 (weight={layer_weight:.0f}%)")
    print(f"  {'─' * 60}")
    
    for f in factors:
        f_name = f.get("name", "?")
        f_score = f.get("score", 0)
        f_max = f.get("max_score", 0)
        pct = (f_score / f_max * 100) if f_max > 0 else 0
        bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        print(f"    {f_name:40s}: {f_score:5.1f}/{f_max:5.1f} ({pct:4.0f}%) {bar}")
        
        # Show factor details if available
        details = f.get("details", [])
        if details and isinstance(details, list):
            for d in details[:3]:
                if isinstance(d, str):
                    print(f"      -> {d}")

print("\n" + "=" * 70)
print("DONE")
print("=" * 70)
