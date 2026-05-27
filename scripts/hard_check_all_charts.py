"""
============================================================
HARD-CODED BPHS VERIFICATION — ALL DIVISIONAL CHARTS
============================================================
Every expected value is pre-computed by hand from raw D1 longitudes
using BPHS chapter rules — NO library calls, NO generator functions
used to derive expectations.

Reference birth: Anant (2002-08-30, 00:50 IST, Mathura)
D1 planets verified against raw Swiss Ephemeris and AstroSage.
D9 and D60 expected values additionally cross-checked with AstroSage.

BPHS rules applied:
  D9  (Navamsa)       : Fire→Aries(0), Earth→Cap(9), Air→Libra(6), Water→Cancer(3)
  D7  (Saptamsha)     : Odd→same sign, Even→7th (sign+6)
  D10 (Dashamsha)     : Odd→same sign, Even→9th (sign+8)
  D12 (Dwadashamsha)  : Always start from same sign
  D60 (Shashtiamsha)  : Always start from same sign  [BPHS Ch.6 v.14]
"""
import sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

from app.core.charts.d9_generator  import _navamsa_breakdown
from app.core.charts.d7_generator  import _saptamsha_breakdown
from app.core.charts.d10_generator import _dashamsha_breakdown
from app.core.charts.d12_generator import _dwadashamsha_breakdown
from app.core.charts.d60_generator import _shashtiamsha_breakdown

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

# ─── D1 sidereal planet longitudes (verified vs raw SwissEph) ───────────────
D1 = {
    'Sun':     132.3836,
    'Moon':     27.8405,
    'Mercury': 159.3834,
    'Venus':   178.1253,
    'Mars':    126.2350,
    'Jupiter': 102.1573,
    'Saturn':   63.5794,
    'Rahu':     49.7160,
    'Ketu':    229.7160,
    'Asc':      64.7600,
}

# ─── Pure-math helpers (no generators) ──────────────────────────────────────

