"""Smoke-test for all transit scoring components."""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.calculators.derived_params import add_details
from app.core.analysis.aspects_analyzer import find_aspects
from app.core.analysis.strength_calculator import calc_strength
from app.core.prediction.transit_scorer import (
    _transit_lord_score,
    _functional_lord_modifier,
    _saturn_moon_phase,
    _exact_hit_score,
    _bhava_madhya_factor,
    _retrograde_dusthana_delta,
    score_transit_day,
    score_transit_range,
    _date_to_jd,
    W_SAV, W_BAV, W_STRENGTH, W_ASPECT, W_DASHA, W_TARA, W_GOCHAR, W_LORD, W_HIT,
)

# 1. Weights must sum to 1.0 (now 9 components)
total_w = W_SAV + W_BAV + W_STRENGTH + W_ASPECT + W_DASHA + W_TARA + W_GOCHAR + W_LORD + W_HIT
assert abs(total_w - 1.0) < 1e-9, f"Weights sum to {total_w}, expected 1.0"
print(f"[OK] Weight sum (9 components) = {total_w:.4f}")

# 2. add_details: combust_severity, chesta_bala, nakshatra_lord
planets = {
    "Sun":     {"longitude": 45.0,  "speed": 0.99,  "retro": False},
    "Moon":    {"longitude": 120.0, "speed": 13.5,  "retro": False},
    "Mars":    {"longitude": 50.0,  "speed": 0.45,  "retro": False},
    "Jupiter": {"longitude": 200.0, "speed": 0.08,  "retro": True},
    "Rahu":    {"longitude": 300.0, "speed": 0.0,   "retro": True},
    "Ketu":    {"longitude": 120.0, "speed": 0.0,   "retro": True},
}
enriched = add_details(planets)

moon = enriched["Moon"]
assert "nakshatra_lord" in moon,   "nakshatra_lord missing from Moon"
assert "chesta_bala" in moon,      "chesta_bala missing from Moon"
assert "combust_severity" in moon, "combust_severity missing from Moon"
print(f"[OK] Moon  nakshatra={moon['nakshatra']!r}  lord={moon['nakshatra_lord']!r}  chesta={moon['chesta_bala']}  combust_sev={moon['combust_severity']}")

mars = enriched["Mars"]
assert mars["is_combust"] is True, "Mars should be combust (5 deg from Sun)"
assert 0 < mars["combust_severity"] <= 1.0, f"Mars combust_severity out of range: {mars['combust_severity']}"
assert mars["chesta_bala"] is not None, "chesta_bala missing from Mars"
print(f"[OK] Mars  is_combust={mars['is_combust']}  combust_severity={mars['combust_severity']}  chesta={mars['chesta_bala']}")

jup = enriched["Jupiter"]
assert jup["chesta_bala"] > 50, f"Retrograde Jupiter chesta_bala should be >50, got {jup['chesta_bala']}"
print(f"[OK] Jupiter retro chesta_bala={jup['chesta_bala']} (>50 expected for Vakri)")

rahu = enriched["Rahu"]
print(f"[OK] Rahu  nakshatra_lord={rahu.get('nakshatra_lord')!r}  combust_severity={rahu['combust_severity']}")

# 3. Aspects
asp_test = {"Saturn": {"longitude": 0.0}, "Jupiter": {"longitude": 60.0}}
asps = find_aspects(asp_test)
assert len(asps) > 0, "Expected at least one aspect between Saturn(0) and Jupiter(60)"
for a in asps:
    assert "strength" in a, f"strength field missing from aspect: {a}"
    assert 0.0 <= a["strength"] <= 1.0, f"strength out of range: {a}"
print(f"[OK] Aspects Jupiter-Saturn: {asps}")

asp_test2 = {"Saturn": {"longitude": 0.0}, "Moon": {"longitude": 270.0}}
asps2 = find_aspects(asp_test2)
found_10th = any("270" in a.get("type", "") for a in asps2)
assert found_10th, f"Saturn 10th (270deg) aspect not found, got: {asps2}"
print(f"[OK] Saturn 10th aspect (270 deg): {asps2}")

