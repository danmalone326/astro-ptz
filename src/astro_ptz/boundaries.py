"""Extraction of scheduler-relevant solar boundaries from cached API records."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Boundary, Position

def parse_time(value: Any) -> datetime:
    if not isinstance(value, str): raise ValueError("event time is missing")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None: raise ValueError(f"event time has no timezone: {value}")
    return parsed
def nested(data: dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict): return None
        current = current.get(key)
    return current
def numeric(value: Any) -> float:
    if isinstance(value, bool): raise ValueError("azimuth is not numeric")
    return float(value)

def extract_boundaries(days: dict[str, dict[str, Any]]) -> list[Boundary]:
    result: list[Boundary] = []
    fields = (("morning_blue_begin", ("blue_hour", "morning", "begin"), "sunrise", ("solar_position", "sunrise_azimuth")),
              ("morning_golden_end", ("golden_hour", "morning", "end"), "sunrise", ("solar_position", "sunrise_azimuth")),
              ("evening_golden_begin", ("golden_hour", "evening", "begin"), "sunset", ("solar_position", "sunset_azimuth")),
              ("evening_blue_end", ("blue_hour", "evening", "end"), "sunset", ("solar_position", "sunset_azimuth")))
    for source_date, day in days.items():
        for boundary_type, time_path, kind, azimuth_path in fields:
            try:
                result.append(Boundary(parse_time(nested(day, *time_path)), boundary_type, Position(kind, numeric(nested(day, *azimuth_path))), source_date))
            except (TypeError, ValueError):
                continue
    return sorted(result, key=lambda boundary: boundary.time)
