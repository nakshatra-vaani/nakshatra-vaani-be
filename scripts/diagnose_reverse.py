"""Quick diagnostic: score reverse-engineered candidates through real matching."""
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

print("=== Ideal Chart Spec ===")
print(f"  Ideal ASC: {spec.get('ideal_asc')}")
print(f"  Ideal ASC list: {spec.get('ideal_asc_list')}")
moon = spec.get("ideal_moon", {})
print(f"  Ideal Moon: {moon.get('best_sign')} nak_idx={moon.get('best_nakshatra_idx')}")
for p, v in spec.get("slow_planets", {}).items():
    print(f"  Slow {p}: {v.get('best_sign')} ({v.get('preferred_signs', [])[:3]})")
for p, v in spec.get("medium_planets", {}).items():
    print(f"  Medium {p}: {v.get('best_sign')} ({v.get('preferred_signs', [])[:3]})")
print(f"  Conjunction targets: {len(spec.get('conjunction_targets', {}))}")
for p, ct in spec.get("conjunction_targets", {}).items():
    print(f"    {p}: deg={ct.get('target_degree', 0):.1f} sign={ct.get('target_sign')}")
print()

meta = natal.get("meta", {})
user_dob = meta.get("dob", "")
user_geo = {"lat": float(meta.get("lat", 28.6)), "lon": float(meta.get("lon", 77.2))}

cands = generate_reverse_candidates(
    natal, d9, bp, spec,
    user_dob=user_dob, user_geo=user_geo,
    age_range=(-8, 8), max_candidates=80,
)
print(f"Reverse candidates: {len(cands)}\n")

print("=== Scoring Top 12 Reverse-Engineered Candidates ===\n")
for i, c in enumerate(cands[:12]):
    d = datetime.strptime(c["date"], "%Y-%m-%d").date()
    jd = _date_to_jd(d, float(c["hour_utc"]))
    geo = c["geo"]
    natal_b, d9_b = _build_synthetic_chart(jd, geo)

    mr = generate_matching_report(
        natal, natal_b, d9_a=d9, d9_b=d9_b,
        selected_filters=["nadi", "manglik", "bhakut"],
    )
    pct = float(mr.get("percentage", 0))
    verdict = mr.get("verdict", "?")

    # Check ASC of built chart
    built_asc = (natal_b.get("lagna") or {}).get("sign", "?")

    print(f"#{i+1} Date={c['date']} Hr={c['hour_utc']:.1f} "
          f"ASC_spec={c.get('asc_sign', '?')} ASC_built={built_asc} "
          f"Moon={c.get('moon_sign', '?')} align={c['alignment_score']:.3f} "
          f"D9={c.get('d9_score', 0):.2f} Sat={c.get('sat_score', 0):.2f} "
          f"Tara={c.get('tara_score', 0):.0f}")
    print(f"   => {pct:.1f}% ({verdict})")

    layers = mr.get("layers", [])
    for layer in layers:
        lname = layer.get("layer", layer.get("layer_key", "?"))
        lscore = layer.get("score", 0)
        factors = layer.get("factors", [])
        top3 = sorted(factors, key=lambda f: -f.get("score", 0))[:3]
        f_str = ", ".join(f"{f.get('name', '?')[:25]}={f.get('score', 0):.0f}" for f in top3)
        print(f"   {lname[:45]:45s} {lscore:5.1f}/100  [{f_str}]")
    print()
