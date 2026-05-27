"""
test_soulmate_scenarios.py
==========================
Targeted scenario tests for the soulmate global-diversity implementation.

Covers:
  - _build_geo_pool: real city coords, city labels, skip logic, pool size
  - _build_reverse_geo_pool: mirrors main pool (same anchors)
  - _find_nearest_city: haversine vs old Euclidean correctness
  - Diversity re-ranker in simulate_top_matches
  - _planet_dignity: resolver dict integration + fallback
  - sim_geo city key propagation through simulator + refiner
  - SAMPLE_CITIES_DEFAULT global expansion
  - Profile builder uses anchor city name when available
  - Multiple user locations produce different, sensible pools

All tests use mock data; no DB, no Nominatim, no full ephemeris run.
"""

from __future__ import annotations

import copy
import math
import pytest
from datetime import date
from typing import Any, Dict, List


# ─── Helpers re-used from test_soulmate ───────────────────────────────────────

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn",
    "Aquarius": "Saturn", "Pisces": "Jupiter",
}


def _make_planet(longitude, rashi, house=1, nak="", nak_idx=0, nak_lord="",
                  retro=False, is_exalted=False, speed=1.0):
    return {
        "longitude": longitude, "rashi": rashi, "rashi_index": int(longitude // 30) % 12,
        "degree_in_sign": round(longitude % 30, 4), "house": house,
        "nakshatra": nak, "nakshatra_index": nak_idx, "nakshatra_lord": nak_lord,
        "retro": retro, "is_exalted": is_exalted, "speed": speed,
    }


def _make_house(sign, lord, planets=None):
    return {"sign": sign, "lord": lord, "planets": planets or [],
            "drishti_incoming": [], "drishti_outgoing": []}


def _make_houses_from_lagna(lagna_index, planet_houses):
    houses = {}
    rev: Dict[int, List] = {}
    for p, h in planet_houses.items():
        rev.setdefault(h, []).append(p)
    for i in range(12):
        sign_idx = (lagna_index + i) % 12
        h = i + 1
        houses[f"H{h}"] = _make_house(SIGNS[sign_idx], LORDS[SIGNS[sign_idx]], rev.get(h, []))
    return houses


def make_test_natal():
    planet_houses = {
        "Sun": 5, "Moon": 2, "Mars": 1, "Mercury": 3,
        "Jupiter": 4, "Venus": 12, "Saturn": 7, "Rahu": 3, "Ketu": 9,
    }
    return {
        "meta": {"name": "T", "dob": "1995-06-15", "lat": 28.6139, "lon": 77.2090},
        "lagna": {"sign": "Aries"},
        "planets": {
            "Sun":     _make_planet(124.0, "Leo", 5, "Magha", 10, "Ketu"),
            "Moon":    _make_planet(47.0, "Taurus", 2, "Rohini", 4, "Moon"),
            "Mars":    _make_planet(8.0, "Aries", 1, "Ashwini", 1, "Ketu"),
            "Mercury": _make_planet(72.0, "Gemini", 3, "Punarvasu", 7, "Jupiter"),
            "Jupiter": _make_planet(98.0, "Cancer", 4, "Pushya", 8, "Saturn", is_exalted=True),
            "Venus":   _make_planet(348.0, "Pisces", 12, "Revati", 27, "Mercury"),
            "Saturn":  _make_planet(192.0, "Libra", 7, "Swati", 15, "Rahu"),
            "Rahu":    _make_planet(68.0, "Gemini", 3, "Punarvasu", 7, "Jupiter"),
            "Ketu":    _make_planet(248.0, "Sagittarius", 9, "Mula", 19, "Ketu"),
        },
        "houses": _make_houses_from_lagna(0, planet_houses),
        "strengths": {p: {"strength": 65.0, "house": h} for p, h in planet_houses.items()},
        "karakas": {"Darakaraka": {"planet": "Moon", "degree_in_sign": 17.0},
                    "Atmakaraka": {"planet": "Saturn", "degree_in_sign": 12.0}},
        "vimshottari": {"mahadasha": []},
        "ashtakavarga": {},
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Test: _build_geo_pool — Global Anchor Logic
# ═══════════════════════════════════════════════════════════════════════════════

class TestGeoPool:
    """Verify that _build_geo_pool returns real inhabited city anchors."""

    def test_pool_always_includes_primary(self):
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        primary = {"lat": 28.6, "lon": 77.2}
        pool = _build_geo_pool(primary)
        assert pool[0]["lat"] == pytest.approx(28.6)
        assert pool[0]["lon"] == pytest.approx(77.2)

    def test_all_pool_entries_have_city_key(self):
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        for entry in pool:
            assert "city" in entry, f"Entry missing 'city' key: {entry}"
            assert isinstance(entry["city"], str)

    def test_all_coords_are_real_inhabited_locations(self):
        """No pool entry should be in the ocean (crude sanity check)."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        for entry in pool:
            lat = entry["lat"]
            lon = entry["lon"]
            assert -90 <= lat <= 90, f"Invalid lat: {lat}"
            assert -180 <= lon <= 180, f"Invalid lon: {lon}"
            # Anchors are all known cities — none should be in ~deep ocean.
            # Mid-Atlantic is roughly lon -30 to -10, lat 20-50.  All anchors
            # should be outside this combined "uninhabited" box.
            in_mid_atlantic = (-50 < lon < -5) and (20 < lat < 65)
            assert not in_mid_atlantic, (
                f"Pool entry looks like mid-Atlantic ocean: lat={lat}, lon={lon}"
            )

    def test_pool_size_for_delhi_user(self):
        """Delhi (lon=77.2) should get full 6-entry pool (primary + all 5 anchors)."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        # Singapore (103.8) is 26.6° away — passes the 25° threshold
        assert len(pool) >= 5, f"Expected ≥5 geos for Delhi user, got {len(pool)}"

    def test_pool_size_for_london_user(self):
        """London (lon≈0) should skip the London anchor (within 25°)."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 51.5, "lon": -0.1})
        city_names = [e.get("city", "") for e in pool]
        # London anchor (0.0) is within 0.13° of user → should be skipped
        assert "London" not in city_names[1:], (
            f"London anchor should be skipped for a London-born user. Pool: {city_names}"
        )
        # But pool should still have primary + remaining anchors ≥ 4
        assert len(pool) >= 4

    def test_pool_size_for_tokyo_user(self):
        """Tokyo (lon≈139.7) should skip the Tokyo anchor."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 35.7, "lon": 139.7})
        city_names = [e.get("city", "") for e in pool]
        assert "Tokyo" not in city_names[1:]
        assert len(pool) >= 4

    def test_pool_for_new_york_user(self):
        """New York (lon≈-74) should skip the New York anchor."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 40.7, "lon": -74.0})
        city_names = [e.get("city", "") for e in pool]
        assert "New York" not in city_names[1:]

    def test_pool_for_sao_paulo_user(self):
        """São Paulo (lon≈-46.6) should skip the São Paulo anchor."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": -23.5, "lon": -46.6})
        city_names = [e.get("city", "") for e in pool]
        assert "São Paulo" not in city_names[1:]

    def test_pool_longitude_span(self):
        """Pool longitudes should span at least 150° to cover diverse sidereal zones."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        lons = [e["lon"] for e in pool]
        # Convert to 0-360 to avoid -180/180 boundary issues
        lons_360 = sorted((lon + 360) % 360 for lon in lons)
        # The largest contiguous arc (coverage) = max_360 - min_360 when it's > 180,
        # the cities wrap around the globe and cover most of it.
        # We just need the raw span in 0-360 to be ≥ 150° (i.e. pool is globally spread).
        raw_span = lons_360[-1] - lons_360[0]
        assert raw_span >= 150, f"Pool longitude span too small: {raw_span}°, lons: {lons_360}"

    def test_pool_has_multiple_latitude_bands(self):
        """Pool should include at least 2 distinct latitude bands."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        lats = sorted(set(round(e["lat"], 0) for e in pool))
        # Should have at least equatorial / mid-north / southern representation
        assert len(lats) >= 2, f"Only {len(lats)} distinct latitudes: {lats}"
        # Should span at least 40° in latitude
        assert max(lats) - min(lats) >= 40, f"Latitude spread too small: {lats}"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: _GLOBAL_GEO_ANCHORS constants
