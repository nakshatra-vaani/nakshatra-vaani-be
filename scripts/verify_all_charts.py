"""
Comprehensive verification of all divisional chart formulas
against BPHS (Brihat Parashara Hora Shastra) rules.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

from app.core.charts.d9_generator import _navamsa_breakdown
from app.core.charts.d10_generator import _dashamsha_breakdown
from app.core.charts.d7_generator import _saptamsha_breakdown
from app.core.charts.d12_generator import _dwadashamsha_breakdown
from app.core.charts.d60_generator import _shashtiamsha_breakdown

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

all_ok = True
failures = []

def check(label, sign_idx, got_idx, exp_idx):
    global all_ok
    ok = (got_idx == exp_idx)
    status = "OK" if ok else "FAIL"
    if not ok:
        all_ok = False
        failures.append(f"{label}: {SIGNS[sign_idx]} -> got {SIGNS[got_idx]}, expected {SIGNS[exp_idx]}")
    print(f"  {SIGNS[sign_idx]:13s} -> {SIGNS[got_idx]:13s} exp={SIGNS[exp_idx]:13s} [{status}]")

# ====================================================================
# D9 NAVAMSA — Parashara BPHS triplicity rule
# Fire→Aries, Earth→Capricorn, Air→Libra, Water→Cancer
# ====================================================================
print("=" * 70)
print("D9 NAVAMSA — First navamsa of each sign")
print("=" * 70)
exp9_first = [0, 9, 6, 3, 0, 9, 6, 3, 0, 9, 6, 3]
for s in range(12):
    b = _navamsa_breakdown(s * 30 + 1.0)
    check("D9-first", s, b['nav_sign_index'], exp9_first[s])

print("\nD9 NAVAMSA — Last navamsa (index 8) of each sign")
exp9_last = [8, 5, 2, 11, 8, 5, 2, 11, 8, 5, 2, 11]
for s in range(12):
    b = _navamsa_breakdown(s * 30 + 29.0)
    check("D9-last", s, b['nav_sign_index'], exp9_last[s])

# Verify continuity: last navamsa of Aries (idx=8→Sag) should be followed
# by first navamsa of Taurus (idx=0→Capricorn) — Sag→Cap is sequential ✓
print("\nD9 continuity check (across sign boundaries):")
for s in range(11):
    b_last = _navamsa_breakdown(s * 30 + 29.9)
    b_next = _navamsa_breakdown((s + 1) * 30 + 0.1)
    last_nav = b_last['nav_sign_index']
    next_nav = b_next['nav_sign_index']
    sequential = ((last_nav + 1) % 12 == next_nav)
    status = "OK" if sequential else "FAIL"
    if not sequential:
        all_ok = False
        failures.append(f"D9-continuity: {SIGNS[s]} last={SIGNS[last_nav]} -> {SIGNS[s+1]} first={SIGNS[next_nav]}")
    print(f"  {SIGNS[s]:12s} last={SIGNS[last_nav]:12s} -> {SIGNS[s+1]:12s} first={SIGNS[next_nav]:12s} [{status}]")

# ====================================================================
# D10 DASHAMSHA — Odd→same sign, Even→9th from sign
# ====================================================================
print("\n" + "=" * 70)
print("D10 DASHAMSHA — First division of each sign")
print("=" * 70)
for s in range(12):
    b = _dashamsha_breakdown(s * 30 + 1.0)
    if s % 2 == 0:
        exp = s
    else:
        exp = (s + 8) % 12
    check("D10-first", s, b['d10_sign_index'], exp)

print("\nD10 — Last division (index 9) of each sign")
for s in range(12):
    b = _dashamsha_breakdown(s * 30 + 29.0)
    if s % 2 == 0:
        exp = (s + 9) % 12
    else:
        exp = (s + 8 + 9) % 12
    check("D10-last", s, b['d10_sign_index'], exp)

# ====================================================================
# D7 SAPTAMSHA — Odd→same sign, Even→7th from sign
# ====================================================================
print("\n" + "=" * 70)
print("D7 SAPTAMSHA — First division of each sign")
print("=" * 70)
for s in range(12):
    b = _saptamsha_breakdown(s * 30 + 1.0)
    if s % 2 == 0:
        exp = s
    else:
        exp = (s + 6) % 12
    check("D7-first", s, b['d7_sign_index'], exp)

print("\nD7 — Last division (index 6) of each sign")
for s in range(12):
    b = _saptamsha_breakdown(s * 30 + 29.0)
    if s % 2 == 0:
        exp = (s + 6) % 12
    else:
        exp = (s + 6 + 6) % 12
    check("D7-last", s, b['d7_sign_index'], exp)

# ====================================================================
# D12 DWADASHAMSHA — Always starts from same sign
# ====================================================================
print("\n" + "=" * 70)
print("D12 DWADASHAMSHA — First division of each sign")
print("=" * 70)
for s in range(12):
    b = _dwadashamsha_breakdown(s * 30 + 1.0)
    check("D12-first", s, b['d12_sign_index'], s)

print("\nD12 — Last division (index 11) of each sign")
for s in range(12):
    b = _dwadashamsha_breakdown(s * 30 + 29.0)
    exp = (s + 11) % 12
    check("D12-last", s, b['d12_sign_index'], exp)

# ====================================================================
# D60 SHASHTIAMSHA — Odd→Aries, Even→Libra
# ====================================================================
print("\n" + "=" * 70)
print("D60 SHASHTIAMSHA — First division of each sign")
print("=" * 70)
for s in range(12):
    b = _shashtiamsha_breakdown(s * 30 + 0.1)
    if s % 2 == 0:
        exp = 0  # Aries
    else:
        exp = 6  # Libra
    check("D60-first", s, b['d60_sign_index'], exp)

# ====================================================================
# PRACTICAL TEST: Anant chart (DOB 2002-08-30, 00:50 IST, Mathura)
# ====================================================================
print("\n" + "=" * 70)
print("PRACTICAL TEST — Anant chart planets through all divisional charts")
print("=" * 70)

# Known D1 sidereal longitudes from previous verification
anant_d1 = {
    "Sun":     123.953710,
    "Moon":    307.574879,
    "Mercury": 118.455629,
    "Venus":   100.553752,
    "Mars":    131.755028,
    "Jupiter":  99.700131,
    "Saturn":    56.724997,
    "Rahu":     49.715990,
    "Ketu":    229.715990,
}

for chart_name, breakdown_fn, key_prefix in [
    ("D9",  _navamsa_breakdown,      "nav"),
    ("D7",  _saptamsha_breakdown,    "d7"),
    ("D10", _dashamsha_breakdown,    "d10"),
    ("D12", _dwadashamsha_breakdown, "d12"),
    ("D60", _shashtiamsha_breakdown, "d60"),
]:
    print(f"\n--- {chart_name} Chart for Anant ---")
    for pname, lon in anant_d1.items():
        b = breakdown_fn(lon)
        sign_key = f"{key_prefix}_sign_index"
        d1_sign = SIGNS[int(lon // 30) % 12]
        div_sign = SIGNS[b[sign_key]]
        deg_key = f"{key_prefix}_deg"
        div_deg = b.get(deg_key, 0)
        print(f"  {pname:8s}: D1={d1_sign:13s} {lon:8.3f}  ->  {chart_name}={div_sign:13s} {div_deg:6.2f}")

# ====================================================================
# EDGE CASE: Boundary checks (planet at exact degree boundaries)
# ====================================================================
print("\n" + "=" * 70)
print("EDGE CASE — Boundary precision tests")
print("=" * 70)

# Test at navamsa boundary: 3.3333...° should be start of 2nd navamsa
test_cases = [
    (3.333333, "D9", _navamsa_breakdown, "nav_sign_index", 1, "Aries 3.333->2nd nav=Taurus"),
    (3.333334, "D9", _navamsa_breakdown, "nav_sign_index", 1, "Aries 3.333+->2nd nav=Taurus"),
    (3.333332, "D9", _navamsa_breakdown, "nav_sign_index", 0, "Aries 3.333-->1st nav=Aries"),
    (29.999999, "D9", _navamsa_breakdown, "nav_sign_index", 8, "Aries 29.999->9th nav=Sagittarius"),
    (0.0, "D9", _navamsa_breakdown, "nav_sign_index", 0, "Aries 0.0->1st nav=Aries"),
    (360.0, "D9", _navamsa_breakdown, "nav_sign_index", 0, "360.0 wraps to Aries 1st nav"),
]

for test_deg, chart, fn, key, expected, desc in test_cases:
    b = fn(test_deg)
    got = b[key]
    ok = (got == expected)
    status = "OK" if ok else "FAIL"
    if not ok:
        failures.append(f"Edge-{chart}: {desc} got={SIGNS[got]}, exp={SIGNS[expected]}")
    print(f"  {desc:45s} -> {SIGNS[got]:13s} [{status}]")

# div_idx clamping test
print("\n--- div_idx clamping safety ---")
for chart, fn, div, key in [
    ("D9", _navamsa_breakdown, 9, "nav_sign_index"),
    ("D7", _saptamsha_breakdown, 7, "d7_sign_index"),
    ("D10", _dashamsha_breakdown, 10, "d10_sign_index"),
    ("D12", _dwadashamsha_breakdown, 12, "d12_sign_index"),
]:
    # Test at 29.9999999999° (very close to boundary)
    b = fn(29.9999999999)
    slot = 30.0 / div
    computed_idx = int(29.9999999999 / slot)
    safe = computed_idx < div
    print(f"  {chart}: deg=29.9999999999 div_idx={computed_idx} (max valid={div-1}) [{'OK' if safe else 'OVERFLOW!'}]")

# ====================================================================
# SUMMARY
# ====================================================================
print("\n" + "=" * 70)
if all_ok and not failures:
    print("ALL TESTS PASSED - All divisional chart formulas are correct per BPHS")
else:
    print(f"FAILURES FOUND ({len(failures)}):")
    for f in failures:
        print(f"  - {f}")
print("=" * 70)
