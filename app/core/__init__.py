"""
app/core/__init__.py
--------------------
Backward-compatibility re-exports.

The core package is organized into sub-packages:
  calculators/  – ephemeris & coordinate calculations
  analysis/     – aspects, strengths, ashtakavarga, yogas, vimshottari
  charts/       – divisional chart generators (D9, D7, D10, D12, D60)
  prediction/   – transit scoring, event rules, backtesting
  output/       – formatting & summary generation

These re-exports ensure that any legacy `from app.core import X` statements
continue to work without changes.
"""

# calculators
from app.core.calculators import (
    geo_handler,
    time_converter,
    planet_calculator,
    house_calculator,
    lagna_calculator,
    derived_params,
)

# analysis
from app.core.analysis import (
    aspects_analyzer,
    strength_calculator,
    ashtakavarga,
    karakas,
    vimshottari,
    yoga_detector,
)

# charts
from app.core.charts import (
    generate_d2_from_d1,
    generate_d3_from_d1,
    generate_d4_from_d1,
    generate_d5_from_d1,
    generate_d6_from_d1,
    generate_d7_from_d1,
    generate_d8_from_d1,
    generate_d9_from_d1,
    generate_d10_from_d1,
    generate_d11_from_d1,
    generate_d12_from_d1,
    generate_d16_from_d1,
    generate_d20_from_d1,
    generate_d24_from_d1,
    generate_d27_from_d1,
    generate_d30_from_d1,
    generate_d40_from_d1,
    generate_d45_from_d1,
    generate_d60_from_d1,
)

# output
from app.core.output import formatter, summary_generator

# prediction
from app.core.prediction import transit_scorer, event_rules, backtest

__all__ = [
    # calculators
    "geo_handler", "time_converter", "planet_calculator", "house_calculator",
    "lagna_calculator", "derived_params",
    # analysis
    "aspects_analyzer", "strength_calculator", "ashtakavarga",
    "karakas", "vimshottari", "yoga_detector",
    # charts
    "generate_d2_from_d1", "generate_d3_from_d1", "generate_d4_from_d1",
    "generate_d5_from_d1", "generate_d6_from_d1", "generate_d7_from_d1",
    "generate_d8_from_d1", "generate_d9_from_d1", "generate_d10_from_d1",
    "generate_d11_from_d1", "generate_d12_from_d1", "generate_d16_from_d1",
    "generate_d20_from_d1", "generate_d24_from_d1", "generate_d27_from_d1",
    "generate_d30_from_d1", "generate_d40_from_d1", "generate_d45_from_d1",
    "generate_d60_from_d1",
    # output
    "formatter", "summary_generator",
    # prediction
    "transit_scorer", "event_rules", "backtest",
]
