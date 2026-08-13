"""Validation gate that protects the last stored valid schedule."""
from __future__ import annotations
from math import isfinite
from .models import Segment

def validate_schedule(segments: list[Segment]) -> list[str]:
    errors: list[str] = []
    if not segments: return ["Schedule is empty"]
    for index, segment in enumerate(segments):
        if segment.start.tzinfo is None or segment.end.tzinfo is None: errors.append(f"segment {index} has naive timestamp")
        if segment.end <= segment.start: errors.append(f"segment {index} does not end after it starts")
        for label, position in (("start", segment.start_position), ("end", segment.end_position)):
            if not isinstance(position.azimuth, (int, float)) or isinstance(position.azimuth, bool) or not isfinite(position.azimuth): errors.append(f"segment {index} has invalid {label} azimuth")
        if index:
            previous = segments[index - 1]
            if segment.start != previous.end: errors.append(f"segments {index - 1} and {index} have a gap or overlap")
            if segment.start_position != previous.end_position: errors.append(f"segments {index - 1} and {index} are position-discontinuous")
            if segment.start < previous.start: errors.append(f"segment {index} is out of chronological order")
    return errors
