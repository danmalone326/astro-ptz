"""Pure solar schedule construction and optional moonrise insertion."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from .boundaries import nested, numeric, parse_time
from .models import Boundary, Position, Segment, epoch_ms, iso_time

def make_segment(start: Boundary | Segment, end: Boundary | Segment, start_type: str | None = None, end_type: str | None = None, source_date: str | None = None) -> Segment:
    start_boundary = start_type or (start.type if isinstance(start, Boundary) else start.source_start_boundary)
    end_boundary = end_type or (end.type if isinstance(end, Boundary) else end.source_end_boundary)
    start_time = start.time if isinstance(start, Boundary) else start.start
    end_time = end.time if isinstance(end, Boundary) else end.end
    start_position = start.position if isinstance(start, Boundary) else start.start_position
    end_position = end.position if isinstance(end, Boundary) else end.end_position
    day = source_date or (start.source_date if isinstance(start, Boundary) else start.source_date)
    return Segment(f"{day}-{start_boundary}-to-{end_boundary}", "capture" if start_position == end_position else "transition",
        f"{start_boundary}_to_{end_boundary}", start_time, end_time, start_position, end_position, start_boundary, end_boundary, day)

def build_base_schedule(boundaries: list[Boundary]) -> list[Segment]: return [make_segment(a, b) for a, b in zip(boundaries, boundaries[1:])]

def moon_candidates(days: dict[str, dict[str, Any]], before_minutes: int, after_minutes: int) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for source_date, day in days.items():
        moonrise, azimuth = day.get("moonrise"), nested(day, "lunar_position", "moonrise_azimuth")
        candidate: dict[str, Any] = {"source_date": source_date, "moonrise_time": moonrise, "included": False, "reason": None, "containing_segment_id": None}
        try:
            moment = parse_time(moonrise); moon_azimuth = numeric(azimuth)
            start, end = moment - timedelta(minutes=before_minutes), moment + timedelta(minutes=after_minutes)
            candidate.update({"moonrise_timestamp": epoch_ms(moment), "window_start_time": iso_time(start), "window_start_timestamp": epoch_ms(start), "window_end_time": iso_time(end), "window_end_timestamp": epoch_ms(end), "moonrise_azimuth": moon_azimuth, "_start": start, "_end": end})
        except (TypeError, ValueError): candidate["reason"] = "Moonrise time or azimuth is missing or invalid"
        result.append(candidate)
    return sorted(result, key=lambda c: c.get("window_start_timestamp", float("inf")))

def insert_moonrises(base: list[Segment], candidates: list[dict[str, Any]]) -> tuple[list[Segment], list[dict[str, Any]]]:
    segments = list(base)
    for candidate in candidates:
        if "_start" not in candidate: continue
        start, end = candidate["_start"], candidate["_end"]
        target = next((s for s in segments if s.type == "transition" and start >= s.start and end <= s.end), None)
        if target is None:
            candidate["reason"] = "Moonrise window does not fit inside one transition segment"; continue
        moon = Position("moonrise", candidate["moonrise_azimuth"])
        day = target.source_date
        before = Segment(f"{day}-{target.source_start_boundary}-to-moonrise_capture_start", "transition", f"{target.source_start_boundary}_to_moonrise_capture_start", target.start, start, target.start_position, moon, target.source_start_boundary, "moonrise_capture_start", day)
        capture = Segment(f"{day}-moonrise_capture_start-to-moonrise_capture_end", "capture", "moonrise_capture_start_to_moonrise_capture_end", start, end, moon, moon, "moonrise_capture_start", "moonrise_capture_end", day)
        after = Segment(f"{day}-moonrise_capture_end-to-{target.source_end_boundary}", "transition", f"moonrise_capture_end_to_{target.source_end_boundary}", end, target.end, moon, target.end_position, "moonrise_capture_end", target.source_end_boundary, day)
        position = segments.index(target); segments[position:position + 1] = [before, capture, after]
        candidate.update({"included": True, "reason": "Moonrise window fits inside transition segment", "containing_segment_id": target.id})
    for candidate in candidates: candidate.pop("_start", None); candidate.pop("_end", None)
    return segments, candidates
