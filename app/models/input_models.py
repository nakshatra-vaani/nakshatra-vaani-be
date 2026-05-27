from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Optional, List


# ---------------------------------------------------------------------------
# Base natal input (reused by all chart + predictive endpoints)
# ---------------------------------------------------------------------------

class DivisionalChartInput(BaseModel):
    """Input for any divisional chart (D7, D9, D10, D12, D60).

    Divisional charts are always derived from a saved D1 kundali.
    Pass the MongoDB ``_id`` (or ``meta.kundali_id`` slug) returned by
    ``/generate_kundali`` as ``kundali_id``.
    """
    kundali_id: str = Field(..., min_length=1, description="MongoDB _id of the D1 kundali document")


class GenericDivisionalChartInput(DivisionalChartInput):
    """Input for generating a specific divisional chart dynamically."""
    chart_id: str = Field(..., description="The ID of the divisional chart to generate (e.g., 'D9', 'D10', 'D60')")

    @field_validator('chart_id')
    @classmethod
    def validate_chart_id(cls, v: str) -> str:
        v = v.strip().upper()
        from app.utils.constants import DIVISIONAL_CHARTS
        if v not in DIVISIONAL_CHARTS and v != "D1":
            valid_keys = ", ".join(DIVISIONAL_CHARTS.keys())
            raise ValueError(f"Invalid chart_id '{v}'. Valid options are: {valid_keys}")
        return v


class MarriageReportInput(DivisionalChartInput):
    """Input for the individual marriage strength report.

    Extends ``DivisionalChartInput`` with a gender field so the scorer can
    apply gender-aware karaka weighting (BPHS Ch. 32 / Phaladeepika):
      - 'M' (default): Venus = primary karaka (max 15 pts), Jupiter = secondary (max 10 pts)
      - 'F': Jupiter = husband karaka (max 15 pts), Venus = secondary (max 10 pts)
    """
    gender: str = Field("M", description="Gender of the native: 'M' (male) or 'F' (female).")

    @field_validator('gender')
    @classmethod
    def validate_gender(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in ("M", "F"):
            raise ValueError("gender must be 'M' or 'F'")
        return v


class KundaliInput(BaseModel):
    """Base input for all kundali-derived operations.

    Accepts either:
      - Full birth data: name + dob + time + place + timezone  (computed on the fly)
      - Just kundali_id  (D1 and D9 loaded from MongoDB — faster, consistent)
    """
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "summary": "By birth data (Recommended)",
                    "value": {
                        "name": "Anant",
                        "dob": "1990-05-15",
                        "time": "14:30",
                        "place": "Mumbai, India",
                        "timezone": "Asia/Kolkata",
                        "gender": "M",
                    },
                },
                {
                    "summary": "By kundali_id",
                    "value": {"kundali_id": "<MongoDB _id from /api/generate_kundali>"},
                },
            ]
        }
    )

    kundali_id: Optional[str] = Field(
        None, 
        min_length=1, 
        description="MongoDB _id of a saved D1 kundali — omit if providing full birth data",
        example="507f1f77bcf86cd799439011"
    )
    name:     Optional[str] = Field(None, min_length=1, max_length=100, example="Anant")
    dob:      Optional[str] = Field(None, description="Date of birth in YYYY-MM-DD format", example="1990-05-15")
    time:     Optional[str] = Field(None, description="Time of birth in HH:MM 24-hour format", example="14:30")
    place:    Optional[str] = Field(None, min_length=2, max_length=200, example="Mumbai, India")
    timezone: Optional[str] = Field(None, description="Timezone name (e.g., 'Asia/Kolkata'). Required when providing birth data.", example="Asia/Kolkata")
    gender:   str = Field("M", description="Gender of the native: 'M' (male) or 'F' (female). Affects karaka weighting in marriage scoring.")

    @field_validator('gender')
    @classmethod
    def validate_gender(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in ("M", "F"):
            raise ValueError("gender must be 'M' or 'F'")
        return v

    @model_validator(mode='after')
    def require_id_or_birth_data(self) -> 'KundaliInput':
        # When kundali_id is provided, skip all birth-data validation —
        # dob/time/place may be absent or contain Swagger placeholder values.
        if self.kundali_id:
            # Clear any placeholder string values so downstream code sees None
            if self.dob and not self._looks_like_date(self.dob):
                self.dob = None
            if self.time and not self._looks_like_time(self.time):
                self.time = None
            return self

        # No kundali_id — require and validate all birth fields (including timezone).
        missing = [f for f in ('name', 'dob', 'time', 'place', 'timezone') if not getattr(self, f)]
        if missing:
            raise ValueError(
                f"Provide either 'kundali_id' or all birth fields. "
                f"Missing when no kundali_id: {missing}"
            )
        if self.dob and not self._looks_like_date(self.dob):
            raise ValueError("Date must be in YYYY-MM-DD format")
        if self.time and not self._looks_like_time(self.time):
            raise ValueError("Time must be in 24-hour HH:MM format")
        return self

    @staticmethod
    def _looks_like_date(v: str) -> bool:
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return True
        except (ValueError, TypeError):
            return False

    @staticmethod
    def _looks_like_time(v: str) -> bool:
        try:
            datetime.strptime(v, "%H:%M")
            return True
        except (ValueError, TypeError):
            return False


# ---------------------------------------------------------------------------
# Predictive / transit input models (extend KundaliInput)
# ---------------------------------------------------------------------------

class TransitInput(KundaliInput):
    """Natal fields + a single transit date to score."""
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "summary": "By kundali_id (recommended)",
                    "value": {
                        "kundali_id": "<MongoDB _id from /api/generate_kundali>",
                        "transit_date": "2026-03-02",
                    },
                },
                {
                    "summary": "By birth data",
                    "value": {
                        "name": "Anant",
                        "dob": "1990-05-15",
                        "time": "14:30",
                        "place": "Mumbai, India",
                        "transit_date": "2026-03-02",
                    },
                },
            ]
        }
    )

    transit_date: str = Field(..., description="Date to score in YYYY-MM-DD format")

    @field_validator('transit_date')
    @classmethod
    def validate_transit_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("transit_date must be YYYY-MM-DD")
        return v


