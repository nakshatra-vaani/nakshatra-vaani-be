import sys, os
sys.path.insert(0, r'd:\astro_app')
os.chdir(r'd:\astro_app')

from app.core.analysis.remedies import generate_remedies

r = generate_remedies(
    {'Sun': {'rashi': 'Leo', 'longitude': 120}},
    {'Sun': {'strength': 50}},
    {'houses': {}}
)
print('Keys:', sorted(r.keys()))
print('Has afflicted_planets:', 'afflicted_planets' in r)
