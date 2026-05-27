"""
test_reverse_engineering.py
----------------------------
End-to-end test for the reverse-engineering soulmate approach.

Tests the full pipeline:
  1. Fetch user chart from DB
  2. Run soulmate pipeline (which now includes Stage 2.5 reverse engineering)
  3. Show reverse-engineered candidates vs brute-force candidates
  4. Cross-validate top profiles against real matching engine
  5. Print detailed layer breakdowns for 75%+ target

Usage:
    python scripts/test_reverse_engineering.py [--kundali-id <id>]
"""

import sys
import os
import argparse
import logging
import time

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

# Also import the new modules for standalone testing
from app.core.soulmate.relationship_dna import extract_relationship_dna
from app.core.soulmate.partner_blueprint import generate_partner_blueprint
from app.core.soulmate.ideal_chart_builder import build_ideal_chart_spec
from app.core.soulmate.ephemeris_inverter import (
    generate_reverse_candidates,
    find_slow_planet_windows,
    find_medium_planet_dates,
    find_moon_dates,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
_log = logging.getLogger("test_reverse_eng")

# Suppress noisy DEBUG output from swisseph
logging.getLogger("swisseph").setLevel(logging.WARNING)

DEFAULT_KUNDALI_ID = "699b73a61aab59f217e67458"
SEP = "=" * 80


def _build_chart_from_profile(profile: dict) -> tuple:
    """Build a full natal + D9 chart from a sample profile."""
    dob = profile["dob"]
    tob = profile["birth_time"]
    lat = float(profile["lat"])
    lon = float(profile["lon"])

    geo = {"lat": lat, "lon": lon, "timezone_offset": 5.5}
    jd, _ = to_julian_day(dob, tob, geo)
    natal, d9 = _build_synthetic_chart(jd, {"lat": lat, "lon": lon})
    natal["meta"] = {
        **natal.get("meta", {}),
        "dob": dob, "tob": tob, "lat": lat, "lon": lon,
        "city": profile.get("city", "Unknown"),
    }
    return natal, d9


def _print_layers(match_report: dict, indent: str = "    "):
    """Print per-layer breakdown from a matching report."""
    layers = match_report.get("layers", [])
    if not layers:
        return
    for layer in layers:
        lname = layer.get("layer", layer.get("layer_key", "?"))
        lscore = layer.get("score", 0)
        lmax = layer.get("max_score", 100)
        pct = (lscore / lmax * 100) if lmax > 0 else 0
        factors = layer.get("factors", [])
        factor_summary = ""
        if factors:
            top_factors = sorted(factors, key=lambda f: -f.get("score", 0))[:3]
            factor_summary = "  [" + ", ".join(
                f"{f.get('name', '?')}={f.get('score', 0):.0f}" for f in top_factors
            ) + "]"
        print(f"{indent}{lname:42s}: {lscore:5.1f}/{lmax:5.1f} ({pct:4.1f}%){factor_summary}")


def run_test(kundali_id: str, standalone_stages: bool = True):
    """Run end-to-end reverse engineering test."""

    print(f"\n{SEP}")
    print("  REVERSE ENGINEERING SOULMATE TEST")
    print(SEP)

    # ── 1. Fetch user chart ──────────────────────────────────────────
    print("\n[1] Fetching user kundali...")
    natal_a = _fetch_d1(kundali_id)
    d9_a = _fetch_d9(kundali_id, natal_a)

    if "active_dasha" not in natal_a:
        natal_a["active_dasha"] = extract_active_dasha(natal_a)

    meta = natal_a.get("meta", {})
    planets = natal_a.get("planets", {})
    user_name = meta.get("name", meta.get("kundali_id", kundali_id))
    print(f"    User        : {user_name}")
    print(f"    Lagna       : {natal_a.get('lagna', {}).get('sign', '?')}")
    print(f"    Moon        : {planets.get('Moon', {}).get('rashi', '?')} "
          f"({planets.get('Moon', {}).get('nakshatra', '?')})")
    print(f"    Venus       : {planets.get('Venus', {}).get('rashi', '?')}")
    print(f"    Mars        : {planets.get('Mars', {}).get('rashi', '?')}")
    print(f"    Jupiter     : {planets.get('Jupiter', {}).get('rashi', '?')}")
    print(f"    7th Lord    : {planets.get('Jupiter', {}).get('rashi', '?')}")

    # ── 2. (Optional) Stage-by-stage standalone test ─────────────────
    if standalone_stages:
        print(f"\n{SEP}")
        print("  STANDALONE STAGE TESTS")
        print(SEP)

        # Stage 1: Relationship DNA
        print("\n[2a] Extracting Relationship DNA...")
        dna = extract_relationship_dna(natal_a, d9_a)
        print(f"    Emotional   : Moon element={dna.get('emotional', {}).get('moon_element', '?')}")
        print(f"    Romantic    : Venus element={dna.get('romantic', {}).get('venus_element', '?')}")
        print(f"    Darakaraka  : {dna.get('darakaraka', {}).get('dk_planet', '?')}")

        # Stage 2: Blueprint
        print("\n[2b] Generating Partner Blueprint...")
        blueprint = generate_partner_blueprint(dna, natal_a, d9_a)
        print(f"    Ideal Moon  : {blueprint.get('ideal_moon_signs', [])[:4]}")
        print(f"    Ideal Venus : {blueprint.get('ideal_venus_signs', [])[:4]}")
        print(f"    Ideal Mars  : {blueprint.get('ideal_mars_signs', [])[:4]}")
        print(f"    Ideal Lagna : {blueprint.get('ideal_lagna_signs', [])[:4]}")
        print(f"    Ideal Naks  : {blueprint.get('ideal_moon_nakshatras', [])[:6]}")
        print(f"    MD Lord     : {blueprint.get('user_mahadasha_lord', '?')}")

        # Stage 2.5a: Ideal chart spec
        print("\n[2c] Building Ideal Chart Specification...")
        spec = build_ideal_chart_spec(natal_a, d9_a, blueprint)
        print(f"    Ideal ASC   : {spec.get('ideal_asc', '?')}")
        print(f"    ASC list    : {spec.get('ideal_asc_list', [])}")
        print(f"    Moon spec   : best_sign={spec.get('ideal_moon', {}).get('best_sign', '?')}, "
              f"nak_idx={spec.get('ideal_moon', {}).get('best_nakshatra_idx', '?')}")
        print(f"    Slow planets:")
        for p, v in spec.get("slow_planets", {}).items():
            print(f"      {p:10s}: {v.get('best_sign', '?')} ({v.get('preferred_signs', [])[:3]})")
        print(f"    Medium planets:")
        for p, v in spec.get("medium_planets", {}).items():
            print(f"      {p:10s}: {v.get('best_sign', '?')} ({v.get('preferred_signs', [])[:3]})")
        print(f"    Conjunction targets: {len(spec.get('conjunction_targets', {}))}")
        for p, ct in spec.get("conjunction_targets", {}).items():
            print(f"      {p:10s}: degree={ct.get('target_degree', 0):.1f}, "
                  f"sign={ct.get('target_sign', '?')}, "
                  f"weight={ct.get('weight', 0):.2f}")
        print(f"    Ideal karakas: AK={spec.get('ideal_karakas', {}).get('ideal_partner_AK', '?')}, "
              f"DK={spec.get('ideal_karakas', {}).get('ideal_partner_DK', '?')}")
        print(f"    Ideal dasha: {spec.get('ideal_dasha_lord', '?')}")

        # Stage 2.5b: Reverse engineering search
        print("\n[2d] Running Reverse Engineering Search...")
        user_dob_str = meta.get("dob") or meta.get("date_of_birth", "")
        if not user_dob_str:
            print("    ERROR: No DOB found in metadata")
            return
        user_geo = {"lat": float(meta.get("lat", 28.6)),
                    "lon": float(meta.get("lon", 77.2))}

        t0 = time.time()
        reverse_cands = generate_reverse_candidates(
            natal_a, d9_a, blueprint, spec,
            user_dob=user_dob_str,
            user_geo=user_geo,
            age_range=(0, 6),
            max_candidates=50,
        )
        elapsed = time.time() - t0
        print(f"    Found {len(reverse_cands)} candidates in {elapsed:.1f}s")

        if reverse_cands:
            print(f"\n    Top 10 reverse-engineered candidates:")
            print(f"    {'#':>3}  {'Date':>12}  {'Hour':>5}  {'ASC':>12}  {'Moon':>10}  "
                  f"{'Match':>6}  {'Align':>6}  {'Geo':>16}")
            print(f"    {'─'*3}  {'─'*12}  {'─'*5}  {'─'*12}  {'─'*10}  "
                  f"{'─'*6}  {'─'*6}  {'─'*16}")
            for i, c in enumerate(reverse_cands[:10]):
                g = c.get("geo", {})
                print(f"    {i+1:>3}  {c['date']:>12}  {c['hour_utc']:>5.1f}  "
                      f"{c.get('asc_sign', '?'):>12}  {c.get('moon_sign', '?'):>10}  "
                      f"{c.get('moon_match', '?'):>6}  {c['alignment_score']:>6.3f}  "
                      f"({g.get('lat', 0):.1f},{g.get('lon', 0):.1f})")

    # ── 3. Full pipeline run ─────────────────────────────────────────
    print(f"\n{SEP}")
    print("  FULL PIPELINE RUN")
    print(SEP)

    print("\n[3] Running full soulmate pipeline (with reverse engineering)...")
    t0 = time.time()
    report = generate_soul_partner_report(natal_a, d9=d9_a)
    elapsed = time.time() - t0
    print(f"    Pipeline completed in {elapsed:.1f}s")

    # Report diagnostics
    ideal_spec_report = report.get("ideal_spec", {})
    rev_eng_report = report.get("reverse_engineering", {})
    print(f"\n    Reverse Engineering Report:")
    print(f"      Ideal ASC      : {ideal_spec_report.get('ideal_asc', '?')}")
    print(f"      Ideal ASC list : {ideal_spec_report.get('ideal_asc_list', [])}")
    print(f"      Ideal Moon     : {ideal_spec_report.get('ideal_moon', {}).get('best_sign', '?')}")
    print(f"      Candidates     : {rev_eng_report.get('candidates_found', 0)}")
    print(f"      Top alignment  : {rev_eng_report.get('top_alignment_score', 0):.3f}")

    top_matches = report.get("top_matches", [])
    sample_profiles = report.get("sample_profiles", [])

    print(f"\n    Pipeline Results:")
    print(f"      Top matches       : {len(top_matches)}")
    print(f"      Sample profiles   : {len(sample_profiles)}")

    # Count reverse-engineered vs brute-force
    rev_count = sum(1 for m in top_matches if m.get("source") == "reverse_engineered")
    bf_count = len(top_matches) - rev_count
    print(f"      Reverse-engineered: {rev_count}")
    print(f"      Brute-force       : {bf_count}")

    if top_matches:
        print(f"\n    Top 10 matches from simulator:")
        print(f"    {'#':>3}  {'Date':>12}  {'Hour':>5}  {'Match%':>7}  {'Comb%':>6}  "
              f"{'Verdict':>12}  {'Source':>18}")
        print(f"    {'─'*3}  {'─'*12}  {'─'*5}  {'─'*7}  {'─'*6}  "
              f"{'─'*12}  {'─'*18}")
        for i, m in enumerate(top_matches[:10]):
            src = m.get("source", "brute_force")
            print(f"    {i+1:>3}  {m.get('representative_date', '?'):>12}  "
                  f"{m.get('birth_hour_utc', 0):>5.1f}  "
                  f"{m.get('matching_score', 0):>7.1f}  "
                  f"{m.get('combined_score', 0):>6.1f}  "
                  f"{m.get('matching_verdict', '?'):>12}  "
                  f"{src:>18}")

    # ── 4. Cross-validate top profiles ───────────────────────────────
    print(f"\n{SEP}")
    print("  CROSS-VALIDATION: Sample Profiles vs Real Matching Engine")
    print(SEP)

    if not sample_profiles:
        print("\n  No sample profiles generated — skipping cross-validation.")
        return

    results = []
    best_real_pct = 0.0
    best_profile = None

    for i, profile in enumerate(sample_profiles):
        profile_num = profile.get("profile_number", i + 1)
        dob = profile["dob"]
        tob = profile["birth_time"]
        city = profile.get("city", "?")
        lat = profile.get("lat", 0)
        lon = profile.get("lon", 0)
        soulmate_score = profile.get("matching_score", 0)
        combined_score = profile.get("combined_score", 0)
        source = profile.get("source", "brute_force")

        print(f"\n  Profile #{profile_num}: DOB={dob} TOB={tob} City={city} [{source}]")
        print(f"    Soulmate scores: matching={soulmate_score:.1f}%, combined={combined_score:.1f}%")

        try:
            natal_b, d9_b = _build_chart_from_profile(profile)
        except Exception as exc:
            print(f"    ERROR building chart: {exc}")
            results.append({"profile": profile_num, "error": str(exc)})
            continue

        try:
            match_report = generate_matching_report(
                natal_a, natal_b,
                d9_a=d9_a, d9_b=d9_b,
                selected_filters=["nadi", "manglik", "bhakut"],
            )
            real_pct = float(match_report.get("percentage", 0))
            real_verdict = match_report.get("verdict", "?")
        except Exception as exc:
            print(f"    ERROR matching: {exc}")
            results.append({"profile": profile_num, "error": str(exc)})
            continue

        gap = abs(soulmate_score - real_pct)
        print(f"    Real matching = {real_pct:.1f}%  verdict={real_verdict}  gap={gap:.1f}%")

        # Layer breakdown
        _print_layers(match_report)

        # Track best
        if real_pct > best_real_pct:
            best_real_pct = real_pct
            best_profile = {
                "profile_num": profile_num,
                "dob": dob, "tob": tob, "city": city,
                "source": source,
                "real_pct": real_pct,
                "match_report": match_report,
            }

        results.append({
            "profile": profile_num, "dob": dob, "tob": tob, "city": city,
            "source": source,
            "soulmate_score": soulmate_score, "combined_score": combined_score,
            "real_pct": real_pct, "real_verdict": real_verdict, "gap": gap,
        })

    # ── 5. Summary ───────────────────────────────────────────────────
    print(f"\n{SEP}")
    print("  SUMMARY")
    print(SEP)

    valid = [r for r in results if "real_pct" in r]
    if valid:
        rev_results = [r for r in valid if r.get("source") == "reverse_engineered"]
        bf_results = [r for r in valid if r.get("source") != "reverse_engineered"]

        print(f"\n  Total profiles validated  : {len(valid)}")
        print(f"  Reverse-engineered        : {len(rev_results)}")
        print(f"  Brute-force               : {len(bf_results)}")

        avg_real = sum(r["real_pct"] for r in valid) / len(valid) if valid else 0
        avg_gap = sum(r["gap"] for r in valid) / len(valid) if valid else 0
        best = max(r["real_pct"] for r in valid) if valid else 0

        print(f"\n  Avg real matching score   : {avg_real:.1f}%")
        print(f"  Best real matching score  : {best:.1f}%")
        print(f"  Avg gap (soul vs real)    : {avg_gap:.1f}%")

        if rev_results:
            avg_rev = sum(r["real_pct"] for r in rev_results) / len(rev_results)
            best_rev = max(r["real_pct"] for r in rev_results)
            print(f"\n  [Reverse-Engineered Only]")
            print(f"    Avg real matching      : {avg_rev:.1f}%")
            print(f"    Best real matching     : {best_rev:.1f}%")

        if bf_results:
            avg_bf = sum(r["real_pct"] for r in bf_results) / len(bf_results)
            best_bf = max(r["real_pct"] for r in bf_results)
            print(f"\n  [Brute-Force Only]")
            print(f"    Avg real matching      : {avg_bf:.1f}%")
            print(f"    Best real matching     : {best_bf:.1f}%")

        # Verdict
        print(f"\n  {'─' * 60}")
        if best >= 75:
            print("  TARGET ACHIEVED: At least one profile scores 75%+ !")
        elif best >= 70:
            print("  CLOSE: Best profile is 70%+ — within 5% of 75% target.")
        elif best >= 65:
            print("  PROGRESS: Best profile is 65%+ — getting closer to 75%.")
        else:
            print(f"  NEEDS WORK: Best profile is {best:.1f}% — still below 65% threshold.")

        # Best profile detail
        if best_profile:
            print(f"\n  Best profile detail:")
            bp = best_profile
            print(f"    Profile #{bp['profile_num']}: {bp['dob']} {bp['tob']} {bp['city']} [{bp['source']}]")
            print(f"    Real matching: {bp['real_pct']:.1f}%")
            print(f"    Layer breakdown:")
            _print_layers(bp["match_report"], indent="      ")

    else:
        print("  No valid results to summarize.")

    print(f"\n{SEP}")
    print("  DONE")
    print(SEP)

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reverse Engineering Soulmate Test")
    parser.add_argument("--kundali-id", default=DEFAULT_KUNDALI_ID,
                        help=f"MongoDB kundali _id (default: {DEFAULT_KUNDALI_ID})")
    parser.add_argument("--no-standalone", action="store_true",
                        help="Skip standalone stage tests (run only full pipeline)")
    args = parser.parse_args()

    run_test(args.kundali_id, standalone_stages=not args.no_standalone)
