"""
Dense ceiling scan — tests EVERY DAY across the most promising years
at 4 hours × 1 geo to find the absolute maximum.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from datetime import date, timedelta
from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.synastry_simulator import (
    _date_to_jd, _build_synthetic_chart, _run_matching_safe,
)

KUNDALI_ID = "699b73a61aab59f217e67458"
USER_DOB = date(2002, 8, 30)
NEAR_DOB_SKIP_DAYS = 60

# Promising year ranges from coarse scan
# Top hits came from 1993, 1996-1999, 2002-2003
SCAN_RANGES = [
    (date(1993, 1, 1), date(1993, 12, 31)),
    (date(1996, 1, 1), date(1999, 12, 31)),   # 4 years
    (date(2002, 6, 1), date(2003, 12, 31)),    # already-known good range
    (date(2005, 1, 1), date(2005, 12, 31)),
    (date(2008, 1, 1), date(2008, 12, 31)),
]
HOURS = [4, 10, 16, 22]  # 4 representative hours
GEO = {"lat": 28.6, "lon": 77.2}

print("=" * 70)
print("DENSE CEILING SCAN — every day × 4 hours")
print("=" * 70)

natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

t0 = time.time()
results = []
evals = 0
best_so_far = 0

for (range_start, range_end) in SCAN_RANGES:
    d = range_start
    while d <= range_end:
        if abs((d - USER_DOB).days) < NEAR_DOB_SKIP_DAYS:
            d += timedelta(days=1)
            continue
        for hour in HOURS:
            try:
                jd = _date_to_jd(d, float(hour))
                natal_b, d9_b = _build_synthetic_chart(jd, GEO)
                report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                pct = report.get("percentage", 0)
                verdict = report.get("verdict", "?")
                rejected = (verdict == "Rejected")
                evals += 1
                
                if not rejected and pct > 55:
                    layers = report.get("layers", [])
                    layer_scores = {}
                    for l in layers:
                        lname = l.get("layer", l.get("name", "?"))[:4]
                        layer_scores[lname] = l.get("score", 0)
                    results.append({
                        "date": d, "hour": hour, "pct": pct,
                        "rejected": rejected, "layers": layer_scores,
                    })
                    if pct > best_so_far:
                        best_so_far = pct
                        print(f"  NEW BEST: {d} h={hour:2d} -> {pct:.1f}% "
                              f"({' | '.join(f'{k}={v:.0f}' for k,v in layer_scores.items())})")
                elif rejected and pct > 60:
                    results.append({
                        "date": d, "hour": hour, "pct": pct,
                        "rejected": True, "layers": {},
                    })
            except Exception:
                pass
        d += timedelta(days=1)
    
    elapsed = time.time() - t0
    print(f"  Range {range_start} - {range_end}: {evals} evals, {elapsed:.1f}s, best={best_so_far:.1f}%")

# Sort and show results
results.sort(key=lambda x: (-int(not x["rejected"]), -x["pct"]))
non_rejected = [r for r in results if not r["rejected"]]

print(f"\n{'='*70}")
print(f"DENSE SCAN RESULTS")
print(f"  Evaluations: {evals}")
print(f"  Time: {time.time()-t0:.1f}s")
print(f"\n  TOP 30 non-rejected matches:")
for i, r in enumerate(non_rejected[:30]):
    layers_str = " | ".join(f"{k}={v:.0f}" for k, v in r["layers"].items())
    print(f"    {i+1:2d}. {r['date']}  h={r['hour']:2d}  match={r['pct']:.1f}%  {layers_str}")

# Analyze: what's the max ACHIEVABLE per layer across all results?
if non_rejected:
    all_layers = {}
    for r in non_rejected:
        for k, v in r.get("layers", {}).items():
            if k not in all_layers:
                all_layers[k] = []
            all_layers[k].append(v)
    
    print(f"\n  PER-LAYER MAXIMUMS (across all non-rejected matches):")
    for k, vals in sorted(all_layers.items()):
        print(f"    {k}: max={max(vals):.0f}, avg={sum(vals)/len(vals):.1f}, "
              f"min={min(vals):.0f}")

# Find the ultra-fine best: take top 5 dates, try all 24 hours × 3 geos
print(f"\n--- Ultra-fine search on top 5 dates ---")
TOP_DATES = list(set(r["date"] for r in non_rejected[:10]))[:5]
ULTRA_GEOS = [
    {"lat": 13.0, "lon": 77.6},
    {"lat": 19.1, "lon": 72.9},
    {"lat": 28.6, "lon": 77.2},
]
ultra_results = []
for d in TOP_DATES:
    for hour in range(24):
        for geo in ULTRA_GEOS:
            try:
                jd = _date_to_jd(d, float(hour))
                natal_b, d9_b = _build_synthetic_chart(jd, geo)
                report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                pct = report.get("percentage", 0)
                verdict = report.get("verdict", "?")
                rejected = (verdict == "Rejected")
                if not rejected and pct > 55:
                    layers = report.get("layers", [])
                    layer_scores = {}
                    for l in layers:
                        lname = l.get("layer", l.get("name", "?"))[:4]
                        layer_scores[lname] = l.get("score", 0)
                    ultra_results.append({
                        "date": d, "hour": hour, "pct": pct,
                        "geo_lat": geo["lat"], "layers": layer_scores,
                    })
                    evals += 1
            except Exception:
                pass

ultra_results.sort(key=lambda x: -x["pct"])
print(f"\n  TOP 10 ultra-fine results:")
for i, r in enumerate(ultra_results[:10]):
    layers_str = " | ".join(f"{k}={v:.0f}" for k, v in r["layers"].items())
    print(f"    {i+1:2d}. {r['date']}  h={r['hour']:2d}  lat={r['geo_lat']:.0f}  "
          f"match={r['pct']:.1f}%  {layers_str}")

overall_best = max([r["pct"] for r in non_rejected] + [r["pct"] for r in ultra_results]) if ultra_results else best_so_far
print(f"\n  ABSOLUTE CEILING: {overall_best:.1f}%")
print(f"{'='*70}")
