"""Explicit, one-shot application of a current planned pan target."""
from __future__ import annotations
from datetime import datetime
from typing import Any, Callable, Protocol
from ..config import Config
from .calibration import CalibrationService
from .circular_pan import shortest_circular_delta
from .current_schedule import CurrentScheduleService
from .models import Position
from .move_wait import wait_for_completion
from .astro_targeting import AstroTargetAzimuthPreference

class ApplyCurrentError(ValueError): pass


class MoveVerificationError(ApplyCurrentError):
    def __init__(self, message: str, move_result: dict[str, Any]) -> None:
        super().__init__(message)
        self.move_result = move_result


class PtzAdapter(Protocol):
    def position(self) -> Position: ...
    def capabilities(self) -> Any: ...
    def send_absolute_move(self, pan: float, tilt: float, zoom: float | None = None) -> None: ...

class ApplyCurrentService:
    def __init__(self, config: Config, calibration: CalibrationService, adapter: PtzAdapter, *, clock: Callable[[], float] | None = None, sleeper: Callable[[float], None] | None = None) -> None:
        self.config, self.calibration, self.adapter = config, calibration, adapter
        self.clock, self.sleeper = clock, sleeper
    def apply(self, schedule: dict[str, Any], at: datetime, move: bool = False, no_wait: bool = False, axes: str = "pan") -> dict[str, Any]:
        preference = AstroTargetAzimuthPreference(self.config.astro_target_azimuth_min_degrees, self.config.astro_target_azimuth_max_degrees)
        plan = CurrentScheduleService(self.calibration, self.config.ptz_framing, preference).get_desired_ptz_state(schedule, at)
        if not plan["active"]:
            if move: raise ApplyCurrentError("No active schedule segment; refusing to move")
            return {"moved": False, "camera_queried": False, "plan": plan}
        desired = plan["desired_ptz_target"]; desired_pan = float(desired["pan"])
        model = self.calibration.list().get("model", {}); period = float(model.get("pan_period", 0)); slope = float(model.get("slope", 0)); pan_range = model.get("pan_range", {})
        try: minimum, maximum = float(pan_range["minimum"]), float(pan_range["maximum"])
        except (KeyError, TypeError, ValueError): raise ApplyCurrentError("Calibration model lacks usable pan range")
        if period <= 0 or abs(slope) < 1e-12: raise ApplyCurrentError("Calibration model lacks usable pan period or slope")
        actual = self.adapter.position()
        if actual.pan is None: raise ApplyCurrentError("Camera did not report current pan")
        result = {"moved": False, "camera_queried": True, "plan": plan, "desired_pan": desired_pan, "desired_tilt": desired.get("tilt"), "desired_zoom": desired.get("zoom"), "actual_pan": actual.pan, "actual_tilt": actual.tilt, "actual_zoom": actual.zoom, "initial_actual_pan": actual.pan, "error": self._error(actual.pan, desired_pan, minimum, maximum, slope)}
        if axes not in ("pan", "all"): raise ApplyCurrentError("axes must be pan or all")
        if not move: return result
        caps = self.adapter.capabilities()
        if not getattr(caps, "pan", None) or not caps.pan.contains(desired_pan): raise ApplyCurrentError("Desired pan is outside camera-reported range")
        if actual.tilt is None: raise ApplyCurrentError("Camera did not report current tilt; refusing pan-only move")
        tilt, zoom = (actual.tilt, actual.zoom) if axes == "pan" else (desired.get("tilt"), desired.get("zoom"))
        if tilt is None or zoom is None: raise ApplyCurrentError("Planned tilt and zoom are required for all-axis move")
        for name, value in (("tilt", tilt), ("zoom", zoom)):
            space = getattr(caps, name, None)
            if space is None or not space.contains(float(value)): raise ApplyCurrentError(f"Commanded {name} is outside camera-reported range")
        commanded = {"pan": desired_pan, "tilt": tilt, "zoom": zoom}
        self.adapter.send_absolute_move(desired_pan, tilt, zoom)
        result.update({"moved": True, "axes": axes, "requested_pan": desired_pan, "requested_target": commanded, "commanded_target": commanded, "sent_tilt": tilt, "sent_zoom": zoom})
        if no_wait:
            result.update({"waited_for_completion": False, "verification_performed": False, "within_tolerance": None})
            return result
        def error_for(position: Position) -> dict[str, Any]:
            if position.pan is None: raise ApplyCurrentError("Camera did not report pan after move")
            pan = self._error(position.pan, desired_pan, minimum, maximum, slope); pan["within_tolerance"] = pan["absolute_degrees"] <= self.config.ptz_move_tolerance_degrees
            tilt_error = self._linear_error(position.tilt, float(tilt), self.config.ptz_tilt_move_tolerance)
            zoom_error = self._linear_error(position.zoom, float(zoom), self.config.ptz_zoom_move_tolerance)
            return {"pan": pan, "tilt": tilt_error, "zoom": zoom_error, "within_tolerance": bool(pan["within_tolerance"]) and (axes == "pan" or (tilt_error["within_tolerance"] and zoom_error["within_tolerance"]))}
        options: dict[str, Any] = {}
        if self.clock is not None: options["clock"] = self.clock
        if self.sleeper is not None: options["sleeper"] = self.sleeper
        waited = wait_for_completion(self.adapter, error_for=error_for, timeout_seconds=self.config.ptz_move_wait_timeout_seconds, poll_interval_seconds=self.config.ptz_move_poll_interval_seconds, **options)
        result.update({
            "waited_for_completion": True,
            "verification_performed": True,
            "within_tolerance": waited.within_tolerance,
            "move_wait": waited.as_dict(),
        })
        if waited.position is None or waited.error is None:
            detail = f": {waited.last_read_error}" if waited.last_read_error else ""
            raise MoveVerificationError(f"Unable to verify camera position after move{detail}", result)

        result.update({
            "post_move_pan": waited.position.pan,
            "final_pan": waited.position.pan,
            "post_move_error": waited.error["pan"],
            "final_error": waited.error,
        })
        if not waited.within_tolerance:
            result.update({"final_tilt": waited.position.tilt, "final_zoom": waited.position.zoom})
        return result
    @staticmethod
    def _error(actual: float, desired: float, minimum: float, maximum: float, slope: float) -> dict[str, float | bool]:
        period = maximum - minimum; delta = shortest_circular_delta(actual, desired, minimum, maximum)
        return {"signed_pan": delta, "absolute_pan": abs(delta), "absolute_degrees": abs(delta / slope), "crosses_seam": abs(desired - actual) > period / 2}
    @staticmethod
    def _linear_error(actual: float | None, desired: float, tolerance: float) -> dict[str, float | bool]:
        if actual is None: return {"signed": float("inf"), "absolute": float("inf"), "within_tolerance": False}
        delta = actual - desired; return {"signed": delta, "absolute": abs(delta), "within_tolerance": abs(delta) <= tolerance}