asp_test3 = {"Mars": {"longitude": 0.0}, "Sun": {"longitude": 210.0}}
asps3 = find_aspects(asp_test3)
found_8th = any("210" in a.get("type", "") for a in asps3)
assert found_8th, f"Mars 8th (210deg) aspect not found, got: {asps3}"
print(f"[OK] Mars 8th aspect (210 deg): {asps3}")

# 4. _transit_lord_score
ls = _transit_lord_score("Mars", "Aries", {"H1": {"sign": "Aries", "planets": []}})
assert ls == 15, f"Expected 15 (Mars is Aries lord AND in Aries), got {ls}"
print(f"[OK] transit_lord_score (Mars in Aries, Aries lagna) = {ls}")

ls2 = _transit_lord_score("Jupiter", "Sagittarius", {"H1": {"sign": "Aries"}, "H9": {"sign": "Sagittarius"}, "H12": {"sign": "Pisces"}})
assert ls2 >= 10, f"Expected >=10 (Jupiter is H9 lord), got {ls2}"
print(f"[OK] transit_lord_score (Jupiter in Sagittarius, H9=Sagittarius) = {ls2}")

# 5. _functional_lord_modifier
# Aries lagna: H1=Aries(Mars), H5=Leo(Sun), H6=Virgo(Mercury), H8=Scorpio(Mars), H9=Sagittarius(Jupiter)
# Saturn rules H10=Capricorn and H11=Aquarius — neither dusthana nor trikona → 0
aries_houses = {
    "H1":  {"sign": "Aries"},
    "H2":  {"sign": "Taurus"},
    "H3":  {"sign": "Gemini"},
    "H4":  {"sign": "Cancer"},
    "H5":  {"sign": "Leo"},
    "H6":  {"sign": "Virgo"},
    "H7":  {"sign": "Libra"},
    "H8":  {"sign": "Scorpio"},
    "H9":  {"sign": "Sagittarius"},
    "H10": {"sign": "Capricorn"},
    "H11": {"sign": "Aquarius"},
    "H12": {"sign": "Pisces"},
}
# Jupiter rules H9 (trikona) AND H12 (dusthana) in Aries lagna → net negative
fm_jup = _functional_lord_modifier("Jupiter", aries_houses)
assert fm_jup < 0, f"Jupiter (H9+H12 lord) should net negative due to H12, got {fm_jup}"
print(f"[OK] functional_lord_modifier (Jupiter H9+H12) = {fm_jup}  [trikona+dusthana net]")

# Sun rules ONLY H5 (Leo, pure trikona, NOT H1) → +8
fm_sun = _functional_lord_modifier("Sun", aries_houses)
assert fm_sun == 8, f"Sun (pure H5 trikona lord) should be +8, got {fm_sun}"
print(f"[OK] functional_lord_modifier (Sun H5 pure trikona) = {fm_sun}")

# Mercury rules H6 only (dusthana, NOT lagna lord) → -10
fm_merc = _functional_lord_modifier("Mercury", aries_houses)
assert fm_merc <= -10, f"Mercury (H6 dusthana lord) should be <= -10, got {fm_merc}"
print(f"[OK] functional_lord_modifier (Mercury H6 dusthana) = {fm_merc}")

# Mars rules H1 (lagna) and H8 — lagna lord exemption prevents dusthana penalty → 0
fm_mars = _functional_lord_modifier("Mars", aries_houses)
assert fm_mars == 0, f"Mars (H1+H8 lagna lord) should be 0 (exempt), got {fm_mars}"
print(f"[OK] functional_lord_modifier (Mars H1 lagna lord) = {fm_mars}")

# Saturn rules H10+H11 — neither trikona nor dusthana → 0
fm_sat = _functional_lord_modifier("Saturn", aries_houses)
assert fm_sat == 0, f"Saturn (H10+H11) should be 0, got {fm_sat}"
print(f"[OK] functional_lord_modifier (Saturn H10+H11) = {fm_sat}")

# 6. _saturn_moon_phase
# Natal Moon in Aries (sign index 0, rashi 1)
# Saturn in Pisces (H12 from Aries) → sade_sati_start
transit_rashis_ss_start = {"Saturn": "Pisces"}
smi = _saturn_moon_phase(transit_rashis_ss_start, "Aries")
assert smi["sade_sati_phase"] == "sade_sati_start", f"Got {smi['sade_sati_phase']}"
assert smi["saturn_delta"] == -10, f"Sade sati start delta should be -10, got {smi['saturn_delta']}"
print(f"[OK] _saturn_moon_phase: Pisces transit, Aries moon → sade_sati_start, delta={smi['saturn_delta']}")

