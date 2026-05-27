"""Quick check: do the 7 new conditions fire for Anant's chart?"""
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
print(f"OVERALL: {s['overall_score']}  cheating_risk: {s['cheating_risk_pct']}%")
print()

dims = s["dimensions"]
for k, v in dims.items():
    print(f"  {k:30s}  score={v['score']:3d}/{v['max']}  pct={v['pct']}%  {v['label']}")

det = r["details"]
print("\n=== COMMITMENT FLAGS ===")
cm = det["commitment_stability"]
for k in ["h7_lord", "h7_lord_exalted", "h7_lord_own", "h7_lord_strong",
          "h7_lord_afflicted", "ketu_own_dusthana", "saturn_kendra_trine"]:
    print(f"  {k}: {cm.get(k)}")

print("\n=== TEMPTATION FLAGS ===")
tr = det["temptation_resistance"]
for k in ["jupiter_strong", "saturn_strong", "jup_sat_synergy",
          "jup_dusthana_purify", "rahu_ketu_good_axis"]:
    print(f"  {k}: {tr.get(k)}")

print("\n=== DHARMA FLAGS ===")
md = det["moral_dharma"]
for k in ["jupiter_strong", "sun_own_exalt", "gajakesari",
          "jup_aspects_venus", "jup_aspects_moon"]:
    print(f"  {k}: {md.get(k)}")

print("\n=== D9 + DK ===")
print(f"  d9_points: {s.get('d9_adjustment', r.get('d9_adjustment', {}).get('points', '?'))}")
print(f"  dk_points: {s.get('dk_adjustment', r.get('dk_adjustment', {}).get('points', '?'))}")
d9a = r.get("d9_adjustment") or r.get("summary", {}).get("d9_adjustment") or {}
dka = r.get("dk_adjustment") or r.get("summary", {}).get("dk_adjustment") or {}
# Try to find them in details
for k, v in r.items():
    if "d9" in str(k).lower() or "dk" in str(k).lower() or "dara" in str(k).lower():
        if isinstance(v, dict) and "points" in v:
            print(f"  {k}: points={v['points']}")
