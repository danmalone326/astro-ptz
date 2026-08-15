"""Read-only derivation of calibrated PTZ endpoint targets from a stored schedule."""
from __future__ import annotations
from typing import Any
from .calibration import CalibrationService
from .fitting import FitError, resolve
from .models import ResolvedPtzTarget
from .framing import FramingPolicy
from .astro_targeting import AstroTargetAzimuthPreference

class ScheduleResolutionError(ValueError): pass

def _equivalent(left: float, right: float, period: float) -> bool:
    return abs(((left - right + period / 2) % period) - period / 2) < 1e-9

class SchedulePtzResolver:
    def __init__(self, calibration: CalibrationService, framing: dict[str, Any] | None = None, preference: AstroTargetAzimuthPreference | None = None) -> None:
        self.calibration = calibration
        self.framing = FramingPolicy(framing or {"sunrise": {"tilt": 0, "zoom": 0}, "sunset": {"tilt": 0, "zoom": 0}, "moonrise": {"tilt": 0, "zoom": 0}})
        self.preference = preference or AstroTargetAzimuthPreference(0, 359.999999)
    def resolve(self, schedule: dict[str, Any], segment_id: str | None = None) -> dict[str, Any]:
        segments = schedule.get("segments")
        if not isinstance(segments, list) or not segments: raise ScheduleResolutionError("Stored schedule has no segments")
        state = self.calibration.list(); model = state.get("model")
        if not isinstance(model, dict): raise ScheduleResolutionError("No persisted calibration model; run ptz calibration-fit first")
        selected = [segment for segment in segments if segment_id is None or segment.get("id") == segment_id]
        if segment_id and not selected: raise ScheduleResolutionError(f"Schedule segment not found: {segment_id}")
        cache: dict[tuple[str, float], ResolvedPtzTarget] = {}
        resolved: list[dict[str, Any]] = []; errors: list[str] = []
        for index, segment in enumerate(selected):
            if not isinstance(segment, dict): errors.append(f"segment {index} is malformed"); continue
            try:
                start = self._target(segment["start_position"], model, cache); end = self._target(segment["end_position"], model, cache)
                resolved.append({"id": segment.get("id"), "type": segment.get("type"), "purpose": segment.get("purpose"), "start_time": segment.get("start_time"), "end_time": segment.get("end_time"), "start_astronomical_position": segment["start_position"], "start_ptz_target": start.as_dict(), "end_astronomical_position": segment["end_position"], "end_ptz_target": end.as_dict()})
            except (KeyError, TypeError, ValueError, FitError) as exc: errors.append(f"segment {segment.get('id', index)}: {exc}")
        if segment_id is None: errors.extend(self._validate(resolved, float(model.get("pan_period", 0))))
        return {"valid": not errors, "errors": errors, "calibration_model": {key: model.get(key) for key in ("type", "version", "fit_at", "rms_residual_degrees", "max_abs_residual_degrees")}, "segment_count": len(resolved), "segments": resolved}
    def _target(self, position: Any, model: dict[str, Any], cache: dict[tuple[str, float], ResolvedPtzTarget]) -> ResolvedPtzTarget:
        if not isinstance(position, dict): raise ScheduleResolutionError("position is malformed")
        kind, azimuth = position.get("kind"), position.get("azimuth")
        if not isinstance(kind, str) or isinstance(azimuth, bool): raise ScheduleResolutionError("position lacks kind or numeric azimuth")
        azimuth = float(azimuth); key = (kind, azimuth)
        if key not in cache:
            target, applied = self.preference.apply(azimuth); result = resolve(model, target)
            framing = self.framing.get(kind)
            cache[key] = ResolvedPtzTarget(kind, azimuth, result["resolved_pan"], result["raw_resolved_pan"], result["pan_wrapped"], int(model["version"]), model.get("fit_at"), framing.tilt, framing.zoom, target, applied)
        return cache[key]
    def _validate(self, segments: list[dict[str, Any]], period: float) -> list[str]:
        errors: list[str] = []
        if period <= 0: return ["Calibration model has invalid pan period"]
        for index, segment in enumerate(segments):
            start, end = segment["start_ptz_target"], segment["end_ptz_target"]
            if segment["type"] == "capture" and segment["start_astronomical_position"] == segment["end_astronomical_position"] and not _equivalent(start["pan"], end["pan"], period): errors.append(f"capture {segment['id']} has discontinuous PTZ targets")
            if segment["type"] == "capture" and (start["tilt"], start["zoom"]) != (end["tilt"], end["zoom"]): errors.append(f"capture {segment['id']} has discontinuous framing")
            if index and not _equivalent(segments[index - 1]["end_ptz_target"]["pan"], start["pan"], period): errors.append(f"segments {segments[index - 1]['id']} and {segment['id']} are PTZ-discontinuous")
        return errors
