"""
test_loyalty_scoring.py
-----------------------
Unit tests for app/core/reports/loyalty.py.

Tests are self-contained — no DB, no ephemeris.  Each test builds a minimal
natal fixture using _mk_natal() and exercises a single scoring rule / path.

Run:
    pytest app/tests/test_loyalty_scoring.py -v
"""
from __future__ import annotations
import copy
from typing import Any, Dict, Optional
import pytest

from app.core.reports.loyalty import generate_loyalty_report
from app.core.reports.loyalty_config import LOYALTY_CONFIG as _CFG


# ---------------------------------------------------------------------------
# Fixture builder
# ---------------------------------------------------------------------------

def _mk_natal(
    *,
    # Moon
    moon_rashi:   str   = "Scorpio",   # fixed sign → emotional bonus
    moon_house:   int   = 5,
    moon_str:     float = 65.0,
    moon_exalt:   bool  = False,
    moon_debil:   bool  = False,
    moon_nak_idx: int   = 8,           # Pushya: stability 0.85 → nak_stable bonus
    moon_drishti: Optional[list] = None,  # [{"from_planet": "Jupiter"}] etc.

    # Venus
    venus_rashi:  str   = "Taurus",    # own sign
    venus_house:  int   = 7,
    venus_str:    float = 65.0,
    venus_exalt:  bool  = False,
    venus_debil:  bool  = False,
    venus_drishti: Optional[list] = None,    # aspects RECEIVED by Venus

    # Jupiter
    jup_rashi:    str   = "Sagittarius",  # own sign
    jup_house:    int   = 9,
    jup_str:      float = 65.0,
    jup_exalt:    bool  = False,
    jup_debil:    bool  = False,

    # Saturn
    sat_rashi:    str   = "Capricorn",    # own sign
    sat_house:    int   = 10,
    sat_str:      float = 65.0,
    sat_exalt:    bool  = False,
    sat_debil:    bool  = False,

    # Mars
    mars_rashi:   str   = "Aries",
    mars_house:   int   = 1,
    mars_str:     float = 55.0,
    mars_combust: bool  = False,

    # Rahu
    rahu_house:   int   = 3,
    rahu_rashi:   str   = "Leo",

    # 7th lord
    h7_lord:      str   = "Venus",

    # Darakaraka
    dk_planet:    str   = "",
    h7_drishti:   Optional[list] = None,  # Saturn aspect on H7?

    # Overrides applied last
    extra_planets: Optional[Dict] = None,
    extra_houses:  Optional[Dict] = None,
    extra_strengths: Optional[Dict] = None,
    karakas: Optional[Dict] = None,
) -> Dict[str, Any]:
    """Build a minimal natal dict safe to pass to generate_loyalty_report()."""

    def _p(houses_map, house_no):
        return [p for p, h in houses_map.items() if h == house_no]

    # ---- longitude helper: mid-sign avoids gandanta (edge) & graha-yuddha (same°) ----
    _SIGN_IDX = {"Aries":0,"Taurus":1,"Gemini":2,"Cancer":3,"Leo":4,"Virgo":5,
                 "Libra":6,"Scorpio":7,"Sagittarius":8,"Capricorn":9,"Aquarius":10,"Pisces":11}
    def _mid_lon(rashi: str, offset: float = 15.0) -> float:
        return _SIGN_IDX.get(rashi, 0) * 30.0 + offset

    houses_map = {
        "Moon":    moon_house,
        "Venus":   venus_house,
        "Jupiter": jup_house,
        "Saturn":  sat_house,
        "Mars":    mars_house,
        "Rahu":    rahu_house,
        "Ketu":    rahu_house + 6 if rahu_house <= 6 else rahu_house - 6,
        "Sun":     2,
        "Mercury": 2,
    }

    # Build planets
    planets: Dict[str, Any] = {
        "Moon": {
            "rashi": moon_rashi, "is_exalted": moon_exalt,
            "is_debilitated": moon_debil, "longitude": _mid_lon(moon_rashi),
            "nakshatra": "TestNak", "nakshatra_index": moon_nak_idx,
            "drishti_received": moon_drishti or [],
        },
        "Venus": {
            "rashi": venus_rashi, "is_exalted": venus_exalt,
            "is_debilitated": venus_debil, "longitude": _mid_lon(venus_rashi, 16.0),
            "drishti_received": venus_drishti or [],
        },
        "Jupiter": {
            "rashi": jup_rashi, "is_exalted": jup_exalt,
            "is_debilitated": jup_debil, "longitude": _mid_lon(jup_rashi, 17.0),
            "drishti_received": [],
        },
        "Saturn": {
            "rashi": sat_rashi, "is_exalted": sat_exalt,
            "is_debilitated": sat_debil, "longitude": _mid_lon(sat_rashi, 18.0),
            "drishti_received": [],
        },
        "Mars": {
            "rashi": mars_rashi, "is_exalted": False,
            "is_debilitated": False, "is_combust": mars_combust, "longitude": _mid_lon(mars_rashi, 19.0),
            "drishti_received": [],
        },
        "Rahu": {"rashi": rahu_rashi, "longitude": _mid_lon(rahu_rashi, 20.0), "drishti_received": []},
        "Ketu": {"rashi": "Aquarius",  "longitude": _mid_lon("Aquarius", 20.0), "drishti_received": []},
        "Sun":  {"rashi": "Aries",     "longitude": _mid_lon("Aries", 21.0), "drishti_received": []},
        "Mercury": {"rashi": "Aries",  "longitude": _mid_lon("Aries", 22.0), "drishti_received": []},
    }
    if extra_planets:
        for k, v in extra_planets.items():
            if k in planets:
                planets[k].update(v)
            else:
                planets[k] = v

    # Build houses (H1–H12)
    def _sign(n):
        SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
                 "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]
        return SIGNS[(n - 1) % 12]

    houses: Dict[str, Any] = {}
    for n in range(1, 13):
        occupants = _p(houses_map, n)
        houses[f"H{n}"] = {"sign": _sign(n), "lord": "Mars", "planets": occupants}

    houses["H7"]["lord"] = h7_lord
    if h7_drishti:
        houses["H7"]["drishti_incoming"] = h7_drishti
    if extra_houses:
        for k, v in extra_houses.items():
            if k in houses:
                houses[k].update(v)
            else:
                houses[k] = v

    # Build strengths
    strengths: Dict[str, Any] = {
        "Moon":    {"strength": moon_str,  "total_score": moon_str},
        "Venus":   {"strength": venus_str, "total_score": venus_str},
        "Jupiter": {"strength": jup_str,   "total_score": jup_str},
        "Saturn":  {"strength": sat_str,   "total_score": sat_str},
        "Mars":    {"strength": mars_str,  "total_score": mars_str},
    }
    if extra_strengths:
        strengths.update(extra_strengths)

    return {
        "lagna":    {"sign": "Aries"},
        "planets":  planets,
        "houses":   houses,
        "house_strengths": {},
        "strengths": strengths,
        "karakas":  karakas or ({"Darakaraka": {"planet": dk_planet}} if dk_planet else {}),
    }


def _mk_d9(
    venus_rashi:   str  = "Taurus",   # own → d9_venus_strong
    venus_exalt:   bool = False,
    venus_house:   int  = 7,          # kendra → strong
    jup_rashi:     str  = "Sagittarius",
    jup_house:     int  = 2,
    sat_rashi:     str  = "Capricorn",
    sat_house:     int  = 4,
    h7_lord:       str  = "Venus",
    rahu_house:    int  = 12,
) -> Dict[str, Any]:
    """Minimal D9 navamsa stub for adjust tests."""
    def _sign(n):
        SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
                 "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]
        return SIGNS[(n - 1) % 12]

    planets_d9 = {
        "Venus":   {"rashi": venus_rashi, "is_exalted": venus_exalt, "drishti_received": []},
        "Jupiter": {"rashi": jup_rashi,   "drishti_received": []},
        "Saturn":  {"rashi": sat_rashi,   "drishti_received": []},
        "Rahu":    {"rashi": _sign(rahu_house), "drishti_received": []},
        "Moon":    {"rashi": "Aries",     "drishti_received": []},
        "Mars":    {"rashi": "Aries",     "drishti_received": []},
        "Sun":     {"rashi": "Aries",     "drishti_received": []},
        "Mercury": {"rashi": "Gemini",    "drishti_received": []},
        "Ketu":    {"rashi": "Scorpio",   "drishti_received": []},
    }

    houses_d9: Dict[str, Any] = {}
    house_planets_map = {
        "Venus": venus_house, "Jupiter": jup_house,
        "Saturn": sat_house, "Rahu": rahu_house,
    }
    for n in range(1, 13):
        occ = [p for p, h in house_planets_map.items() if h == n]
        houses_d9[f"H{n}"] = {"sign": _sign(n), "lord": "Mars", "planets": occ}
    houses_d9["H7"]["lord"] = h7_lord

    return {
        "planets": planets_d9,
        "houses":  houses_d9,
        "house_strengths": {},
        "strengths": {
            "Venus":   {"strength": 65, "total_score": 65},
            "Jupiter": {"strength": 65, "total_score": 65},
            "Saturn":  {"strength": 65, "total_score": 65},
        },
    }


# ===========================================================================
# 1. Output structure
# ===========================================================================
class TestOutputStructure:
    def test_all_top_level_keys_present(self):
        rpt = generate_loyalty_report(_mk_natal())
        assert set(rpt) >= {"summary", "details", "active_dasha", "llm_context"}

    def test_summary_has_required_keys(self):
        s = generate_loyalty_report(_mk_natal())["summary"]
        for key in ("overall_score", "overall_label", "cheating_risk_pct",
                    "loyalty_after_marriage", "jup_sat_dominant", "dimensions",
                    "adjustments"):
            assert key in s, f"Missing summary key: {key}"

    def test_all_five_dimensions_present(self):
        dims = generate_loyalty_report(_mk_natal())["summary"]["dimensions"]
        for d in ("emotional_loyalty", "romantic_loyalty", "commitment_stability",
                  "temptation_resistance", "moral_dharma"):
            assert d in dims, f"Missing dimension: {d}"

    def test_dimension_has_score_max_pct_label(self):
        dims = generate_loyalty_report(_mk_natal())["summary"]["dimensions"]
        for name, v in dims.items():
            for k in ("score", "max", "pct", "label"):
                assert k in v, f"{name} missing key {k}"

    def test_adjustments_has_navamsa_and_darakaraka(self):
        adj = generate_loyalty_report(_mk_natal())["summary"]["adjustments"]
        assert "navamsa" in adj
        assert "darakaraka" in adj

    def test_cheating_risk_complement(self):
        rpt = generate_loyalty_report(_mk_natal())
        s = rpt["summary"]
        assert abs(s["cheating_risk_pct"] - (100 - s["overall_score"])) < 0.01

    def test_loyalty_after_marriage_is_dict_with_score_label(self):
        lam = generate_loyalty_report(_mk_natal())["summary"]["loyalty_after_marriage"]
        assert "score" in lam and "label" in lam


