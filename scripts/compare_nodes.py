"""Compare TRUE_NODE vs MEAN_NODE impact on divisional charts."""
import sys, os, swisseph as swe
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')
swe.set_ephe_path(os.path.join(os.path.dirname(__file__), '..', 'ephe'))

from app.core.charts.d9_generator import _navamsa_breakdown
from app.core.charts.d10_generator import _dashamsha_breakdown
from app.core.charts.d7_generator import _saptamsha_breakdown
from app.core.charts.d12_generator import _dwadashamsha_breakdown
from app.core.charts.d60_generator import _shashtiamsha_breakdown

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

# Anant's Julian Day  (2002-08-30 00:50 IST)
jd = 2452516.305555556
swe.set_sid_mode(swe.SIDM_LAHIRI)
flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED

# MEAN vs TRUE Rahu
mean_rahu = swe.calc_ut(jd, swe.MEAN_NODE, flags)[0][0]
true_rahu = swe.calc_ut(jd, swe.TRUE_NODE, flags)[0][0]
mean_ketu = (mean_rahu + 180) % 360
true_ketu = (true_rahu + 180) % 360

print(f"MEAN_NODE  Rahu: {mean_rahu:.6f}   Ketu: {mean_ketu:.6f}")
print(f"TRUE_NODE  Rahu: {true_rahu:.6f}   Ketu: {true_ketu:.6f}")
print(f"Difference: {abs(true_rahu - mean_rahu):.6f} degrees")
print()

# Compare across all divisional charts
header = f"{'Chart':5s} | {'Body':5s} | {'MEAN sign':13s} | {'TRUE sign':13s} | Match"
print(header)
print("-" * len(header))

charts = [
    ('D9',  _navamsa_breakdown,      'nav_sign_index'),
    ('D7',  _saptamsha_breakdown,    'd7_sign_index'),
    ('D10', _dashamsha_breakdown,    'd10_sign_index'),
    ('D12', _dwadashamsha_breakdown, 'd12_sign_index'),
    ('D60', _shashtiamsha_breakdown, 'd60_sign_index'),
]

diffs_found = 0
for chart_name, fn, key in charts:
    for pname, ml, tl in [('Rahu', mean_rahu, true_rahu), ('Ketu', mean_ketu, true_ketu)]:
        bm = fn(ml)
        bt = fn(tl)
        ms = SIGNS[bm[key]]
        ts = SIGNS[bt[key]]
        match = "OK" if ms == ts else "DIFF!"
        if ms != ts:
            diffs_found += 1
        print(f"{chart_name:5s} | {pname:5s} | {ms:13s} | {ts:13s} | {match}")

print()
if diffs_found:
    print(f"** {diffs_found} DIFFERENCES found between MEAN and TRUE nodes! **")
    print("AstroSage defaults to TRUE_NODE. Our app uses MEAN_NODE.")
    print("This explains Rahu/Ketu sign differences in divisional charts.")
else:
    print("No differences — MEAN and TRUE nodes give same signs for this chart.")

# Also get all other planets for full D9/D10 comparison table
print("\n" + "=" * 70)
print("FULL CHART COMPARISON — all planets (for user to compare with AstroSage)")
print("=" * 70)

# All planet longitudes from swisseph
planet_ids = [
    (swe.SUN, "Sun"), (swe.MOON, "Moon"), (swe.MERCURY, "Mercury"),
    (swe.VENUS, "Venus"), (swe.MARS, "Mars"), (swe.JUPITER, "Jupiter"),
    (swe.SATURN, "Saturn"),
]
planets = {}
for pid, pname in planet_ids:
    lon = swe.calc_ut(jd, pid, flags)[0][0]
    planets[pname] = lon

# Add Rahu/Ketu with TRUE_NODE (matching AstroSage)
planets["Rahu"] = true_rahu
planets["Ketu"] = true_ketu

for chart_name, fn, sign_key, deg_key in [
    ('D9',  _navamsa_breakdown,      'nav_sign_index',  'nav_deg'),
    ('D7',  _saptamsha_breakdown,    'd7_sign_index',   'd7_deg'),
    ('D10', _dashamsha_breakdown,    'd10_sign_index',  'd10_deg'),
    ('D12', _dwadashamsha_breakdown, 'd12_sign_index',  'd12_deg'),
    ('D60', _shashtiamsha_breakdown, 'd60_sign_index',  'd60_deg'),
]:
    print(f"\n--- {chart_name} (using TRUE_NODE for Rahu/Ketu) ---")
    for pname, lon in planets.items():
        b = fn(lon)
        d1_sign = SIGNS[int(lon // 30) % 12]
        div_sign = SIGNS[b[sign_key]]
        div_deg = b.get(deg_key, 0)
        print(f"  {pname:8s}: D1 {d1_sign:13s} {lon:9.4f}  ->  {chart_name} {div_sign:13s} {div_deg:6.2f}")

# House-wise mapping for D9
print("\n--- D9 HOUSE-WISE (Whole Sign from D9 Asc) ---")
asc_lon = swe.houses_ex(jd, 27.4924, 77.6737, b'W', flags)[1][0]  # Asc tropical
# Need sidereal asc
ayanamsa = swe.get_ayanamsa_ut(jd)
asc_sid = (asc_lon - ayanamsa) % 360
print(f"D1 Asc (sidereal): {asc_sid:.4f} ({SIGNS[int(asc_sid//30)%12]} {asc_sid%30:.4f})")
asc_d9 = _navamsa_breakdown(asc_sid)
d9_asc_sign = asc_d9['nav_sign_index']
d9_asc_deg = asc_d9['nav_deg']
print(f"D9 Asc: {SIGNS[d9_asc_sign]} {d9_asc_deg:.4f}")
print()

for h in range(1, 13):
    house_sign_idx = (d9_asc_sign + h - 1) % 12
    house_sign = SIGNS[house_sign_idx]
    planets_in_house = []
    for pname, lon in planets.items():
        b = _navamsa_breakdown(lon)
        if b['nav_sign_index'] == house_sign_idx:
            planets_in_house.append(pname)
    plist = ", ".join(planets_in_house) if planets_in_house else "---"
    print(f"  H{h:2d}: {house_sign:13s}  {plist}")
