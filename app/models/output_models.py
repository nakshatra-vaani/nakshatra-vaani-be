from pydantic import BaseModel
from typing import Dict, List, Any, Optional

class PlanetData(BaseModel):
    longitude: float
    retro: bool
    speed: Optional[float] = None
    rashi_index: Optional[int] = None
    rashi: Optional[str] = None
    degree_in_sign: Optional[float] = None
    nakshatra_index: Optional[int] = None
    nakshatra: Optional[str] = None
    is_exalted: Optional[bool] = None
    is_debilitated: Optional[bool] = None
    is_combust: Optional[bool] = None

class DrishtiPoint(BaseModel):
    from_planet: Optional[str] = None
    from_house: Optional[int] = None
    rashi_from: Optional[str] = None
    to_house: Optional[int] = None
    to_rashi: Optional[str] = None
    aspect_angle: float = 0.0

class HouseStrength(BaseModel):
    strength: int
    label: str
    planets: List[str]
    net_aspect: int
    benefic_planets: Optional[List[str]] = None
    malefic_planets: Optional[List[str]] = None
    # Ashtakavarga fields (populated when lagna sign is available)
    sav: Optional[int] = None          # Sarvashtakavarga bindu count (0–56)
    sav_label: Optional[str] = None    # "Excellent" / "Good" / "Average" / "Below Average" / "Weak"
    bav: Optional[Dict[str, int]] = None  # per-planet Bhinnashtakavarga count (0–8) for the house's sign

class HouseData(BaseModel):
    degree: float
    sign: str
    lord: str
    planets: List[str] = []
    drishti_incoming: List[DrishtiPoint] = []
    drishti_outgoing: List[DrishtiPoint] = []
    strength: Optional[HouseStrength] = None   # structured instead of Any

class StrengthData(BaseModel):
    strength: int
    label: str
    house: int
    sign: Optional[str] = None

class LagnaDetails(BaseModel):
    degree: float
    sign: str
    sign_index: int
    lord: str
    nakshatra: str
    nakshatra_index: int
    nakshatra_lord: str
    degree_in_sign: float
    planets_in_lagna: List[str] = []

class AntardashaData(BaseModel):
    planet: str
    start: str
    end: str
    years: float

class MahadashaData(BaseModel):
    planet: str
    start: str
    end: str
    years: float
    antardasha: List[AntardashaData] = []

class KundaliOutput(BaseModel):
    meta: Dict[str, Any]
    planets: Dict[str, PlanetData]
    houses: Dict[str, HouseData]
    strengths: Dict[str, StrengthData]
    yogas: List[str]
    summary: Dict[str, str]
    karakas: Dict[str, Any]
    lagna: LagnaDetails
    house_strengths: Dict[str, HouseStrength]
    vimshottari: Optional[List[MahadashaData]] = None