# ===========================================================================
# 2. Score clamping
# ===========================================================================
class TestScoreClamping:
    def _catastrophic_natal(self):
        """Every bad placement stacked on top of each other."""
        nat = _mk_natal(
            moon_rashi="Gemini", moon_house=7, moon_str=25,  # Rahu also in 7
            rahu_house=7,                                      # Rahu in 7th
            venus_rashi="Virgo", venus_debil=True,
            venus_drishti=[{"from_planet": "Rahu"}],          # Rahu aspects Venus
            jup_str=20, jup_debil=True,                       # Jupiter waste
            sat_str=25, sat_debil=True,                       # Saturn waste
            mars_combust=True,
            h7_lord="Moon",
        )
        # Rahu also conjuncts Moon (moon in H7 = rahu in H7)
        return nat

    def _perfect_natal(self):
        """Every best placement."""
        nat = _mk_natal(
            moon_rashi="Taurus", moon_str=80, moon_exalt=True,
            moon_drishti=[{"from_planet": "Jupiter"}],
            venus_rashi="Taurus", venus_str=80,
            venus_drishti=[{"from_planet": "Jupiter"}, {"from_planet": "Saturn"}],
            jup_rashi="Cancer", jup_str=90, jup_exalt=True,
            sat_rashi="Libra",  sat_str=80, sat_exalt=True,
            dk_planet="Jupiter",
        )
        return nat

    def test_worst_case_score_not_below_zero(self):
        rpt = generate_loyalty_report(self._catastrophic_natal())
        assert rpt["summary"]["overall_score"] >= 0

    def test_best_case_score_not_above_100(self):
        rpt = generate_loyalty_report(self._perfect_natal(), navamsa=_mk_d9())
        assert rpt["summary"]["overall_score"] <= 100

    def test_loyalty_after_marriage_not_above_100(self):
        rpt = generate_loyalty_report(self._perfect_natal(), navamsa=_mk_d9())
        assert rpt["summary"]["loyalty_after_marriage"]["score"] <= 100

    def test_loyalty_after_marriage_not_below_zero(self):
        rpt = generate_loyalty_report(self._catastrophic_natal())
        assert rpt["summary"]["loyalty_after_marriage"]["score"] >= 0


# ===========================================================================
# 3. Emotional Loyalty dimension
# ===========================================================================
class TestEmotionalLoyalty:

    def test_strong_moon_fixed_sign_unafflicted_maxes_out(self):
        """Moon exalted in Taurus (fixed), Jupiter aspects, unafflicted → expect ≥ 22."""
        nat = _mk_natal(
            moon_rashi="Taurus", moon_str=75, moon_exalt=True,
            moon_drishti=[{"from_planet": "Jupiter"}],
            moon_nak_idx=8,   # Pushya 0.85 → nak_stable +2
            rahu_house=12,
        )
        em = generate_loyalty_report(nat)["summary"]["dimensions"]["emotional_loyalty"]
        assert em["score"] >= 22, f"Expected >= 22, got {em['score']}"

    def test_moon_movable_average_strength_no_aspects(self):
        """Aries Moon (movable), strength 45, unafflicted, no Jupiter → base+unafflicted = 14."""
        nat = _mk_natal(
            moon_rashi="Aries", moon_str=45, moon_house=11,
            moon_drishti=[],
            moon_nak_idx=3,   # Krittika 0.65 → no nak bonus/penalty
            rahu_house=12,
        )
        em = generate_loyalty_report(nat)["summary"]["dimensions"]["emotional_loyalty"]
        # base 12 + unafflicted 2 = 14
        assert em["score"] == 14, f"Expected 14, got {em['score']}"

    def test_rahu_conjunct_moon_gives_heavy_penalty(self):
        """Moon and Rahu in same house → -6 applied."""
        nat = _mk_natal(
            moon_rashi="Aries", moon_str=65, moon_house=7,
            rahu_house=7,
        )
        em = generate_loyalty_report(nat)["summary"]["dimensions"]["emotional_loyalty"]
        details = generate_loyalty_report(nat)["details"]["emotional_loyalty"]
        assert details["rahu_conjunct_moon"] is True
        # Even with strong moon (+6) and nak stable (+2):
        # base 12 + strong 6 - rahu_conj 6 - afflicted (no +2) - dual? no → 12
        # exact: 12 + 6 = 18, - rahu_conj 6 = 12 (afflicted flag suppresses +2), nak bonus may vary
        assert em["score"] <= 14

    def test_saturn_conjunct_moon_gives_penalty(self):
        """Saturn in same house as Moon → -4."""
        nat = _mk_natal(
            moon_rashi="Leo", moon_str=65, moon_house=5,
            sat_house=5, sat_str=65,
        )
        details = generate_loyalty_report(nat)["details"]["emotional_loyalty"]
        assert details["saturn_conjunct_moon"] is True

    def test_jupiter_aspects_moon_adds_bonus(self):
        """Jupiter in drishti_received of Moon → +4 applied (flag set)."""
        nat = _mk_natal(
            moon_rashi="Leo", moon_str=45, moon_house=2,
            moon_drishti=[{"from_planet": "Jupiter"}],
            moon_nak_idx=14,   # Chitra: 0.40 → no nak bonus/penalty
        )
        nat_no_asp = _mk_natal(
            moon_rashi="Leo", moon_str=45, moon_house=2,
            moon_drishti=[],
            moon_nak_idx=14,
        )
        em_with  = generate_loyalty_report(nat)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        em_no    = generate_loyalty_report(nat_no_asp)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        assert em_with - em_no == _CFG["emotional"]["jupiter_asp_moon"]

    def test_dual_sign_moon_gives_penalty(self):
        """Moon in Gemini (dual) → -2 applied."""
        nat = _mk_natal(moon_rashi="Gemini", moon_str=50, moon_house=3, rahu_house=12)
        nat_fixed = _mk_natal(moon_rashi="Leo", moon_str=50, moon_house=3, rahu_house=12)
        sc_dual  = generate_loyalty_report(nat)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        sc_fixed = generate_loyalty_report(nat_fixed)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        # Dual should score lower by exactly 2 (fixed bonus) + 2 (dual penalty) = 5 diff
        assert sc_fixed > sc_dual

    def test_volatile_nakshatra_gives_penalty(self):
        """Nakshatra index 19 (Moola, stability 0.20) → -2 applied."""
        nat_volatile = _mk_natal(moon_str=50, moon_house=3, moon_nak_idx=19, rahu_house=12)
        nat_stable   = _mk_natal(moon_str=50, moon_house=3, moon_nak_idx=8,  rahu_house=12)
        sc_v = generate_loyalty_report(nat_volatile)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        sc_s = generate_loyalty_report(nat_stable)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        # stable (0.85) gives +2, volatile (0.20) gives -2 → 4 point difference
        assert sc_s - sc_v == 4


# ===========================================================================
# 4. Romantic Loyalty dimension
# ===========================================================================
class TestRomanticLoyalty:

    def test_venus_own_sign_gives_bonus(self):
        """Venus in Taurus (own sign) → +6, with Jupiter aspect → +4 more."""
        nat = _mk_natal(
            venus_rashi="Taurus", venus_str=65,
            venus_drishti=[{"from_planet": "Jupiter"}],
        )
        em = generate_loyalty_report(nat)["summary"]["dimensions"]["romantic_loyalty"]
        # base 12 + own 6 + Jupiter 4 + fixed_sign 3 = 25 (capped)
        assert em["score"] == 25

    def test_venus_debil_no_nbr_gives_penalty(self):
        """Venus debilitated with NO NBR → -3 applied."""
        # To ensure no NBR: Venus debil in Virgo.
        # Dispositor Mercury NOT in kendra from lagna or Moon.
        # Exaltation lord (Jupiter, exalted in Pisces) Jupiter NOT in kendra from lagna or Moon.
        # Jupiter NOT conjunct Venus (to avoid benefic protection).
        # Moon in H1 → kendra from Moon = H1,H4,H7,H10.
        # Mercury in H6 (not kendra from lagna H1,H4,H7,H10 NOR from Moon H1,H4,H7,H10).
        # Jupiter in H6 (same, not kendra, not conjunct Venus).
        # Venus in H8 (not kendra from lagna or Moon).
        nat = _mk_natal(
            venus_rashi="Virgo", venus_debil=True, venus_str=35,
            venus_house=8,       # dusthana, not kendra from Moon(H1) or lagna
            jup_house=6,         # NOT in kendra from lagna or Moon, NOT conjunct Venus
            moon_house=1,        # Moon in H1; kendra from Moon = H1,H4,H7,H10
            venus_drishti=[],
            rahu_house=3,
            extra_planets={"Mercury": {"rashi": "Leo", "longitude": 0.0, "drishti_received": []}},
            extra_houses={"H6": {"sign": "Virgo", "lord": "Mercury", "planets": ["Jupiter"]},
                          "H5": {"sign": "Leo", "lord": "Sun", "planets": ["Mercury"]}},
        )
        d = generate_loyalty_report(nat)["details"]["romantic_loyalty"]
        assert d["is_debilitated"] is True
        assert d["neech_bhanga"] is False

    def test_venus_debil_with_nbr_gives_partial_bonus(self):
        """Venus debilitated but NBR (dispositor Mercury in kendra) → neech_bhanga=True."""
        # Venus in Virgo debil. Dispositor = Mercury. Put Mercury in H1 (kendra).
        nat = _mk_natal(
            venus_rashi="Virgo", venus_debil=True, venus_str=35,
            venus_house=4,
            rahu_house=3,
            extra_planets={"Mercury": {"rashi": "Aries", "drishti_received": []}},
            extra_houses={"H1": {"sign": "Aries", "lord": "Mars", "planets": ["Mercury"]}},
        )
        d = generate_loyalty_report(nat)["details"]["romantic_loyalty"]
        assert d["neech_bhanga"] is True

    def test_rahu_aspects_venus_heavy_penalty(self):
        """Rahu in drishti_received of Venus → -7 applied (Venus in neutral sign, no cancellation)."""
        nat_rahu = _mk_natal(
            venus_rashi="Leo", venus_str=65,
            venus_drishti=[{"from_planet": "Rahu"}],
        )
        nat_clean = _mk_natal(
            venus_rashi="Leo", venus_str=65,
            venus_drishti=[],
        )
        sc_rahu  = generate_loyalty_report(nat_rahu)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        sc_clean = generate_loyalty_report(nat_clean)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        assert sc_clean - sc_rahu == abs(_CFG["romantic"]["rahu_on_venus"])

    def test_mars_combust_gives_penalty(self):
        """Mars combust → -3 applied vs not combust."""
        nat_comb = _mk_natal(
            venus_rashi="Leo", venus_str=55,
            mars_combust=True, rahu_house=12,
            mars_rashi="Leo",           # neutral sign — no own-sign combustion mitigation
        )
        nat_norm = _mk_natal(
            venus_rashi="Leo", venus_str=55,
            mars_combust=False, rahu_house=12,
            mars_rashi="Leo",
        )
        sc_c = generate_loyalty_report(nat_comb)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        sc_n = generate_loyalty_report(nat_norm)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        assert sc_n - sc_c == abs(_CFG["romantic"]["mars_combust"])

    def test_saturn_aspects_mars_gives_bonus(self):
        """Saturn in drishti_received of Mars → +3 (controls physical impulse)."""
        nat = _mk_natal(
            venus_rashi="Leo", venus_str=55,
            rahu_house=12, mars_house=3,
            extra_planets={"Mars": {"rashi": "Aries", "is_combust": False, "drishti_received": ["Saturn"]}},
        )
        nat_no = _mk_natal(
            venus_rashi="Leo", venus_str=55,
            rahu_house=12, mars_house=3,
            extra_planets={"Mars": {"rashi": "Aries", "is_combust": False, "drishti_received": []}},
        )
        sc_sat = generate_loyalty_report(nat)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        sc_no  = generate_loyalty_report(nat_no)["summary"]["dimensions"]["romantic_loyalty"]["score"]
        assert sc_sat - sc_no == _CFG["romantic"]["saturn_asp_mars"]


