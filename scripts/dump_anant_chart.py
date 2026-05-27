"""Quick dump of Anant's D1 + D9 chart data."""
import sys, os, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
logging.basicConfig(level=logging.WARNING)

from app.core.services.soulmate_service import _fetch_d1, _fetch_d9

kid = "699b73a61aab59f217e67458"
natal = _fetch_d1(kid)
d9 = _fetch_d9(kid, natal)

lagna = natal.get("lagna", {})
print("=== D1 ===")
print("Lagna:", lagna)
planets = natal.get("planets", {})
for p in ["Moon", "Venus", "Mars", "Jupiter", "Saturn", "Rahu", "Ketu", "Sun", "Mercury"]:
    pd = planets.get(p, {})
    rashi = pd.get("rashi", "?")
    lon = pd.get("longitude", 0)
    house = pd.get("house", "?")
    nak = pd.get("nakshatra", "?")
    nak_idx = pd.get("nakshatra_index", "?")
    deg = pd.get("degree_in_sign", 0)
    print(f"  {p:10s}: {rashi:12s} lon={lon:7.2f} deg_in_sign={deg:6.2f} house={house} nak={nak} idx={nak_idx}")

print()
print("=== D9 ===")
d9_lagna = d9.get("lagna", d9.get("houses", {}).get("H1", {}))
print("D9 Lagna:", d9_lagna)
d9_houses = d9.get("houses", {})
for hi in range(1, 13):
    h = d9_houses.get(f"H{hi}", {})
    sign = h.get("sign", "?")
    plts = h.get("planets", [])
    print(f"  D9 H{hi:2d}: {sign:12s} planets={plts}")

d9_planets = d9.get("planets", {})
print()
for p in ["Moon", "Venus", "Mars", "Jupiter", "Saturn", "Rahu", "Ketu", "Sun", "Mercury"]:
    pd = d9_planets.get(p, {})
    rashi = pd.get("rashi", "?")
    lon = pd.get("longitude", 0)
    print(f"  D9 {p:10s}: {rashi:12s} lon={lon:7.2f}")

karakas = natal.get("karakas", {})
print()
print("=== Karakas ===")
for p, kd in karakas.items():
    if isinstance(kd, dict):
        karaka = kd.get("karaka", "?")
        deg = kd.get("degree_in_sign", 0)
        print(f"  {p:10s}: {karaka:4s} deg={deg:.2f}")

# Compute SIGN_LORDS
SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter"
}
print()
d9_lagna_sign = d9_lagna.get("sign", "?") if isinstance(d9_lagna, dict) else "?"
d9_h7_sign = d9_houses.get("H7", {}).get("sign", "?")
d9_lagna_lord = SIGN_LORDS.get(d9_lagna_sign, "?")
d9_h7_lord = SIGN_LORDS.get(d9_h7_sign, "?")
print(f"D9 Lagna sign={d9_lagna_sign}, lord={d9_lagna_lord}")
print(f"D9 H7 sign={d9_h7_sign}, lord={d9_h7_lord}")

# Find where D9 H7 lord sits in D9
if d9_h7_lord != "?":
    d9_h7_lord_pos = d9_planets.get(d9_h7_lord, {}).get("rashi", "?")
    d9_h7_lord_house = d9_planets.get(d9_h7_lord, {}).get("house", "?")
    print(f"D9 H7 lord ({d9_h7_lord}) sits in D9 sign={d9_h7_lord_pos}, house={d9_h7_lord_house}")
