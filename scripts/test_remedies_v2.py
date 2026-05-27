"""Quick smoke test for the new deep Vedic remedies engine."""
import sys, os
sys.path.insert(0, r"d:\astro_app")

from app.core.analysis.remedies import generate_remedies, _classify_functional_nature

# Aries lagna houses
houses = {
    "H1":  {"sign": "Aries",       "planets": []},
    "H2":  {"sign": "Taurus",      "planets": []},
    "H3":  {"sign": "Gemini",      "planets": []},
    "H4":  {"sign": "Cancer",      "planets": []},
    "H5":  {"sign": "Leo",         "planets": []},
    "H6":  {"sign": "Virgo",       "planets": ["Mercury"]},
    "H7":  {"sign": "Libra",       "planets": []},
    "H8":  {"sign": "Scorpio",     "planets": []},
    "H9":  {"sign": "Sagittarius", "planets": ["Jupiter"]},
    "H10": {"sign": "Capricorn",   "planets": []},
    "H11": {"sign": "Aquarius",    "planets": []},
    "H12": {"sign": "Pisces",      "planets": []},
}

print("=== Functional nature (Aries lagna) ===")
for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
    nature = _classify_functional_nature(p, houses)
    print(f"  {p:<12} {nature}")

# Expected:
# Mars:  lagna_lord (H1+H8)
# Sun:   trikona_lord (H5)
# Moon:  kendra_lord (H4)
# Mercury: malefic (H3+H6, 6th lord)
# Jupiter: trikona_lord (H9+H12 — 9th overrides 12th since no 6/8 overlap)
# Venus: maraka (H2+H7)
# Saturn: kendra_lord (H10+H11)
# Rahu/Ketu: nodes

planets = {
    "Sun":     {"rashi": "Leo"},
    "Moon":    {"rashi": "Cancer"},
    "Mars":    {"rashi": "Aries"},
    "Mercury": {"rashi": "Virgo", "is_combust": True},
    "Jupiter": {"rashi": "Sagittarius"},
    "Venus":   {"rashi": "Taurus"},
    "Saturn":  {"rashi": "Capricorn"},
    "Rahu":    {"rashi": "Gemini"},
    "Ketu":    {"rashi": "Sagittarius"},
}
strengths = {"Mercury": {"strength": 22}, "Mars": {"strength": 35}}
natal = {"houses": houses}

# Simulate a running Saturn Mahadasha / Moon Antardasha
vimshottari = {
    "mahadasha": [
        {"planet": "Saturn", "start": "2020-01-01", "end": "2039-01-01",
         "antardasha": [
             {"planet": "Moon", "start": "2024-01-01", "end": "2025-06-01"},
         ]},
    ]
}

print("\n=== generate_remedies result ===")
result = generate_remedies(planets, strengths, natal, vimshottari=vimshottari)
print("lagna_sign  :", result["lagna_sign"])
print("lagna_lord  :", result["lagna_lord"])
print("yogakaraka  :", repr(result["yogakaraka"]))
print("current_dasha:", result["current_dasha"])
print("gem_conflicts:", len(result["gem_conflicts"]), "pair(s)")
for c in result["gem_conflicts"]:
    print("  CONFLICT:", c["gem_1"], "vs", c["gem_2"], "--", c["reason"])

print("\nAll gem recommendations (sorted by priority):")
for r in result["gem_recommendations"]:
    print(
        f"  Rank {r['rank']:2d}  {r['planet']:<10}  "
        f"type={r['wearing_type']:<12}  "
        f"priority={r['priority']:3d}  "
        f"maha={r['is_maha_dasha']}  antar={r['is_antar_dasha']}  "
        f"afflicted={r['afflicted']}"
    )

print("\nTop priority_remedies (max 5, no avoids):")
for r in result["priority_remedies"]:
    print(f"  Rank {r['rank']}: {r['planet']:<10} [{r['wearing_type']}]  gem={r['gem']}")
    if r.get("mantra"):
        print(f"         mantra: {r['mantra'][:60]}")
    if r.get("wearing_note"):
        print(f"         note: {r['wearing_note'][:90]}")

print("\nGeneral advice:")
for a in result["general_advice"]:
    print("  -", a)

print("\nSummary:", result["summary"])
