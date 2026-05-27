"""
config.py
---------
Central configuration management using environment variables.
"""
from dotenv import load_dotenv
import os

# Load environment variables from .env
load_dotenv()

class Config:
    # Geocoding & Timezone
    OPENCAGE_KEY = os.getenv('OPENCAGE_KEY')
    TIMEZONEDB_KEY = os.getenv('TIMEZONEDB_KEY')
    
    # Swiss Ephemeris
    SWISS_EPHE_PATH = os.getenv(
        'SWISS_EPHE_PATH',
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ephe')
    )
    
    # Vedic astrology mode
    SIDEREAL = os.getenv('SIDEREAL', 'true').lower() == 'true'  # Use sidereal (Lahiri) zodiac
    HOUSE_SYSTEM = os.getenv('HOUSE_SYSTEM', 'W')  # P=Placidus, E=Equal, W=Whole sign, K=Koch
    
    # MongoDB
    MONGO_URI     = os.getenv('MONGO_URI',     'mongodb://localhost:27017')
    MONGO_DB_NAME = os.getenv('MONGO_DB_NAME', 'astro_app')

    # Redis Cache
    REDIS_URL = os.getenv('REDIS_URL')
    
    # Logging
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    
    # App Info
    APP_NAME = os.getenv('APP_NAME', 'Astro Engine')
    APP_ENV = os.getenv('APP_ENV', 'development')
    VERSION = os.getenv('VERSION', '1.0')

    @classmethod
    def validate(cls):
        """Validate required configuration."""
        # Geocoding uses Nominatim (OpenStreetMap) — no API key needed.
        # OPENCAGE_KEY and TIMEZONEDB_KEY are retained in config for optional future use.

        if not os.path.exists(cls.SWISS_EPHE_PATH):
            raise ValueError(f"Swiss Ephemeris path not found: {cls.SWISS_EPHE_PATH}")
