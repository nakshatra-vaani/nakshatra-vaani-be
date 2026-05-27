"""
Brute-force ceiling finder: tests a wide grid of dates × hours across the
full 16-year partner range to find the ABSOLUTE BEST matching % achievable
for the user's chart.  Bypasses all blueprint/ephemeris search logic.

Strategy:
  Phase 1 — Coarse scan: 1 date per month × 6 hours × 1 geo  (~1200 evals)
  Phase 2 — Fine scan:   top 20 months → every 5 days × 12 hours × 3 geos (~2000 evals)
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
NEAR_DOB_SKIP_DAYS = 60  # skip dates within 60 days of user DOB

# Phase 1: coarse grid
START_YEAR, END_YEAR = 1992, 2009
COARSE_HOURS = [2, 6, 10, 14, 18, 22]
GEO_BASE = {"lat": 28.6, "lon": 77.2}  # Delhi

# Phase 2: fine grid
FINE_GEOS = [
    {"lat": 13.0, "lon": 77.6},   # south
    {"lat": 28.6, "lon": 77.2},   # north
    {"lat": 19.1, "lon": 72.9},   # mid
]
FINE_HOURS = list(range(0, 24, 2))  # every 2 hours

print("=" * 70)
print("BRUTE-FORCE MATCHING CEILING FINDER")
print("=" * 70)

# Load user chart
natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

# ── Phase 1: Coarse scan ──
print("\n--- Phase 1: Coarse scan (monthly × 6 hours) ---")
t0 = time.time()
coarse_results = []
evals = 0

for year in range(START_YEAR, END_YEAR):
    for month in range(1, 13):
        sim_date = date(year, month, 15)  # mid-month
        if abs((sim_date - USER_DOB).days) < NEAR_DOB_SKIP_DAYS:
            continue
        for hour in COARSE_HOURS:
            try:
                jd = _date_to_jd(sim_date, float(hour))
                natal_b, d9_b = _build_synthetic_chart(jd, GEO_BASE)
                report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                pct = report.get("percentage", 0)
                verdict = report.get("verdict", "?")
                rejected = (verdict == "Rejected")
                coarse_results.append({
                    "date": sim_date, "hour": hour, "pct": pct,
                    "rejected": rejected, "verdict": verdict,
                })
                evals += 1
            except Exception as e:
                pass

        # Progress every 2 years
    if year % 2 == 0:
        elapsed = time.time() - t0
        print(f"  Year {year}: {evals} evals, {elapsed:.1f}s elapsed")

coarse_results.sort(key=lambda x: (-int(not x["rejected"]), -x["pct"]))
print(f"\n  Phase 1 complete: {evals} evaluations in {time.time()-t0:.1f}s")

# Show top 20 results
print("\n  TOP 20 (Phase 1):")
for i, r in enumerate(coarse_results[:20]):
    flag = " [REJECTED]" if r["rejected"] else ""
    print(f"    {i+1:2d}. {r['date']}  hour={r['hour']:2d}  matching={r['pct']:.1f}%{flag}")

# Identify top months for fine scan
best_months = set()
for r in coarse_results[:40]:  # top 40 results
    if not r["rejected"]:
        best_months.add((r["date"].year, r["date"].month))
best_months = sorted(best_months)[:20]  # cap at 20

print(f"\n  Selected {len(best_months)} months for Phase 2 fine scan")

# ── Phase 2: Fine scan ──
print("\n--- Phase 2: Fine scan (5-day × 12 hours × 3 geos) ---")
t1 = time.time()
fine_results = []
evals2 = 0

for (year, month) in best_months:
    for day_offset in range(0, 28, 5):  # every 5 days
        try:
            sim_date = date(year, month, 1) + timedelta(days=day_offset)
        except ValueError:
            continue
        if abs((sim_date - USER_DOB).days) < NEAR_DOB_SKIP_DAYS:
            continue
        for geo in FINE_GEOS:
            for hour in FINE_HOURS:
                try:
                    jd = _date_to_jd(sim_date, float(hour))
                    natal_b, d9_b = _build_synthetic_chart(jd, geo)
                    report = _run_matching_safe(natal_a, natal_b, d9_a, d9_b)
                    pct = report.get("percentage", 0)
                    verdict = report.get("verdict", "?")
                    rejected = (verdict == "Rejected")
                    layers = report.get("layers", [])
                    layer_scores = {}
                    for l in layers:
                        lname = l.get("layer", l.get("name", "?"))
                        layer_scores[lname] = l.get("score", 0)
                    fine_results.append({
                        "date": sim_date, "hour": hour, "pct": pct,
                        "rejected": rejected, "geo_lat": geo["lat"],
                        "layers": layer_scores, "verdict": verdict,
                    })
                    evals2 += 1
                except Exception:
                    pass
    elapsed2 = time.time() - t1
    print(f"  Month {year}-{month:02d}: {evals2} evals, {elapsed2:.1f}s")

fine_results.sort(key=lambda x: (-int(not x["rejected"]), -x["pct"]))
print(f"\n  Phase 2 complete: {evals2} evaluations in {time.time()-t1:.1f}s")

# Show top 20 fine results
print("\n  TOP 20 (Phase 2 — Fine scan):")
for i, r in enumerate(fine_results[:20]):
    flag = " [REJECTED]" if r["rejected"] else ""
    layers_str = " | ".join(f"{k[:4]}={v:.0f}" for k, v in r["layers"].items())
    print(f"    {i+1:2d}. {r['date']}  h={r['hour']:2d}  lat={r['geo_lat']:.0f}  "
          f"match={r['pct']:.1f}%{flag}")
    if r["layers"]:
        print(f"        {layers_str}")

# Also show best rejected score
best_rejected = [r for r in fine_results if r["rejected"]]
if best_rejected:
    r = best_rejected[0]
    print(f"\n  BEST REJECTED: {r['date']} h={r['hour']} lat={r['geo_lat']:.0f} "
          f"match={r['pct']:.1f}%")

# Overall statistics
all_results = coarse_results + fine_results
non_rejected = [r for r in all_results if not r["rejected"]]
rejected_all = [r for r in all_results if r["rejected"]]

print(f"\n{'='*70}")
print(f"OVERALL STATISTICS:")
print(f"  Total evaluations: {evals + evals2}")
print(f"  Non-rejected: best={non_rejected[0]['pct']:.1f}%, "
      f"avg={sum(r['pct'] for r in non_rejected)/len(non_rejected):.1f}% "
      f"(n={len(non_rejected)})")
if rejected_all:
    print(f"  Rejected:     best={rejected_all[0]['pct']:.1f}%, "
          f"avg={sum(r['pct'] for r in rejected_all)/len(rejected_all):.1f}% "
          f"(n={len(rejected_all)})")
print(f"\n  EMPIRICAL CEILING (non-rejected): {non_rejected[0]['pct']:.1f}%")
print(f"{'='*70}")
