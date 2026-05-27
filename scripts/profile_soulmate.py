"""
Profile the soulmate pipeline to identify bottlenecks.
Measures time spent in each stage and sub-function.
"""
import time
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Setup minimal logging
logging.basicConfig(level=logging.WARNING)

from app.core.soulmate.synastry_simulator import _build_synthetic_chart, _run_matching_safe
from app.core.soulmate.match_refiner import _evaluate_point
from app.core.soulmate.ephemeris_search import _date_to_jd
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
from app.core.calculators.planet_calculator import calculate_planets
from app.core.calculators.derived_params import add_details
from app.core.calculators.house_calculator import calculate_houses
from app.core.charts.d9_generator import generate_d9_from_d1
from app.core.reports.matching import generate_matching_report
from datetime import date as date_type

# Build a realistic user chart (Anant-like fixture)
USER_NATAL = {
    "lagna": {"sign": "Gemini"},
    "planets": {
        "Moon":    {"rashi": "Aries",   "is_exalted": False, "is_debilitated": False,
                    "longitude": 42.0, "nakshatra": "Krittika", "nakshatra_index": 3,
                    "drishti_received": [], "house": 11},
        "Venus":   {"rashi": "Virgo",   "is_exalted": False, "is_debilitated": True,
                    "longitude": 171.0, "drishti_received": [{"from_planet": "Rahu"}], "house": 4},
        "Jupiter": {"rashi": "Cancer",  "is_exalted": True, "is_debilitated": False,
                    "longitude": 97.0,  "drishti_received": [], "house": 2},
        "Saturn":  {"rashi": "Gemini",  "is_exalted": False, "is_debilitated": False,
                    "longitude": 62.0,  "drishti_received": [], "house": 1},
        "Mars":    {"rashi": "Leo",     "is_exalted": False, "is_debilitated": False,
                    "is_combust": True, "longitude": 126.2,
                    "drishti_received": ["Saturn"], "house": 3},
        "Sun":     {"rashi": "Leo",     "longitude": 132.4, "drishti_received": [], "house": 3},
        "Mercury": {"rashi": "Virgo",   "longitude": 169.0, "drishti_received": [], "house": 4},
        "Rahu":    {"rashi": "Taurus",  "longitude": 43.0,  "drishti_received": [], "house": 12},
        "Ketu":    {"rashi": "Scorpio", "longitude": 223.0, "drishti_received": [], "house": 6},
    },
    "houses": {
        "H1":  {"sign": "Gemini",      "lord": "Mercury", "planets": ["Saturn"]},
        "H2":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Jupiter"]},
        "H3":  {"sign": "Leo",         "lord": "Sun",     "planets": ["Sun", "Mars"]},
        "H4":  {"sign": "Virgo",       "lord": "Mercury", "planets": ["Venus", "Mercury"]},
        "H5":  {"sign": "Libra",       "lord": "Venus",   "planets": []},
        "H6":  {"sign": "Scorpio",     "lord": "Mars",    "planets": []},
        "H7":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": []},
        "H8":  {"sign": "Capricorn",   "lord": "Saturn",  "planets": []},
        "H9":  {"sign": "Aquarius",    "lord": "Saturn",  "planets": []},
        "H10": {"sign": "Pisces",      "lord": "Jupiter", "planets": []},
        "H11": {"sign": "Aries",       "lord": "Mars",    "planets": ["Moon"]},
        "H12": {"sign": "Taurus",      "lord": "Venus",   "planets": ["Rahu", "Ketu"]},
    },
    "house_strengths": {},
    "strengths": {
        "Moon":    {"strength": 45, "total_score": 45},
        "Venus":   {"strength": 30, "total_score": 30},
        "Jupiter": {"strength": 70, "total_score": 70},
        "Saturn":  {"strength": 65, "total_score": 65},
        "Mars":    {"strength": 50, "total_score": 50},
    },
    "karakas": {"Darakaraka": {"planet": "Saturn"}},
    "ashtakavarga": {},
    "vimshottari": {},
    "meta": {"dob": "1998-06-15", "lat": 28.6, "lon": 77.2},
}

USER_D9 = {
    "planets": {
        "Venus":   {"rashi": "Taurus",   "is_exalted": False, "drishti_received": []},
        "Jupiter": {"rashi": "Leo",      "is_exalted": False, "drishti_received": []},
        "Saturn":  {"rashi": "Capricorn","is_exalted": False, "drishti_received": []},
        "Mars":    {"rashi": "Capricorn","drishti_received": []},
        "Moon":    {"rashi": "Aries",    "drishti_received": []},
        "Sun":     {"rashi": "Aries",    "drishti_received": []},
        "Mercury": {"rashi": "Gemini",   "drishti_received": []},
        "Rahu":    {"rashi": "Scorpio",  "drishti_received": []},
        "Ketu":    {"rashi": "Taurus",   "drishti_received": []},
    },
    "houses": {
        "H1": {"sign": "Aries",       "lord": "Mars",    "planets": []},
        "H2": {"sign": "Taurus",      "lord": "Venus",   "planets": []},
        "H7": {"sign": "Libra",       "lord": "Venus",   "planets": ["Venus"]},
    },
    "house_strengths": {},
    "strengths": {"Venus": {"strength": 65}, "Jupiter": {"strength": 50}, "Saturn": {"strength": 65}},
}

# Enrich once
enrich_natal_with_dignity(USER_NATAL)
enrich_natal_with_afflictions(USER_NATAL, USER_D9)

geo = {"lat": 28.6, "lon": 77.2}
sample_date = date_type(2000, 3, 15)
jd = _date_to_jd(sample_date, 12.0)

N = 10  # number of timing samples

print("=" * 60)
print("SOULMATE PIPELINE PROFILING")
print("=" * 60)

