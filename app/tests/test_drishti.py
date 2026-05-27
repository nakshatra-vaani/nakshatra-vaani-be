"""Smoke-tests for Rashi Drishti and drishti_received / drishti_cast enrichment."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.aspects_analyzer import (
    find_rashi_drishti,
    enrich_planets_with_drishti,
    find_aspects,
    _RASHI_DRISHTI_TABLE,
    _ZODIAC_NAMES,
)

# ─────────────────────────────────────────────────────────────────────────────
# 1. Rashi Drishti table integrity
# ─────────────────────────────────────────────────────────────────────────────
for sign_idx, targets in _RASHI_DRISHTI_TABLE.items():
    assert len(targets) == 3, f"{_ZODIAC_NAMES[sign_idx]} should have exactly 3 Rashi Drishti targets"
    for t in targets:
        # mutual: t must also aspect sign_idx
        assert sign_idx in _RASHI_DRISHTI_TABLE[t], \
            f"Rashi Drishti not mutual: {_ZODIAC_NAMES[sign_idx]}→{_ZODIAC_NAMES[t]} but not reverse"
print("[OK] _RASHI_DRISHTI_TABLE: all 12 signs have 3 targets, all mutual")

# ─────────────────────────────────────────────────────────────────────────────
# 2. Specific canonical cases
# ─────────────────────────────────────────────────────────────────────────────
# Aries (Chara) should NOT aspect Taurus (adjacent Fixed), but SHOULD aspect Leo/Scorpio/Aquarius
assert 1 not in _RASHI_DRISHTI_TABLE[0], "Aries must NOT aspect Taurus (adjacent)"
assert 4 in _RASHI_DRISHTI_TABLE[0],  "Aries must aspect Leo"
assert 7 in _RASHI_DRISHTI_TABLE[0],  "Aries must aspect Scorpio"
assert 10 in _RASHI_DRISHTI_TABLE[0], "Aries must aspect Aquarius"
print("[OK] Aries Rashi Drishti: Leo, Scorpio, Aquarius (not Taurus)")

# Taurus (Sthira) should NOT aspect Aries (adjacent preceding Chara)
assert 0 not in _RASHI_DRISHTI_TABLE[1], "Taurus must NOT aspect Aries (adjacent)"
assert 3 in _RASHI_DRISHTI_TABLE[1],  "Taurus must aspect Cancer"
assert 6 in _RASHI_DRISHTI_TABLE[1],  "Taurus must aspect Libra"
assert 9 in _RASHI_DRISHTI_TABLE[1],  "Taurus must aspect Capricorn"
print("[OK] Taurus Rashi Drishti: Cancer, Libra, Capricorn (not Aries)")

# Gemini (Dwiswabhava) aspects all other Dual signs
assert _RASHI_DRISHTI_TABLE[2] == [5, 8, 11], f"Gemini: {_RASHI_DRISHTI_TABLE[2]}"
print("[OK] Gemini aspects Virgo, Sagittarius, Pisces")

# ─────────────────────────────────────────────────────────────────────────────
# 3. find_rashi_drishti() output
# ─────────────────────────────────────────────────────────────────────────────
planet_rashis = {
    "Sun":     "Aries",
    "Moon":    "Taurus",
    "Jupiter": "Gemini",
    "Saturn":  "Leo",
    "Mars":    "Scorpio",
    "Venus":   "Sagittarius",
    "Mercury": "Pisces",
}
rds = find_rashi_drishti(planet_rashis)
assert isinstance(rds, list) and len(rds) > 0, "find_rashi_drishti returned empty"
for r in rds:
    for key in ("from_planet","from_rashi","to_rashi","to_planets","sign_type","mutual"):
        assert key in r, f"Missing key {key!r} in: {r}"
    assert r["mutual"] is True
print(f"[OK] find_rashi_drishti returned {len(rds)} entries, all keys present, all mutual=True")

# Sun in Aries should aspect Leo, Scorpio, Aquarius (Chara rule)
sun_aspects = {r["to_rashi"] for r in rds if r["from_planet"] == "Sun"}
assert "Leo"      in sun_aspects, "Sun(Aries) should aspect Leo"
assert "Scorpio"  in sun_aspects, "Sun(Aries) should aspect Scorpio"
assert "Aquarius" in sun_aspects, "Sun(Aries) should aspect Aquarius"
assert "Taurus"   not in sun_aspects, "Sun(Aries) must NOT aspect Taurus"
print("[OK] Sun(Aries) Rashi Drishti: Leo, Scorpio, Aquarius — not Taurus")

# Saturn in Leo should aspect Aries, Libra, Capricorn (Sthira rule, not Cancer)
sat_aspects = {r["to_rashi"] for r in rds if r["from_planet"] == "Saturn"}
assert "Aries"    in sat_aspects, "Saturn(Leo) should aspect Aries"
assert "Libra"    in sat_aspects, "Saturn(Leo) should aspect Libra"
assert "Capricorn" in sat_aspects, "Saturn(Leo) should aspect Capricorn"
assert "Cancer"   not in sat_aspects, "Saturn(Leo) must NOT aspect Cancer"
print("[OK] Saturn(Leo) Rashi Drishti: Aries, Libra, Capricorn — not Cancer")

# to_planets populated: Moon is in Taurus; Jupiter aspects sign Taurus?
# Jupiter is in Gemini → aspects Virgo, Sagittarius, Pisces (Dual) — NOT Taurus
# Venus is in Sagittarius → let's check if it aspects Gemini
venus_aspects = [r for r in rds if r["from_planet"] == "Venus"]
gemini_entry = [r for r in venus_aspects if r["to_rashi"] == "Gemini"]
assert len(gemini_entry) == 1, "Venus(Sagittarius) should aspect Gemini"
assert "Jupiter" in gemini_entry[0]["to_planets"], "to_planets should list Jupiter(Gemini)"
print(f"[OK] Venus(Sagittarius)→Gemini, to_planets includes Jupiter: {gemini_entry[0]['to_planets']}")

# ─────────────────────────────────────────────────────────────────────────────
# 4. enrich_planets_with_drishti()
# ─────────────────────────────────────────────────────────────────────────────
planets = {
    "Jupiter": {"longitude": 0.0},
    "Mars":    {"longitude": 270.0},  # Mars 4th aspect on Jupiter (90° forward arc: 270→0=90°)
    "Saturn":  {"longitude": 300.0},  # Saturn 3rd aspect on Jupiter (60° forward arc: 300→0=60°)
}
aspects = find_aspects(planets)
enriched = enrich_planets_with_drishti(planets, aspects)

# Every planet should now have drishti_received and drishti_cast
for pname, pdata in enriched.items():
    assert "drishti_received" in pdata, f"{pname} missing drishti_received"
    assert "drishti_cast"     in pdata, f"{pname} missing drishti_cast"
    for entry in pdata["drishti_received"]:
        assert "from_planet" in entry
        assert "strength" in entry
        assert 0.0 <= entry["strength"] <= 1.0
    for entry in pdata["drishti_cast"]:
        assert "to_planet" in entry
        assert "strength" in entry
print("[OK] enrich_planets_with_drishti: all planets have drishti_received/drishti_cast with strength")

# Mars should cast drishti on Jupiter (4th aspect = 90° forward, orb=5)
mars_cast = {e["to_planet"] for e in enriched["Mars"]["drishti_cast"]}
assert "Jupiter" in mars_cast, f"Mars should cast 4th aspect on Jupiter, got: {mars_cast}"
print(f"[OK] Mars drishti_cast includes Jupiter: {mars_cast}")

# Jupiter should receive that drishti
jup_received = {e["from_planet"] for e in enriched["Jupiter"]["drishti_received"]}
assert "Mars" in jup_received, f"Jupiter should receive from Mars, got: {jup_received}"
print(f"[OK] Jupiter drishti_received includes Mars: {jup_received}")

print("\n=== ALL DRISHTI TESTS PASSED ===")
