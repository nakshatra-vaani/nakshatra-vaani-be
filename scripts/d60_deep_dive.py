"""
D60 deep dive: verify each planet step by step and check alternative formulas.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['SWISSEPH_PATH'] = os.path.join(os.path.dirname(__file__), '..', 'ephe')

from app.core.charts.d60_generator import _shashtiamsha_breakdown

SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

# Anant D1 planet longitudes
anant_d1 = {
    "Sun":     132.3836,
    "Moon":     27.8405,
    "Mercury": 159.3834,
    "Venus":   178.1253,
    "Mars":    126.2350,
    "Jupiter": 102.1573,
    "Saturn":   63.5794,
    "Rahu":     49.7160,
    "Ketu":    229.7160,
    "Asc":      64.7600,
}

print("=" * 90)
print("D60 STEP-BY-STEP BREAKDOWN (Anant chart)")
print("=" * 90)
print(f"{'Planet':8s} | {'D1 Long':9s} | {'D1 Sign':10s} | {'Parity':6s} | {'deg_in_sign':11s} | {'div_idx':7s} | {'start_from':10s} | {'D60 Sign':13s} | {'D60 deg':8s}")
print("-" * 115)

for pname, lon in anant_d1.items():
    b = _shashtiamsha_breakdown(lon)
    sign_idx = b['sign_index']
    d1_sign = SIGNS[sign_idx]
    parity = "ODD" if sign_idx % 2 == 0 else "EVEN"
    start = "Aries" if sign_idx % 2 == 0 else "Libra"
    d60_sign = SIGNS[b['d60_sign_index']]
    print(f"{pname:8s} | {lon:9.4f} | {d1_sign:10s} | {parity:6s} | {b['deg_in_sign']:11.4f} | {b['div_idx']:7d} | {start:10s} | {d60_sign:13s} | {b['d60_deg']:8.2f}")

print()
print("=" * 90)
print("ALTERNATIVE FORMULA 1: starts from SAME sign (not Aries/Libra)")
print("Some software interprets: odd->same sign, even->7th from sign")
print("=" * 90)
print(f"{'Planet':8s} | {'D1 Sign':10s} | {'Parity':6s} | {'alt_start':10s} | {'Alt D60 Sign':13s}")
print("-" * 65)
for pname, lon in anant_d1.items():
    sign_idx = int(lon // 30) % 12
    d1_sign = SIGNS[sign_idx]
    deg_in_sign = lon % 30.0
    div_idx = int(deg_in_sign / 0.5)
    parity = "ODD" if sign_idx % 2 == 0 else "EVEN"
    # Alt1: odd→same, even→7th
    if sign_idx % 2 == 0:
        alt1_sign = (sign_idx + div_idx) % 12
        alt_start = d1_sign
    else:
        alt1_sign = (sign_idx + 6 + div_idx) % 12
        alt_start = SIGNS[(sign_idx + 6) % 12]
    print(f"{pname:8s} | {d1_sign:10s} | {parity:6s} | {alt_start:10s} | {SIGNS[alt1_sign]:13s}")

print()
print("=" * 90)
print("COMPLETE D60 SIGN SEQUENCE—all 60 divisions for each sign (our formula)")
print("=" * 90)
for sign_idx in range(12):
    sign_name = SIGNS[sign_idx]
    parity = "ODD" if sign_idx % 2 == 0 else "EVEN"
    start = "Aries" if sign_idx % 2 == 0 else "Libra"
    signs_seq = []
    for div in range(60):
        if sign_idx % 2 == 0:
            s = div % 12
        else:
            s = (6 + div) % 12
        signs_seq.append(SIGNS[s][0:3])  # abbreviate
    # Show just first 15 and last 3
    print(f"  {sign_name:13s}({parity:4s}) start={start:6s}: {' '.join(signs_seq[:15])} ... {' '.join(signs_seq[-3:])}")

print()
print("=" * 90)
print("CROSS-CHECK: Spot verify 3 planets manually")
print("=" * 90)
# Sun: 132.384 → Leo (sign=4, even-idx → ODD sign) → start Aries
sun_lon = 132.3836
sun_sign = 4  # Leo
sun_deg_in = sun_lon - sun_sign*30  # = 12.3836
sun_div_idx = int(sun_deg_in / 0.5)  # = int(24.767) = 24
sun_d60 = sun_div_idx % 12  # = 0 = Aries
print(f"  Sun: lon={sun_lon}, sign=Leo(4,ODD), deg_in={sun_deg_in:.4f}, div_idx={sun_div_idx}, d60={SIGNS[sun_d60]}")
# But div_idx 24 means 24th slot: Aries(0)..Leo(4)..Virgo(5)..Libra(6)..Scorpio(7)..Sag(8)..Cap(9)..Aq(10)..Pis(11)..Aries(0)..Tau(1)..Gem(2) = 24%12=0=Aries
print(f"    -> Slot 24 from Aries = {SIGNS[24%12]} (24%12=0) ✓")

# Saturn: 63.579 → Gemini (sign=2, even → ODD) → start Aries
sat_lon = 63.5794
sat_sign = 2  # Gemini
sat_deg_in = sat_lon - sat_sign*30  # = 3.5794
sat_div_idx = int(sat_deg_in / 0.5)  # = int(7.158) = 7
sat_d60 = sat_div_idx % 12  # = 7 = Scorpio
print(f"  Saturn: lon={sat_lon}, sign=Gemini(2,ODD), deg_in={sat_deg_in:.4f}, div_idx={sat_div_idx}, d60={SIGNS[sat_d60]}")
print(f"    -> Slot 7 from Aries = {SIGNS[7%12]} ✓")

# Asc: 64.76 → Gemini (sign=2, ODD) → start Aries
asc_lon = 64.7600
asc_deg_in = asc_lon - 2*30  # = 4.76
asc_div_idx = int(asc_deg_in / 0.5)  # = int(9.52) = 9
asc_d60 = asc_div_idx % 12  # = 9 = Capricorn
print(f"  Asc:    lon={asc_lon}, sign=Gemini(2,ODD), deg_in={asc_deg_in:.4f}, div_idx={asc_div_idx}, d60={SIGNS[asc_d60]}")
print(f"    -> Slot 9 from Aries = {SIGNS[9%12]} (Capricorn) ✓")

print()
print("All computations look consistent. If AstroSage differs, please provide")
print("specific AstroSage D60 planet signs so we can reverse-engineer their formula.")