# Saturn in Aries (H1 from Aries Moon) → sade_sati_peak
transit_rashis_ss_peak = {"Saturn": "Aries"}
smi2 = _saturn_moon_phase(transit_rashis_ss_peak, "Aries")
assert smi2["sade_sati_phase"] == "sade_sati_peak", f"Got {smi2['sade_sati_phase']}"
assert smi2["saturn_delta"] == -20, f"Sade sati peak delta should be -20, got {smi2['saturn_delta']}"
assert smi2["ashtama_shani"] is False
print(f"[OK] _saturn_moon_phase: Aries transit, Aries moon → sade_sati_peak, delta={smi2['saturn_delta']}")

# Jupiter in Scorpio (H8 from Aries Moon) → ashtama_guru, guru_delta=-12
transit_rashis_ag = {"Jupiter": "Scorpio"}
smi3 = _saturn_moon_phase(transit_rashis_ag, "Aries")
assert smi3["ashtama_guru"] is True, f"Expected ashtama_guru=True"
assert smi3["guru_delta"] == -12, f"Got {smi3['guru_delta']}"
print(f"[OK] _saturn_moon_phase: Jupiter Scorpio, Aries moon → ashtama_guru, guru_delta={smi3['guru_delta']}")

# 7. _exact_hit_score
# Venus (benefic) at 45.5° vs natal Jupiter (benefic) at 46.0° → < 1° orb → > 60
natal_for_hit = {
    "Jupiter": {"longitude": 46.0},
    "Saturn":  {"longitude": 200.0},
    "Mars":    {"longitude": 90.0},
    "Venus":   {"longitude": 10.0},
}
hit_ben_ben = _exact_hit_score("Venus", 45.5, natal_for_hit)
assert hit_ben_ben > 60, f"Benefic→Benefic <1° should score >60, got {hit_ben_ben}"
print(f"[OK] _exact_hit_score (Venus 45.5 → natal Jupiter 46.0) = {hit_ben_ben:.1f}")

# Mars (malefic) at 46.2° vs natal Jupiter (benefic) at 46.0° → < 1° orb → < 40
hit_mal_ben = _exact_hit_score("Mars", 46.2, natal_for_hit)
assert hit_mal_ben < 40, f"Malefic→Benefic <1° should score <40, got {hit_mal_ben}"
print(f"[OK] _exact_hit_score (Mars 46.2 → natal Jupiter 46.0) = {hit_mal_ben:.1f}")

# Wide-orb (>2°) → neutral 50
hit_wide = _exact_hit_score("Venus", 100.0, natal_for_hit)
assert abs(hit_wide - 50.0) < 1.0, f"Wide-orb should be ~50, got {hit_wide}"
print(f"[OK] _exact_hit_score (no orb hit) = {hit_wide:.1f}")

# 8. _bhava_madhya_factor
# At 15° = midpoint → 1.15
bmf_mid = _bhava_madhya_factor(15.0)
assert abs(bmf_mid - 1.15) < 0.001, f"At 15° expected 1.15, got {bmf_mid}"
print(f"[OK] _bhava_madhya_factor(15°) = {bmf_mid:.3f}")

# At 0° = cusp → 0.90
bmf_cusp = _bhava_madhya_factor(0.0)
assert abs(bmf_cusp - 0.90) < 0.001, f"At 0° expected 0.90, got {bmf_cusp}"
print(f"[OK] _bhava_madhya_factor(0°) = {bmf_cusp:.3f}")

# At 30° = cusp → 0.90 (mirror)
bmf_cusp2 = _bhava_madhya_factor(30.0)
assert abs(bmf_cusp2 - 0.90) < 0.001, f"At 30° expected 0.90, got {bmf_cusp2}"
print(f"[OK] _bhava_madhya_factor(30°) = {bmf_cusp2:.3f}")

