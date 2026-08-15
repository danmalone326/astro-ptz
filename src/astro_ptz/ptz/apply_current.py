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

class ApplyCurrentError(ValueError): pass
class PtzAdapter(Protocol):
    def position(self) -> Position: ...
    def capabilities(self) -> Any: ...
    def send_absolute_move(self, pan: float, tilt: float, zoom: float | None = None) -> None: ...

class ApplyCurrentService:
    def __init__(self, config: Config, calibration: CalibrationService, adapter: PtzAdapter, *, clock: Callable[[], float] | None = None, sleeper: Callable[[float], None] | None = None) -> None:
        self.config, self.calibration, self.adapter = config, calibration, adapter
        self.clock, self.sleeper = clock, sleeper
    def apply(self, schedule: dict[str, Any], at: datetime, move: bool = False, no_wait: bool = False) -> dict[str, Any]:
        plan = CurrentScheduleService(self.calibration).get_desired_ptz_state(schedule, at)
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
        result = {"moved": False, "camera_queried": True, "plan": plan, "desired_pan": desired_pan, "actual_pan": actual.pan, "initial_actual_pan": actual.pan, "error": self._error(actual.pan, desired_pan, minimum, maximum, slope)}
        if not move: return result
        caps = self.adapter.capabilities()
        if not getattr(caps, "pan", None) or not caps.pan.contains(desired_pan): raise ApplyCurrentError("Desired pan is outside camera-reported range")
        if actual.tilt is None: raise ApplyCurrentError("Camera did not report current tilt; refusing pan-only move")
        self.adapter.send_absolute_move(desired_pan, actual.tilt, actual.zoom)
        result.update({"moved": True, "requested_pan": desired_pan})
        if no_wait:
            result.update({"waited_for_completion": False, "verification_performed": False, "within_tolerance": None})
            return result
        def error_for(pan: float) -> dict[str, float | bool]:
            error = self._error(pan, desired_pan, minimum, maximum, slope)
            error["within_tolerance"] = error["absolute_degrees"] <= self.config.ptz_move_tolerance_degrees
            return error
        options: dict[str, Any] = {}
        if self.clock is not None: options["clock"] = self.clock
        if self.sleeper is not None: options["sleeper"] = self.sleeper
        waited = wait_for_completion(self.adapter, desired_pan=desired_pan, error_for=error_for, timeout_seconds=self.config.ptz_move_wait_timeout_seconds, poll_interval_seconds=self.config.ptz_move_poll_interval_seconds, **options)
        if waited.position is None or waited.error is None:
            detail = f": {waited.last_read_error}" if waited.last_read_error else ""
            raise ApplyCurrentError(f"Unable to verify camera position after move{detail}")
        result.update({
            "waited_for_completion": True,
            "verification_performed": True,
            "within_tolerance": waited.within_tolerance,
            "post_move_pan": waited.position.pan,
            "final_pan": waited.position.pan,
            "post_move_error": waited.error,
            "final_error": waited.error,
            "move_wait": waited.as_dict(),
        })
        return result
    @staticmethod
    def _error(actual: float, desired: float, minimum: float, maximum: float, slope: float) -> dict[str, float | bool]:
        period = maximum - minimum; delta = shortest_circular_delta(actual, desired, minimum, maximum)
        return {"signed_pan": delta, "absolute_pan": abs(delta), "absolute_degrees": abs(delta / slope), "crosses_seam": abs(desired - actual) > period / 2}
