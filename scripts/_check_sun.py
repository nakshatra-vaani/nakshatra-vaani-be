"""Quick check of Sun's actual data in Anant's chart."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from app.core.services.soulmate_service import _fetch_d1
KID = "699b73a61aab59f217e67458"
natal = _fetch_d1(KID)

sun = natal["planets"]["Sun"]
mars = natal["planets"]["Mars"]
print(f"Sun:  rashi={sun.get('rashi')}, house={sun.get('house')}, lon={sun.get('longitude')}")
print(f"      is_exalted={sun.get('is_exalted')}, own_signs=Leo")
print(f"Mars: rashi={mars.get('rashi')}, house={mars.get('house')}, lon={mars.get('longitude')}")
print(f"      is_combust={mars.get('is_combust')}")

# Check house placement
for hk, hv in natal.get("houses", {}).items():
    plist = hv.get("planets", [])
    if "Sun" in plist or "Mars" in plist:
        print(f"  {hk}: sign={hv.get('sign')}, planets={plist}")
