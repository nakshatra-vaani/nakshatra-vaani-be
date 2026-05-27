"""
Test the full-range refiner with Moon nakshatra pre-filtering.
"""
import sys, os, logging, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import (
    _ensure_current_mahadasha, _extract_layers_summary,
    _build_synthetic_chart, _run_matching_safe,
)
from app.core.soulmate.ephemeris_search import _date_to_jd
from app.core.soulmate.match_refiner import (
    refine_top_matches, refinement_stats, _analyse_weaknesses,
)

# ── Load Anant's chart ───────────────────────────────────────────
kid = "699b73a61aab59f217e67458"
print(f"\n{'='*70}")
print(f"Loading chart for {kid}...")
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)
if "active_dasha" not in natal:
    natal["active_dasha"] = extract_active_dasha(natal)
_ensure_current_mahadasha(natal)
print("Chart loaded.")

# ── Build fake top candidates (simulate what brute force produces) ─
# We need at least the top 3 with matching_layers_summary
from datetime import date
test_candidates_raw = [
    (date(2005, 4, 25), 11, {"lat": 27.5, "lon": 77.67}),  # ~62%
    (date(2007, 12, 20), 19, {"lat": 27.5, "lon": 77.67}),  # ~62%
    (date(2008, 10, 11),  0, {"lat": 27.5, "lon": 77.67}),  # ~60%
]

print(f"\nBuilding {len(test_candidates_raw)} candidate charts...")
simulated = []
for d, h, g in test_candidates_raw:
    jd = _date_to_jd(d, float(h))
    nb, d9b = _build_synthetic_chart(jd, g)
    mr = _run_matching_safe(natal, nb, d9, d9b)
    pct = float(mr.get("percentage", 0))
    layers = _extract_layers_summary(mr)
    rej = "reject" in mr.get("verdict", "").lower()
    
    sim_entry = {
        "representative_date": str(d),
        "birth_hour_utc": h,
        "sim_geo": g,
        "matching_score": round(pct, 1),
        "blueprint_score": 85.0,
        "combined_score": round(pct * 0.9 + 85 * 0.1, 1),
        "matching_rejected": rej,
        "matching_verdict": mr.get("verdict", "?"),
        "matching_layers_summary": layers,
        "dob_window": {"start_date": str(d), "end_date": str(d)},
        "planet_signs": {},
    }
    simulated.append(sim_entry)
    
    layer_str = " | ".join(
        f"{l.get('layer_key','?')[:4]}={l.get('percentage',0):.0f}"
        for l in layers
    )
    print(f"  #{len(simulated)}: {d} h={h} => {pct:.1f}% [{layer_str}]")

# Sort desc by matching_score
simulated.sort(key=lambda x: -x["matching_score"])

# Show weakness analysis for top candidate
print(f"\n{'='*70}")
print("WEAKNESS ANALYSIS (top candidate)")
print(f"{'='*70}")
weakness = _analyse_weaknesses(simulated[0]["matching_layers_summary"])
print(f"  Strategy: {weakness['strategy']}")
print(f"  Potential gain: +{weakness['total_potential_gain']}%")
print(f"    hour-tunable: +{weakness['hour_gain']}%")
print(f"    date-tunable: +{weakness['date_gain']}%")
print(f"    fixed (locked): {weakness['fixed_loss']}%")
for wl in weakness["weak_layers"]:
    print(f"\n  Layer '{wl['layer_key']}' (score={wl['score']}, w={wl['weight']}, gap={wl['gap']})")
    for wf in wl["weak_factors"][:3]:
        print(f"    {wf['name']}: {wf['score']}/{wf['max']} ({wf['pct']*100:.0f}%) "
              f"[{wf['tunability']}] potential +{wf['potential_gain']}")

# ── Run the refiner (full-range search) ──────────────────────────
print(f"\n{'='*70}")
print("RUNNING FULL-RANGE REFINER")
print(f"{'='*70}")
t0 = time.time()

refined = refine_top_matches(
    natal, d9,
    simulated,
    blueprint={"overall_score": 85, "user_mahadasha_lord": "Rahu"},
    user_dob="2002-08-30",
    user_geo={"lat": 27.5, "lon": 77.67},
)

elapsed = time.time() - t0
stats = refinement_stats(simulated, refined)
print(f"\nCompleted in {elapsed:.1f}s")
print(f"Stats: {stats}")

# ── Compare before/after ─────────────────────────────────────────
print(f"\n{'='*70}")
print("BEFORE / AFTER COMPARISON")
print(f"{'='*70}")
for i, (orig, ref) in enumerate(zip(simulated, refined)):
    o_score = orig.get("matching_score", 0)
    r_score = ref.get("matching_score", 0)
    source = ref.get("source", "original")
    delta = r_score - o_score
    print(f"\n  Candidate #{i+1}:")
    print(f"    Before: {o_score:.1f}% ({orig.get('representative_date')} h={orig.get('birth_hour_utc')})")
    print(f"    After:  {r_score:.1f}% ({ref.get('representative_date')} h={ref.get('birth_hour_utc')}) [{source}]")
    
    if delta > 0:
        print(f"    >>> IMPROVED by +{delta:.1f}% <<<")
        # Show per-layer comparison
        orig_layers = {l.get("layer_key"): l for l in orig.get("matching_layers_summary", [])}
        ref_layers = {l.get("layer_key"): l for l in ref.get("matching_layers_summary", [])}
        for key in orig_layers:
            op = float(orig_layers[key].get("percentage", 0))
            rp = float(ref_layers.get(key, {}).get("percentage", 0))
            dp = rp - op
            marker = " (+)" if dp > 2 else (" (-)" if dp < -2 else "")
            print(f"      {key:12s} {op:5.1f} -> {rp:5.1f} ({dp:+.1f}){marker}")
    elif delta == 0:
        print(f"    (no change)")
    else:
        print(f"    (different candidate, delta={delta:.1f})")

print(f"\n{'='*70}")
print("DONE")
print(f"{'='*70}")
