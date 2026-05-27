"""Quick diagnostic: search a specific date at 15-min resolution."""
import sys, os, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.WARNING)

from datetime import date
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import _build_synthetic_chart, _run_matching_safe
from app.core.soulmate.ephemeris_search import _date_to_jd

kid = "699b73a61aab59f217e67458"
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)
if "active_dasha" not in natal:
    natal["active_dasha"] = extract_active_dasha(natal)

# Test dates: top 3 from brute force
test_dates = [
    date(2005, 4, 25),   # #1 at 64.3%
    date(2007, 12, 20),  # #2 at 62.4%
    date(2008, 10, 11),  # #4 at 61.9%
]

geos = [
    {"lat": 27.5, "lon": 77.67},   # Mathura
    {"lat": 13.0, "lon": 77.67},   # South India
    {"lat": 19.1, "lon": 72.9},    # Mumbai
    {"lat": 8.0,  "lon": 77.67},   # Deep south
    {"lat": 38.0, "lon": 77.67},   # Northern
    {"lat": 48.0, "lon": 77.67},   # High lat
]

for d in test_dates:
    all_results = []
    count = 0

    for g in geos:
        for slot in range(96):  # 15-min intervals
            h = slot * 0.25
            jd = _date_to_jd(d, h)
            nb, d9b = _build_synthetic_chart(jd, g)
            mr = _run_matching_safe(natal, nb, d9, d9b)
            pct = float(mr.get("percentage", 0))
            rej = "reject" in mr.get("verdict", "").lower()
            count += 1
            if not rej and pct > 50:
                layers = mr.get("layers", [])
                parts = []
                for l in layers:
                    lk = l.get("layer_key", "?")[:4]
                    ls = l.get("score", 0)
                    parts.append(f"{lk}={ls:.0f}")
                all_results.append((pct, h, g["lat"], " ".join(parts)))

    all_results.sort(key=lambda x: -x[0])
    best = all_results[0] if all_results else (0, 0, 0, "")
    print(f"\n{d}: best={best[0]:.1f}% at h={best[1]:.2f} lat={best[2]} ({count} evals)")
    print(f"  Layers: {best[3]}")
    print(f"  Top 10 non-rejected >50%:")
    for pct, h, lat, ls in all_results[:10]:
        print(f"    {pct:.1f}%  h={h:.2f}  lat={lat:5.1f}  {ls}")