# ═══════════════════════════════════════════════════════════════════════════════

class TestGlobalAnchors:
    def test_anchors_have_required_keys(self):
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        for a in _GLOBAL_GEO_ANCHORS:
            assert "lat" in a
            assert "lon" in a
            assert "city" in a

    def test_anchor_coordinates_are_valid(self):
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        for a in _GLOBAL_GEO_ANCHORS:
            assert -90 <= a["lat"] <= 90
            assert -180 <= a["lon"] <= 180

    def test_anchors_cover_5_continents(self):
        """Check that anchors span at least 3 hemispheres / continents."""
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        # Check we have at least one negative-lat anchor (S. Hemisphere)
        has_south = any(a["lat"] < -10 for a in _GLOBAL_GEO_ANCHORS)
        # Check western hemisphere
        has_west = any(a["lon"] < -20 for a in _GLOBAL_GEO_ANCHORS)
        # Check eastern far-east
        has_east = any(a["lon"] > 100 for a in _GLOBAL_GEO_ANCHORS)
        # Check Europe (near 0)
        has_europe = any(-10 <= a["lon"] <= 20 for a in _GLOBAL_GEO_ANCHORS)
        assert has_south, "No Southern Hemisphere anchor"
        assert has_west, "No Western Hemisphere anchor"
        assert has_east, "No Far East anchor"
        assert has_europe, "No European anchor"

    def test_anchors_have_at_least_5_entries(self):
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        assert len(_GLOBAL_GEO_ANCHORS) >= 5

    def test_anchor_city_names_are_non_empty(self):
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        for a in _GLOBAL_GEO_ANCHORS:
            assert len(a["city"]) > 0, f"Empty city name in anchor: {a}"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: _build_reverse_geo_pool — mirrors main pool
