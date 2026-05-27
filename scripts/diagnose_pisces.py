"""V3 compact: score ALL Pisces ASC candidates + top others."""
import sys, os, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.WARNING)

from datetime import datetime
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.soulmate.synastry_simulator import _build_synthetic_chart
from app.core.soulmate.ephemeris_inverter import generate_reverse_candidates
from app.core.soulmate.relationship_dna import extract_relationship_dna
from app.core.soulmate.partner_blueprint import generate_partner_blueprint
from app.core.soulmate.ideal_chart_builder import build_ideal_chart_spec
from app.core.reports.matching import generate_matching_report
from app.core.soulmate.ephemeris_search import _date_to_jd

kid = "699b73a61aab59f217e67458"
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)
if "active_dasha" not in natal:
    natal["active_dasha"] = extract_active_dasha(natal)
dna = extract_relationship_dna(natal, d9)
bp = generate_partner_blueprint(dna, natal, d9)
spec = build_ideal_chart_spec(natal, d9, bp)
meta = natal.get("meta", {})
user_dob = meta.get("dob", "")
user_geo = {"lat": float(meta.get("lat", 28.6)), "lon": float(meta.get("lon", 77.2))}

cands = generate_reverse_candidates(
    natal, d9, bp, spec,
    user_dob=user_dob, user_geo=user_geo,
    age_range=(-8, 8), max_candidates=120,
)

# Get all Pisces candidates AND unique dates from Capricorn that have Stab>70
pisces_cands = [c for c in cands if c.get("asc_sign") == "Pisces"]
print(f"Total: {len(cands)}, Pisces: {len(pisces_cands)}")

# Score all Pisces candidates
print(f"\n{'#':>3} {'Date':>10} {'Hr':>5} {'ASC':>12} {'align':>6} | {'Pct':>5} | "
      f"{'Stab':>5} {'Emo':>5} {'Karm':>5} {'Fin':>5} {'Rom':>5} {'Fam':>5} {'Int':>5}")
print("-" * 100)

scored = []
for i, c in enumerate(pisces_cands):
    d = datetime.strptime(c["date"], "%Y-%m-%d").date()
    jd = _date_to_jd(d, float(c["hour_utc"]))
    geo = c["geo"]
    nb, d9b = _build_synthetic_chart(jd, geo)
    mr = generate_matching_report(
        natal, nb, d9_a=d9, d9_b=d9b,
        selected_filters=["nadi", "manglik", "bhakut"],
    )
    pct = float(mr.get("percentage", 0))
    layers = mr.get("layers", [])
    ls = {}
    for layer in layers:
        key = layer.get("layer", "")[:4]
        ls[key] = layer.get("score", 0)

    asc = c.get("asc_sign", "?")
    print(f"{i+1:3d} {c['date']:>10} {c['hour_utc']:5.1f} {asc:>12} {c['alignment_score']:6.3f} | "
          f"{pct:5.1f} | "
          f"{ls.get('Long', 0):5.1f} {ls.get('Emot', 0):5.1f} {ls.get('Karm', 0):5.1f} "
          f"{ls.get('Fina', 0):5.1f} {ls.get('Attr', 0):5.1f} {ls.get('Fami', 0):5.1f} "
          f"{ls.get('Phys', 0):5.1f}")
    scored.append((pct, c["date"], c["hour_utc"], asc))

print("-" * 100)
print(f"REF {'2007-12-21':>10} {'0.5':>5} {'Pisces':>12} {'brute':>6} | "
      f"{'62.4':>5} | "
      f"{'84.7':>5} {'74.9':>5} {'50.7':>5} {'45.5':>5} {'53.5':>5} {'51.0':>5} {'42.0':>5}")

# Sort by actual score
scored.sort(key=lambda x: -x[0])
print(f"\nTop 5 by actual match score:")
for pct, dt, hr, asc in scored[:5]:
    print(f"  {pct:5.1f}% — {dt} {hr:.1f}h {asc}")