# 1. Profile _build_synthetic_chart
print("\n--- _build_synthetic_chart ---")
t0 = time.perf_counter()
for _ in range(N):
    natal_b, d9_b = _build_synthetic_chart(jd, geo)
t1 = time.perf_counter()
avg_chart = (t1 - t0) / N * 1000
print(f"  Avg: {avg_chart:.1f} ms  (x{N})")

# 2. Break down chart building
print("\n--- Chart build breakdown ---")
t0 = time.perf_counter()
for _ in range(N):
    planets = calculate_planets(jd)
t1 = time.perf_counter()
print(f"  calculate_planets:    {(t1-t0)/N*1000:.1f} ms")

t0 = time.perf_counter()
for _ in range(N):
    planets2 = add_details(calculate_planets(jd))
t1 = time.perf_counter()
print(f"  add_details:          {(t1-t0)/N*1000:.1f} ms (incl planets)")

t0 = time.perf_counter()
for _ in range(N):
    houses = calculate_houses(jd, geo, planets=planets2)
t1 = time.perf_counter()
print(f"  calculate_houses:     {(t1-t0)/N*1000:.1f} ms")

t0 = time.perf_counter()
for _ in range(N):
    d9 = generate_d9_from_d1(planets2, houses)
t1 = time.perf_counter()
print(f"  generate_d9:          {(t1-t0)/N*1000:.1f} ms")

# Strength calculation
t0 = time.perf_counter()
for _ in range(N):
    try:
        from app.core.analysis.strength_calculator import calc_strength
        calc_strength(planets2, houses)
    except: pass
t1 = time.perf_counter()
print(f"  calc_strength:        {(t1-t0)/N*1000:.1f} ms")

# Karakas
t0 = time.perf_counter()
for _ in range(N):
    try:
        from app.core.analysis.karakas import calculate_chara_karakas
        calculate_chara_karakas(planets2)
    except: pass
t1 = time.perf_counter()
print(f"  calculate_karakas:    {(t1-t0)/N*1000:.1f} ms")

# Dignity enrichment
test_natal = {"planets": planets2, "houses": houses, "strengths": {}, "karakas": {}}
t0 = time.perf_counter()
for _ in range(N):
    test_natal.pop("dignity_resolved", None)
    enrich_natal_with_dignity(test_natal)
t1 = time.perf_counter()
print(f"  enrich_dignity:       {(t1-t0)/N*1000:.1f} ms")

# Affliction enrichment
t0 = time.perf_counter()
for _ in range(N):
    test_natal.pop("afflictions_resolved", None)
    enrich_natal_with_afflictions(test_natal, d9)
t1 = time.perf_counter()
print(f"  enrich_afflictions:   {(t1-t0)/N*1000:.1f} ms")

# 3. Profile _run_matching_safe
print("\n--- _run_matching_safe ---")
natal_b, d9_b = _build_synthetic_chart(jd, geo)
t0 = time.perf_counter()
for _ in range(N):
    _run_matching_safe(USER_NATAL, natal_b, USER_D9, d9_b)
t1 = time.perf_counter()
avg_match = (t1 - t0) / N * 1000
print(f"  Avg: {avg_match:.1f} ms  (x{N})")

# 4. Full eval point
print("\n--- Full _evaluate_point (chart + matching) ---")
t0 = time.perf_counter()
for _ in range(N):
    _evaluate_point(USER_NATAL, USER_D9, sample_date, 12.0, geo, 0.85, "Venus")
t1 = time.perf_counter()
avg_eval = (t1 - t0) / N * 1000
print(f"  Avg: {avg_eval:.1f} ms  (x{N})")

# 5. Matching engine only (without chart build)
print("\n--- generate_matching_report directly ---")
t0 = time.perf_counter()
for _ in range(N):
    generate_matching_report(USER_NATAL, natal_b, d9_a=USER_D9, d9_b=d9_b,
                             selected_filters=["nadi", "manglik", "bhakut"])
t1 = time.perf_counter()
avg_direct_match = (t1 - t0) / N * 1000
print(f"  Avg: {avg_direct_match:.1f} ms  (x{N})")

# 6. Estimate pipeline totals
print("\n" + "=" * 60)
print("ESTIMATED PIPELINE TIMES")
print("=" * 60)

# Exploration scan: ~200 dates × 6 hours × ~4 geos
exploration_evals = 200 * 6 * 4
t_exp = exploration_evals * avg_eval / 1000
print(f"  Exploration scan: ~{exploration_evals} evals × {avg_eval:.1f}ms = {t_exp:.0f}s")

# Main simulation: MAX_SIMULATIONS = 30000
from app.core.soulmate.config import MAX_SIMULATIONS, REFINE_MAX_EVALS
t_sim = MAX_SIMULATIONS * avg_eval / 1000
print(f"  Simulation (up to {MAX_SIMULATIONS}): {t_sim:.0f}s")

# Match refiner: REFINE_MAX_EVALS = 30000
t_ref = REFINE_MAX_EVALS * avg_eval / 1000
print(f"  Match refiner (up to {REFINE_MAX_EVALS}): {t_ref:.0f}s")

print(f"\n  TOTAL WORST CASE: {t_exp + t_sim + t_ref:.0f}s ({(t_exp + t_sim + t_ref)/60:.1f} min)")
print(f"\n  Per-eval cost breakdown:")
print(f"    Chart build:    {avg_chart:.1f}ms ({avg_chart/avg_eval*100:.0f}%)")
print(f"    Matching:       {avg_match:.1f}ms ({avg_match/avg_eval*100:.0f}%)")
print(f"    Overhead:       {max(0, avg_eval - avg_chart - avg_match):.1f}ms")