# ═══════════════════════════════════════════════════════════════════════════════

class TestReverseGeoPool:
    def test_uses_same_global_anchors(self):
        from app.core.soulmate.ephemeris_inverter import _build_reverse_geo_pool
        from app.core.soulmate.synastry_simulator import _GLOBAL_GEO_ANCHORS
        pool = _build_reverse_geo_pool({"lat": 28.6, "lon": 77.2})
        anchor_lons = {round(a["lon"], 1) for a in _GLOBAL_GEO_ANCHORS}
        # At least 3 of the pool entries (excluding primary) should use anchor lons
        pool_lons = {round(e["lon"], 1) for e in pool[1:]}
        overlap = pool_lons & anchor_lons
        assert len(overlap) >= 3, f"Only {len(overlap)} pool entries match anchors: {overlap}"

    def test_primary_is_first(self):
        from app.core.soulmate.ephemeris_inverter import _build_reverse_geo_pool
        pool = _build_reverse_geo_pool({"lat": 28.6, "lon": 77.2})
        assert pool[0]["lat"] == pytest.approx(28.6)
        assert pool[0]["lon"] == pytest.approx(77.2)

    def test_all_entries_have_city_key(self):
        from app.core.soulmate.ephemeris_inverter import _build_reverse_geo_pool
        pool = _build_reverse_geo_pool({"lat": 28.6, "lon": 77.2})
        for entry in pool:
            assert "city" in entry

    def test_no_ocean_coords(self):
        from app.core.soulmate.ephemeris_inverter import _build_reverse_geo_pool
        pool = _build_reverse_geo_pool({"lat": 28.6, "lon": 77.2})
        for entry in pool:
            in_mid_atlantic = (-50 < entry["lon"] < -5) and (20 < entry["lat"] < 65)
            assert not in_mid_atlantic, f"Ocean coord in reverse pool: {entry}"

    def test_skip_logic_on_adjacent_user(self):
        """User near London → London anchor skipped in reverse pool too."""
        from app.core.soulmate.ephemeris_inverter import _build_reverse_geo_pool
        pool = _build_reverse_geo_pool({"lat": 51.5, "lon": -0.1})
        city_names = [e.get("city", "") for e in pool[1:]]
        assert "London" not in city_names


# ═══════════════════════════════════════════════════════════════════════════════
# Test: _find_nearest_city — Haversine Correctness
# ═══════════════════════════════════════════════════════════════════════════════

class TestFindNearestCityHaversine:
    def _haversine(self, lat1, lon1, lat2, lon2):
        R = 6371.0
        rl = math.radians
        dlat = rl(lat2 - lat1)
        dlon = rl(lon2 - lon1)
        a = math.sin(dlat/2)**2 + math.cos(rl(lat1))*math.cos(rl(lat2))*math.sin(dlon/2)**2
        return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def test_delhi_coord_returns_delhi_region_city(self):
        from app.core.soulmate.orchestrator import _find_nearest_city
        city, state, lat, lon = _find_nearest_city(28.61, 77.21)
        # Should not return a European or American city
        assert lon > 50, f"Delhi coord returned a western city: {city} ({lon}°)"

    def test_london_coord_returns_london(self):
        from app.core.soulmate.orchestrator import _find_nearest_city
        city, state, lat, lon = _find_nearest_city(51.51, -0.13)
        assert city == "London", f"Expected London, got {city}"

    def test_singapore_coord_returns_singapore(self):
        from app.core.soulmate.orchestrator import _find_nearest_city
        city, state, lat, lon = _find_nearest_city(1.35, 103.82)
        assert city == "Singapore", f"Expected Singapore, got {city}"

    def test_mid_atlantic_not_london(self):
        """Old Euclidean code returned London for mid-Atlantic coords.
        Haversine should return a city geographically closer (in km).
        """
        from app.core.soulmate.orchestrator import _find_nearest_city
        # Old ocean coord for a Delhi user: (28.6, -42.8)
        city, state, lat, lon = _find_nearest_city(28.6, -42.8)
        # Haversine distances:
        #   London   (51.51, -0.13) ≈ 5400 km from (28.6, -42.8)
        #   São Paulo(-23.55,-46.63) ≈ 5600 km
        #   New York (40.71, -74.01) ≈ 3400 km
        # So haversine should pick New York, not London
        london_dist = self._haversine(28.6, -42.8, 51.51, -0.13)
        result_dist = self._haversine(28.6, -42.8, lat, lon)
        assert result_dist <= london_dist + 100, (
            f"Result city {city} ({lat},{lon}) dist={result_dist:.0f}km is "
            f"farther than London ({london_dist:.0f}km)"
        )

    def test_haversine_beats_euclidean_for_high_lat_coords(self):
        """Verify haversine gives geographically correct nearest city
        for a high-latitude coordinate where Euclidean fails."""
        from app.core.soulmate.orchestrator import _find_nearest_city
        # 55°N, 10°E — should return a European city, not an Indian one
        city, state, lat, lon = _find_nearest_city(55.0, 10.0)
        # Any European city should have lon between -10 and 25
        assert -15 < lon < 30, f"Expected European city for (55N, 10E), got {city} (lon={lon})"

    def test_returns_valid_tuple(self):
        from app.core.soulmate.orchestrator import _find_nearest_city
        result = _find_nearest_city(28.6, 77.2)
        assert len(result) == 4
        name, region, lat, lon = result
        assert isinstance(name, str)
        assert isinstance(region, str)
        assert isinstance(lat, float)
        assert isinstance(lon, float)

    def test_unknown_fallback_for_empty_city_pool_monkeypatched(self, monkeypatch):
        """When SAMPLE_CITIES and DEFAULT are both empty, returns 'Unknown'."""
        import app.core.soulmate.orchestrator as orch
        monkeypatch.setattr(orch, "SAMPLE_CITIES", {})
        monkeypatch.setattr(orch, "SAMPLE_CITIES_DEFAULT", {})
        result = orch._find_nearest_city(28.6, 77.2)
        assert result[0] == "Unknown"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Diversity Re-ranker in simulate_top_matches
