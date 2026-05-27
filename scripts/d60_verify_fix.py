"""Quick D60 output test after fix."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

from app.core.charts.d60_generator import _shashtiamsha_breakdown, generate_d60_from_d1

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

anant_d1_planets = {
    'Sun':     {'longitude': 132.3836},
    'Moon':    {'longitude': 27.8405},
    'Mercury': {'longitude': 159.3834},
    'Venus':   {'longitude': 178.1253},
    'Mars':    {'longitude': 126.2350},
    'Jupiter': {'longitude': 102.1573},
    'Saturn':  {'longitude': 63.5794},
    'Rahu':    {'longitude': 49.7160},
    'Ketu':    {'longitude': 229.7160},
}
anant_d1_houses = {
    'Ascendant': {'degree': 64.7600},
}

result = generate_d60_from_d1(anant_d1_planets, anant_d1_houses)

chart_planets = result['planets']
meta = result['meta']
d60_asc = meta['ascendant_d60_degree']
asc_sign_idx = int(d60_asc // 30) % 12

print("D60 after fix (should match AstroSage):")
print(f"  Ascendant: {SIGNS[asc_sign_idx]} {d60_asc % 30:.2f}  (AstroSage: Pisces)")
print()

astrosage = {
    'Sun':'Leo','Moon':'Scorpio','Mercury':'Pisces','Venus':'Taurus',
    'Mars':'Leo','Jupiter':'Cancer','Saturn':'Capricorn','Rahu':'Leo','Ketu':'Aquarius',
}

all_ok = True
for p in ['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Rahu','Ketu']:
    rashi = chart_planets.get(p, {}).get('rashi', '?')
    exp = astrosage[p]
    ok = rashi == exp
    if not ok: all_ok = False
    print(f"  {p:8s}: {rashi:13s}  AstroSage={exp:13s}  {'OK' if ok else 'FAIL'}")

print()
print("Asc match:", SIGNS[asc_sign_idx] == 'Pisces')
print("ALL MATCH!" if all_ok else "Still issues!")

print()
print("House-wise D60:")
for h in range(1, 13):
    h_sign_idx = (asc_sign_idx + h - 1) % 12
    h_sign = SIGNS[h_sign_idx]
    plist = [p for p in ['Sun','Moon','Mercury','Venus','Mars','Jupiter','Saturn','Rahu','Ketu']
             if chart_planets.get(p, {}).get('rashi') == h_sign]
    is_asc = " (Asc)" if h == 1 else ""
    planets_str = ", ".join(plist) if plist else "---"
    print(f"  H{h:2d}: {h_sign:13s}{is_asc}  {planets_str}")
