import json, sys
sys.path.insert(0, '.')
from app.core.services.soulmate_service import generate_soul_partner_report_for_kundali
report = generate_soul_partner_report_for_kundali('699b73a61aab59f217e67458', age_range_min=-5, age_range_max=5)
matches = report.get('top_matches', [])
print('=== CORRECTED TOP MATCHES ===')
for m in matches[:5]:
    print(f"  {m['representative_date']}  match={m['matching_score']}%  bp={m['blueprint_score']}%  combined={m['combined_score']}  final={m.get('final_score','-')}  rejected={m.get('matching_rejected')}  verdict={m['matching_verdict']}")
print()
print(f"Overall score: {report['overall_score']}")
print(f"Verdict: {report['verdict']}")
print()
print("=== SAMPLE PROFILES ===")
for p in report.get('sample_profiles', []):
    print(f"  #{p['profile_number']} {p['dob']} {p['birth_time']} {p['city']}, {p['state_or_country']}  score={p['combined_score']}")
