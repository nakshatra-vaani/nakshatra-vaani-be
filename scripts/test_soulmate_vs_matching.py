"""
test_soulmate_vs_matching.py
----------------------------
End-to-end validation: produce soulmate profiles, then verify each profile's
score through the REAL matching algorithm.

Flow:
  1. Fetch user's natal chart from DB
  2. Run full soulmate pipeline → sample_profiles
  3. For each sample profile, build a full synthetic chart using the profile's
     exact DOB + birth_time + lat/lon
  4. Run generate_matching_report (with ALL filters) against the user's chart
  5. Compare soulmate combined_score vs real matching percentage
  6. Print a summary table and flag any gap > threshold

Usage:
    python scripts/test_soulmate_vs_matching.py [--kundali-id <id>] [--gap-threshold 10]
"""

import sys
import os
import argparse
import logging

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from datetime import datetime

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.orchestrator import generate_soul_partner_report
from app.core.soulmate.synastry_simulator import _build_synthetic_chart
from app.core.reports.matching import generate_matching_report
from app.core.calculators.time_converter import to_julian_day

# Suppress noisy debug output from swe / time_converter
logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

# Default test kundali (Anant)
DEFAULT_KUNDALI_ID = "699b73a61aab59f217e67458"


def _build_chart_from_profile(profile: dict) -> tuple:
    """Build a full natal + D9 chart from a sample profile's DOB/time/geo.

    Uses to_julian_day (identical to the real kundali creation path) to convert
    local time → JD, then _build_synthetic_chart to compute planets/houses/
    karakas/strengths/vimshottari/D9.

    Returns (natal_dict, d9_dict).
    """
    dob = profile["dob"]                   # "2005-04-25"
    tob = profile["birth_time"]            # "16:30" (local time, IST assumed)
    lat = float(profile["lat"])
    lon = float(profile["lon"])

    geo = {
        "lat": lat,
        "lon": lon,
        "timezone_offset": 5.5,             # IST default; adjust if non-Indian
    }

    # Convert local time to Julian Day (UT)
    jd, _tz_offset = to_julian_day(dob, tob, geo)

    # Build full synthetic chart (planets, houses, karakas, strengths, D9)
    natal, d9 = _build_synthetic_chart(jd, {"lat": lat, "lon": lon})

    # Inject metadata so downstream code can identify the profile
    natal["meta"] = {
        **natal.get("meta", {}),
        "dob": dob,
        "tob": tob,
        "lat": lat,
        "lon": lon,
        "city": profile.get("city", "Unknown"),
    }

    return natal, d9


