"""Validate the 5 soulmate fixes by running a real pipeline for Anant."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    from app.core.services.soulmate_service import generate_soul_partner_report_for_kundali
    result = generate_soul_partner_report_for_kundali("699b73a61aab59f217e67458")

    print("=" * 60)
    print(f"OVERALL SCORE: {result.get('overall_score', 0):.1f}")
    print(f"VERDICT: {result.get('verdict', '?')}")
    print()

    matches = result.get("top_matches", [])[:5]
    for i, m in enumerate(matches):
        w = m.get("dob_window", {})
        print(f"--- Match {i+1} ---")
        print(f"  Date: {m.get('representative_date','?')} ({w.get('start_date','?')}->{w.get('end_date','?')})")
        print(f"  Hour: {m.get('birth_hour_utc')} UT")
        print(f"  Matching: {m.get('matching_score',0):.1f}%  Blueprint: {m.get('blueprint_score',0):.1f}%  Combined: {m.get('combined_score',0):.1f}%")
        print(f"  Verdict: {m.get('matching_verdict','?')}  Rejected: {m.get('matching_rejected','?')}")
        layers = m.get("matching_layers_summary", [])
        for la in layers:
            print(f"    {la['layer']:12s} = {la.get('percentage',0):.1f}")
        print()

    # Summary of improvements
    non_rejected = [m for m in matches if not m.get("matching_rejected")]
    print(f"Non-rejected matches: {len(non_rejected)} / {len(matches)}")
    if matches:
        best = max(m.get("matching_score", 0) for m in matches)
        print(f"Best matching score: {best:.1f}%")


main()
