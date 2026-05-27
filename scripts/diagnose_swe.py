"""
Diagnose: do app imports change SwissEph state?
Compare raw swisseph output before and after importing app modules.
"""
import sys, os, swisseph as swe
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

swe.set_ephe_path(os.path.join(os.path.dirname(__file__), '..', 'ephe'))
swe.set_sid_mode(swe.SIDM_LAHIRI)

flags = swe.FLG_SWIEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED
jd = 2452516.305555556

print("=== RAW SwissEph BEFORE app imports ===")
ayanamsa = swe.get_ayanamsa_ut(jd)
print(f"Ayanamsa: {ayanamsa:.6f}")
raw_before = {}
for pid, name in [(0,'Sun'),(1,'Moon'),(2,'Mercury'),(3,'Venus'),(4,'Mars'),(5,'Jupiter'),(6,'Saturn')]:
    pos = swe.calc_ut(jd, pid, flags)
    raw_before[name] = pos[0][0]
    print(f"  {name:8s}: {pos[0][0]:.6f}")
rpos = swe.calc_ut(jd, swe.MEAN_NODE, flags)
raw_before['Rahu'] = rpos[0][0]
print(f"  Rahu    : {rpos[0][0]:.6f}")

# NOW import app modules (which also call swe.set_sid_mode etc)
from app.core.calculators.planet_calculator import calculate_planets

print("\n=== RAW SwissEph AFTER app imports ===")
ayanamsa2 = swe.get_ayanamsa_ut(jd)
print(f"Ayanamsa: {ayanamsa2:.6f}")
raw_after = {}
for pid, name in [(0,'Sun'),(1,'Moon'),(2,'Mercury'),(3,'Venus'),(4,'Mars'),(5,'Jupiter'),(6,'Saturn')]:
    pos = swe.calc_ut(jd, pid, flags)
    raw_after[name] = pos[0][0]
    print(f"  {name:8s}: {pos[0][0]:.6f}")
rpos2 = swe.calc_ut(jd, swe.MEAN_NODE, flags)
raw_after['Rahu'] = rpos2[0][0]
print(f"  Rahu    : {rpos2[0][0]:.6f}")

print(f"\n=== App planet_calculator.calculate_planets(jd) ===")
planets = calculate_planets(jd)
for name in ['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Rahu','Ketu']:
    lon = planets[name]['longitude']
    print(f"  {name:8s}: {lon:.6f}")

# Check for differences
print("\n=== Differences ===")
any_diff = False
for name in ['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Rahu']:
    d = abs(raw_before[name] - raw_after[name])
    app_lon = planets[name]['longitude']
    d2 = abs(raw_before[name] - app_lon)
    if d > 0.0001 or d2 > 0.0001:
        any_diff = True
        print(f"  {name}: before={raw_before[name]:.6f} after={raw_after[name]:.6f} app={app_lon:.6f}  DIFF!")
    else:
        print(f"  {name}: all match ({raw_before[name]:.6f})")

if not any_diff:
    print("\n  All positions match — no swisseph state corruption from imports.")