def run_validation(kundali_id: str, gap_threshold: float = 10.0):
    """Run full soulmate → matching cross-validation."""

    separator = "=" * 78
    print(separator)
    print("  SOULMATE vs MATCHING — End-to-End Validation")
    print(separator)

    # ── 1. Fetch user data ───────────────────────────────────────────
    print("\n[1] Fetching user kundali...")
    natal_a = _fetch_d1(kundali_id)
    d9_a = _fetch_d9(kundali_id, natal_a)

    # Inject active dasha (exactly like matching_service does)
    if "active_dasha" not in natal_a:
        natal_a["active_dasha"] = extract_active_dasha(natal_a)

    meta = natal_a.get("meta", {})
    user_name = meta.get("name", meta.get("kundali_id", kundali_id))
    print(f"    User: {user_name}")
    print(f"    Moon: {natal_a.get('planets', {}).get('Moon', {}).get('rashi', '?')}")
    print(f"    Lagna: {natal_a.get('lagna', {}).get('sign', '?')}")

    # ── 2. Run soulmate pipeline ─────────────────────────────────────
    print("\n[2] Running soulmate pipeline (this takes ~30-60s)...")
    report = generate_soul_partner_report(natal_a, d9=d9_a)

    sample_profiles = report.get("sample_profiles", [])
    top_matches = report.get("top_matches", [])

    print(f"    Generated {len(sample_profiles)} sample profiles")
    print(f"    Top matches from simulator: {len(top_matches)}")

    if not sample_profiles:
        print("\n  ✗ No sample profiles generated — cannot validate.")
        return

    # ── 3. Cross-validate each profile ───────────────────────────────
    print(f"\n[3] Cross-validating {len(sample_profiles)} profiles against matching algo...\n")

    results = []
    for i, profile in enumerate(sample_profiles):
        profile_num = profile.get("profile_number", i + 1)
        dob = profile["dob"]
        tob = profile["birth_time"]
        city = profile.get("city", "?")
        lat = profile.get("lat", 0)
        lon = profile.get("lon", 0)
        soulmate_combined = profile.get("combined_score", 0)
        soulmate_matching = profile.get("matching_score", 0)

        print(f"  Profile #{profile_num}: DOB={dob} TOB={tob} City={city} "
              f"(lat={lat:.2f}, lon={lon:.2f})")
        print(f"    Soulmate combined_score = {soulmate_combined:.1f}  "
              f"matching_score = {soulmate_matching:.1f}")

        # Build chart from profile's exact params
        try:
            natal_b, d9_b = _build_chart_from_profile(profile)
        except Exception as exc:
            print(f"    ✗ Chart build failed: {exc}")
            results.append({
                "profile": profile_num, "error": str(exc),
                "soulmate_combined": soulmate_combined,
                "soulmate_matching": soulmate_matching,
                "real_matching": None, "gap": None,
            })
            continue

        # Run real matching engine with ALL filters (same as matching API)
        try:
            match_report = generate_matching_report(
                natal_a, natal_b,
                d9_a=d9_a, d9_b=d9_b,
                selected_filters=["nadi", "manglik", "bhakut"],
            )
            real_pct = float(match_report.get("percentage", 0))
            real_verdict = match_report.get("verdict", "?")
        except Exception as exc:
            print(f"    ✗ Matching failed: {exc}")
            results.append({
                "profile": profile_num, "error": str(exc),
                "soulmate_combined": soulmate_combined,
                "soulmate_matching": soulmate_matching,
                "real_matching": None, "gap": None,
            })
            continue

        gap = abs(soulmate_matching - real_pct)
        flag = " ⚠️ GAP" if gap > gap_threshold else " ✓"

        print(f"    Real matching API     = {real_pct:.1f}%  verdict={real_verdict}")
        print(f"    Gap (soulmate vs real) = {gap:.1f}%{flag}")

        # Per-layer breakdown
        layers = match_report.get("layers", [])
        if layers:
            print(f"    Layers:")
            for layer in layers:
                lname = layer.get("layer", layer.get("layer_key", "?"))
                lscore = layer.get("score", 0)
                print(f"      {lname:42s}: {lscore:5.1f}/100")

        results.append({
            "profile": profile_num,
            "dob": dob,
            "tob": tob,
            "city": city,
            "soulmate_combined": soulmate_combined,
            "soulmate_matching": soulmate_matching,
            "real_matching": real_pct,
            "real_verdict": real_verdict,
            "gap": gap,
            "error": None,
        })
        print()

    # ── 4. Summary table ─────────────────────────────────────────────
    print(separator)
    print("  SUMMARY TABLE")
    print(separator)
    print(f"  {'#':>3}  {'DOB':>12}  {'TOB':>6}  {'City':>14}  "
          f"{'Soul%':>6}  {'Real%':>6}  {'Gap':>5}  {'Verdict':>12}")
    print(f"  {'─'*3}  {'─'*12}  {'─'*6}  {'─'*14}  "
          f"{'─'*6}  {'─'*6}  {'─'*5}  {'─'*12}")

    gaps = []
    ok_count = 0
    for r in results:
        if r.get("error"):
            print(f"  {r['profile']:>3}  {'ERROR':>12}  {'':>6}  {'':>14}  "
                  f"{r['soulmate_matching'] or 0:>6.1f}  {'N/A':>6}  {'N/A':>5}  {'Error':>12}")
            continue

        gap = r["gap"]
        gaps.append(gap)
        mark = "✓" if gap <= gap_threshold else "⚠️"
        if gap <= gap_threshold:
            ok_count += 1

        print(f"  {r['profile']:>3}  {r['dob']:>12}  {r['tob']:>6}  {r['city']:>14}  "
              f"{r['soulmate_matching']:>6.1f}  {r['real_matching']:>6.1f}  "
              f"{gap:>5.1f}  {r['real_verdict']:>12}  {mark}")

    # ── 5. Aggregate stats ───────────────────────────────────────────
    print(f"\n{separator}")
    print("  AGGREGATE STATISTICS")
    print(separator)

    valid = [r for r in results if r.get("real_matching") is not None]
    if valid:
        avg_gap = sum(r["gap"] for r in valid) / len(valid)
        max_gap = max(r["gap"] for r in valid)
        avg_real = sum(r["real_matching"] for r in valid) / len(valid)
        best_real = max(r["real_matching"] for r in valid)
        avg_soul = sum(r["soulmate_matching"] for r in valid) / len(valid)

        print(f"  Profiles validated    : {len(valid)}")
        print(f"  Within gap threshold  : {ok_count}/{len(valid)} (threshold={gap_threshold:.0f}%)")
        print(f"  Average gap           : {avg_gap:.1f}%")
        print(f"  Max gap               : {max_gap:.1f}%")
        print(f"  Avg soulmate matching : {avg_soul:.1f}%")
        print(f"  Avg real matching     : {avg_real:.1f}%")
        print(f"  Best real matching    : {best_real:.1f}%")

        # Pass/fail verdict
        print()
        if best_real >= 75:
            print("  🎯 PASS: At least one profile scores 75%+ on the real matching engine!")
        elif best_real >= 65:
            print("  ⚡ CLOSE: Best profile scores 65%+ — within striking distance of 75%.")
        else:
            print("  ❌ NEEDS WORK: No profile reaches 65% on the real matching engine.")

        if avg_gap <= gap_threshold:
            print(f"  ✅ Score alignment OK — avg gap {avg_gap:.1f}% ≤ {gap_threshold:.0f}% threshold.")
        else:
            print(f"  ⚠️  Score alignment POOR — avg gap {avg_gap:.1f}% > {gap_threshold:.0f}% threshold.")
    else:
        print("  No valid results to summarize.")

    print(f"\n{separator}")
    print("  DONE")
    print(separator)

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Soulmate vs Matching cross-validation")
    parser.add_argument("--kundali-id", default=DEFAULT_KUNDALI_ID,
                        help=f"MongoDB kundali _id (default: {DEFAULT_KUNDALI_ID})")
    parser.add_argument("--gap-threshold", type=float, default=10.0,
                        help="Max acceptable gap between soulmate and real score (default: 10)")
    args = parser.parse_args()

    run_validation(args.kundali_id, args.gap_threshold)
