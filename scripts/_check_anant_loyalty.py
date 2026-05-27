"""Direct loyalty score check for Anant's chart."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.reports.loyalty import generate_loyalty_report

KID = "699b73a61aab59f217e67458"
natal = _fetch_d1(KID)
d9 = _fetch_d9(KID, natal)

r = generate_loyalty_report(natal, navamsa=d9)
s = r["summary"]

print("=" * 65)
print("  ANANT LOYALTY REPORT  (direct scorer)")
print("=" * 65)
print(f"  OVERALL SCORE:    {s['overall_score']}")
print(f"  CHEATING RISK:    {s['cheating_risk_pct']}%")
print(f"  LABEL:            {s.get('label', s.get('loyalty_label', '?'))}")
print(f"  BEHAVIORAL:       {s.get('behavioral_loyalty_pct', '?')}%")
print(f"  JUP/SAT DOMINANT: {s.get('jup_sat_dominant', '?')}")
print("=" * 65)

dims = s["dimensions"]
print(f"\n  {'DIMENSION':32s} {'SCORE':>7s}  {'PCT':>5s}  LABEL")
print("  " + "-" * 60)
for k, v in dims.items():
    print(f"  {k:32s} {v['score']:3d}/{v['max']}  {v['pct']:5.1f}%  {v['label']}")

adj = s.get("adjustments", {})
if adj:
    print(f"\n  {'ADJUSTMENT':32s} {'POINTS':>7s}")
    print("  " + "-" * 40)
    for k, v in adj.items():
        pts = v.get("points", 0)
        avail = v.get("available", True)
        print(f"  {k:32s} {pts:+7d}  {'(available)' if avail else '(N/A)'}")

det = r["details"]
print("\n" + "=" * 65)
print("  DIMENSION DETAILS")
print("=" * 65)
for dim_key in ["emotional_loyalty", "romantic_loyalty", "commitment_stability",
                "temptation_resistance", "moral_dharma"]:
    d = det.get(dim_key, {})
    print(f"\n--- {dim_key} ---")
    for fk, fv in sorted(d.items()):
        if fk == "score":
            continue
        print(f"    {fk:35s} {fv}")

# D9 and DK details
print("\n--- navamsa_adjustment ---")
na = s.get("adjustments", {}).get("navamsa", {})
for k2, v2 in sorted(na.items()):
    print(f"    {k2:35s} {v2}")

print("\n--- darakaraka_adjustment ---")
da = s.get("adjustments", {}).get("darakaraka", {})
for k2, v2 in sorted(da.items()):
    print(f"    {k2:35s} {v2}")

# Context note if present
cn = s.get("context_note")
if cn:
    print(f"\n  CONTEXT NOTE: {cn}")

print("\n" + "=" * 65)
print("  DONE")