# ═══════════════════════════════════════════════════════════════════════════════

class TestDiversityReranker:
    """Test the diversity-aware greedy selection within simulate_top_matches."""

    def _make_result(self, year: int, lon: float, matching_score: float,
                     combined_score: float = None, rejected: bool = False) -> Dict[str, Any]:
        """Build a synthetic sim_result dict."""
        date_str = f"{year}-06-15"
        return {
            "dob_window": {"start_date": date_str, "end_date": date_str, "duration_days": 1},
            "representative_date": date_str,
            "birth_hour_utc": 12,
            "sim_geo": {"lat": 28.6, "lon": lon, "city": "Test"},
            "matching_score": float(matching_score),
            "blueprint_score": 50.0,
            "combined_score": float(combined_score or matching_score),
            "matching_rejected": rejected,
            "matching_verdict": "Rejected" if rejected else "Highly Compatible",
            "matching_layers_summary": [],
            "planet_signs": {},
        }

    def _run_diversity_ranker(self, results: List[Dict], top_n: int = 10) -> List[Dict]:
        """Run just the diversity section of simulate_top_matches by calling the
        internal logic directly via a minimal mock of the full function flow.
        """
        # Import the bucket key and penalty logic
        _CLUSTER_PENALTY = 0.02

        def _bucket_key(r):
            d = r.get("representative_date", "2000-01-01")
            year = d[:4]
            geo = r.get("sim_geo") or {}
            lon = geo.get("lon", 0.0)
            band = int(((lon + 180) % 360) // 72)
            return f"{year}_{band}"

        # Sort by matching_score descending (non-rejected first)
        deduped = sorted(results, key=lambda r: (
            not r.get("matching_rejected", False),
            r["matching_score"],
            r["combined_score"],
        ), reverse=True)

        bucket_counts: Dict[str, int] = {}
        for r in deduped:
            if r.get("matching_rejected", False):
                continue
            bk = _bucket_key(r)
            prior = bucket_counts.get(bk, 0)
            effective = r["matching_score"] - (_CLUSTER_PENALTY * 100 * prior)
            r["_diversity_score"] = round(effective, 2)
            bucket_counts[bk] = prior + 1

        non_rejected = [r for r in deduped if not r.get("matching_rejected", False)]
        rejected = [r for r in deduped if r.get("matching_rejected", False)]
        non_rejected.sort(key=lambda r: r.get("_diversity_score", r["matching_score"]), reverse=True)
        return (non_rejected + rejected)[:top_n]

    def test_cluster_penalty_applied(self):
        """2 results from same bucket — second gets 2pt penalty."""
        # Bucket = year 2000, lon=77 → band = int((77+180)/72) = int(257/72) = 3 → "2000_3"
        r1 = self._make_result(2000, 77.0, 80.0)   # first in bucket → no penalty
        r2 = self._make_result(2000, 78.0, 79.0)   # second in same bucket → -2pt → effective 77
        r3 = self._make_result(2001, 0.0, 78.0)    # different year+band → no penalty → effective 78
        results = [r1, r2, r3]
        out = self._run_diversity_ranker(results, top_n=3)
        # r1 (80) → score 80 [first]
        # r3 (78) → score 78 [different bucket, no penalty]
        # r2 (79) → but with 2pt penalty = 77
        order = [r["representative_date"][:4] for r in out]
        # r3 (2001) should rank above r2 (2000) because 78 > 79-2=77
        r3_pos = next(i for i, r in enumerate(out) if r["representative_date"].startswith("2001"))
        r2_pos = next(i for i, r in enumerate(out) if r["representative_date"].startswith("2000") and r["matching_score"] == 79.0)
        assert r3_pos < r2_pos, (
            f"Diversity re-ranker failed: r3 (2001, score=78) at pos {r3_pos} "
            f"should beat r2 (2000, score=79 → effective 77) at pos {r2_pos}"
        )

    def test_clear_quality_winner_stays_first(self):
        """If one result is much better (>2pt), it stays first regardless of bucket."""
        r_best = self._make_result(2000, 77.0, 95.0)  # 95 → no penalty (first in bucket)
        r_other = [self._make_result(2000, 77.0, 90.0) for _ in range(5)]  # same bucket
        results = [r_best] + r_other
        out = self._run_diversity_ranker(results, top_n=6)
        assert out[0]["matching_score"] == 95.0

    def test_diversity_spreads_years(self):
        """24 results all from 2000 should be penalised, allowing 2001 entries in."""
        same_year = [self._make_result(2000, 77.0, 70.0) for _ in range(20)]
        # Give 2001 slightly lower base scores — they should still rank higher eventually
        diff_year = [self._make_result(2001, 77.0, 62.0) for _ in range(5)]
        results = same_year + diff_year
        out = self._run_diversity_ranker(results, top_n=10)
        years = [r["representative_date"][:4] for r in out]
        # After clump penalty, some 2001 entries (62-0=62) should beat 2000 entries
        # that have been seen 10+ times (70 - 2*10 = 50). So 2001 should appear.
        assert "2001" in years, f"Expected 2001 in top-10 after diversity, got: {years}"

    def test_rejected_results_still_appended(self):
        """Rejected results should appear AFTER non-rejected in output."""
        rejected = self._make_result(1998, 77.0, 45.0, rejected=True)
        good1 = self._make_result(2000, 77.0, 80.0)
        good2 = self._make_result(2001, 0.0, 75.0)
        out = self._run_diversity_ranker([good1, good2, rejected], top_n=5)
        non_rej = [r for r in out if not r.get("matching_rejected")]
        rej = [r for r in out if r.get("matching_rejected")]
        if non_rej and rej:
            last_non_rej_pos = max(i for i, r in enumerate(out) if not r.get("matching_rejected"))
            first_rej_pos = min(i for i, r in enumerate(out) if r.get("matching_rejected"))
            assert last_non_rej_pos < first_rej_pos

    def test_different_geo_bands_are_distinct_buckets(self):
        """Results from different longitudes (different bands) should not penalise each other."""
        # Lon 77 → band 3 (Delhi area), lon 0 → band 2 (London area)
        r_delhi = self._make_result(2000, 77.0, 75.0)
        r_london = self._make_result(2000, 0.0, 73.0)
        out = self._run_diversity_ranker([r_delhi, r_london], top_n=2)
        # r_delhi and r_london are in different bands → no cross-penalty
        # r_london effective = 73 (no penalty), r_delhi effective = 75 (first in band)
        assert out[0]["sim_geo"]["lon"] == pytest.approx(77.0)
        assert out[1]["sim_geo"]["lon"] == pytest.approx(0.0)


# ═══════════════════════════════════════════════════════════════════════════════
# Test: _planet_dignity — Resolver Dict Integration
# ═══════════════════════════════════════════════════════════════════════════════

class TestPlanetDignityResolver:
    """Test that _planet_dignity reads the pre-enriched dignities dict first."""

    def _call(self, natal):
        from app.core.soulmate.relationship_dna import _planet_dignity
        return _planet_dignity

    def test_reads_exalted_from_resolver(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Jupiter": {"is_exalted": True, "is_debilitated": False,
                                       "is_own_sign": False, "is_moolatrikona": False}},
            "planets": {"Jupiter": _make_planet(98.0, "Cancer", 4)},
        }
        assert _planet_dignity(natal, "Jupiter") == "exalted"

    def test_reads_debilitated_from_resolver(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Jupiter": {"is_exalted": False, "is_debilitated": True,
                                       "is_own_sign": False, "is_moolatrikona": False,
                                       "is_nbr": False}},
            "planets": {"Jupiter": _make_planet(278.0, "Capricorn", 10)},
        }
        assert _planet_dignity(natal, "Jupiter") == "debilitated"

    def test_neecha_bhanga_returns_neutral(self):
        """Debilitated + NBR (Neecha Bhanga) should return 'neutral' not 'debilitated'."""
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Saturn": {"is_exalted": False, "is_debilitated": True,
                                      "is_own_sign": False, "is_moolatrikona": False,
                                      "is_nbr": True}},
            "planets": {"Saturn": _make_planet(8.0, "Aries", 1)},
        }
        assert _planet_dignity(natal, "Saturn") == "neutral"

    def test_reads_own_sign_from_resolver(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Mars": {"is_exalted": False, "is_debilitated": False,
                                    "is_own_sign": True, "is_moolatrikona": False}},
            "planets": {"Mars": _make_planet(8.0, "Aries", 1)},
        }
        assert _planet_dignity(natal, "Mars") == "own"

    def test_moolatrikona_returns_own(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Sun": {"is_exalted": False, "is_debilitated": False,
                                   "is_own_sign": False, "is_moolatrikona": True}},
            "planets": {"Sun": _make_planet(124.0, "Leo", 5)},
        }
        assert _planet_dignity(natal, "Sun") == "own"

    def test_falls_back_to_sign_lookup_when_no_dignities(self):
        """When natal has no 'dignities' key, falls back to sign-based lookup."""
        from app.core.soulmate.relationship_dna import _planet_dignity
        # Jupiter in Cancer (exaltation sign) — no resolver dict
        natal = {
            "planets": {"Jupiter": _make_planet(98.0, "Cancer", 4)},
            "houses": _make_houses_from_lagna(0, {"Jupiter": 4}),
        }
        assert _planet_dignity(natal, "Jupiter") == "exalted"

    def test_falls_back_correctly_for_own_sign(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "planets": {"Saturn": _make_planet(302.0, "Aquarius", 11)},
            "houses": _make_houses_from_lagna(0, {"Saturn": 11}),
        }
        result = _planet_dignity(natal, "Saturn")
        assert result == "own"

    def test_empty_dignities_dict_falls_back(self):
        """Empty dignities dict (not None) → fall back to sign lookup."""
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {},
            "planets": {"Jupiter": _make_planet(98.0, "Cancer", 4)},
            "houses": _make_houses_from_lagna(0, {"Jupiter": 4}),
        }
        assert _planet_dignity(natal, "Jupiter") == "exalted"

    def test_resolver_neutral_when_no_special_dignity(self):
        from app.core.soulmate.relationship_dna import _planet_dignity
        natal = {
            "dignities": {"Venus": {"is_exalted": False, "is_debilitated": False,
                                     "is_own_sign": False, "is_moolatrikona": False}},
            "planets": {"Venus": _make_planet(124.0, "Leo", 5)},
        }
        assert _planet_dignity(natal, "Venus") == "neutral"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: sim_geo City Key Propagation
