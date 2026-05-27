"""Detailed per-factor breakdown of top match to find scoring gaps."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

from app.core.services import db_client
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.soulmate.synastry_simulator import _build_synthetic_chart, _find_moon_target_dates
from app.core.soulmate.ephemeris_search import _date_to_jd
from app.core.soulmate.config import SIGN_INDEX

from app.core.reports.matching.synastry import build_synastry
from app.core.reports.matching.layer_stability import score_stability
from app.core.reports.matching.layer_karma import score_karma
from app.core.reports.matching.layer_emotional import score_emotional
from app.core.reports.matching.layer_romantic import score_romantic
from app.core.reports.matching.layer_practical import score_practical
from app.core.reports.matching.layer_family import score_family
from app.core.reports.matching.layer_intimacy import score_intimacy
from app.core.reports.matching import generate_matching_report
from app.core.reports.matching.filters import run_filters
from datetime import date


KUNDALI_ID = "699b73a61aab59f217e67458"
natal_a = _fetch_d1(KUNDALI_ID)
d9_a = _fetch_d9(KUNDALI_ID, natal_a)

# Build the best synthetic partner from the last run's top window
# 2007-07-05 at 18:00 UT, Delhi geo
sim_date = date(2007, 7, 5)
geo = {"lat": 28.6, "lon": 77.2}

print("=" * 70)
print("DETAILED LAYER BREAKDOWN FOR TOP MATCH")
print("=" * 70)

for hour in [18, 6, 12, 0, 9, 15, 21, 3]:
    jd = _date_to_jd(sim_date, float(hour))
    natal_b, d9_b = _build_synthetic_chart(jd, geo)

    # Check filters
    filt = run_filters(natal_a, natal_b, selected=["nadi", "manglik", "bhakut"])
    if not filt["passed"]:
        continue

    synastry = build_synastry(natal_a, natal_b)

    # Score each layer
    stab = score_stability(natal_a, natal_b, d9_a, d9_b, synastry, {}, {})
    karm = score_karma(natal_a, natal_b, d9_a, d9_b, synastry)
    emot = score_emotional(natal_a, natal_b, synastry)
    roma = score_romantic(natal_a, natal_b, synastry)
    prac = score_practical(natal_a, natal_b, d9_a, d9_b, synastry)
    fami = score_family(natal_a, natal_b, d9_a, d9_b, synastry)
    inti = score_intimacy(natal_a, natal_b, d9_a, d9_b, synastry)

    # Print summary
    moon_b = natal_b["planets"].get("Moon", {})
    lagna_sign = natal_b.get("houses", {}).get("H1", {}).get("sign", "?")
    print(f"\nHour={hour} UT | Moon={moon_b.get('rashi','?')} | Lagna={lagna_sign}")
    print(f"  Filters: PASSED")

    total_w = 0
    for name, res, wt in [
        ("Stability", stab, 25),
        ("Karma",     karm, 20),
        ("Emotional", emot, 18),
        ("Practical", prac, 13),
        ("Romantic",  roma, 10),
        ("Family",    fami,  8),
        ("Intimacy",  inti,  6),
    ]:
        sc = res.get("score", 0)
        pct = round(sc / max(res.get("max_score", 1), 1) * 100, 1)
        total_w += sc * wt
        print(f"  {name:12s}: {sc:5.1f}/100 ({pct}%) [wt={wt}]")
        # Print individual factors
        for f in res.get("factors", []):
            fn = f.get("factor", f.get("name", "?"))
            fs = f.get("score", 0)
            fm = f.get("max", f.get("max_score", 0))
            fd = f.get("detail", "")[:60]
            print(f"    {fn:38s}: {fs:5.1f}/{fm}  {fd}")

    total_pct = round(total_w / 100, 1)
    print(f"\n  WEIGHTED TOTAL: {total_pct}%")
    print("-" * 70)
    break  # Just show first passing hour
