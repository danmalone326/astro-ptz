"""Persistent schedule orchestration, separate from pure scheduling functions."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from .astronomy import AstronomyService
from .boundaries import extract_boundaries
from .config import Config
from .schedule import build_base_schedule, insert_moonrises, moon_candidates
from .state import JsonStateStore
from .time_utils import local_iso, localize_metadata
from .validation import validate_schedule

class ScheduleService:
    def __init__(self, config: Config) -> None:
        self.config = config; self.store = JsonStateStore(config.schedule_state_path, config.lock_timeout_seconds)
        self.astronomy = AstronomyService(config)
    def build(self) -> tuple[bool, dict[str, Any]]:
        astronomy = self.astronomy.initialize()
        boundaries = extract_boundaries(astronomy["days"])
        base = build_base_schedule(boundaries)
        candidates = moon_candidates(astronomy["days"], self.config.moonrise_before_minutes, self.config.moonrise_after_minutes)
        segments, candidates = insert_moonrises(base, candidates)
        errors = validate_schedule(segments)
        with self.store.locked():
            previous = self.store.read_unlocked({})
            if errors:
                previous["last_error"] = "; ".join(errors); self.store.write_unlocked(previous)
                return False, previous
            generated = local_iso(datetime.now(timezone.utc))
            state = {"segments": [segment.as_dict() for segment in segments], "generated_at": generated,
                "previous_generated_at": localize_metadata(previous.get("generated_at")),
                "source_astronomy_refresh": localize_metadata(astronomy.get("last_refresh")),
                "source_request_url": astronomy.get("last_successful_request_url"), "first_segment_start": segments[0].as_dict()["start_time"],
                "last_segment_end": segments[-1].as_dict()["end_time"], "segment_count": len(segments),
                "moonrise_candidates": candidates, "valid": True, "last_error": None}
            self.store.write_unlocked(state); return True, state