# 9. _retrograde_dusthana_delta
# Retro Saturn in Scorpio (H8 from Aries lagna) → malefic retro in dusthana → -10
sat_retro_data = {"retro": True, "longitude": 215.0}
retro_delta_sat = _retrograde_dusthana_delta("Saturn", sat_retro_data, "Scorpio", aries_houses)
assert retro_delta_sat == -10, f"Retro Saturn H8 should be -10, got {retro_delta_sat}"
print(f"[OK] _retrograde_dusthana_delta (retro Saturn in Scorpio/H8) = {retro_delta_sat}")

# Retro Jupiter in Aries (H1 from Aries lagna) → benefic retro in kendra/trikona → +8
jup_retro_data = {"retro": True, "longitude": 15.0}
retro_delta_jup = _retrograde_dusthana_delta("Jupiter", jup_retro_data, "Aries", aries_houses)
assert retro_delta_jup == 8, f"Retro Jupiter H1 should be +8, got {retro_delta_jup}"
print(f"[OK] _retrograde_dusthana_delta (retro Jupiter in Aries/H1) = {retro_delta_jup}")

# Direct Saturn → 0
sat_direct = {"retro": False, "longitude": 215.0}
retro_delta_direct = _retrograde_dusthana_delta("Saturn", sat_direct, "Scorpio", aries_houses)
assert retro_delta_direct == 0, f"Direct Saturn should be 0, got {retro_delta_direct}"
print(f"[OK] _retrograde_dusthana_delta (direct Saturn) = {retro_delta_direct}")

# 10. score_transit_day return contains sade_sati keys
_t_natal_planets = {
    "Sun":     {"longitude": 45.0,  "speed": 1.0,  "retro": False},
    "Moon":    {"longitude": 10.0,  "speed": 13.5, "retro": False},   # Aries Moon
    "Mars":    {"longitude": 10.0,  "speed": 0.5,  "retro": False},
    "Mercury": {"longitude": 50.0,  "speed": 1.2,  "retro": False},
    "Jupiter": {"longitude": 195.0, "speed": 0.08, "retro": False},
    "Venus":   {"longitude": 80.0,  "speed": 1.0,  "retro": False},
    "Saturn":  {"longitude": 280.0, "speed": 0.03, "retro": False},
    "Rahu":    {"longitude": 290.0, "speed": -0.05,"retro": True},
    "Ketu":    {"longitude": 110.0, "speed": -0.05,"retro": True},
}
_t_natal_houses = {f"H{i}": {"sign": list(["Aries","Taurus","Gemini","Cancer","Leo","Virgo","Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"])[i-1]} for i in range(1, 13)}
from datetime import date as _date
_test_jd = _date_to_jd(_date(2024, 1, 15))
_day_res = score_transit_day(_t_natal_planets, _t_natal_houses, _test_jd)
for key in ("sade_sati_phase", "dhaiya_phase", "ashtama_shani", "ashtama_guru"):
    assert key in _day_res, f"score_transit_day result missing key: {key}"
print(f"[OK] score_transit_day has sade_sati keys: sade_sati_phase={_day_res['sade_sati_phase']!r}, ashtama_shani={_day_res['ashtama_shani']}")

# 11. score_transit_range ingress detection
from datetime import timedelta as _td
_start_date = _date(2024, 3, 1)
_end_date   = _date(2024, 3, 5)   # short range to keep test fast
_start_jd   = _date_to_jd(_start_date)
_end_jd     = _date_to_jd(_end_date)
_range_res  = score_transit_range(_t_natal_planets, _t_natal_houses, _start_jd, _end_jd)
assert isinstance(_range_res, list), "score_transit_range should return a list"
# Each day record should have the expected shape
for rec in _range_res:
    assert "date" in rec,           f"Missing 'date' in range record: {rec.keys()}"
    assert "overall_score" in rec,  f"Missing 'overall_score' in range record: {rec.keys()}"
# ingresses key appears IF a planet changed sign; in a 4-day window it may or may not,
# but if it's present it must be a list
for rec in _range_res:
    if "ingresses" in rec:
        assert isinstance(rec["ingresses"], list), "'ingresses' must be a list"
        for ing in rec["ingresses"]:
            assert "planet" in ing and "from_sign" in ing and "to_sign" in ing
        print(f"[OK] Ingress detected on {rec['date']}: {rec['ingresses']}")
        break
else:
    print("[OK] score_transit_range ran without ingress in 4-day window (expected for slow planets)")

print("\n=== ALL SMOKE TESTS PASSED ===")