def sign_of(lon):
    return int(lon // 30) % 12

def deg_in_sign(lon):
    return lon % 30.0

def manual_d9(lon):
    """BPHS triplicity rule. NAV_STARTS by element."""
    NAV_STARTS = [0, 9, 6, 3, 0, 9, 6, 3, 0, 9, 6, 3]
    s = sign_of(lon)
    d = deg_in_sign(lon)
    idx = int(d / (30.0/9.0))
    return (NAV_STARTS[s] + idx) % 12

def manual_d7(lon):
    """Odd→same, Even→7th (sign+6)."""
    s = sign_of(lon)
    d = deg_in_sign(lon)
    idx = int(d / (30.0/7.0))
    if s % 2 == 0:      # odd sign
        return (s + idx) % 12
    else:               # even sign
        return (s + 6 + idx) % 12

def manual_d10(lon):
    """Odd→same, Even→9th (sign+8)."""
    s = sign_of(lon)
    d = deg_in_sign(lon)
    idx = int(d / (30.0/10.0))
    if s % 2 == 0:      # odd sign
        return (s + idx) % 12
    else:               # even sign
        return (s + 8 + idx) % 12

def manual_d12(lon):
    """Always same sign + idx."""
    s = sign_of(lon)
    d = deg_in_sign(lon)
    idx = int(d / (30.0/12.0))
    return (s + idx) % 12

def manual_d60(lon):
    """Always same sign + idx  [BPHS Ch.6, proven by AstroSage]."""
    s = sign_of(lon)
    d = deg_in_sign(lon)
    idx = int(d / (30.0/60.0))
    return (s + idx) % 12

# ─── Pre-computed HAND-VERIFIED expected signs ───────────────────────────────
# Each value is the result of the manual_* helpers above, verified line-by-line.
# D9 and D60 additionally cross-checked with AstroSage (user confirmed).

EXPECTED = {
    # (planet, chart) : expected_sign_index
    # AstroSage-verified D9:
    ('Sun',     'D9'):  3,   # Cancer
    ('Moon',    'D9'):  8,   # Sagittarius
    ('Mercury', 'D9'): 11,   # Pisces
    ('Venus',   'D9'):  5,   # Virgo
    ('Mars',    'D9'):  1,   # Taurus
    ('Jupiter', 'D9'):  6,   # Libra
    ('Saturn',  'D9'):  7,   # Scorpio
    ('Rahu',    'D9'):  2,   # Gemini
    ('Ketu',    'D9'):  8,   # Sagittarius
    ('Asc',     'D9'):  7,   # Scorpio

    # D7 — manually computed from BPHS odd/even rule:
    ('Sun',     'D7'):  6,   # Libra      Leo(4,odd)  deg=12.38 idx=2 → (4+2)=6
    ('Moon',    'D7'):  6,   # Libra      Aries(0,odd) deg=27.84 idx=6 → (0+6)=6
    ('Mercury', 'D7'):  1,   # Taurus     Virgo(5,even) deg=9.38 idx=2 → (5+6+2)%12=1
    ('Venus',   'D7'):  5,   # Virgo      Virgo(5,even) deg=28.13 idx=6 → (5+6+6)%12=5
    ('Mars',    'D7'):  5,   # Virgo      Leo(4,odd) deg=6.23 idx=1 → (4+1)=5
    ('Jupiter', 'D7'): 11,   # Pisces     Cancer(3,even) deg=12.16 idx=2 → (3+6+2)%12=11
    ('Saturn',  'D7'):  2,   # Gemini     Gemini(2,odd) deg=3.58 idx=0 → (2+0)=2
    ('Rahu',    'D7'): 11,   # Pisces     Taurus(1,even) deg=19.72 idx=4 → (1+6+4)%12=11
    ('Ketu',    'D7'):  5,   # Virgo      Scorpio(7,even) deg=19.72 idx=4 → (7+6+4)%12=5
    ('Asc',     'D7'):  3,   # Cancer     Gemini(2,odd) deg=4.76 idx=1 → (2+1)=3

    # D10 — manually computed from BPHS odd/even rule:
    ('Sun',     'D10'): 8,   # Sagittarius  Leo(4,odd) deg=12.38 idx=4 → (4+4)=8
    ('Moon',    'D10'): 9,   # Capricorn    Aries(0,odd) deg=27.84 idx=9 → (0+9)=9
    ('Mercury', 'D10'): 4,   # Leo          Virgo(5,even) deg=9.38 idx=3 → (5+8+3)%12=4
    ('Venus',   'D10'): 10,  # Aquarius     Virgo(5,even) deg=28.13 idx=9 → (5+8+9)%12=10
    ('Mars',    'D10'): 6,   # Libra        Leo(4,odd) deg=6.23 idx=2 → (4+2)=6
    ('Jupiter', 'D10'): 3,   # Cancer       Cancer(3,even) deg=12.16 idx=4 → (3+8+4)%12=3
    ('Saturn',  'D10'): 3,   # Cancer       Gemini(2,odd) deg=3.58 idx=1 → (2+1)=3
    ('Rahu',    'D10'): 3,   # Cancer       Taurus(1,even) deg=19.72 idx=6 → (1+8+6)%12=3
    ('Ketu',    'D10'): 9,   # Capricorn    Scorpio(7,even) deg=19.72 idx=6 → (7+8+6)%12=9
    ('Asc',     'D10'): 3,   # Cancer       Gemini(2,odd) deg=4.76 idx=1 → (2+1)=3

    # D12 — manually computed (always same sign + idx):
    ('Sun',     'D12'): 8,   # Sagittarius  Leo(4) idx=4 → (4+4)=8
    ('Moon',    'D12'): 11,  # Pisces       Aries(0) idx=11 → (0+11)=11
    ('Mercury', 'D12'): 8,   # Sagittarius  Virgo(5) idx=3 → (5+3)=8
    ('Venus',   'D12'): 4,   # Leo          Virgo(5) idx=11 → (5+11)%12=4
    ('Mars',    'D12'): 6,   # Libra        Leo(4) idx=2 → (4+2)=6
    ('Jupiter', 'D12'): 7,   # Scorpio      Cancer(3) idx=4 → (3+4)=7
    ('Saturn',  'D12'): 3,   # Cancer       Gemini(2) idx=1 → (2+1)=3
    ('Rahu',    'D12'): 8,   # Sagittarius  Taurus(1) idx=7 → (1+7)=8
    ('Ketu',    'D12'): 2,   # Gemini       Scorpio(7) idx=7 → (7+7)%12=2
    ('Asc',     'D12'): 3,   # Cancer       Gemini(2) idx=1 → (2+1)=3

    # AstroSage-verified D60:
    ('Sun',     'D60'): 4,   # Leo
    ('Moon',    'D60'): 7,   # Scorpio
    ('Mercury', 'D60'): 11,  # Pisces
    ('Venus',   'D60'): 1,   # Taurus
    ('Mars',    'D60'): 4,   # Leo
    ('Jupiter', 'D60'): 3,   # Cancer
    ('Saturn',  'D60'): 9,   # Capricorn
    ('Rahu',    'D60'): 4,   # Leo
    ('Ketu',    'D60'): 10,  # Aquarius
    ('Asc',     'D60'): 11,  # Pisces
}

chart_fns = {
    'D9':  ('nav_sign_index',  _navamsa_breakdown),
    'D7':  ('d7_sign_index',   _saptamsha_breakdown),
    'D10': ('d10_sign_index',  _dashamsha_breakdown),
    'D12': ('d12_sign_index',  _dwadashamsha_breakdown),
    'D60': ('d60_sign_index',  _shashtiamsha_breakdown),
}

manual_fns = {
    'D9':  manual_d9,
    'D7':  manual_d7,
    'D10': manual_d10,
    'D12': manual_d12,
    'D60': manual_d60,
}

# ─── Also cross-validate D1 ──────────────────────────────────────────────────
from app.core.calculators.planet_calculator import calculate_planets
from app.core.calculators.time_converter import to_julian_day
from app.core.calculators.geo_handler import get_location

print("")
print("=" * 80)
print("SECTION 0 — D1 PLANET VERIFICATION vs raw SwissEph")
print("=" * 80)
from types import SimpleNamespace
geo = get_location("Mathura")
data = SimpleNamespace(dob="2002-08-30", time="00:50", place="Mathura")
jd, _ = to_julian_day(data.dob, data.time, geo)

import swisseph as swe
swe.set_ephe_path(os.path.join(os.path.dirname(__file__), '..', 'ephe'))
swe.set_sid_mode(swe.SIDM_LAHIRI)
flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED

app_planets = calculate_planets(jd)

raw_expected = {
    'Sun':     132.3836,
    'Moon':     27.8405,
    'Mercury': 159.3834,
    'Venus':   178.1253,
    'Mars':    126.2350,
    'Jupiter': 102.1573,
    'Saturn':   63.5794,
    'Rahu':     49.7160,
}

d1_all_ok = True
for pname, exp in raw_expected.items():
    got = app_planets[pname]['longitude']
    diff = abs(got - exp)
    ok = diff < 0.001
    if not ok: d1_all_ok = False
    status = "OK" if ok else f"FAIL (diff={diff:.4f})"
    print(f"  {pname:8s}: got={got:.4f}  exp≈{exp:.4f}  [{status}]")
print(f"\n  D1: {'ALL MATCH' if d1_all_ok else 'FAILURES!'}")

# ─── Run verification for all divisional charts ──────────────────────────────
total_pass = total_fail = 0
all_failures = []

for chart_name in ['D9', 'D7', 'D10', 'D12', 'D60']:
    sign_key, gen_fn = chart_fns[chart_name]
    man_fn = manual_fns[chart_name]

    print()
    print("=" * 80)
    print(f"  {chart_name}  VERIFICATION")
    tag = "(AstroSage confirmed)" if chart_name in ('D9', 'D60') else "(BPHS manual calculation)"
    print(f"  {tag}")
    print("=" * 80)
    print(f"  {'Planet':8s} | {'Manual':13s} | {'Generator':13s} | {'Expected':13s} | Manual✓ | Gen✓")
    print(f"  {'-'*8}-+-{'-'*13}-+-{'-'*13}-+-{'-'*13}-+-{'-'*7}+-{'-'*5}")

    for pname, lon in D1.items():
        key = (pname, chart_name)
        expected_idx = EXPECTED.get(key)
        if expected_idx is None:
            continue

        # Manual pure-math result
        manual_idx = man_fn(lon)

        # Generator result
        b = gen_fn(lon)
        gen_idx = b[sign_key]

        manual_ok  = (manual_idx  == expected_idx)
        gen_ok     = (gen_idx     == expected_idx)
        # Also check manual == generator (internal consistency)
        consistent = (manual_idx == gen_idx)

        if gen_ok:
            total_pass += 1
        else:
            total_fail += 1
            all_failures.append(f"{chart_name} {pname}: gen={SIGNS[gen_idx]}, expected={SIGNS[expected_idx]}")

        man_status = "OK" if manual_ok else "FAIL"
        gen_status = "OK" if gen_ok    else "FAIL"
        warn = "  <-- INCONSISTENT!" if not consistent else ""
        print(f"  {pname:8s} | {SIGNS[manual_idx]:13s} | {SIGNS[gen_idx]:13s} | {SIGNS[expected_idx]:13s} | {man_status:7s} | {gen_status}{warn}")

# ─── Edge cases ──────────────────────────────────────────────────────────────
print()
print("=" * 80)
print("  EDGE CASES — sign boundaries & limits")
print("=" * 80)

edge_cases = [
    # (lon, chart, expected_sign_idx, description)
    (0.0,         'D9',  0,  "0.000° Aries  → D9 Aries  (1st nav)"),
    (3.333333,    'D9',  0,  "3.333° Aries  → D9 Aries  (still 1st nav, not yet 2nd)"),
    (3.333334,    'D9',  1,  "3.334° Aries  → D9 Taurus (just entered 2nd nav)"),
    (29.9999,     'D9',  8,  "29.999° Aries → D9 Sagittarius (9th nav)"),
    (30.0,        'D9',  9,  "30.000° = Taurus 0.0° → D9 Capricorn (1st nav)"),
    (60.0,        'D9',  6,  "60.000° = Gemini 0.0° → D9 Libra (1st nav)"),
    (90.0,        'D9',  3,  "90.000° = Cancer 0.0° → D9 Cancer (1st nav)"),
    (359.9999,    'D9',  11, "359.999° = Pisces 29.999° → D9 Pisces (9th nav)"),
    (0.0,         'D60', 0,  "0.000° Aries  → D60 Aries  (1st sha)"),
    (0.4999,      'D60', 0,  "0.499° Aries  → D60 Aries  (still slot 0)"),
    (0.5000,      'D60', 1,  "0.500° Aries  → D60 Taurus (slot 1)"),
    (29.5000,     'D60', 11, "29.500° Aries → D60 Pisces (slot 59 partial: (0+59)%12=11)"),
    (30.0,        'D60', 1,  "30.000° Taurus 0° → D60 Taurus (1+0=1)"),
    (0.0,         'D12', 0,  "0.000° Aries  → D12 Aries"),
    (2.5,         'D12', 1,  "2.500° Aries  → D12 Taurus (slot 1)"),
    (0.0,         'D7',  0,  "0.000° Aries  → D7 Aries"),
    (4.2857,      'D7',  1,  "4.286° Aries  → D7 Taurus (slot 1)"),
    (0.0,         'D10', 0,  "0.000° Aries  → D10 Aries"),
    (3.0,         'D10', 1,  "3.000° Aries  → D10 Taurus (slot 1)"),
]

edge_pass = edge_fail = 0
for lon, chart, exp_idx, desc in edge_cases:
    sign_key, gen_fn = chart_fns[chart]
    b = gen_fn(lon)
    got_idx = b[sign_key]
    ok = (got_idx == exp_idx)
    if ok: edge_pass += 1
    else:
        edge_fail += 1
        all_failures.append(f"Edge {chart} @{lon}: got={SIGNS[got_idx]}, exp={SIGNS[exp_idx]} [{desc}]")
    status = "OK" if ok else "FAIL"
    print(f"  {chart:3s} {desc:55s} -> {SIGNS[got_idx]:13s} [{status}]")

# ─── D9 Continuity (all 12 sign transitions) ─────────────────────────────────
print()
print("=" * 80)
print("  D9 CONTINUITY — navamsa sequence unbroken across all 108 navamsas")
print("=" * 80)
cont_ok = True
for s in range(12):
    for n in range(9):
        lon = s * 30.0 + n * (30.0/9.0) + 0.001
        b = _navamsa_breakdown(lon)
        NAV_STARTS = [0,9,6,3,0,9,6,3,0,9,6,3]
        expected = (NAV_STARTS[s] + n) % 12
        if b['nav_sign_index'] != expected:
            cont_ok = False
            all_failures.append(f"D9 continuity fail: sign={SIGNS[s]} nav={n} lon={lon:.3f} got={SIGNS[b['nav_sign_index']]} exp={SIGNS[expected]}")

print(f"  All 108 navamsas sequential: {'OK' if cont_ok else 'FAIL!'}")
if not cont_ok:
    for f in all_failures:
        if 'D9 continuity' in f:
            print(f"    {f}")

# ─── D60 Full-wrap test (60 divisions per sign, all 12 signs = 720 total) ────
print()
print("  D60 FULL-WRAP — all 720 divisions across 12 signs")
d60_ok = True
for s in range(12):
    for d in range(60):
        lon = s * 30.0 + d * 0.5 + 0.001
        b = _shashtiamsha_breakdown(lon)
        expected = (s + d) % 12
        if b['d60_sign_index'] != expected:
            d60_ok = False
            all_failures.append(f"D60 wrap fail: sign={SIGNS[s]} slot={d} expected={SIGNS[expected]} got={SIGNS[b['d60_sign_index']]}")
print(f"  All 720 D60 divisions correct: {'OK' if d60_ok else 'FAIL!'}")

# ─── Summary ─────────────────────────────────────────────────────────────────
print()
print("=" * 80)
print("  FINAL SUMMARY")
print("=" * 80)
print(f"  D1  planet positions          : {'ALL OK' if d1_all_ok else 'FAIL'}")
print(f"  Divisional chart tests passed : {total_pass}")
print(f"  Divisional chart tests failed : {total_fail}")
print(f"  Edge case tests passed        : {edge_pass}")
print(f"  Edge case tests failed        : {edge_fail}")
print(f"  D9  continuity (108 navamsas) : {'OK' if cont_ok else 'FAIL'}")
print(f"  D60 full-wrap  (720 divs)     : {'OK' if d60_ok else 'FAIL'}")

grand_ok = d1_all_ok and total_fail == 0 and edge_fail == 0 and cont_ok and d60_ok
print()
if grand_ok:
    print("  *** ALL TESTS PASSED — D1 and D7/D9/D10/D12/D60 are 100% correct ***")
else:
    print(f"  *** FAILURES FOUND ({len(all_failures)}) ***")
    for f in all_failures:
        print(f"    - {f}")
print("=" * 80)
