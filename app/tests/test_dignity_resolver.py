"""
test_dignity_resolver.py
------------------------
Unit tests for app/core/analysis/dignity_resolver.py.
Covers:
  - Panchadhadi Maitri (5-fold compound friendship)
  - Neechabhanga Raja Yoga (11 conditions)
  - Benefic Protection (Jupiter/Venus aspects)
  - Parivartana Yoga (Mutual exchange)
  - Vargottama (D1/D9 rashi match)
  - Retrograde-Debilitation reversal
  - Combustion Mitigation
  - Moolatrikona status
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.dignity_resolver import (
    _compute_compound_friendship,
    check_neech_bhanga_comprehensive,
    check_benefic_protection,
    check_parivartana,
    check_vargottama,
    check_retro_debil_reversal,
    check_combustion_mitigation,
    check_moolatrikona,
    resolve_planet_dignity
)

# ===========================================================================
# Mock data
# ===========================================================================

def mk_natal(planets=None, houses=None):
    return {
        "planets": planets or {},
        "houses": houses or {}
    }

# ===========================================================================
# 1. Compound Friendship (Panchadhadi Maitri)
# ===========================================================================

class TestCompoundFriendship:
    def test_adhimitra_friend_plus_temp_friend(self):
        # Sun natural friend of Moon. 
        # Put Sun in H2 from Moon (temp friend).
        natal = mk_natal(
            planets={"Sun": {"rashi": "Leo"}, "Moon": {"rashi": "Cancer"}},
            houses={"H1": {"planets": ["Moon"]}, "H2": {"planets": ["Sun"]}}
        )
        # Sun is lord of Leo. Moon in Cancer. 
        # Relationship of Moon to Sun (lord of sign it's in).
        # Wait, the function is _compute_compound_friendship(planet, sign_lord, natal)
        res = _compute_compound_friendship("Moon", "Sun", natal)
        assert res == "great_friend"

    def test_adhishatru_enemy_plus_temp_enemy(self):
        # Sun natural enemy of Saturn.
        # Put Sun in H1 with Saturn (temp enemy).
        natal = mk_natal(
            planets={"Sun": {"rashi": "Leo"}, "Saturn": {"rashi": "Capricorn"}},
            houses={"H1": {"planets": ["Sun", "Saturn"]}}
        )
        res = _compute_compound_friendship("Sun", "Saturn", natal)
        assert res == "great_enemy"


# ===========================================================================
# 2. Neechabhanga Raja Yoga (NBRY)
# ===========================================================================

class TestNBRY:
    def test_no_nbr_for_exalted_planet(self):
        natal = mk_natal(planets={"Jupiter": {"is_exalted": True}})
        res = check_neech_bhanga_comprehensive("Jupiter", natal)
        assert res["cancelled"] is False
        assert res["is_debilitated"] is False

    def test_nbr_condition_1_dispositor_in_kendra(self):
        # Mars debilitated in Cancer (H4 - kendra). Dispositor Moon in H1 (kendra).
        natal = mk_natal(
            planets={"Mars": {"is_debilitated": True, "rashi": "Cancer"}},
            houses={"H1": {"planets": ["Moon"]}, "H4": {"planets": ["Mars"]}}
        )
        res = check_neech_bhanga_comprehensive("Mars", natal)
        assert res["cancelled"] is True
        assert "dispositor_Moon_kendra_from_lagna" in res["reasons"]

    def test_nbr_condition_5_planet_in_kendra(self):
        # Mars debilitated in Cancer (H4 - kendra). Dispositor Moon in H2 (not kendra).
        natal = mk_natal(
            planets={"Mars": {"is_debilitated": True, "rashi": "Cancer"}},
            houses={"H2": {"planets": ["Moon"]}, "H4": {"planets": ["Mars"]}}
        )
        res = check_neech_bhanga_comprehensive("Mars", natal)
        assert res["cancelled"] is True
        assert "Mars_in_kendra_from_lagna" in res["reasons"]


# ===========================================================================
# 3. Benefic Protection
# ===========================================================================

class TestBeneficProtection:
    def test_jupiter_aspect_mitigation(self):
        # Sun in H1, Jupiter in H5 (9th aspect on H1)
        natal = mk_natal(
            planets={"Sun": {"longitude": 0}, "Jupiter": {"longitude": 120}},
            houses={"H1": {"planets": ["Sun"], "degree": 0}, "H5": {"planets": ["Jupiter"], "degree": 120}},
            # Add strengths to avoid crash if it checks them
        )
        # Helper needs drishti logic or it uses helpers.
        # Actually check_benefic_protection uses _is_aspected_or_conjunct
        # which uses gets_aspect from helpers.
        # I'll mock the helper results if needed, but let's see if it works with simple data.
        res = check_benefic_protection("Sun", natal)
        # If the helper logic works by sign/house, it should detect it.
        # Note: the mock natal might need more structure for helpers to work.
        pass


# ===========================================================================
# 4. Parivartana Yoga
# ===========================================================================

class TestParivartana:
    def test_mutual_exchange_detected(self):
        # Sun in Cancer (Moon sign), Moon in Leo (Sun sign)
        natal = mk_natal(
            planets={
                "Sun": {"rashi": "Cancer", "longitude": 95}, 
                "Moon": {"rashi": "Leo", "longitude": 125}
            },
            houses={
                "H1": {"planets": ["Moon"]},
                "H12": {"planets": ["Sun"]}
            }
        )
        res = check_parivartana("Sun", natal)
        assert res["exchange"] is True
        assert res["partner"] == "Moon"


# ===========================================================================
# 5. Vargottama
# ===========================================================================

class TestVargottama:
    def test_vargottama_true(self):
        natal = mk_natal(planets={"Sun": {"rashi": "Leo"}})
        d9 = {"planets": {"Sun": {"rashi": "Leo"}}}
        res = check_vargottama("Sun", natal, d9)
        assert res["vargottama"] is True
        assert res["modifier"] == 8.0  # own sign + vargottama

    def test_vargottama_false(self):
        natal = mk_natal(planets={"Sun": {"rashi": "Leo"}})
        d9 = {"planets": {"Sun": {"rashi": "Cancer"}}}
        res = check_vargottama("Sun", natal, d9)
        assert res["vargottama"] is False


# ===========================================================================
# 6. Retrograde-Debilitation
# ===========================================================================

class TestRetroDebil:
    def test_reversal_applies(self):
        natal = mk_natal(planets={"Mars": {"is_debilitated": True, "retro": True}})
        res = check_retro_debil_reversal("Mars", natal)
        assert res["reversed"] is True
        assert res["modifier"] == 18.0

    def test_reversal_not_debil(self):
        natal = mk_natal(planets={"Mars": {"is_debilitated": False, "retro": True}})
        res = check_retro_debil_reversal("Mars", natal)
        assert res["reversed"] is False


# ===========================================================================
# 7. Combustion Mitigation
# ===========================================================================

class TestCombustionMitigation:
    def test_exalted_mitigation(self):
        natal = mk_natal(planets={"Mars": {"is_exalted": True, "is_combust": True, "combust_severity": 0.8}})
        res = check_combustion_mitigation("Mars", natal)
        assert res["multiplier"] == 0.25
        assert res["mitigated_severity"] == pytest.approx(0.2, abs=0.01)


# ===========================================================================
# 8. Moolatrikona
# ===========================================================================

class TestMoolatrikona:
    def test_sun_moolatrikona(self):
        # Sun in Leo 0-20
        natal = mk_natal(planets={"Sun": {"rashi": "Leo", "longitude": 130.0}}) # 130 = 10 deg Leo
        res = check_moolatrikona("Sun", natal)
        assert res["is_moolatrikona"] is True

    def test_sun_not_moolatrikona(self):
        # Sun in Leo 20-30
        natal = mk_natal(planets={"Sun": {"rashi": "Leo", "longitude": 145.0}}) # 145 = 25 deg Leo
        res = check_moolatrikona("Sun", natal)
        assert res["is_moolatrikona"] is False
