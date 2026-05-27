"""
test_remedies.py
----------------
Unit tests for app/core/analysis/remedies.py.
Covers:
  - Functional nature classification (Lagna lord, Yogakaraka, etc.)
  - Gemstone recommendations based on lordship and dasha
  - Gem conflict detection
  - Non-gem remedies (mantra, charity)
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.remedies import generate_remedies

# ===========================================================================
# Mock data
# ===========================================================================

def mk_natal(houses=None, planets=None, strengths=None):
    return {
        "houses": houses or {},
        "planets": planets or {},
        "strengths": strengths or {}
    }

# ===========================================================================
# 1. Functional Nature / Gem Type
# ===========================================================================

class TestRemedyLogic:
    def test_lagna_lord_gem_is_permanent(self):
        # Aries Lagna: Mars is Lagna Lord
        natal = mk_natal(
            houses={
                "H1": {"sign": "Aries", "lord": "Mars"},
                "H2": {"sign": "Taurus", "lord": "Venus"},
                # ...
            }
        )
        planets = {"Mars": {"rashi": "Aries"}}
        strengths = {"Mars": {"strength": 50}}
        
        res = generate_remedies(planets, strengths, natal)
        print(f"DEBUG: gem_recs keys: {[r['planet'] for r in res['gem_recommendations']]}")
        mars_rec = next((r for r in res["gem_recommendations"] if r["planet"] == "Mars"), None)
        assert mars_rec is not None
        assert mars_rec["wearing_type"] == "permanent"
        assert "Lagna Lord" in mars_rec["functional_role"]

    def test_yogakaraka_gem_for_taurus_lagna(self):
        # Taurus Lagna: Saturn rules 9th (trikona) and 10th (kendra) -> Yogakaraka
        natal = mk_natal(
            houses={
                "H1": {"sign": "Taurus", "lord": "Venus"},
                "H9": {"sign": "Capricorn", "lord": "Saturn"},
                "H10": {"sign": "Aquarius", "lord": "Saturn"}
            }
        )
        planets = {"Saturn": {"rashi": "Capricorn"}}
        strengths = {"Saturn": {"strength": 50}}
        vimshottari = {"mahadasha": [{"planet": "Saturn", "start": "2020-01-01", "end": "2039-01-01"}]}
        
        res = generate_remedies(planets, strengths, natal, vimshottari)
        sat_rec = next((r for r in res["gem_recommendations"] if r["planet"] == "Saturn"), None)
        assert sat_rec is not None
        assert sat_rec["wearing_type"] == "permanent"
        assert "Yogakaraka" in sat_rec["functional_role"]


# ===========================================================================
# 2. Gem Conflicts
# ===========================================================================

class TestGemConflicts:
    def test_ruby_and_blue_sapphire_conflict(self):
        # Sun is Lagna Lord (Leo), Saturn is Trikona Lord (rules H9? No, Capricorn is H6 for Leo)
        # Let's make Sun Lagna Lord and Saturn Yogakaraka (if possible) or just Trikona.
        # Actually, let's just force both into recommendations.
        # Leo Lagna: Sun rules H1. Saturn rules H6, H7 (malefic/maraka).
        # Put Saturn in Mahadasha to make it recommended.
        natal = mk_natal(
            houses={
                "H1": {"sign": "Leo", "lord": "Sun"},
                "H6": {"sign": "Capricorn", "lord": "Saturn"},
                "H7": {"sign": "Aquarius", "lord": "Saturn"}
            }
        )
        planets = {"Sun": {"rashi": "Leo"}, "Saturn": {"rashi": "Capricorn"}}
        strengths = {"Sun": {"strength": 50}, "Saturn": {"strength": 50}}
        vimshottari = {"mahadasha": [{"planet": "Saturn", "start": "2020-01-01", "end": "2039-01-01"}]}
        
        res = generate_remedies(planets, strengths, natal, vimshottari)
        # ruby and blue sapphire should be in conflicts
        conflict_gems = [(c["gem_1"], c["gem_2"]) for c in res["gem_conflicts"]]
        # Ruby (Manik) and Blue Sapphire (Neelam)
        assert ("Ruby (Manik)", "Blue Sapphire (Neelam)") in conflict_gems


# ===========================================================================
# 3. Non-Gem Remedies
# ===========================================================================

class TestNonGemRemedies:
    def test_mantra_for_afflicted_planet(self):
        # Saturn debilitated
        planets = {"Saturn": {"rashi": "Aries", "is_debilitated": True}}
        strengths = {"Saturn": {"strength": 20}}
        natal = mk_natal(houses={"H1": {"sign": "Aries"}}, planets=planets)
        vimshottari = {"mahadasha": [{"planet": "Saturn", "start": "2020-01-01", "end": "2039-01-01"}]}
        
        res = generate_remedies(planets, strengths, natal, vimshottari)
        sat_rec = next((r for r in res["gem_recommendations"] if r["planet"] == "Saturn"), None)
        # Note: if it's functional malefic it might be excluded from gems but other_remedies should be there?
        # Actually, generate_remedies filters out priority 0 gems.
        # For Aries lagna, Saturn rules 10, 11. It's kendra_lord. Priority > 0.
        assert sat_rec is not None
        assert "other_remedies" in sat_rec
        assert "mantra" in sat_rec["other_remedies"]
        assert "Saturn" in sat_rec["other_remedies"]["mantra"] or "Shanaischaraya" in sat_rec["other_remedies"]["mantra"]
