from datetime import datetime, timezone
from pathlib import Path
import pytest
from astro_ptz.config import Config

@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config("https://example.test/v2", 35.0, -120.0, 5, 20, tmp_path / "state")

@pytest.fixture
def now(): return lambda: datetime(2026, 8, 3, 12, tzinfo=timezone.utc)

def day(date, morning, golden_end, golden_begin, blue_end, sunrise, sunset, moonrise=None, moon_azimuth=None):
    value = {"date": date, "blue_hour": {"morning": {"begin": morning}, "evening": {"end": blue_end}}, "golden_hour": {"morning": {"end": golden_end}, "evening": {"begin": golden_begin}}, "solar_position": {"sunrise_azimuth": sunrise, "sunset_azimuth": sunset}}
    if moonrise is not None: value["moonrise"] = moonrise; value["lunar_position"] = {"moonrise_azimuth": moon_azimuth}
    return value

@pytest.fixture
def days():
    return {"2026-08-02": day("2026-08-02", "2026-08-02T05:44:30-07:00", "2026-08-02T06:47:40-07:00", "2026-08-02T19:28:40-07:00", "2026-08-02T20:31:40-07:00", 67.8, 292.0), "2026-08-03": day("2026-08-03", "2026-08-03T05:45:22-07:00", "2026-08-03T06:48:35-07:00", "2026-08-03T19:27:50-07:00", "2026-08-03T20:30:54-07:00", 67.91, 291.90, "2026-08-03T22:43:19-07:00", 77.05), "2026-08-04": day("2026-08-04", "2026-08-04T05:46:12-07:00", "2026-08-04T06:49:25-07:00", "2026-08-04T19:26:55-07:00", "2026-08-04T20:29:55-07:00", 68.25, 291.7), "2026-08-05": day("2026-08-05", "2026-08-05T05:47:00-07:00", "2026-08-05T06:50:00-07:00", "2026-08-05T19:26:00-07:00", "2026-08-05T20:29:00-07:00", 68.4, 291.5), "2026-08-06": day("2026-08-06", "2026-08-06T05:48:00-07:00", "2026-08-06T06:51:00-07:00", "2026-08-06T19:25:00-07:00", "2026-08-06T20:28:00-07:00", 68.5, 291.4)}