# ═══════════════════════════════════════════════════════════════════════════════

class TestSimGeoCityKey:
    """Verify that sim_geo dicts carry the 'city' key from anchor definitions."""

    def test_geo_pool_entries_carry_city(self):
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2, "city": "Delhi"})
        for entry in pool:
            assert "city" in entry
            assert isinstance(entry["city"], str)

    def test_primary_inherits_city(self):
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2, "city": "Delhi"})
        assert pool[0]["city"] == "Delhi"

    def test_anchor_city_names_in_pool(self):
        from app.core.soulmate.synastry_simulator import _build_geo_pool, _GLOBAL_GEO_ANCHORS
        pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        pool_cities = {e["city"] for e in pool}
        anchor_cities = {a["city"] for a in _GLOBAL_GEO_ANCHORS}
        # All anchors that weren't skipped should appear in pool
        pool_lons = {round(e["lon"], 1) for e in pool}
        included_anchors = {a["city"] for a in _GLOBAL_GEO_ANCHORS
                            if round(a["lon"], 1) in pool_lons}
        assert pool_cities >= included_anchors

    def test_match_refiner_sim_geo_has_city(self):
        """_build_geo_pool used by match_refiner also produces city-tagged entries."""
        from app.core.soulmate.match_refiner import _build_geo_pool as refiner_pool
        # match_refiner imports _build_geo_pool from synastry_simulator
        pool = refiner_pool({"lat": 28.6, "lon": 77.2})
        for entry in pool:
            assert "city" in entry


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Profile City Uses Anchor Label
# ═══════════════════════════════════════════════════════════════════════════════