# ===========================================================================
# 5. Commitment Stability dimension
# ===========================================================================
class TestCommitmentStability:

    def test_strong_saturn_plus_strong_7th_lord_maxes_commitment(self):
        """Saturn own sign + 7th lord Jupiter exalted → commitment should cap at 20."""
        nat = _mk_natal(
            sat_rashi="Capricorn", sat_str=65, sat_house=1,
            jup_rashi="Cancer", jup_str=70, jup_exalt=True, jup_house=7,
            h7_lord="Jupiter",
            rahu_house=3,
        )
        cm = generate_loyalty_report(nat)["summary"]["dimensions"]["commitment_stability"]
        assert cm["score"] == 20

    def test_rahu_in_h7_applies_penalty(self):
        """Rahu in H7 → -5 applied. Use neutral Saturn/7th-lord so score doesn't cap."""
        # Saturn in Leo (not Capricorn/Aquarius) str=55: not strong, not weak → neutral
        # 7th lord Jupiter in Leo str=55: not own/exalt/>=60 → not strong
        common = dict(sat_rashi="Leo", sat_str=55, sat_house=3,
                      jup_rashi="Leo",  jup_str=55, jup_house=9,
                      h7_lord="Jupiter", venus_house=4)
        nat_rahu_h7 = _mk_natal(**common, rahu_house=7)
        nat_clean   = _mk_natal(**common, rahu_house=3)
        sc_r = generate_loyalty_report(nat_rahu_h7)["summary"]["dimensions"]["commitment_stability"]["score"]
        sc_c = generate_loyalty_report(nat_clean)["summary"]["dimensions"]["commitment_stability"]["score"]
        assert sc_c - sc_r == abs(_CFG["commitment"]["rahu_in_h7"])

    def test_weak_saturn_gives_penalty(self):
        """Saturn strength 25, not exalted, not Capricorn → weak, -6 applied."""
        nat = _mk_natal(
            sat_rashi="Cancer", sat_str=25, sat_house=6,
            jup_str=65, rahu_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["commitment_stability"]
        assert d["saturn_weak"] is True

    def test_saturn_dk_bonus_applied(self):
        """Saturn as Darakaraka → +3 bonus in commitment. Neutral base so cap doesn't hide diff."""
        # Saturn Leo str=55: not strong/not weak; h7 lord Mars in *Gemini* (not own/exalt)
        # so no h7lord_own / yoga_amplified bonus — keeps base well under cap.
        common = dict(sat_rashi="Leo", sat_str=55, sat_house=3,
                      h7_lord="Mars", mars_rashi="Gemini", rahu_house=3, venus_house=4)
        nat_dk = _mk_natal(**common, dk_planet="Saturn")
        nat_no = _mk_natal(**common, dk_planet="")
        sc_dk = generate_loyalty_report(nat_dk)["summary"]["dimensions"]["commitment_stability"]["score"]
        sc_no = generate_loyalty_report(nat_no)["summary"]["dimensions"]["commitment_stability"]["score"]
        assert sc_dk - sc_no == _CFG["commitment"]["saturn_dk_bonus"]


# ===========================================================================
# 6. Temptation Resistance (Jupiter+Saturn principle)
# ===========================================================================
class TestTemptationResistance:

    def test_rahu_rapes_venus_minus8(self):
        """Rahu aspects Venus → -8.  Jupiter/Saturn  in Leo (not own/exalt) with str<65/60 = not strong."""
        # Leo is not own sign for Jupiter (Sag/Pis) or Saturn (Cap/Aqr) → own-sign rule disabled
        # Venus in Leo (neutral) so affliction resolver gives no own-sign mitigation
        # rahu_house=1 → ketu in H7 → axis 1-7 (bad): no rahu_ketu_good_axis bonus
        neutral = dict(jup_rashi="Leo", jup_str=45, sat_rashi="Leo", sat_str=45, venus_house=4, rahu_house=1, venus_rashi="Leo")
        nat_rahu  = _mk_natal(**neutral, venus_drishti=[{"from_planet": "Rahu"}])
        nat_clean = _mk_natal(**neutral, venus_drishti=[])
        sc_r = generate_loyalty_report(nat_rahu )["summary"]["dimensions"]["temptation_resistance"]["score"]
        sc_c = generate_loyalty_report(nat_clean)["summary"]["dimensions"]["temptation_resistance"]["score"]
        diff = sc_c - sc_r
        assert diff == abs(_CFG["temptation"]["rahu_venus"]), f"Expected {abs(_CFG['temptation']['rahu_venus'])}, got {diff}"

    def test_rahu_in_h7_minus7(self):
        """Rahu in H7 → -7. Venus in H4 to avoid double-counting rahu_venus rule."""
        # Venus in Leo (neutral) so 7th lord not in own sign → no H7_lord_strong mitigation
        # Venus str=45 (< 60 threshold) so lord_strong check fails
        neutral = dict(jup_rashi="Leo", jup_str=45, jup_house=5, sat_rashi="Leo", sat_str=45, venus_house=4, venus_rashi="Leo", venus_str=45)
        nat_h7 = _mk_natal(**neutral, rahu_house=7)
        nat_cl = _mk_natal(**neutral, rahu_house=3)
        sc_h7 = generate_loyalty_report(nat_h7)["summary"]["dimensions"]["temptation_resistance"]["score"]
        sc_cl = generate_loyalty_report(nat_cl)["summary"]["dimensions"]["temptation_resistance"]["score"]
        assert sc_cl - sc_h7 == abs(_CFG["temptation"]["rahu_h7"])

    def test_jup_sat_synergy_overrides_rahu_venus(self):
        """Jupiter + Saturn both strong fully cancel Rahu-Venus -8 and cap at 20."""
        nat = _mk_natal(
            jup_rashi="Cancer", jup_str=70, jup_exalt=True,
            sat_rashi="Capricorn", sat_str=65,
            venus_drishti=[{"from_planet": "Rahu"}],  # -8
        )
        tr = generate_loyalty_report(nat)["summary"]["dimensions"]["temptation_resistance"]
        # 20 - 8 + 5 + 4 + 3 = 24 → capped to 20
        assert tr["score"] == 20
        assert generate_loyalty_report(nat)["details"]["temptation_resistance"]["jup_sat_synergy"] is True

    def test_no_protection_no_risk_gives_base(self):
        """Jupiter/Saturn weak, no Rahu disruption → score = base (20)."""
        nat = _mk_natal(
            jup_str=35, sat_str=35,
            rahu_house=3,
            venus_drishti=[],
        )
        tr = generate_loyalty_report(nat)["summary"]["dimensions"]["temptation_resistance"]["score"]
        # base 20, no risk, no protection → stays 20
        assert tr == 20

    def test_weak_jup_sat_with_rahu_on_venus_low_resistance(self):
        """Jupiter+Saturn in Leo (not own) with str=30 + Rahu on Venus + Rahu in H7 → very low."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=30, jup_exalt=False, jup_house=5,
            sat_rashi="Leo", sat_str=30, sat_exalt=False,
            venus_drishti=[{"from_planet": "Rahu"}],  # -8
            rahu_house=7, venus_house=4,               # -7 more (no double-count)
            venus_rashi="Leo", venus_str=45,           # neutral sign + weak → no own-sign mitigation
        )
        tr = generate_loyalty_report(nat)["summary"]["dimensions"]["temptation_resistance"]["score"]
        # base 20 - 8 (rahu asp venus) - 7 (rahu H7) = 5
        assert tr <= 5


# ===========================================================================
# 7. Moral Dharma dimension
# ===========================================================================
class TestMoralDharma:

    def test_jupiter_exalted_maxes_dharma(self):
        """Jupiter exalted, strength 70 → dharma = 10."""
        nat = _mk_natal(
            jup_rashi="Cancer", jup_str=70, jup_exalt=True,
            rahu_house=3,
        )
        md = generate_loyalty_report(nat)["summary"]["dimensions"]["moral_dharma"]
        assert md["score"] == 10

    def test_jupiter_aspects_venus_bonus(self):
        """Jupiter aspect on Venus → +3. Use jup_rashi=Leo str=50 so base score doesn't cap at 10."""
        common = dict(jup_rashi="Leo", jup_str=50, rahu_house=3)
        nat_asp = _mk_natal(**common, venus_drishti=[{"from_planet": "Jupiter"}])
        nat_no  = _mk_natal(**common, venus_drishti=[])
        sc_asp = generate_loyalty_report(nat_asp)["summary"]["dimensions"]["moral_dharma"]["score"]
        sc_no  = generate_loyalty_report(nat_no)["summary"]["dimensions"]["moral_dharma"]["score"]
        assert sc_asp - sc_no == _CFG["dharma"]["jup_asp_venus_or_moon"]

    def test_jupiter_weak_debil_gives_penalty(self):
        """Jupiter debilitated, strength 25, no NBRY → -5 applied."""
        # Ensure Saturn (dispositor of Capricorn) is NOT in own sign/kendra/
        # aspecting Jupiter — otherwise the centralized resolver detects NBRY.
        nat = _mk_natal(
            jup_rashi="Capricorn", jup_debil=True, jup_str=25,
            sat_rashi="Aries", sat_house=12, sat_str=30,  # Saturn weak, not strong dispositor
            moon_house=2,                       # Moon NOT creating kendra alignment
            rahu_house=3,
        )
        md = generate_loyalty_report(nat)["summary"]["dimensions"]["moral_dharma"]
        assert md["score"] <= 3

    def test_rahu_conjunct_jupiter_gives_penalty(self):
        """Rahu same house as Jupiter → -3 applied."""
        # Jupiter in Leo (neutral) with str < 60 so own-sign doesn't cancel Guru Chandal
        nat_rahu = _mk_natal(jup_rashi="Leo", jup_str=55, jup_house=9, rahu_house=9)
        nat_clean = _mk_natal(jup_rashi="Leo", jup_str=55, jup_house=9, rahu_house=3)
        sc_r = generate_loyalty_report(nat_rahu)["summary"]["dimensions"]["moral_dharma"]["score"]
        sc_c = generate_loyalty_report(nat_clean)["summary"]["dimensions"]["moral_dharma"]["score"]
        diff = sc_c - sc_r
        assert diff >= abs(_CFG["dharma"]["rahu_on_jupiter"])


# ===========================================================================
# 8. Jupiter+Saturn dominance flag
# ===========================================================================
class TestJupSatDominance:

    def test_both_strong_dominant_flag_true(self):
        """Commitment ≥ 18 AND dharma ≥ 8 → jup_sat_dominant = True."""
        nat = _mk_natal(
            sat_rashi="Capricorn", sat_str=65, sat_house=1,
            jup_rashi="Cancer", jup_str=70, jup_exalt=True, jup_house=7,
            h7_lord="Jupiter", rahu_house=3,
        )
        rpt = generate_loyalty_report(nat)
        assert rpt["summary"]["jup_sat_dominant"] is True

    def test_only_saturn_strong_flag_false(self):
        """Good commitment but Jupiter weak → flag False."""
        nat = _mk_natal(
            sat_rashi="Capricorn", sat_str=65, sat_house=1,
            jup_rashi="Capricorn", jup_debil=True, jup_str=25,
            h7_lord="Venus", rahu_house=3,
        )
        rpt = generate_loyalty_report(nat)
        assert rpt["summary"]["jup_sat_dominant"] is False

    def test_only_jupiter_strong_flag_false(self):
        """Good dharma but Saturn weak → flag False."""
        nat = _mk_natal(
            sat_rashi="Aries", sat_str=25, sat_debil=True, sat_house=6,
            jup_rashi="Cancer", jup_exalt=True, jup_str=70,
            h7_lord="Venus", rahu_house=3,
            # Prevent Saturn NBRY: Mars not in own sign, Venus not in own sign,
            # Saturn not in kendra from lagna, Venus not in kendra from Moon
            mars_rashi="Gemini", mars_house=3, mars_str=30,
            venus_rashi="Leo", venus_house=3,
        )
        rpt = generate_loyalty_report(nat)
        assert rpt["summary"]["jup_sat_dominant"] is False

    def test_dominance_thresholds_from_config(self):
        """Dominance check uses values from loyalty_config.py."""
        dom = _CFG["dominance"]
        assert dom["commitment_min"] <= 20
        assert dom["dharma_min"] <= 10


# ===========================================================================
# 9. D9 Navamsa adjustment
# ===========================================================================
class TestNavamsaAdjustment:

    def test_no_navamsa_zero_points(self):
        """No navamsa passed → d9 adjustment = 0."""
        rpt = generate_loyalty_report(_mk_natal())
        adj = rpt["summary"]["adjustments"]["navamsa"]
        assert adj["points"] == 0
        assert adj["available"] is False

    def test_d9_venus_strong_gives_positive_points(self):
        """D9 Venus in kendra → +5."""
        rpt = generate_loyalty_report(_mk_natal(), navamsa=_mk_d9(venus_house=7))
        adj = rpt["summary"]["adjustments"]["navamsa"]
        assert adj["points"] > 0
        assert adj.get("d9_venus_strong") is True

    def test_d9_venus_rahu_afflicted_gives_penalty(self):
        """D9 Rahu conjuncts Venus → -6 points. Minimal D9 so nothing else is strong."""
        # Hand-build a D9 where ONLY Rahu-on-Venus matters:
        # Venus in H6 (non-kendra, non-own rashi Virgo debil, str=20) + Rahu same house
        # Jupiter in H8 (non-kendra, debil Capricorn, str=20) → not strong
        # Saturn in H9 (non-own Sagittarius, str=20) → not strong
        # H7 lord = Venus (weak) → no +5
        neg_d9 = {
            "planets": {
                "Venus":   {"rashi": "Virgo", "is_exalted": False, "drishti_received": []},
                "Jupiter": {"rashi": "Capricorn", "is_exalted": False, "drishti_received": []},
                "Saturn":  {"rashi": "Sagittarius", "is_exalted": False, "drishti_received": []},
                "Rahu":    {"rashi": "Virgo",    "drishti_received": []},
                "Moon":    {"rashi": "Aries",    "drishti_received": []},
                "Mars":    {"rashi": "Cancer",   "drishti_received": []},
                "Sun":     {"rashi": "Libra",    "drishti_received": []},
                "Mercury": {"rashi": "Pisces",   "drishti_received": []},
                "Ketu":    {"rashi": "Pisces",   "drishti_received": []},
            },
            "houses": {
                "H1":  {"sign": "Aries",       "lord": "Mars",    "planets": []},
                "H2":  {"sign": "Taurus",      "lord": "Venus",   "planets": []},
                "H3":  {"sign": "Gemini",      "lord": "Mercury", "planets": []},
                "H4":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Mars"]},
                "H5":  {"sign": "Leo",         "lord": "Sun",     "planets": []},
                "H6":  {"sign": "Virgo",       "lord": "Mercury", "planets": ["Venus", "Rahu"]},
                "H7":  {"sign": "Libra",       "lord": "Venus",   "planets": []},
                "H8":  {"sign": "Scorpio",     "lord": "Mars",    "planets": ["Jupiter"]},
                "H9":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": ["Saturn"]},
                "H10": {"sign": "Capricorn",   "lord": "Saturn",  "planets": []},
                "H11": {"sign": "Aquarius",    "lord": "Saturn",  "planets": []},
                "H12": {"sign": "Pisces",      "lord": "Jupiter", "planets": []},
            },
            "house_strengths": {},
            "strengths": {
                "Venus":   {"strength": 20, "total_score": 20},
                "Jupiter": {"strength": 20, "total_score": 20},
                "Saturn":  {"strength": 20, "total_score": 20},
            },
        }
        rpt = generate_loyalty_report(_mk_natal(venus_rashi="Libra"), navamsa=neg_d9)  # diff rashi → no vargottama
        adj = rpt["summary"]["adjustments"]["navamsa"]
        assert adj.get("d9_venus_rahu_afflicted") is True
        assert adj["points"] < 0, f"Expected negative D9 points, got {adj['points']}"

    def test_loyalty_after_marriage_amplifies_d9(self):
        """loyalty_after_marriage uses D9 points × 2."""
        d9 = _mk_d9(venus_house=7, sat_house=4, jup_house=1)
        nat = _mk_natal()
        rpt = generate_loyalty_report(nat, navamsa=d9)
        s = rpt["summary"]
        d9_pts = s["adjustments"]["navamsa"]["points"]
        dk_pts = s["adjustments"]["darakaraka"]["points"]
        core = sum(v["score"] for v in s["dimensions"].values())
        expected_lam = min(100.0, max(0.0, core + d9_pts * 2 + dk_pts))
        assert abs(s["loyalty_after_marriage"]["score"] - expected_lam) < 0.1

    def test_vargottama_venus_bonus(self):
        """Venus same rashi in D1 and D9 → vargottama +3."""
        # Use non-default Jup/Sat rashis to avoid accidental vargottama with D9
        # defaults, which would push raw D9 score past the cap (15).
        nat = _mk_natal(venus_rashi="Taurus", jup_rashi="Leo", sat_rashi="Pisces")
        d9_no_vargo  = _mk_d9(venus_rashi="Libra")   # different rashi
        d9_vargo     = _mk_d9(venus_rashi="Taurus")  # same rashi = vargottama
        pts_no  = generate_loyalty_report(nat, navamsa=d9_no_vargo )["summary"]["adjustments"]["navamsa"]["points"]
        pts_yes = generate_loyalty_report(nat, navamsa=d9_vargo)["summary"]["adjustments"]["navamsa"]["points"]
        assert pts_yes - pts_no == _CFG["navamsa"]["venus_vargottama"]


# ===========================================================================
# 10. Darakaraka adjustment
# ===========================================================================
class TestDarakarakaAdjustment:

    def test_no_darakaraka_zero_points(self):
        """No karakas, no 7th lord fallback → 0 points (or no crash)."""
        nat = _mk_natal(dk_planet="", extra_houses={"H7": {"sign": "Libra", "lord": "", "planets": []}})
        rpt = generate_loyalty_report(nat)
        dk = rpt["summary"]["adjustments"]["darakaraka"]
        assert dk["points"] == 0 or dk.get("dk_planet") is None

    def test_saturn_dk_in_lagna_gives_max_bonus(self):
        """Saturn strong in H1 as DK → +2 (strong) + 2 (H1 favorable) + 1 (nature) = +5."""
        nat = _mk_natal(
            sat_str=65, sat_house=1, sat_rashi="Capricorn",
            dk_planet="Saturn",
            rahu_house=3,
        )
        dk = generate_loyalty_report(nat)["summary"]["adjustments"]["darakaraka"]
        assert dk["points"] == 5

    def test_rahu_dk_gives_negative(self):
        """Rahu as Darakaraka → nature -3, probably in dusthana or H7."""
        nat = _mk_natal(
            dk_planet="Rahu", rahu_house=8,   # dusthana
        )
        dk = generate_loyalty_report(nat)["summary"]["adjustments"]["darakaraka"]
        assert dk["points"] < 0

    def test_dk_conjunct_rahu_gives_penalty(self):
        """Jupiter as DK but same house as Rahu → -3 conj penalty."""
        nat = _mk_natal(
            jup_house=8, rahu_house=8,     # same house
            dk_planet="Jupiter", jup_str=65,
        )
        dk = generate_loyalty_report(nat)["summary"]["adjustments"]["darakaraka"]
        assert dk.get("dk_rahu_ketu_conj") is True
        assert dk["points"] <= 5   # strong + favorable - conj + nature = 3+3-3+2=5


# ===========================================================================
# 11. Label boundaries
# ===========================================================================
class TestLabels:

    @pytest.mark.parametrize("score,expected", [
        (100.0, "Highly Loyal"),
        (82.0,  "Highly Loyal"),
        (81.9,  "Loyal"),
        (67.0,  "Loyal"),
        (66.9,  "Mostly Loyal"),
        (60.0,  "Mostly Loyal"),
        (59.9,  "Moderate"),
        (50.0,  "Moderate"),
        (49.9,  "Variable"),
        (33.0,  "Variable"),
        (32.9,  "Unpredictable"),
        (0.0,   "Unpredictable"),
    ])
    def test_overall_label_boundaries(self, score, expected):
        from app.core.reports.loyalty import _label
        assert _label(score) == expected

    @pytest.mark.parametrize("score,mx,expected", [
        (20, 25, "Strong"),      # 80% → Strong
        (19, 25, "Good"),        # 76% → Good
        (15, 25, "Good"),        # 60% → Good
        (14, 25, "Moderate"),    # 56% → Moderate
        (10, 25, "Moderate"),    # 40% → Moderate
        ( 9, 25, "Weak"),        # 36% → Weak
        ( 5, 25, "Weak"),        # 20% → Weak
        ( 4, 25, "Poor"),        # 16% → Poor
        ( 0, 25, "Poor"),
    ])
    def test_dim_label_boundaries(self, score, mx, expected):
        from app.core.reports.loyalty import _dim_label
        assert _dim_label(score, mx) == expected


# ===========================================================================
# 12. Regression — Anant chart (Gemini lagna)
# ===========================================================================
class TestAnantRegression:
    """
    Cross-check: Anant chart (Gemini lagna) reproduced as a fixture.
    Key positions:
      Moon Aries H11 str45 nakshatra_idx=3 (Krittika 0.65)
      Venus Virgo H4 debil, NBR (Mercury in H4 kendra), Rahu aspects Venus, str30
      Jupiter Cancer H2 exalted str70, 7th lord (Sagittarius H7)
      Saturn Gemini H1 str65, Darakaraka
      Mars Leo H3 combust, Saturn aspects Mars
      Rahu Taurus H12 aspects Venus

    Without D9:  core(71) + DK(8)   = 79
    With anant_d9: core(71) + D9(13) + DK(8) = 92  → Highly Loyal
    """

    def _anant_natal(self):
        """Hand-crafted fixture matching the real Anant chart structure."""
        planets = {
            "Moon":    {"rashi": "Aries",   "is_exalted": False, "is_debilitated": False,
                        "longitude": 42.0, "nakshatra": "Krittika", "nakshatra_index": 3,
                        "drishti_received": []},
            "Venus":   {"rashi": "Virgo",   "is_exalted": False, "is_debilitated": True,
                        "longitude": 171.0, "drishti_received": [{"from_planet": "Rahu"}]},
            "Jupiter": {"rashi": "Cancer",  "is_exalted": True, "is_debilitated": False,
                        "longitude": 97.0, "drishti_received": []},
            "Saturn":  {"rashi": "Gemini",  "is_exalted": False, "is_debilitated": False,
                        "longitude": 62.0, "drishti_received": []},
            "Mars":    {"rashi": "Leo",     "is_exalted": False, "is_debilitated": False,
                        "is_combust": True, "longitude": 126.2,
                        "drishti_received": ["Saturn"]},
            "Sun":     {"rashi": "Leo",     "longitude": 132.4, "drishti_received": []},
            "Mercury": {"rashi": "Virgo",   "longitude": 169.0, "drishti_received": []},  # H4 → NBR
            "Rahu":    {"rashi": "Taurus",  "longitude": 43.0, "drishti_received": []},
            "Ketu":    {"rashi": "Scorpio",  "longitude": 223.0, "drishti_received": []},
        }
        houses = {
            # Gemini lagna
            "H1":  {"sign": "Gemini",      "lord": "Mercury", "planets": ["Saturn"]},
            "H2":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Jupiter"]},
            "H3":  {"sign": "Leo",         "lord": "Sun",     "planets": ["Sun", "Mars"]},
            "H4":  {"sign": "Virgo",       "lord": "Mercury", "planets": ["Venus", "Mercury"]},  # Mercury kendra → NBR
            "H5":  {"sign": "Libra",       "lord": "Venus",   "planets": []},
            "H6":  {"sign": "Scorpio",     "lord": "Mars",    "planets": []},
            "H7":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": []},
            "H8":  {"sign": "Capricorn",   "lord": "Saturn",  "planets": []},
            "H9":  {"sign": "Aquarius",    "lord": "Saturn",  "planets": []},
            "H10": {"sign": "Pisces",      "lord": "Jupiter", "planets": []},
            "H11": {"sign": "Aries",       "lord": "Mars",    "planets": ["Moon"]},
            "H12": {"sign": "Taurus",      "lord": "Venus",   "planets": ["Rahu", "Ketu"]},
        }
        return {
            "lagna":  {"sign": "Gemini"},
            "planets": planets,
            "houses":  houses,
            "house_strengths": {},
            "strengths": {
                "Moon":    {"strength": 45, "total_score": 45},
                "Venus":   {"strength": 30, "total_score": 30},
                "Jupiter": {"strength": 70, "total_score": 70},
                "Saturn":  {"strength": 65, "total_score": 65},
                "Mars":    {"strength": 50, "total_score": 50},
            },
            "karakas": {"Darakaraka": {"planet": "Saturn"}},
        }

    def _anant_d9(self):
        """Minimal D9 that produces +13 adj: Venus strong(+5), H7lord(+5), Saturn(+3), no Jupiter."""
        return {
            "planets": {
                "Venus":   {"rashi": "Taurus",   "is_exalted": False, "drishti_received": []},  # own→strong
                "Jupiter": {"rashi": "Leo",       "is_exalted": False, "drishti_received": []},  # not own/exalt
                "Saturn":  {"rashi": "Capricorn", "is_exalted": False, "drishti_received": []},  # own→strong
                "Rahu":    {"rashi": "Scorpio",   "drishti_received": []},
                "Moon":    {"rashi": "Aries",     "drishti_received": []},
                "Mars":    {"rashi": "Capricorn",  "drishti_received": []},
                "Sun":     {"rashi": "Aries",     "drishti_received": []},
                "Mercury": {"rashi": "Gemini",    "drishti_received": []},
                "Ketu":    {"rashi": "Taurus",    "drishti_received": []},
            },
            "houses": {
                "H1":  {"sign": "Aries",       "lord": "Mars",    "planets": []},
                "H2":  {"sign": "Taurus",      "lord": "Venus",   "planets": []},
                "H3":  {"sign": "Gemini",      "lord": "Mercury", "planets": ["Mercury"]},
                "H4":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Saturn"]},  # Saturn kendra
                "H5":  {"sign": "Leo",         "lord": "Sun",     "planets": ["Jupiter"]},  # Jupiter H5 trikona, not kendra
                "H6":  {"sign": "Virgo",       "lord": "Mercury", "planets": []},
                "H7":  {"sign": "Libra",       "lord": "Venus",   "planets": ["Venus"]},  # Venus kendra→strong, H7lord=Venus→strong
                "H8":  {"sign": "Scorpio",     "lord": "Mars",    "planets": ["Rahu", "Ketu"]},
                "H9":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": []},
                "H10": {"sign": "Capricorn",   "lord": "Saturn",  "planets": []},
                "H11": {"sign": "Aquarius",    "lord": "Saturn",  "planets": []},
                "H12": {"sign": "Pisces",      "lord": "Jupiter", "planets": ["Mars"]},
            },
            "house_strengths": {},
            "strengths": {
                "Venus":   {"strength": 65, "total_score": 65},
                "Jupiter": {"strength": 50, "total_score": 50},  # < 60 → not strong via str
                "Saturn":  {"strength": 65, "total_score": 65},
            },
        }

    def test_anant_core_dimensions(self):
        """Verify each dimension score individually."""
        rpt = generate_loyalty_report(self._anant_natal())
        dims = rpt["summary"]["dimensions"]
        assert dims["emotional_loyalty"]["score"]    == 17, f"emotional: {dims['emotional_loyalty']['score']}"
        assert dims["romantic_loyalty"]["score"]     == 12, f"romantic: {dims['romantic_loyalty']['score']}"
        assert dims["commitment_stability"]["score"] == 20, f"commitment: {dims['commitment_stability']['score']}"
        assert dims["temptation_resistance"]["score"]== 20, f"temptation: {dims['temptation_resistance']['score']}"
        assert dims["moral_dharma"]["score"]         == 10, f"dharma: {dims['moral_dharma']['score']}"

    def test_anant_without_d9(self):
        """Without D9: Gajakesari mitigates kemadruma → core(77) + DK(5) + UL(3) = 87 (Upapada adjuster added)."""
        rpt = generate_loyalty_report(self._anant_natal())
        s = rpt["summary"]
        assert s["overall_score"] == 87.0, f"Expected 87.0 (without D9), got {s['overall_score']}"

    def test_anant_with_d9_overall_score(self):
        """With D9 (+6): Gajakesari mitigates kemadruma → 77 + 6 + 5 + 3 = 93 (Upapada adjuster added)."""
        rpt = generate_loyalty_report(self._anant_natal(), navamsa=self._anant_d9())
        assert rpt["summary"]["overall_score"] == 93.0

    def test_anant_is_highly_loyal(self):
        rpt = generate_loyalty_report(self._anant_natal(), navamsa=self._anant_d9())
        assert rpt["summary"]["overall_label"] == "Highly Loyal"

    def test_anant_jup_sat_dominant(self):
        rpt = generate_loyalty_report(self._anant_natal())
        assert rpt["summary"]["jup_sat_dominant"] is True

    def test_anant_cheating_risk(self):
        rpt = generate_loyalty_report(self._anant_natal(), navamsa=self._anant_d9())
        assert rpt["summary"]["cheating_risk_pct"] == 7.0

    def test_anant_commitment_maxed(self):
        rpt = generate_loyalty_report(self._anant_natal())
        cm = rpt["summary"]["dimensions"]["commitment_stability"]
        assert cm["score"] == 20

    def test_anant_moral_dharma_maxed(self):
        rpt = generate_loyalty_report(self._anant_natal())
        md = rpt["summary"]["dimensions"]["moral_dharma"]
        assert md["score"] == 10

    def test_anant_romantic_loyalty_weak(self):
        rpt = generate_loyalty_report(self._anant_natal())
        ro = rpt["summary"]["dimensions"]["romantic_loyalty"]
        assert ro["score"] == 12, f"Expected 12, got {ro['score']}"

    def test_anant_temptation_resistance_maxed(self):
        rpt = generate_loyalty_report(self._anant_natal())
        tr = rpt["summary"]["dimensions"]["temptation_resistance"]
        assert tr["score"] == 20


# ===========================================================================
# 13. Active dasha context
# ===========================================================================
class TestDashaContext:

    def test_rahu_dasha_marked_risky(self):
        rpt = generate_loyalty_report(_mk_natal(), active_dasha={"maha": "Rahu"})
        d = rpt["active_dasha"]
        assert d["loyalty_risky"] is True
        assert d["loyalty_favorable"] is False

    def test_jupiter_dasha_marked_favorable(self):
        rpt = generate_loyalty_report(_mk_natal(), active_dasha={"maha": "Jupiter"})
        d = rpt["active_dasha"]
        assert d["loyalty_favorable"] is True
        assert d["loyalty_risky"] is False

    def test_no_dasha_returns_empty(self):
        rpt = generate_loyalty_report(_mk_natal())
        assert rpt["active_dasha"] == {}


# ===========================================================================
# 14. Config sanity checks
# ===========================================================================
class TestConfigSanity:

    def test_bases_sum_equals_max_100(self):
        """Base scores (12+12+10+20+5=59). They don't sum to 100 — that's intentional."""
        bases = _CFG["bases"]
        assert sum(bases.values()) == 59   # intentional: bonuses fill the rest

    def test_thresholds_ordered_correctly(self):
        th = _CFG["thresholds"]
        assert th["weak_strength"] < th["strong_strength"] < th["jupiter_dom_strength"]

    def test_rahu_venus_is_largest_romantic_penalty(self):
        rom = _CFG["romantic"]
        penalties = [v for v in rom.values() if v < 0]
        assert min(penalties) == rom["rahu_on_venus"]

    def test_jup_and_sat_synergy_together_exceed_rahu_venus_penalty(self):
        """Core principle: Jup+Sat protection > Rahu-Venus disruption."""
        t = _CFG["temptation"]
        protection = t["jupiter_protection"] + t["saturn_protection"] + t["jup_sat_synergy"]
        disruption = abs(t["rahu_venus"])
        assert protection > disruption, (
            f"Jupiter+Saturn ({protection}) must exceed Rahu-Venus ({disruption})"
        )


# ===========================================================================
# 15. NEW CONDITIONS — 7th lord tiered scoring
# ===========================================================================
class TestH7LordTiering:

    def test_h7lord_exalted_gives_8(self):
        """H7 lord Jupiter exalted → +8 (highest tier)."""
        nat = _mk_natal(
            h7_lord="Jupiter",
            jup_rashi="Cancer", jup_str=70, jup_exalt=True, jup_house=2,
            sat_rashi="Leo", sat_str=40, sat_house=3,  # neutral Saturn
            rahu_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["commitment_stability"]
        assert d["h7_lord_exalted"] is True
        assert d["h7_lord_own"] is False

    def test_h7lord_own_gives_6(self):
        """H7 lord Jupiter in Sagittarius (own) → +6 (second tier)."""
        nat = _mk_natal(
            h7_lord="Jupiter",
            jup_rashi="Sagittarius", jup_str=55, jup_exalt=False, jup_house=2,
            sat_rashi="Leo", sat_str=40, sat_house=3,
            rahu_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["commitment_stability"]
        assert d["h7_lord_own"] is True
        assert d["h7_lord_exalted"] is False

    def test_h7lord_strong_gives_4(self):
        """H7 lord Jupiter str=65 (not exalted/own) → +4 (third tier)."""
        nat = _mk_natal(
            h7_lord="Jupiter",
            jup_rashi="Leo", jup_str=65, jup_exalt=False, jup_house=2,
            sat_rashi="Leo", sat_str=40, sat_house=3,
            rahu_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["commitment_stability"]
        assert d["h7_lord_strong"] is True
        assert d["h7_lord_exalted"] is False
        assert d["h7_lord_own"] is False

    def test_h7lord_exalted_scores_higher_than_own(self):
        """Exalted H7 lord should produce higher commitment than own-sign."""
        common = dict(
            h7_lord="Jupiter", jup_house=2,
            sat_rashi="Leo", sat_str=40, sat_house=3,
            rahu_house=3,
        )
        nat_ex = _mk_natal(**common, jup_rashi="Cancer", jup_str=70, jup_exalt=True)
        nat_ow = _mk_natal(**common, jup_rashi="Sagittarius", jup_str=55, jup_exalt=False)
        sc_ex = generate_loyalty_report(nat_ex)["summary"]["dimensions"]["commitment_stability"]["score"]
        sc_ow = generate_loyalty_report(nat_ow)["summary"]["dimensions"]["commitment_stability"]["score"]
        expected_diff = _CFG["commitment"]["h7lord_exalted"] - _CFG["commitment"]["h7lord_own"]
        assert sc_ex - sc_ow == expected_diff


# ===========================================================================
# 16. NEW CONDITIONS — Ketu own sign in dusthana
# ===========================================================================
class TestKetuOwnDusthana:

    def test_ketu_exalted_in_dusthana_gives_bonus(self):
        """Ketu exalted in H12 (dusthana) → +2 commitment bonus."""
        # rahu_house=6 → ketu in H12 (dusthana)
        common = dict(
            sat_rashi="Leo", sat_str=40, sat_house=3,
            h7_lord="Jupiter", jup_rashi="Leo", jup_str=45, jup_house=2,
        )
        nat_ketu = _mk_natal(**common, rahu_house=6,
                              extra_planets={"Ketu": {"is_exalted": True}})
        nat_base = _mk_natal(**common, rahu_house=6)
        sc_k = generate_loyalty_report(nat_ketu)["summary"]["dimensions"]["commitment_stability"]["score"]
        sc_b = generate_loyalty_report(nat_base)["summary"]["dimensions"]["commitment_stability"]["score"]
        assert sc_k - sc_b == _CFG["commitment"]["ketu_own_dusthana"]

    def test_ketu_exalted_not_in_dusthana_no_bonus(self):
        """Ketu exalted in H10 (not dusthana) → no bonus."""
        # rahu_house=4 → ketu in H10 (not dusthana)
        nat = _mk_natal(
            rahu_house=4,
            extra_planets={"Ketu": {"is_exalted": True}},
            sat_rashi="Leo", sat_str=40, sat_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["commitment_stability"]
        assert d["ketu_own_dusthana"] is False


# ===========================================================================
# 17. NEW CONDITIONS — Jupiter dusthana purification
# ===========================================================================
class TestJupDusthanaPurify:

    def test_jup_aspects_one_dusthana(self):
        """Jupiter in H10 aspects H2,H4,H6 → 1 dusthana (H6) → +2."""
        common = dict(
            jup_rashi="Leo", jup_str=45, sat_rashi="Leo", sat_str=45,
            venus_house=4, venus_rashi="Leo", venus_str=45,
            rahu_house=4,  # ketu=10, axis={4,10}=good
        )
        nat_h10 = _mk_natal(**common, jup_house=10)
        nat_h9  = _mk_natal(**common, jup_house=9)  # H9 aspects H1,H3,H5 → 0 dusthana
        d10 = generate_loyalty_report(nat_h10)["details"]["temptation_resistance"]
        d9  = generate_loyalty_report(nat_h9)["details"]["temptation_resistance"]
        assert d10["jup_dusthana_purify"] == 1
        assert d9["jup_dusthana_purify"] == 0

    def test_jup_aspects_two_dusthanas(self):
        """Jupiter in H2 aspects H6,H8,H10 → 2 dusthanas (H6,H8) → +4."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=2,
            sat_rashi="Leo", sat_str=45,
            venus_house=4, venus_rashi="Leo", venus_str=45,
            rahu_house=4,
        )
        d = generate_loyalty_report(nat)["details"]["temptation_resistance"]
        assert d["jup_dusthana_purify"] == 2


# ===========================================================================
# 18. NEW CONDITIONS — Rahu-Ketu good axis
# ===========================================================================
class TestRahuKetuAxis:

    def test_good_axis_gives_bonus(self):
        """Rahu-Ketu on 3-9 axis (good) → +2 temptation bonus."""
        common = dict(
            jup_rashi="Leo", jup_str=45, jup_house=2,
            sat_rashi="Leo", sat_str=45,
            venus_house=4, venus_rashi="Leo", venus_str=45,
        )
        nat_good = _mk_natal(**common, rahu_house=3)  # ketu=9, axis={3,9}=good
        nat_bad  = _mk_natal(**common, rahu_house=1)  # ketu=7, axis={1,7}=bad
        dg = generate_loyalty_report(nat_good)["details"]["temptation_resistance"]
        db = generate_loyalty_report(nat_bad)["details"]["temptation_resistance"]
        assert dg["rahu_ketu_good_axis"] is True
        assert db["rahu_ketu_good_axis"] is False

    def test_axis_2_8_is_bad(self):
        """Rahu-Ketu on 2-8 axis → bad → no bonus."""
        nat = _mk_natal(
            jup_house=2, rahu_house=2, venus_house=4,
            jup_rashi="Leo", jup_str=45, sat_rashi="Leo", sat_str=45,
        )
        d = generate_loyalty_report(nat)["details"]["temptation_resistance"]
        assert d["rahu_ketu_good_axis"] is False


# ===========================================================================
# 19. NEW CONDITIONS — Sun own/exalted + Gajakesari yoga
# ===========================================================================
class TestDharmaNewConditions:

    def test_sun_own_sign_gives_dharma_bonus(self):
        """Sun in Leo (own sign) → +2 dharma bonus."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=2,
            rahu_house=3,
            extra_planets={"Sun": {"rashi": "Leo", "is_exalted": False}},
        )
        d = generate_loyalty_report(nat)["details"]["moral_dharma"]
        assert d["sun_own_exalt"] is True

    def test_sun_exalted_gives_dharma_bonus(self):
        """Sun exalted in Aries → +2 dharma bonus."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=2,
            rahu_house=3,
            extra_planets={"Sun": {"rashi": "Aries", "is_exalted": True}},
        )
        d = generate_loyalty_report(nat)["details"]["moral_dharma"]
        assert d["sun_own_exalt"] is True

    def test_sun_neutral_no_dharma_bonus(self):
        """Sun in Gemini (neutral) → no dharma bonus."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=2,
            rahu_house=3,
            extra_planets={"Sun": {"rashi": "Gemini", "is_exalted": False}},
        )
        d = generate_loyalty_report(nat)["details"]["moral_dharma"]
        assert d["sun_own_exalt"] is False

    def test_gajakesari_jup_kendra_from_moon(self):
        """Jupiter in H10, Moon in H7 → Jupiter 4th from Moon (kendra) → Gajakesari."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=10,
            moon_house=7,
            rahu_house=3,
        )
        d = generate_loyalty_report(nat)["details"]["moral_dharma"]
        assert d["gajakesari"] is True

    def test_no_gajakesari_jup_not_kendra_from_moon(self):
        """Jupiter in H8, Moon in H5 → Jupiter 4th from Moon but (8-5)%12+1=4... wait.
        Jupiter in H3, Moon in H5 → (3-5)%12+1 = 11 → not kendra."""
        nat = _mk_natal(
            jup_rashi="Leo", jup_str=45, jup_house=3,
            moon_house=5,
            rahu_house=4,
        )
        d = generate_loyalty_report(nat)["details"]["moral_dharma"]
        assert d["gajakesari"] is False


# ===========================================================================
# TEST: Gajakesari Moon Emotional Boost
# ===========================================================================
class TestGajakesariMoonEmotional:
    """Gajakesari yoga should boost Moon's emotional loyalty score.
    Saravali Ch. 25: Moon becomes 'elephant-strong' when Jupiter is in kendra."""

    def test_gajakesari_moon_boost_fires(self):
        """Moon H5, Jupiter H5 (conjunction = kendra H1 from Moon) → +3."""
        nat = _mk_natal(moon_house=5, jup_house=5)
        rpt = generate_loyalty_report(nat)
        flags = rpt["details"]["emotional_loyalty"]
        assert flags["gajakesari_moon"] is True

    def test_gajakesari_moon_h11_jup_h2(self):
        """Moon H11, Jupiter H2 → (2-11)%12+1 = 4 (kendra) → fires."""
        nat = _mk_natal(moon_house=11, jup_house=2)
        rpt = generate_loyalty_report(nat)
        flags = rpt["details"]["emotional_loyalty"]
        assert flags["gajakesari_moon"] is True

    def test_no_gajakesari_moon_not_kendra(self):
        """Moon H5, Jupiter H3 → (3-5)%12+1 = 11 → NOT kendra."""
        nat = _mk_natal(moon_house=5, jup_house=3)
        rpt = generate_loyalty_report(nat)
        flags = rpt["details"]["emotional_loyalty"]
        assert flags["gajakesari_moon"] is False

    def test_gajakesari_moon_score_delta(self):
        """With vs without Gajakesari: score should improve."""
        # With Gajakesari: Moon H1, Jupiter H4 → (4-1)%12+1=4 kendra
        nat_gk = _mk_natal(moon_house=1, jup_house=4)
        score_gk = generate_loyalty_report(nat_gk)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        # Without: Moon H1, Jupiter H3 → (3-1)%12+1=3 NOT kendra
        nat_no = _mk_natal(moon_house=1, jup_house=3)
        score_no = generate_loyalty_report(nat_no)["summary"]["dimensions"]["emotional_loyalty"]["score"]
        # Gajakesari should give a positive delta (compound friendship may shift baseline)
        assert score_gk > score_no, f"Gajakesari should boost: {score_gk} vs {score_no}"


# ===========================================================================
# TEST: Yoga Amplification in dignity_resolver
# ===========================================================================
class TestYogaAmplification:
    """Test check_yoga_amplification() for Gajakesari, PMP, and Budhaditya."""

    def test_gajakesari_amplifies_moon(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Moon":    {"rashi": "Aries", "house": 1},
                "Jupiter": {"rashi": "Cancer", "is_exalted": True, "house": 4},
            },
            "houses":   {"H1": {"planets": ["Moon"]}, "H4": {"planets": ["Jupiter"]}},
            "strengths": {"Moon": {"strength": 50}, "Jupiter": {"strength": 70}},
        }
        result = check_yoga_amplification("Moon", natal)
        assert result["amplified"] is True
        assert "Gajakesari" in result["yogas"]
        # Strong Jupiter → +8 for Moon
        assert result["modifier"] == 8.0

    def test_gajakesari_amplifies_jupiter(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Moon":    {"rashi": "Aries", "house": 1},
                "Jupiter": {"rashi": "Cancer", "is_exalted": True, "house": 4},
            },
            "houses":   {"H1": {"planets": ["Moon"]}, "H4": {"planets": ["Jupiter"]}},
            "strengths": {"Moon": {"strength": 50}, "Jupiter": {"strength": 70}},
        }
        result = check_yoga_amplification("Jupiter", natal)
        assert result["amplified"] is True
        assert "Gajakesari" in result["yogas"]
        # Jupiter in kendra + exalted → also gets Hamsa yoga (+6) + Gajakesari (+4) = 10
        assert "Hamsa" in result["yogas"]
        assert result["modifier"] == 10.0

    def test_no_gajakesari_not_kendra(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Moon":    {"rashi": "Aries", "house": 1},
                "Jupiter": {"rashi": "Sagittarius", "house": 3},
            },
            "houses":   {"H1": {"planets": ["Moon"]}, "H3": {"planets": ["Jupiter"]}},
            "strengths": {"Moon": {"strength": 50}, "Jupiter": {"strength": 60}},
        }
        result = check_yoga_amplification("Moon", natal)
        assert result["amplified"] is False

    def test_hamsa_yoga_jupiter_kendra_exalted(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Moon":    {"rashi": "Aries", "house": 5},
                "Jupiter": {"rashi": "Cancer", "is_exalted": True, "house": 4},
            },
            "houses":   {"H5": {"planets": ["Moon"]}, "H4": {"planets": ["Jupiter"]}},
            "strengths": {"Jupiter": {"strength": 70}},
        }
        result = check_yoga_amplification("Jupiter", natal)
        assert result["amplified"] is True
        assert "Hamsa" in result["yogas"]
        # Gajakesari (H4 from Moon H5: dist=12→kendra? (4-5)%12+1=12, not kendra)
        # Actually (4-5)%12+1 = (-1%12)+1 = 11+1 = 12 → NOT kendra
        # So only Hamsa fires: exalted=+6
        assert result["modifier"] == 6.0

    def test_budhaditya_sun_mercury(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Sun":     {"rashi": "Leo", "house": 3},
                "Mercury": {"rashi": "Leo", "house": 3},
                "Moon":    {"rashi": "Aries", "house": 1},
                "Jupiter": {"rashi": "Sagittarius", "house": 9},
            },
            "houses":   {"H3": {"planets": ["Sun", "Mercury"]}, "H1": {"planets": ["Moon"]}, "H9": {"planets": ["Jupiter"]}},
            "strengths": {},
        }
        result = check_yoga_amplification("Sun", natal)
        assert result["amplified"] is True
        assert "Budhaditya" in result["yogas"]
        assert result["modifier"] == 3.0

    def test_venus_not_amplified_no_yoga(self):
        from app.core.analysis.dignity_resolver import check_yoga_amplification
        natal = {
            "planets": {
                "Venus":   {"rashi": "Taurus", "house": 2},
                "Moon":    {"rashi": "Aries", "house": 1},
                "Jupiter": {"rashi": "Sagittarius", "house": 9},
            },
            "houses":   {"H2": {"planets": ["Venus"]}, "H1": {"planets": ["Moon"]}, "H9": {"planets": ["Jupiter"]}},
            "strengths": {},
        }
        result = check_yoga_amplification("Venus", natal)
        # Venus in H2 own sign but NOT kendra → no Malavya
        assert result["amplified"] is False


# ===========================================================================
# TEST: Moolatrikona in dignity_resolver
# ===========================================================================
class TestMoolatrikona:
    """Test check_moolatrikona() degree-range checks."""

    def test_sun_in_moolatrikona_leo(self):
        from app.core.analysis.dignity_resolver import check_moolatrikona
        # Sun in Leo at 10° (within 0-20° MT range)
        natal = {"planets": {"Sun": {"rashi": "Leo", "longitude": 130.0}}}  # 130 % 30 = 10°
        result = check_moolatrikona("Sun", natal)
        assert result["is_moolatrikona"] is True

    def test_sun_outside_mt_range(self):
        from app.core.analysis.dignity_resolver import check_moolatrikona
        # Sun in Leo at 25° (outside 0-20° MT range)
        natal = {"planets": {"Sun": {"rashi": "Leo", "longitude": 145.0}}}  # 145 % 30 = 25°
        result = check_moolatrikona("Sun", natal)
        assert result["is_moolatrikona"] is False

    def test_jupiter_in_mt_sagittarius(self):
        from app.core.analysis.dignity_resolver import check_moolatrikona
        # Jupiter in Sagittarius at 5° (within 0-10° MT)
        natal = {"planets": {"Jupiter": {"rashi": "Sagittarius", "longitude": 245.0}}}  # 245%30=5°
        result = check_moolatrikona("Jupiter", natal)
        assert result["is_moolatrikona"] is True

    def test_jupiter_outside_mt(self):
        from app.core.analysis.dignity_resolver import check_moolatrikona
        # Jupiter in Sagittarius at 15° (outside 0-10° MT)
        natal = {"planets": {"Jupiter": {"rashi": "Sagittarius", "longitude": 255.0}}}
        result = check_moolatrikona("Jupiter", natal)
        assert result["is_moolatrikona"] is False

    def test_wrong_sign_no_mt(self):
        from app.core.analysis.dignity_resolver import check_moolatrikona
        # Sun in Aries (not Leo) → no MT regardless of degrees
        natal = {"planets": {"Sun": {"rashi": "Aries", "longitude": 10.0}}}
        result = check_moolatrikona("Sun", natal)
        assert result["is_moolatrikona"] is False


# ===========================================================================
# TEST: Marana Karaka Sthana in affliction_resolver
# ===========================================================================
class TestMaranaKarakaSthana:
    """Test resolve_marana_karaka_sthana() for MKS affliction."""

    def test_sun_in_h12_is_mks(self):
        from app.core.analysis.affliction_resolver import resolve_marana_karaka_sthana
        natal = {
            "planets": {"Sun": {"rashi": "Pisces", "house": 12}},
            "houses": {"H12": {"planets": ["Sun"]}},
            "house_strengths": {"H12": {"planets": [{"name": "Sun"}]}},
            "strengths": {"Sun": {"strength": 40}},
        }
        result = resolve_marana_karaka_sthana("Sun", natal)
        assert result["afflicted"] is True
        assert result["multiplier"] == 1.0  # no mitigation

    def test_moon_in_h8_is_mks(self):
        from app.core.analysis.affliction_resolver import resolve_marana_karaka_sthana
        natal = {
            "planets": {"Moon": {"rashi": "Scorpio", "house": 8}},
            "houses": {"H8": {"planets": ["Moon"]}},
            "house_strengths": {"H8": {"planets": [{"name": "Moon"}]}},
            "strengths": {"Moon": {"strength": 30}},
        }
        result = resolve_marana_karaka_sthana("Moon", natal)
        assert result["afflicted"] is True

    def test_saturn_in_h1_mks_cancelled_by_own_sign(self):
        from app.core.analysis.affliction_resolver import resolve_marana_karaka_sthana
        natal = {
            "planets": {"Saturn": {"rashi": "Capricorn", "house": 1}},
            "houses": {"H1": {"planets": ["Saturn"]}},
            "house_strengths": {"H1": {"planets": [{"name": "Saturn"}]}},
            "strengths": {"Saturn": {"strength": 70}},
        }
        result = resolve_marana_karaka_sthana("Saturn", natal)
        assert result["afflicted"] is True
        # Own sign (+0.50) + strong (+0.25) = 0.75 mitigation → multiplier 0.25
        assert result["multiplier"] <= 0.30

    def test_not_in_mks_house(self):
        from app.core.analysis.affliction_resolver import resolve_marana_karaka_sthana
        natal = {
            "planets": {"Sun": {"rashi": "Leo", "house": 10}},
            "houses": {"H10": {"planets": ["Sun"]}},
            "house_strengths": {"H10": {"planets": [{"name": "Sun"}]}},
            "strengths": {"Sun": {"strength": 60}},
        }
        result = resolve_marana_karaka_sthana("Sun", natal)
        assert result["afflicted"] is False


# ===========================================================================
# TEST: Gandanta in affliction_resolver
# ===========================================================================
class TestGandanta:
    """Test resolve_gandanta() for water/fire junction affliction."""

    def test_planet_at_end_of_cancer(self):
        from app.core.analysis.affliction_resolver import resolve_gandanta
        # Cancer spans 90-120°. Last 3.333° = 116.667-120°. Planet at 118°
        natal = {
            "planets": {"Moon": {"rashi": "Cancer", "longitude": 118.0}},
            "strengths": {"Moon": {"strength": 40}},
        }
        result = resolve_gandanta("Moon", natal)
        assert result["afflicted"] is True

    def test_planet_at_start_of_leo(self):
        from app.core.analysis.affliction_resolver import resolve_gandanta
        # Leo starts at 120°. First 3.333° = 120-123.333°. Planet at 121°
        natal = {
            "planets": {"Mars": {"rashi": "Leo", "longitude": 121.0}},
            "strengths": {"Mars": {"strength": 45}},
        }
        result = resolve_gandanta("Mars", natal)
        assert result["afflicted"] is True

    def test_planet_not_at_gandanta(self):
        from app.core.analysis.affliction_resolver import resolve_gandanta
        # Cancer at 100° = 10° within sign, not at end
        natal = {
            "planets": {"Moon": {"rashi": "Cancer", "longitude": 100.0}},
            "strengths": {"Moon": {"strength": 50}},
        }
        result = resolve_gandanta("Moon", natal)
        assert result["afflicted"] is False

    def test_gandanta_mitigated_by_jupiter(self):
        from app.core.analysis.affliction_resolver import resolve_gandanta
        natal = {
            "planets": {
                "Moon": {"rashi": "Cancer", "longitude": 119.5,
                         "drishti_received": [{"from_planet": "Jupiter"}]},
                "Jupiter": {"rashi": "Sagittarius", "house": 9},
            },
            "strengths": {"Moon": {"strength": 60}},
        }
        result = resolve_gandanta("Moon", natal)
        assert result["afflicted"] is True
        # Jupiter aspect (+0.45) + strong (+0.25) = 0.70 → multiplier 0.30
        assert result["multiplier"] <= 0.35


# ===========================================================================
# TEST: Graha Yuddha in affliction_resolver
# ===========================================================================
class TestGrahaYuddha:
    """Test resolve_graha_yuddha() for planetary war."""

    def test_war_loser_afflicted(self):
        from app.core.analysis.affliction_resolver import resolve_graha_yuddha
        natal = {
            "planets": {
                "Mars":    {"rashi": "Aries", "longitude": 15.5},
                "Mercury": {"rashi": "Aries", "longitude": 15.8},
            },
            "strengths": {
                "Mars":    {"strength": 60},
                "Mercury": {"strength": 40},  # weaker → loser
            },
        }
        result = resolve_graha_yuddha("Mercury", natal)
        assert result["afflicted"] is True
        assert result.get("winner") is False
        assert result.get("opponent") == "Mars"

    def test_war_winner_not_afflicted(self):
        from app.core.analysis.affliction_resolver import resolve_graha_yuddha
        natal = {
            "planets": {
                "Mars":    {"rashi": "Aries", "longitude": 15.5},
                "Mercury": {"rashi": "Aries", "longitude": 15.8},
            },
            "strengths": {
                "Mars":    {"strength": 60},
                "Mercury": {"strength": 40},
            },
        }
        result = resolve_graha_yuddha("Mars", natal)
        assert result["afflicted"] is False
        assert result.get("winner") is True

    def test_no_war_planets_far_apart(self):
        from app.core.analysis.affliction_resolver import resolve_graha_yuddha
        natal = {
            "planets": {
                "Mars":    {"rashi": "Aries", "longitude": 15.0},
                "Mercury": {"rashi": "Aries", "longitude": 20.0},
            },
            "strengths": {
                "Mars":    {"strength": 60},
                "Mercury": {"strength": 40},
            },
        }
        result = resolve_graha_yuddha("Mercury", natal)
        assert result["afflicted"] is False

    def test_sun_moon_excluded_from_war(self):
        from app.core.analysis.affliction_resolver import resolve_graha_yuddha
        natal = {
            "planets": {
                "Sun":  {"rashi": "Aries", "longitude": 15.0},
                "Moon": {"rashi": "Aries", "longitude": 15.3},
            },
            "strengths": {
                "Sun":  {"strength": 60},
                "Moon": {"strength": 30},
            },
        }
        # Sun and Moon are excluded from Graha Yuddha
        result = resolve_graha_yuddha("Sun", natal)
        assert result["afflicted"] is False
        result2 = resolve_graha_yuddha("Moon", natal)
        assert result2["afflicted"] is False


class TestCombustionSunDignified:
    """Test that Sun in own/exalted sign softens combustion (Saravali Ch. 3)."""

    def test_sun_own_sign_mitigates_combustion(self):
        from app.core.analysis.affliction_resolver import resolve_combustion
        natal = {
            "planets": {
                "Sun":  {"rashi": "Leo", "longitude": 120.0, "house": 3},
                "Mars": {"rashi": "Leo", "longitude": 125.0, "is_combust": True, "house": 3},
            },
            "houses": {"H3": {"planets": ["Sun", "Mars"]}},
            "house_strengths": {"H3": {"planets": [{"name": "Sun"}, {"name": "Mars"}]}},
            "strengths": {"Sun": {"strength": 65}, "Mars": {"strength": 40}},
        }
        result = resolve_combustion("Mars", natal)
        assert result["afflicted"] is True
        assert "Sun_dignified_softens_combustion" in result["reasons"]
        assert result["multiplier"] < 1.0  # reduced from full penalty

    def test_sun_exalted_mitigates_combustion(self):
        from app.core.analysis.affliction_resolver import resolve_combustion
        natal = {
            "planets": {
                "Sun":     {"rashi": "Aries", "is_exalted": True, "longitude": 10.0, "house": 1},
                "Mercury": {"rashi": "Aries", "longitude": 15.0, "is_combust": True, "house": 1},
            },
            "houses": {"H1": {"planets": ["Sun", "Mercury"]}},
            "house_strengths": {"H1": {"planets": [{"name": "Sun"}, {"name": "Mercury"}]}},
            "strengths": {"Sun": {"strength": 70}, "Mercury": {"strength": 45}},
        }
        result = resolve_combustion("Mercury", natal)
        assert result["afflicted"] is True
        assert "Sun_dignified_softens_combustion" in result["reasons"]
        assert result["multiplier"] == 0.75

    def test_sun_not_dignified_no_softening(self):
        from app.core.analysis.affliction_resolver import resolve_combustion
        natal = {
            "planets": {
                "Sun":  {"rashi": "Gemini", "longitude": 70.0, "house": 5},
                "Mars": {"rashi": "Gemini", "longitude": 75.0, "is_combust": True, "house": 5},
            },
            "houses": {"H5": {"planets": ["Sun", "Mars"]}},
            "house_strengths": {"H5": {"planets": [{"name": "Sun"}, {"name": "Mars"}]}},
            "strengths": {"Sun": {"strength": 50}, "Mars": {"strength": 35}},
        }
        result = resolve_combustion("Mars", natal)
        assert result["afflicted"] is True
        assert "Sun_dignified_softens_combustion" not in result["reasons"]
        assert result["multiplier"] == 1.0  # no mitigation at all