class ForecastInput(KundaliInput):
    """Natal fields + a date range for multi-day event forecast."""
    start_date: str = Field(..., description="Forecast start date YYYY-MM-DD")
    end_date:   str = Field(..., description="Forecast end date YYYY-MM-DD")
    step_days:  int = Field(1, ge=1, le=30, description="Scoring step in days (1=daily, 7=weekly)")

    @field_validator('start_date', 'end_date')
    @classmethod
    def validate_range_dates(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Dates must be YYYY-MM-DD")
        return v


class BacktestEventItem(BaseModel):
    date:   str            = Field(..., description="Event date YYYY-MM-DD")
    domain: str            = Field(..., description="Life domain key e.g. career_status")
    label:  Optional[str]  = Field(None, description="Human description of the event")


class BacktestInput(KundaliInput):
    """Natal fields + list of known historical events for backtest / calibration."""
    events:      List[BacktestEventItem] = Field(..., min_length=1)
    window_days: int   = Field(3,    ge=1,   le=14,  description="Days either side of event to check")
    threshold:   float = Field(60.0, ge=20.0, le=95.0, description="Domain score threshold for a 'hit'")
    calibrate:   bool  = Field(False, description="Sweep thresholds 40-80 and return calibration curve")


# ---------------------------------------------------------------------------
# Matching input (two kundali IDs for compatibility)
# ---------------------------------------------------------------------------

class VarshaphalInput(KundaliInput):
    """Natal fields + target year for Varshaphal (Solar Return) computation."""
    target_year: int = Field(..., ge=1900, le=2200, description="The calendar year to compute the solar return for")


class ChartImageInput(DivisionalChartInput):
    """Input for SVG chart rendering from a saved kundali."""
    style: str = Field("south_indian", description="Chart style: 'south_indian' or 'north_indian'")
    title: Optional[str] = Field(None, description="Optional chart title")

    @field_validator('style')
    @classmethod
    def validate_style(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ("south_indian", "north_indian"):
            raise ValueError("style must be 'south_indian' or 'north_indian'")
        return v


class FullReportInput(DivisionalChartInput):
    """Input for full PDF report generation from a saved kundali."""
    target_year: Optional[int] = Field(None, ge=1900, le=2200, description="Optional year for Varshaphal section")


class MatchingInput(BaseModel):
    """Input for the kundali matching / compatibility endpoint.

    Requires two distinct kundali IDs (MongoDB ``_id`` strings from
    ``/generate_kundali``).
    """
    kundali_id_1: str = Field(..., min_length=1, description="MongoDB _id of the first D1 kundali")
    kundali_id_2: str = Field(..., min_length=1, description="MongoDB _id of the second D1 kundali")

    @field_validator('kundali_id_2')
    @classmethod
    def ids_must_differ(cls, v: str, info) -> str:
        if info.data.get('kundali_id_1') and v == info.data['kundali_id_1']:
            raise ValueError("kundali_id_1 and kundali_id_2 must be different")
        return v


class MuhurtaInput(BaseModel):
    """Input for Panchanga and Muhurta (electional astrology) endpoints.

    Requires date, time, location coordinates, and optional activity type.
    """
    date: str = Field(..., description="Date in YYYY-MM-DD format")
    time: str = Field(..., description="Time in HH:MM format (24h)")
    latitude: float = Field(..., ge=-90, le=90, description="Latitude of the location")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude of the location")
    activity_type: Optional[str] = Field(
        "general",
        description="Activity type for Muhurta scoring: general, marriage, travel, business, education, medical, construction, religious, legal, moving",
    )

    @field_validator('date')
    @classmethod
    def validate_date(cls, v: str) -> str:
        from datetime import datetime
        try:
            datetime.strptime(v.strip(), "%Y-%m-%d")
        except ValueError:
            raise ValueError("date must be in YYYY-MM-DD format")
        return v.strip()

    @field_validator('time')
    @classmethod
    def validate_time(cls, v: str) -> str:
        from datetime import datetime
        try:
            datetime.strptime(v.strip(), "%H:%M")
        except ValueError:
            raise ValueError("time must be in HH:MM format")
        return v.strip()