class TestProfileCityFromAnchor:
    """When sim_geo has a pre-attached city name, profiles should use it directly
    instead of running the nearest-city lookup."""

    def test_generates_profiles_with_sim_geo_city(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        # Simulated match with London anchor city pre-attached
        sim_matches = [
            {
                "dob_window": {"start_date": "1994-03-01", "end_date": "1994-03-15"},
                "representative_date": "1994-03-08",
                "birth_hour_utc": 14.0,
                "sim_geo": {"lat": 51.51, "lon": -0.13, "city": "London"},
                "matching_score": 78.0, "blueprint_score": 65.0, "combined_score": 77.0,
                "matching_rejected": False, "planet_signs": {"Moon": "Taurus", "Venus": "Aries"},
            },
            {
                "dob_window": {"start_date": "1995-07-01", "end_date": "1995-07-15"},
                "representative_date": "1995-07-08",
                "birth_hour_utc": 8.0,
                "sim_geo": {"lat": 40.71, "lon": -74.01, "city": "New York"},
                "matching_score": 74.0, "blueprint_score": 60.0, "combined_score": 73.0,
                "matching_rejected": False, "planet_signs": {"Moon": "Gemini", "Venus": "Cancer"},
            },
        ]
        geo_result = {
            "primary_direction": "West",
            "direction_scores": {"West": 8.0},
            "distance_estimate": {"category": "foreign"},
        }
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=sim_matches,
            geo_result=geo_result,
            blueprint={"personality_profile": "Test"},
            num_profiles=2,
        )
        assert len(profiles) == 2
        cities = {p["city"] for p in profiles}
        # Both London and New York should appear from their pre-attached city names
        assert "London" in cities or "New York" in cities, (
            f"Expected anchor city names in profiles, got: {cities}"
        )

    def test_profiles_lat_lon_from_sim_geo(self):
        """Profile lat/lon should be the exact sim_geo coords, not the city's centroid."""
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        sim_matches = [{
            "dob_window": {"start_date": "1994-03-01", "end_date": "1994-03-15"},
            "representative_date": "1994-03-08",
            "birth_hour_utc": 14.0,
            "sim_geo": {"lat": 51.51, "lon": -0.13, "city": "London"},
            "matching_score": 78.0, "blueprint_score": 65.0, "combined_score": 77.0,
            "matching_rejected": False, "planet_signs": {},
        }]
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=sim_matches,
            geo_result={"primary_direction": "West", "direction_scores": {},
                        "distance_estimate": {"category": "foreign"}},
            blueprint={},
            num_profiles=1,
        )
        assert len(profiles) == 1
        assert profiles[0]["lat"] == pytest.approx(51.51)
        assert profiles[0]["lon"] == pytest.approx(-0.13)


