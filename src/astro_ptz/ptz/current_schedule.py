"""Pure read-only planning of the desired calibrated PTZ endpoint state at a time."""
from __future__ import annotations
from datetime import datetime
from typing import Any
from .calibration import CalibrationService
from .circular_pan import interpolate_circular_pan
from .schedule_resolution import SchedulePtzResolver, ScheduleResolutionError
from .astro_targeting import AstroTargetAzimuthPreference

class CurrentScheduleError(ValueError): pass

def epoch_milliseconds(at: datetime) -> int:
    if at.tzinfo is None or at.utcoffset() is None: raise CurrentScheduleError("Evaluation timestamp must include a timezone offset")
    return int(at.timestamp() * 1000)

def select_active_segment(segments: list[dict[str, Any]], now_ms: int) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if not isinstance(segments, list) or not segments: raise CurrentScheduleError("Stored schedule has no segments")
    previous_end: int | None = None
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict): raise CurrentScheduleError(f"Schedule segment {index} is malformed")
        try: start, end = int(segment["start_timestamp"]), int(segment["end_timestamp"])
        except (KeyError, TypeError, ValueError): raise CurrentScheduleError(f"Schedule segment {index} has invalid timestamps")
        if end <= start: raise CurrentScheduleError(f"Schedule segment {segment.get('id', index)} has non-positive duration")
        if previous_end is not None and start != previous_end: raise CurrentScheduleError("Stored schedule has a gap, overlap, or is not chronologically continuous")
        previous_end = end
        if start <= now_ms < end: return segment, {"start_timestamp": start, "end_timestamp": end}
    first, last = segments[0], segments[-1]
    if now_ms < int(first["start_timestamp"]): return None, {"schedule_begins": first.get("start_time")}
    return None, {"schedule_ended": last.get("end_time")}

class CurrentScheduleService:
    def __init__(self, calibration: CalibrationService, framing: dict[str, Any] | None = None, preference: AstroTargetAzimuthPreference | None = None) -> None: self.calibration, self.framing, self.preference = calibration, framing, preference
    def get_desired_ptz_state(self, schedule: dict[str, Any], at: datetime) -> dict[str, Any]:
        now_ms = epoch_milliseconds(at); active, interval = select_active_segment(schedule.get("segments"), now_ms)
        result: dict[str, Any] = {"evaluation_time": at.isoformat(timespec="seconds"), "evaluation_timestamp": now_ms, "active": active is not None}
        if active is None: result.update(interval); return result
        full = SchedulePtzResolver(self.calibration, self.framing, self.preference).resolve(schedule)
        if not full["valid"]: raise CurrentScheduleError("Schedule PTZ resolution failed: " + "; ".join(full["errors"]))
        target_segment = next((segment for segment in full["segments"] if segment["id"] == active.get("id")), None)
        if target_segment is None: raise CurrentScheduleError("Active segment was not resolved")
        start_ms, end_ms = interval["start_timestamp"], interval["end_timestamp"]; duration = end_ms - start_ms; progress = (now_ms - start_ms) / duration
        if not 0 <= progress < 1: raise CurrentScheduleError("Active segment progress is out of bounds")
        model = self.calibration.list().get("model", {})
        try: pan_range = model["pan_range"]; minimum, maximum = float(pan_range["minimum"]), float(pan_range["maximum"])
        except (KeyError, TypeError, ValueError): raise CurrentScheduleError("Calibration model has no valid pan range")
        start_target, end_target = target_segment["start_ptz_target"], target_segment["end_ptz_target"]
        if active.get("type") == "capture":
            if abs(float(start_target["pan"]) - float(end_target["pan"])) > 1e-9 or (start_target["tilt"], start_target["zoom"]) != (end_target["tilt"], end_target["zoom"]): raise CurrentScheduleError("Capture segment has inconsistent PTZ targets")
            desired = {**start_target, "source_kind": "capture", "raw_pan": start_target["raw_pan"], "pan": start_target["pan"], "pan_wrapped": start_target["pan_wrapped"]}
        elif active.get("type") == "transition":
            path = interpolate_circular_pan(float(start_target["pan"]), float(end_target["pan"]), progress, minimum, maximum)
            desired = {"source_kind": "interpolated_transition", "source_azimuth_degrees": None, "raw_pan": path["raw_pan"], "pan": path["pan"], "pan_wrapped": path["pan_wrapped"], "tilt": float(start_target["tilt"]) + progress * (float(end_target["tilt"]) - float(start_target["tilt"])), "zoom": float(start_target["zoom"]) + progress * (float(end_target["zoom"]) - float(start_target["zoom"])), "calibration_model_version": model.get("version"), "calibration_fit_at": model.get("fit_at")}
        else: raise CurrentScheduleError(f"Active segment has unsupported type: {active.get('type')}")
        result.update({"segment_id": active.get("id"), "segment_type": active.get("type"), "purpose": active.get("purpose"), "segment_start_time": active.get("start_time"), "segment_end_time": active.get("end_time"), "duration_seconds": duration / 1000, "elapsed_seconds": (now_ms - start_ms) / 1000, "remaining_seconds": (end_ms - now_ms) / 1000, "progress_fraction": progress, "progress_percent": progress * 100, "start_astronomical_position": active.get("start_position"), "end_astronomical_position": active.get("end_position"), "start_ptz_target": start_target, "end_ptz_target": end_target, "desired_ptz_target": desired, "calibration_model": full["calibration_model"]})
        if active.get("type") == "transition": result["transition_path"] = {"start_pan": start_target["pan"], "end_pan": end_target["pan"], "signed_delta": path["signed_delta"], "pan_period": path["pan_period"], "crosses_seam": path["crosses_seam"]}
        return result
