"""Deep trace: which filter blocks the top match after fixes?"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.relationship_dna import extract_relationship_dna
from app.core.soulmate.partner_blueprint import generate_partner_blueprint
from app.core.soulmate.ephemeris_search import search_dob_ranges
from app.core.soulmate.synastry_simulator import _build_synthetic_chart, _midpoint_date
from app.core.soulmate.config import REPRESENTATIVE_TIMES
from app.core.soulmate.ephemeris_search import _date_to_jd
from app.core.reports.matching import generate_matching_report


KUNDALI_ID = "699b73a61aab59f217e67458"

natal = _fetch_d1(KUNDALI_ID)
d9 = _fetch_d9(KUNDALI_ID, natal)

# User Moon
user_moon = natal.get("planets", {}).get("Moon", {})
print(f"User Moon: rashi={user_moon.get('rashi')} nak={user_moon.get('nakshatra')} nak_idx={user_moon.get('nakshatra_index')}")

# DNA + Blueprint
dna = extract_relationship_dna(natal, d9=d9)
blueprint = generate_partner_blueprint(dna, natal, d9=d9)
print(f"\nBlueprint ideal_moon_signs: {blueprint.get('ideal_moon_signs')}")

# Ephemeris search
user_dob_str = natal.get("meta", {}).get("date", "")
if not user_dob_str:
    user_dob_str = natal.get("meta", {}).get("dob", "")
print(f"\nUser DOB string: '{user_dob_str}'")
print(f"Meta keys: {list(natal.get('meta', {}).keys())}")
dob_windows = search_dob_ranges(blueprint, user_dob_str)
print(f"\nDOB windows: {len(dob_windows)}")

if dob_windows:
    # Take top window
    w = dob_windows[0]
    mid = _midpoint_date(w)
    print(f"\nTop window: {w.get('start_date')} -> {w.get('end_date')}, bp_score={w.get('blueprint_score')}")
    print(f"Planet signs: {w.get('planet_signs', {})}")

    geo = {"lat": 28.6, "lon": 77.2}

    for hour in REPRESENTATIVE_TIMES[:4]:  # test a few
        jd = _date_to_jd(mid, float(hour))
        natal_b, d9_b = _build_synthetic_chart(jd, geo)

        pb = natal_b.get("planets", {})
        print(f"\n  Hour={hour} UT:")
        moon_b = pb.get("Moon", {})
        mars_b = pb.get("Mars", {})
        print(f"    Moon B: rashi={moon_b.get('rashi')} nak={moon_b.get('nakshatra')} nak_idx={moon_b.get('nakshatra_index')} house={moon_b.get('house')}")
        print(f"    Mars B: house={mars_b.get('house')}")
        print(f"    Karakas: {list(natal_b.get('karakas', {}).keys())}")
        print(f"    Strengths present: {bool(natal_b.get('strengths'))}")

        # Run matching with selected_filters (no score filter)
        report = generate_matching_report(
            natal, natal_b,
            d9_a=d9, d9_b=d9_b,
            selected_filters=["nadi", "manglik", "bhakut"],
        )
        print(f"    Matching: {report.get('percentage',0):.1f}%  Verdict: {report.get('verdict')}")
        filt = report.get("filters", {})
        print(f"    Filters passed: {filt.get('passed')}  Failed: {filt.get('failed_filters')}")
        for fk, fd in filt.get("details", {}).items():
            reason = fd.get('reason', '').encode('ascii', 'replace').decode('ascii')
            print(f"      {fk}: passed={fd.get('passed')} - {reason}")
