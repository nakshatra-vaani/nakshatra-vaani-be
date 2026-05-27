"""
test_yoga_detector.py
---------------------
Unit tests for app/core/analysis/yoga_detector.py.
Covers:
  - Raja Yogas (Kendra-Trikona)
  - Pancha Mahapurusha Yogas (Hamsa, Malavya, etc.)
  - Dhana Yogas
  - Knowledge Yogas (Budha-Aditya)
  - Chandra Yogas (Sunapha, Anapha, Durudhura)
  - Kala Sarpa Yoga
  - Marital Yogas
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.yoga_detector import (
    detect_general_yogas,
    detect_marital_yogas,
    check_kala_sarpa
)

# ===========================================================================
# Mock data
# ===========================================================================

def mk_natal(planets=None, houses=None, strengths=None):
    return {
        "planets": planets or {},
        "houses": houses or {},
        "strengths": strengths or {}
    }

# ===========================================================================
# 1. Raja Yogas
# ===========================================================================

class TestRajaYogas:
    def test_dharma_karmadhipati_yoga(self):
        # 9th lord + 10th lord connection
        # Lagna Aries: 9th lord is Jupiter, 10th lord is Saturn.
        # Put them in H1 (conjunction).
        natal = mk_natal(
            planets={"Jupiter": {"rashi": "Aries"}, "Saturn": {"rashi": "Aries"}},
            houses={
                "H1": {"sign": "Aries", "lord": "Mars", "planets": ["Jupiter", "Saturn"]},
                "H9": {"sign": "Sagittarius", "lord": "Jupiter"},
                "H10": {"sign": "Capricorn", "lord": "Saturn"}
            }
        )
        res = detect_general_yogas(natal["planets"], natal, {}, "Aries")
        yoga_names = [y["name"] for y in res["yogas"]]
        assert "Dharma_Karmadhipati_Yoga" in yoga_names


# ===========================================================================
# 2. Pancha Mahapurusha Yogas
# ===========================================================================

class TestMahapurushaYogas:
    def test_hamsa_yoga(self):
        # Jupiter in kendra (H1) in own sign (Sagittarius)
        natal = mk_natal(
            planets={"Jupiter": {"rashi": "Sagittarius", "is_exalted": False}},
            houses={"H1": {"sign": "Sagittarius", "lord": "Jupiter", "planets": ["Jupiter"]}}
        )
        res = detect_general_yogas(natal["planets"], natal, {}, "Sagittarius")
        yoga_names = [y["name"] for y in res["yogas"]]
        assert "Hamsa_Yoga" in yoga_names


# ===========================================================================
# 3. Knowledge Yogas
# ===========================================================================

class TestKnowledgeYogas:
    def test_budha_aditya_yoga(self):
        natal = mk_natal(
            planets={"Sun": {"rashi": "Leo"}, "Mercury": {"rashi": "Leo"}},
            houses={"H1": {"sign": "Leo", "lord": "Sun", "planets": ["Sun", "Mercury"]}}
        )
        res = detect_general_yogas(natal["planets"], natal, {}, "Leo")
        yoga_names = [y["name"] for y in res["yogas"]]
        assert "Budha_Aditya_Yoga" in yoga_names


# ===========================================================================
# 4. Chandra Yogas
# ===========================================================================

class TestChandraYogas:
    def test_sunapha_yoga(self):
        # Planet in 2nd from Moon
        natal = mk_natal(
            planets={"Moon": {"rashi": "Aries"}, "Mars": {"rashi": "Taurus"}},
            houses={
                "H1": {"sign": "Aries", "planets": ["Moon"]},
                "H2": {"sign": "Taurus", "planets": ["Mars"]}
            }
        )
        res = detect_general_yogas(natal["planets"], natal, {}, "Aries")
        yoga_names = [y["name"] for y in res["yogas"]]
        assert "Sunapha_Yoga" in yoga_names


# ===========================================================================
# 5. Kala Sarpa Yoga
# ===========================================================================

class TestKalaSarpa:
    def test_full_kala_sarpa(self):
        # Rahu in H1, Ketu in H7, all other planets in H2-H6
        planets = {
            "Rahu": {"longitude": 10},
            "Ketu": {"longitude": 190},
            "Sun": {"longitude": 40},
            "Moon": {"longitude": 70},
            "Mars": {"longitude": 100},
            "Mercury": {"longitude": 130},
            "Jupiter": {"longitude": 160}
        }
        houses = {f"H{i}": {"planets": []} for i in range(1, 13)}
        houses["H1"]["planets"] = ["Rahu"]
        houses["H7"]["planets"] = ["Ketu"]
        houses["H2"]["planets"] = ["Sun"]
        houses["H3"]["planets"] = ["Moon"]
        houses["H4"]["planets"] = ["Mars"]
        houses["H5"]["planets"] = ["Mercury"]
        houses["H6"]["planets"] = ["Jupiter"]
        
        natal = mk_natal(planets, houses)
        res = check_kala_sarpa(planets, natal)
        assert res["present"] is True
        assert res["full"] is True


# ===========================================================================
# 6. Marital Yogas
# ===========================================================================

class TestMaritalYogas:
    def test_gaja_kesari_marital(self):
        # Jupiter in kendra from Moon
        natal = mk_natal(
            planets={"Moon": {"rashi": "Aries"}, "Jupiter": {"rashi": "Cancer"}},
            houses={
                "H1": {"sign": "Aries", "planets": ["Moon"]},
                "H4": {"sign": "Cancer", "planets": ["Jupiter"]}
            }
        )
        res = detect_marital_yogas(natal["planets"], natal, {}, "Aries")
        yoga_names = [y["name"] for y in res["positive"]]
        assert "Gaja_Kesari_Yoga" in yoga_names
