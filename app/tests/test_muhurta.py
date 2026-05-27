"""
test_muhurta.py
===============
Unit tests for app/core/analysis/muhurta.py.

Covers:
  - Activity type validation
  - Scoring dimensions (tithi, nakshatra, yoga, karana, vara, inauspicious, vishti, activity-specific)
  - Total score range (0-100)
  - Label assignment
  - Recommendations generation
  - From-planets convenience wrapper
  - Multiple activity types
  - Edge cases

Run:
    pytest app/tests/test_muhurta.py -v
"""
from __future__ import annotations

import sys, os
from datetime import datetime
from typing import Any, Dict

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.muhurta import (
    compute_muhurta,
    compute_muhurta_from_planets,
    ACTIVITY_TYPES,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

DT_TEST = datetime(2024, 4, 14, 10, 0)  # a Sunday
LAT, LON = 28.6139, 77.2090
MOON_60, SUN_0 = 60.0, 0.0


# ===========================================================================
# Activity types
# ===========================================================================

class TestActivityTypes:
    def test_known_activities(self):
        """All documented activity types should be accepted."""
        for act in ACTIVITY_TYPES:
            result = compute_muhurta(MOON_60, SUN_0, DT_TEST, act, LAT, LON)
            assert result["activity"] == act

    def test_unknown_activity_falls_back_to_general(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST, "unknown_xyz", LAT, LON)
        assert result["activity"] == "general"

    def test_activity_types_list_not_empty(self):
        assert len(ACTIVITY_TYPES) >= 8


# ===========================================================================
# Output structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST, "general", LAT, LON)
        for key in ("activity", "total_score", "max_score", "label",
                     "panchanga", "scoring", "recommendations"):
            assert key in result, f"Missing key: {key}"

    def test_max_score_is_100(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        assert result["max_score"] == 100

    def test_total_score_in_range(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        assert 0 <= result["total_score"] <= 100

    def test_scoring_dimensions(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        scoring = result["scoring"]
        for dim in ("tithi", "nakshatra", "yoga", "karana", "vara",
                     "inauspicious_periods", "vishti_penalty", "activity_specific"):
            assert dim in scoring, f"Missing scoring dimension: {dim}"

    def test_each_dimension_has_score_and_max(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        for dim_name, dim_val in result["scoring"].items():
            assert "score" in dim_val, f"{dim_name} missing 'score'"
            assert "max" in dim_val, f"{dim_name} missing 'max'"

    def test_dimension_scores_non_negative(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        for dim_name, dim_val in result["scoring"].items():
            assert dim_val["score"] >= 0, f"{dim_name} score negative"

    def test_total_equals_sum_of_dimensions(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        dim_sum = sum(d["score"] for d in result["scoring"].values())
        assert result["total_score"] == dim_sum


# ===========================================================================
# Labels
# ===========================================================================

class TestLabels:
    def test_label_is_string(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        assert isinstance(result["label"], str)

    def test_valid_labels(self):
        """Label must be one of the defined thresholds."""
        valid = {"Highly Auspicious", "Auspicious", "Moderately Auspicious",
                 "Below Average", "Inauspicious"}
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        assert result["label"] in valid


# ===========================================================================
# Recommendations
# ===========================================================================

class TestRecommendations:
    def test_recommendations_is_list(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        assert isinstance(result["recommendations"], list)

    def test_recommendations_are_strings(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        for r in result["recommendations"]:
            assert isinstance(r, str)


# ===========================================================================
# Panchanga integration
# ===========================================================================

class TestPanchangaIntegration:
    def test_panchanga_embedded(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST)
        p = result["panchanga"]
        assert "tithi" in p
        assert "nakshatra" in p
        assert "vara" in p


# ===========================================================================
# From-planets wrapper
# ===========================================================================

class TestFromPlanets:
    def test_wrapper_returns_same_structure(self):
        planets = {"Moon": {"longitude": 90.0}, "Sun": {"longitude": 30.0}}
        result = compute_muhurta_from_planets(planets, DT_TEST, "general", LAT, LON)
        assert "total_score" in result
        assert result["activity"] == "general"

    def test_wrapper_consistent_with_direct(self):
        planets = {"Moon": {"longitude": MOON_60}, "Sun": {"longitude": SUN_0}}
        direct = compute_muhurta(MOON_60, SUN_0, DT_TEST, "general", LAT, LON)
        wrapper = compute_muhurta_from_planets(planets, DT_TEST, "general", LAT, LON)
        assert direct["total_score"] == wrapper["total_score"]


# ===========================================================================
# Multiple activities
# ===========================================================================

class TestMultipleActivities:
    def test_different_activities_may_differ(self):
        """Marriage and travel might score differently for the same datetime."""
        r_marriage = compute_muhurta(MOON_60, SUN_0, DT_TEST, "marriage", LAT, LON)
        r_travel = compute_muhurta(MOON_60, SUN_0, DT_TEST, "travel", LAT, LON)
        # At least the activity-specific dimension should potentially differ
        assert r_marriage["activity"] == "marriage"
        assert r_travel["activity"] == "travel"

    @pytest.mark.parametrize("activity", ACTIVITY_TYPES)
    def test_all_activities_produce_valid_output(self, activity):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST, activity, LAT, LON)
        assert 0 <= result["total_score"] <= 100
        assert isinstance(result["label"], str)


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_zero_longitudes(self):
        result = compute_muhurta(0.0, 0.0, DT_TEST)
        assert "total_score" in result

    def test_max_longitudes(self):
        result = compute_muhurta(359.99, 359.99, DT_TEST)
        assert "total_score" in result

    def test_midnight(self):
        dt_mid = datetime(2024, 4, 14, 0, 0)
        result = compute_muhurta(MOON_60, SUN_0, dt_mid, "general", LAT, LON)
        assert "total_score" in result

    def test_equator(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST, "general", 0.0, 0.0)
        assert "total_score" in result

    def test_different_tz_offset(self):
        result = compute_muhurta(MOON_60, SUN_0, DT_TEST, "general", LAT, LON, tz_offset_hours=0.0)
        assert "total_score" in result