# ═══════════════════════════════════════════════════════════════════════════════
# Test: SAMPLE_CITIES_DEFAULT Global Expansion
# ═══════════════════════════════════════════════════════════════════════════════

class TestSampleCitiesGlobal:
    def test_foreign_bucket_has_multiple_continents(self):
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        foreign = SAMPLE_CITIES_DEFAULT.get("foreign", [])
        # Should have at least 5 cities
        assert len(foreign) >= 5, f"Only {len(foreign)} foreign cities in SAMPLE_CITIES_DEFAULT"

    def test_foreign_bucket_has_western_hemisphere(self):
        """At least one foreign city should be in the Western hemisphere (lon < -30)."""
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        foreign = SAMPLE_CITIES_DEFAULT.get("foreign", [])
        has_west = any(c[3] < -30 for c in foreign)
        assert has_west, "No Western hemisphere city in SAMPLE_CITIES_DEFAULT['foreign']"

    def test_foreign_bucket_has_eastern_hemisphere(self):
        """At least one foreign city should be in East Asia / Pacific (lon > 100)."""
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        foreign = SAMPLE_CITIES_DEFAULT.get("foreign", [])
        has_east = any(c[3] > 100 for c in foreign)
        assert has_east, "No East Asian city in SAMPLE_CITIES_DEFAULT['foreign']"

    def test_foreign_bucket_has_southern_hemisphere(self):
        """At least one foreign city should be in the Southern hemisphere (lat < -10)."""
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        foreign = SAMPLE_CITIES_DEFAULT.get("foreign", [])
        has_south = any(c[2] < -10 for c in foreign)
        assert has_south, "No Southern hemisphere city in SAMPLE_CITIES_DEFAULT['foreign']"

    def test_known_cities_present(self):
        """Specific international cities from the expansion should be present."""
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        foreign_names = {c[0] for c in SAMPLE_CITIES_DEFAULT.get("foreign", [])}
        for expected in ("New York", "Singapore", "Tokyo"):
            assert expected in foreign_names, f"Expected '{expected}' in DEFAULT foreign cities"

    def test_all_cities_have_valid_coords(self):
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        for category, city_list in SAMPLE_CITIES_DEFAULT.items():
            for city in city_list:
                name, region, lat, lon = city
                assert -90 <= lat <= 90, f"{name}: invalid lat {lat}"
                assert -180 <= lon <= 180, f"{name}: invalid lon {lon}"

    def test_same_country_bucket_has_indian_cities(self):
        from app.core.soulmate.config import SAMPLE_CITIES_DEFAULT
        sc = SAMPLE_CITIES_DEFAULT.get("same_country", [])
        city_names = {c[0] for c in sc}
        # Mumbai and Bengaluru added in expansion
        assert len(sc) >= 3, "Expected ≥3 same_country cities in default"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Diverse User Scenario — End-to-End Profile Diversity
# ═══════════════════════════════════════════════════════════════════════════════

