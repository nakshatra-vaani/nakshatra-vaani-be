"""
Quick check: what is the ACTUAL ceiling when using the pipeline's geo pool
(user's longitude) vs the ceiling finder's Mumbai longitude?
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from datetime import date
from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.synastry_simulator import (
    _date_to_jd, _build_synthetic_chart, _run_matching_safe,
    _build_geo_pool, _extract_user_geo,
)

KUNDALI_ID = "699b73a61aab59f217e67458"

natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

# 1. Show user's actual geo
user_geo = _extract_user_geo(natal_a) or {"lat": 28.6, "lon": 77.2}
print(f"User geo from natal: {user_geo}")
print(f"Geo pool: {_build_geo_pool(user_geo)}")

# 2. Test April 25, 2003 at several hours × several geos
test_date = date(2003, 4, 25)
test_geos = [
    {"lat": 19.1, "lon": 72.9, "label": "Mumbai (ceiling finder)"},
    {"lat": 19.0, "lon": user_geo['lon'], "label": f"lat19/user_lon={user_geo['lon']}"},
    {"lat": 28.6, "lon": user_geo['lon'], "label": "Delhi/user_lat"},
    {"lat": 13.0, "lon": user_geo['lon'], "label": "Bengaluru/user_lon"},
    {"lat": 40.0, "lon": user_geo['lon'], "label": "High lat/user_lon"},
]

print(f"\n{'='*80}")
print(f"Testing {test_date} across hours 0-23 × 5 geos")
print(f"{'='*80}")

best_overall = 0
best_info = ""

for geo_info in test_geos:
    geo = {"lat": geo_info["lat"], "lon": geo_info["lon"]}
    label = geo_info["label"]
    best_for_geo = 0
    best_hour = -1
    best_verdict = ""
    
    for hour in range(24):
        jd = _date_to_jd(test_date, float(hour))
        natal_b, d9_b = _build_synthetic_chart(jd, geo)
        report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
        pct = report.get("percentage", 0)
        verdict = report.get("verdict", "?")
        rejected = (pct < 50 or "reject" in verdict.lower())
        
        if not rejected and pct > best_for_geo:
            best_for_geo = pct
            best_hour = hour
            best_verdict = verdict
            
            if pct > best_overall:
                best_overall = pct
                best_info = f"{label} h={hour} -> {pct:.1f}% ({verdict})"
    
    print(f"  {label:35s}: best={best_for_geo:.1f}% at h={best_hour} ({best_verdict})")

# 3. Also test top dates from previous scans
print(f"\n--- Also testing other known good dates ---")
other_dates = [
    (date(2003, 5, 10), "May 10 (current best)"),
    (date(2003, 4, 18), "Apr 18 (Moon-targeted)"),
    (date(1996, 1, 28), "Jan 28 1996 (different era)"),
]

for test_d, label in other_dates:
    geo_pool = _build_geo_pool(user_geo)
    best = 0
    best_h = -1
    best_g = None
    for geo in geo_pool:
        for hour in range(24):
            jd = _date_to_jd(test_d, float(hour))
            natal_b, d9_b = _build_synthetic_chart(jd, geo)
            report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
            pct = report.get("percentage", 0)
            verdict = report.get("verdict", "?")
            rejected = (pct < 50 or "reject" in verdict.lower())
            if not rejected and pct > best:
                best = pct
                best_h = hour
                best_g = geo
    print(f"  {label:35s}: best={best:.1f}% at h={best_h} geo={best_g}")

print(f"\n  BEST OVERALL (Apr 25): {best_info}")
print(f"  BEST OVERALL (Apr 25 score): {best_overall:.1f}%")
