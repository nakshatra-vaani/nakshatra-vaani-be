"""
Validate matching percentage optimization.

Runs the full soulmate pipeline for test kundali (Anant) and reports:
1. Best matching percentage (before/after comparison target)
2. Per-layer scores for the top match
3. Nakshatra targeting effectiveness
4. Vimshottari data availability in synthetic charts
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.relationship_dna import extract_relationship_dna
from app.core.soulmate.partner_blueprint import generate_partner_blueprint, compute_ideal_nakshatras
from app.core.soulmate.ephemeris_search import search_dob_ranges, search_chemistry_windows
from app.core.soulmate.synastry_simulator import simulate_top_matches
from app.core.soulmate.orchestrator import _compute_overall_score

KUNDALI_ID = "699b73a61aab59f217e67458"

print("=" * 70)
print("SOULMATE OPTIMIZATION VALIDATION")
print("=" * 70)

# Step 1: Fetch user data
print("\n[1] Fetching user kundali...")
natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

moon_a = natal_a.get("planets", {}).get("Moon", {})
print(f"    User Moon: {moon_a.get('rashi', '?')} (nak={moon_a.get('nakshatra_name', '?')}, idx={moon_a.get('nakshatra_index', '?')})")
print(f"    User Lagna: {natal_a.get('lagna', {}).get('sign', '?')}")

# Step 2: Extract DNA
print("\n[2] Extracting relationship DNA...")
dna = extract_relationship_dna(natal_a, d9=d9_a)

# Step 3: Generate blueprint (with nakshatra optimization)
print("\n[3] Generating partner blueprint...")
blueprint = generate_partner_blueprint(dna, natal_a, d9=d9_a)

print(f"    Ideal Moon signs: {blueprint.get('ideal_moon_signs', [])}")
ideal_naks = blueprint.get("ideal_moon_nakshatras", [])
print(f"    Ideal Moon nakshatras: {ideal_naks}")
print(f"    Ideal Rahu signs: {blueprint.get('ideal_rahu_signs', [])}")
print(f"    Ideal Lagna signs: {blueprint.get('ideal_lagna_signs', [])}")
print(f"    Ideal Venus signs: {blueprint.get('ideal_venus_signs', [])[:4]}")
print(f"    Ideal Mars signs: {blueprint.get('ideal_mars_signs', [])[:4]}")
print(f"    User Mahadasha Lord: {blueprint.get('user_mahadasha_lord', '?')}")

# Show lagna analysis
lagna_analysis = blueprint.get("ideal_lagna_analysis", [])
if lagna_analysis:
    print(f"\n    Top-6 lagna overlay scores:")
    for la in lagna_analysis[:6]:
        det = la.get("detail", {})
        print(f"      {la['sign']:12s}: score={la['score']:6.3f}  "
              f"Stab={det.get('stability',0):5.1f} Karm={det.get('karma',0):5.1f} "
              f"Emot={det.get('emotional',0):5.1f} Prac={det.get('practical',0):5.1f} "
              f"Rom={det.get('romantic',0):5.1f} Fam={det.get('family',0):5.1f} "
              f"Inti={det.get('intimacy',0):5.1f}")

# Show top nakshatra details
nak_detail = blueprint.get("ideal_nakshatras_detail", [])
if nak_detail:
    print(f"\n    Top-5 nakshatra scoring (max 55 pts):")
    for n in nak_detail[:5]:
        print(f"      Nak {n['nak_idx']:2d} ({n['sign']:12s}): "
              f"total={n['score']:5.1f}  "
              f"Gana={n['gana_score']:5.1f}  "
              f"Tara={n['tara_score']:4.1f}  "
              f"Yoni={n['yoni_score']:5.1f}  "
              f"Lord={n['lord_score']:4.1f}")

# Step 4: Search DOB ranges
print("\n[4] Searching ephemeris for DOB windows...")
user_dob = "2002-08-30"
dob_windows = search_dob_ranges(
    blueprint, user_dob,
)
print(f"    Found {len(dob_windows)} blueprint-based DOB windows")

# Cross-generation chemistry scan
try:
    chem_windows = search_chemistry_windows(
        natal_a, user_dob,
        existing_windows=dob_windows,
        max_extra=10,
    )
    if chem_windows:
        print(f"    Found {len(chem_windows)} chemistry-scan windows")
        for cw in chem_windows[:5]:
            print(f"      {cw['start_date']} - {cw['end_date']} (pass={cw['pass']})")
        dob_windows.extend(chem_windows)
    print(f"    Total windows: {len(dob_windows)}")
except Exception as e:
    print(f"    Chemistry scan failed: {e}")

# Exploration scan - real matching engine on coarse grid
from app.core.soulmate.synastry_simulator import quick_exploration_scan
try:
    # Extract user's geo for accurate ascendant-aware scanning
    user_meta = natal_a.get("meta", {})
    u_lat = user_meta.get("lat") or user_meta.get("latitude")
    u_lon = user_meta.get("lon") or user_meta.get("lng") or user_meta.get("longitude")
    u_geo = {"lat": float(u_lat), "lon": float(u_lon)} if u_lat and u_lon else None
    print(f"    User geo for exploration: {u_geo}")
    explore_windows = quick_exploration_scan(
        natal_a, d9_a, user_dob,
        user_geo=u_geo,
        existing_windows=dob_windows,
        max_extra=10,
    )
    if explore_windows:
        print(f"    Found {len(explore_windows)} exploration-scan windows")
        for ew in explore_windows[:5]:
            print(f"      {ew['start_date']} - {ew['end_date']} (pass={ew['pass']}) best={ew['blueprint_score']:.1f}%")
        dob_windows.extend(explore_windows)
    else:
        print(f"    No exploration windows found above threshold")
    print(f"    Total windows after all scans: {len(dob_windows)}")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"    Exploration scan failed: {e}")

# Step 5: Simulate matches (with all optimizations)
print("\n[5] Simulating synastry matches (nakshatra + multi-geo + vimshottari)...")
matches = simulate_top_matches(
    natal_a, d9_a, dob_windows,
    blueprint=blueprint,
    user_dob=user_dob,
)
print(f"    Generated {len(matches)} match results")

# Step 5b: Enrich top matches with city/country/timezone
print("\n[5b] Enriching results with city & timezone...")
try:
    from app.core.soulmate.orchestrator import _enrich_matches_with_location
    _enrich_matches_with_location(matches[:10])
    print("    Location enrichment complete")
except Exception as e:
    print(f"    Location enrichment failed: {e}")

# Step 6: Report results
print("\n" + "=" * 70)
print("RESULTS")
print("=" * 70)

non_rejected = [m for m in matches if not m.get("matching_rejected")]
print(f"\nNon-rejected matches: {len(non_rejected)} / {len(matches)}")

if matches:
    best = matches[0]
    print(f"\n--- TOP MATCH ---")
    print(f"  Date: {best.get('representative_date')}")
    # Show local time with timezone (enriched) + UTC fallback
    if best.get("birth_time_local"):
        print(f"  Time: {best['birth_time_local']}  ({best.get('birth_time_utc', '')})")
    else:
        print(f"  Time: {best.get('birth_hour_utc')} UT")
    # Show city/country (enriched) instead of raw lat/lon
    city = best.get("city", "")
    country = best.get("country", "")
    tz = best.get("timezone", "")
    if city and city != "Unknown":
        print(f"  Location: {city}, {country}  (tz: {tz})")
    else:
        sim_geo = best.get("sim_geo", {})
        print(f"  Geo:  lat={sim_geo.get('lat', '?')}, lon={sim_geo.get('lon', '?')}")
    print(f"  Matching Score: {best.get('matching_score', 0):.1f}%")
    print(f"  Blueprint Score: {best.get('blueprint_score', 0):.1f}%")
    print(f"  Combined Score: {best.get('combined_score', 0):.1f}")
    print(f"  Verdict: {best.get('matching_verdict', '?')}")
    print(f"  Rejected: {best.get('matching_rejected', '?')}")

    print(f"\n  Layer Scores:")
    for layer in best.get("matching_layers_summary", []):
        print(f"    {layer.get('layer', '?'):40s}: {layer.get('score', 0):6.1f}/100")

    # Show top 10 matches with city/time info
    print(f"\n--- ALL MATCHES (top 10) ---")
    for i, m in enumerate(matches[:10]):
        tag = " [REJECTED]" if m.get("matching_rejected") else ""
        loc = m.get("city", "")
        if loc and loc != "Unknown":
            loc_str = f"{loc}, {m.get('country', '')}"
        else:
            g = m.get("sim_geo", {})
            loc_str = f"({g.get('lat','?')},{g.get('lon','?')})"
        time_str = m.get("birth_time_local", f"{m.get('birth_hour_utc','?')} UT")
        print(f"  #{i+1}: matching={m.get('matching_score',0):5.1f}%  "
              f"date={m.get('representative_date')} "
              f"time={time_str:12s} "
              f"loc={loc_str:20s} "
              f"verdict={m.get('matching_verdict', '?')}{tag}")

# Step 7: Compute overall score
print(f"\n--- OVERALL SCORE ---")
timing_result = {"timing_score": 50}  # default
overall = _compute_overall_score(dna, matches, timing_result)
print(f"  Overall Score: {overall:.1f}")

# Previous baseline for comparison
print(f"\n--- COMPARISON WITH BASELINE ---")
print(f"  Phase 1 best matching: 61.1%")
print(f"  Phase 1 overall score: 73.0")
print(f"  Current best matching:  {matches[0].get('matching_score', 0):.1f}%" if matches else "  No matches")
print(f"  Current overall score:  {overall:.1f}")

best_matching = matches[0].get("matching_score", 0) if matches else 0
delta = best_matching - 61.1
print(f"  Delta matching: {delta:+.1f}%")
print(f"  Delta overall:  {overall - 73.0:+.1f}")

print("\n" + "=" * 70)
print("DONE")
print("=" * 70)
