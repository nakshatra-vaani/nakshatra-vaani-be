"""
Definitive full-pipeline test: compute D1 → all divisional charts
using the actual app code (planet_calculator + chart generators).
Output a table the user can directly compare with AstroSage.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

from app.core.calculators.planet_calculator import calculate_planets
from app.core.calculators.time_converter import to_julian_day
from app.core.calculators.geo_handler import get_location
from app.core.calculators.house_calculator import calculate_houses
from app.core.calculators.derived_params import add_details
from app.core.analysis.aspects_analyzer import find_aspects

from app.core.charts.d9_generator import _navamsa_breakdown, generate_d9_from_d1
from app.core.charts.d7_generator import _saptamsha_breakdown, generate_d7_from_d1
from app.core.charts.d10_generator import _dashamsha_breakdown, generate_d10_from_d1
from app.core.charts.d12_generator import _dwadashamsha_breakdown, generate_d12_from_d1
from app.core.charts.d60_generator import _shashtiamsha_breakdown, generate_d60_from_d1

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

# ======================================================================
# Step 1: Compute D1 exactly as the app does
# ======================================================================
print("=" * 80)
print("STEP 1: D1 COMPUTATION via app pipeline")
print("(Anant — DOB 2002-08-30, 00:50 IST, Mathura)")
print("=" * 80)

# Geo
geo = get_location("Mathura")
print(f"  Geo: {geo}")

# Time → JD
from types import SimpleNamespace
data = SimpleNamespace(dob="2002-08-30", time="00:50", place="Mathura")
jd, tz = to_julian_day(data.dob, data.time, geo)
print(f"  JD: {jd:.6f}  TZ: {tz}")

# Planets
planets = calculate_planets(jd)
planets = add_details(planets)
print(f"\n  D1 Planets (sidereal Lahiri):")
for p in ["Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Rahu","Ketu"]:
    pd = planets.get(p, {})
    lon = pd.get("longitude", 0)
    rashi = pd.get("rashi", SIGNS[int(lon//30)%12])
    deg = lon % 30
    retro = " (R)" if pd.get("retro") else ""
    print(f"    {p:8s}: {lon:9.4f}  {rashi:13s} {deg:6.2f}{retro}")

# Houses & Ascendant
aspects = find_aspects(planets)
houses = calculate_houses(jd, geo, planets, aspects)

asc_data = houses.get("Ascendant") or houses.get("H1", {})
asc_deg = asc_data.get("degree", 0)
asc_sign = SIGNS[int(asc_deg // 30) % 12] if asc_deg else "?"
print(f"\n  D1 Ascendant: {asc_deg:.4f} ({asc_sign} {asc_deg % 30:.4f})")

# ======================================================================
# Step 2: Generate ALL divisional charts through actual generators
# ======================================================================
print("\n" + "=" * 80)
print("STEP 2: DIVISIONAL CHARTS via actual generators")
print("=" * 80)

chart_generators = [
    ("D9 (Navamsa)",       generate_d9_from_d1),
    ("D7 (Saptamsha)",     generate_d7_from_d1),
    ("D10 (Dashamsha)",    generate_d10_from_d1),
    ("D12 (Dwadashamsha)", generate_d12_from_d1),
    ("D60 (Shashtiamsha)", generate_d60_from_d1),
]

for chart_name, gen_fn in chart_generators:
    print(f"\n{'─' * 80}")
    print(f"  {chart_name}")
    print(f"{'─' * 80}")

    result = gen_fn(planets, houses)
    chart_planets = result.get("planets", {})
    chart_houses = result.get("houses", {})

    # Get chart ascendant
    chart_asc_deg = result.get("meta", {}).get(
        list(k for k in result.get("meta", {}) if "ascendant" in k.lower())[0] if
        any("ascendant" in k.lower() for k in result.get("meta", {})) else "x", 0
    )
    chart_asc_sign = SIGNS[int(chart_asc_deg // 30) % 12] if chart_asc_deg else "?"
    print(f"  Ascendant: {chart_asc_deg:.4f} ({chart_asc_sign} {chart_asc_deg % 30:.4f})")

    # Planet table
    print(f"  {'Planet':8s} | {'Sign':13s} | {'Degree':8s}")
    print(f"  {'-'*8}-+-{'-'*13}-+-{'-'*8}")
    for p in ["Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Rahu","Ketu"]:
        pd = chart_planets.get(p, {})
        rashi = pd.get("rashi", "?")
        deg = pd.get("degree_in_sign", pd.get("longitude", 0) % 30)
        print(f"  {p:8s} | {rashi:13s} | {deg:8.2f}")

    # House-wise view
    asc_sign_idx = int(chart_asc_deg // 30) % 12
    print(f"\n  House-wise layout:")
    for h in range(1, 13):
        h_sign_idx = (asc_sign_idx + h - 1) % 12
        h_sign = SIGNS[h_sign_idx]
        plist = []
        for p in ["Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn","Rahu","Ketu"]:
            pd = chart_planets.get(p, {})
            p_sign = pd.get("rashi", "")
            if p_sign == h_sign:
                plist.append(p)
        line = ", ".join(plist) if plist else "---"
        # Check if house data exists
        h_key = f"H{h}"
        h_data = chart_houses.get(h_key, {})
        h_planets = h_data.get("planets", []) if isinstance(h_data, dict) else []
        print(f"    H{h:2d}: {h_sign:13s}  {line}")

print("\n" + "=" * 80)
print("Compare the above with AstroSage charts (same birth data).")
print("If differences exist, they are likely due to:")
print("  1. Birth time interpretation (even 1 min matters for lagna)")
print("  2. Rahu/Ketu: we use MEAN_NODE, AstroSage uses TRUE_NODE")
print("  3. Ayanamsa micro-differences at division boundaries")
print("=" * 80)
