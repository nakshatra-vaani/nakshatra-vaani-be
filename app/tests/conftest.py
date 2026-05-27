"""Pytest configuration and fixtures shared across all test modules.

Performance note
----------------
The soulmate orchestrator pipeline includes three optional "enhancement" scans
that are expensive in tests but not needed to validate orchestrator structure:

  * quick_exploration_scan   — ~6-8 s per call (full matching engine on a grid)
  * search_chemistry_windows — secondary ephemeris pass
  * generate_reverse_candidates — ephemeris inverter

These are patched to return [] for all soulmate tests via the autouse fixture
below.  Core behaviour (search_dob_ranges, synastry, timing, geographic,
relationship-DNA) still runs normally.
"""

import pytest
from unittest.mock import patch


_HEAVY_SOULMATE_PATCHES = [
    # (target_in_orchestrator_namespace, return_value)
    # Optional "enhancement" scans — safe to stub with []
    ("app.core.soulmate.orchestrator.quick_exploration_scan",      []),
    ("app.core.soulmate.orchestrator.search_chemistry_windows",    []),
    ("app.core.soulmate.orchestrator.generate_reverse_candidates", []),
    # Full matching-engine sweeps — very slow per call
    ("app.core.soulmate.orchestrator.simulate_top_matches",        []),
    ("app.core.soulmate.orchestrator.refine_top_matches",          []),
]


@pytest.fixture(autouse=True)
def _fast_soulmate_orchestrator(request):
    """Patch expensive orchestrator operations to [] when running soulmate tests.

    Only activates for tests in test_soulmate.py so all other test files
    remain completely unaffected.

    Functions patched (all return []):
      - quick_exploration_scan  : full matching engine over coarse grid (~6-8s)
      - search_chemistry_windows: secondary ephemeris pass
      - generate_reverse_candidates: ephemeris inverter
      - simulate_top_matches    : synastry simulation per DOB window
      - refine_top_matches      : refinement pass over simulated matches
    """
    if not str(request.fspath).endswith("test_soulmate.py"):
        yield
        return

    patches = [patch(target, return_value=rv) for target, rv in _HEAVY_SOULMATE_PATCHES]
    for p in patches:
        p.start()
    try:
        yield
    finally:
        for p in patches:
            p.stop()
