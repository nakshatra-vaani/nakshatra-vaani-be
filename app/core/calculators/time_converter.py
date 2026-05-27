import swisseph as swe
from datetime import datetime, timezone, timedelta
try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None


def to_julian_day(dob, tob, geo):
    """Convert local date (YYYY-MM-DD) and time (HH:MM) to Julian Day (UT).
    
    - Uses timezone info from geo (prefer tz name, fallback to +5.5).
    - Returns (Julian Day, tz_offset_hours).
    - JD is in UT for Swiss Ephemeris functions.
    """
    # Parse date and time
    try:
        dt_local = datetime.fromisoformat(f"{dob}T{tob}")
    except Exception:
        raise ValueError(f"Invalid date/time format: {dob} {tob}")

    # Determine timezone info
    tz_info = geo.get("timezone") or geo.get("timezone_offset", 5.5)
    
    # Attach timezone
    if isinstance(tz_info, str):
        if ZoneInfo is not None:
            try:
                tz = ZoneInfo(tz_info)
            except Exception:
                try:
                    offset_h = float(tz_info)
                    tz = timezone(timedelta(hours=offset_h))
                except Exception:
                    tz = timezone(timedelta(hours=5.5))
        else:
            try:
                offset_h = float(tz_info)
                tz = timezone(timedelta(hours=offset_h))
            except Exception:
                tz = timezone(timedelta(hours=5.5))
    elif isinstance(tz_info, (int, float)):
        tz = timezone(timedelta(hours=float(tz_info)))
    else:
        tz = timezone(timedelta(hours=5.5))  # default Asia/Kolkata

    # Attach and convert to UTC
    dt_local = dt_local.replace(tzinfo=tz)
    tz_offset_hours = dt_local.utcoffset().total_seconds() / 3600.0
    dt_utc = dt_local.astimezone(timezone.utc)

    # Compute UT decimal hour
    ut_hour = dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0 + dt_utc.microsecond / 3_600_000_000.0

    # Julian Day (UT) - swe.julday uses astronomical JD (noon-based)
    jd = swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, ut_hour)
    
    # Debug logging
    print(f"[TIME_CONVERTER] Local: {dt_local} | UTC: {dt_utc} | UT Hour: {ut_hour} | JD: {jd}")

    return jd, tz_offset_hours