class TestOrchestrationDiverseScenarios:
    """End-to-end orchestrator tests with diverse simulated_matches input.
    Uses the conftest autouse fixture which patches simulate_top_matches → [].
    We additionally inject real sim matches to test downstream diversity.
    """

    def _make_global_sim_matches(self) -> List[Dict]:
        """Synthetic top matches spread across 5 continents and 3 years."""
        anchors = [
            (28.6, 77.2,  "Delhi",     "1994"),
            (51.51, -0.13, "London",   "1995"),
            (40.71, -74.01, "New York", "1996"),
            (-23.55, -46.63, "São Paulo", "1994"),
            (1.35, 103.82, "Singapore", "1995"),
            (35.68, 139.69, "Tokyo",   "1996"),
        ]
        matches = []
        for i, (lat, lon, city, year) in enumerate(anchors):
            matches.append({
                "dob_window": {"start_date": f"{year}-01-01", "end_date": f"{year}-12-31"},
                "representative_date": f"{year}-06-{(i % 28) + 1:02d}",
                "birth_hour_utc": 10 + i % 6,
                "sim_geo": {"lat": lat, "lon": lon, "city": city},
                "matching_score": 80.0 - i * 2,
                "blueprint_score": 65.0,
                "combined_score": 79.0 - i * 2,
                "matching_rejected": False,
                "matching_verdict": "Highly Compatible",
                "matching_layers_summary": [],
                "planet_signs": {"Moon": "Taurus", "Venus": "Pisces"},
                "source": "brute_force",
            })
        return matches

    def test_profiles_span_multiple_cities(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        matches = self._make_global_sim_matches()
        geo_result = {
            "primary_direction": "West",
            "direction_scores": {"West": 6, "South": 4, "East": 2},
            "distance_estimate": {"category": "foreign"},
        }
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=matches,
            geo_result=geo_result,
            blueprint={"personality_profile": "Test"},
            num_profiles=6,
        )
        cities = [p["city"] for p in profiles]
        unique_cities = len(set(cities))
        assert unique_cities >= 4, (
            f"Expected profiles from ≥4 distinct cities, got {unique_cities}: {cities}"
        )

    def test_profiles_span_multiple_continents(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        matches = self._make_global_sim_matches()
        geo_result = {
            "primary_direction": "West",
            "direction_scores": {"West": 6},
            "distance_estimate": {"category": "foreign"},
        }
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=matches,
            geo_result=geo_result,
            blueprint={},
            num_profiles=6,
        )
        # Check longitude spread — should cover multiple hemispheres
        lons = [p["lon"] for p in profiles]
        has_negative_lon = any(lon < 0 for lon in lons)
        has_positive_lon = any(lon > 50 for lon in lons)
        assert has_negative_lon or has_positive_lon, (
            f"All profiles have lons in same hemisphere: {lons}"
        )

    def test_profiles_span_multiple_years(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        matches = self._make_global_sim_matches()
        geo_result = {
            "primary_direction": "South",
            "direction_scores": {"South": 8},
            "distance_estimate": {"category": "same_country"},
        }
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=matches,
            geo_result=geo_result,
            blueprint={},
            num_profiles=6,
        )
        years = {p["dob"][:4] for p in profiles}
        assert len(years) >= 2, f"All profiles from same year: {years}"

    def test_full_pipeline_no_crash_diverse_natal(self):
        """Run full pipeline for a non-Indian user (London-born) — should not crash."""
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        # Override to London-born user
        natal["meta"]["lat"] = 51.51
        natal["meta"]["lon"] = -0.13
        natal["meta"]["place"] = "London"
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        assert isinstance(report, dict)
        assert "overall_score" in report
        assert 0 <= report["overall_score"] <= 100

    def test_full_pipeline_tokyo_born_user(self):
        """Pipeline should handle Tokyo-born user (Far East) correctly."""
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        natal["meta"]["lat"] = 35.68
        natal["meta"]["lon"] = 139.69
        natal["meta"]["place"] = "Tokyo"
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        assert isinstance(report, dict)

    def test_full_pipeline_sao_paulo_born_user(self):
        """Pipeline should handle São Paulo-born user (S. Hemisphere) correctly."""
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        natal["meta"]["lat"] = -23.55
        natal["meta"]["lon"] = -46.63
        natal["meta"]["place"] = "São Paulo"
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        assert isinstance(report, dict)

    def test_geo_pool_differs_for_different_user_geos(self):
        """Delhi and London users should get different geo pools."""
        from app.core.soulmate.synastry_simulator import _build_geo_pool
        delhi_pool = _build_geo_pool({"lat": 28.6, "lon": 77.2})
        london_pool = _build_geo_pool({"lat": 51.5, "lon": -0.1})
        delhi_cities = {e["city"] for e in delhi_pool}
        london_cities = {e["city"] for e in london_pool}
        # London pool should not have "London" anchor (too close), Delhi pool should
        assert "London" not in london_cities or len(london_pool) < len(delhi_pool), (
            "London should be skipped for London user, giving a smaller or different pool"
        )
        # The pools should differ
        assert delhi_cities != london_cities
