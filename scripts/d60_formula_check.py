"""Reverse-engineer AstroSage D60 formula from user-provided chart data."""
SIGNS = ['Aries','Taurus','Gemini','Cancer','Leo','Virgo',
         'Libra','Scorpio','Sagittarius','Capricorn','Aquarius','Pisces']

anant_d1 = {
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

# AstroSage D60 chart per user:
# Asc=Pisces(12th rashi), Mer=Pisces, Ven=Taurus(H3), Jup=Cancer(H5)
# Sun+Mars+Rahu=Leo(H6), Moon=Scorpio(H9/8th rashi), Sat=Capricorn(H11/10th rashi), Ketu=Aquarius(H12/11th rashi)
astrosage = {
    'Asc':     'Pisces',
    'Sun':     'Leo',
    'Moon':    'Scorpio',
    'Mercury': 'Pisces',
    'Venus':   'Taurus',
    'Mars':    'Leo',
    'Jupiter': 'Cancer',
    'Saturn':  'Capricorn',
    'Rahu':    'Leo',
    'Ketu':    'Aquarius',
}

print("=" * 80)
print("Testing formula: d60_sign = (sign + div_idx) % 12  [start from same sign]")
print("This is the same logic as D12 — always begins from the sign itself")
print("=" * 80)

all_match = True
for pname, lon in anant_d1.items():
    sign = int(lon // 30) % 12
    deg_in_sign = lon % 30.0
    div_idx = int(deg_in_sign / 0.5)
    d60_sign = (sign + div_idx) % 12
    got = SIGNS[d60_sign]
    exp = astrosage[pname]
    ok = (got == exp)
    if not ok:
        all_match = False
    status = "OK" if ok else "FAIL"
    print(f"  {pname:8s}: D1={SIGNS[sign]:13s} deg={deg_in_sign:6.3f} idx={div_idx:3d}  ->  {got:13s}  AstroSage={exp:13s}  [{status}]")

print()
print("RESULT:", "ALL MATCH - formula confirmed!" if all_match else "Still mismatches!")
print()

# Also show what OLD buggy formula was giving
print("=" * 80)
print("Old (buggy) formula: odd→Aries, even→Libra")
print("=" * 80)
for pname, lon in anant_d1.items():
    sign = int(lon // 30) % 12
    deg_in_sign = lon % 30.0
    div_idx = int(deg_in_sign / 0.5)
    if sign % 2 == 0:
        old = div_idx % 12
    else:
        old = (6 + div_idx) % 12
    exp = astrosage[pname]
    ok = SIGNS[old] == exp
    print(f"  {pname:8s}: old={SIGNS[old]:13s}  correct={exp:13s}  {'OK' if ok else 'WRONG'}")
