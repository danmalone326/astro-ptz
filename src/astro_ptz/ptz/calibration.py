"""Locked, atomic storage for observed azimuth-to-camera-coordinate points."""
from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any
from ..config import Config
from ..state import JsonStateStore
from ..time_utils import local_iso
from .models import Position
from .fitting import FitError, fit, resolve

class CalibrationService:
    def __init__(self, config: Config) -> None: self.store = JsonStateStore(config.calibration_state_path, config.lock_timeout_seconds)
    def list(self) -> dict[str, Any]:
        state = self.store.read({"points": []}); state.setdefault("points", []); return state
    def add(self, azimuth: float, position: Position, note: str | None = None, method: str | None = None) -> dict[str, Any]:
        if not 0 <= azimuth <= 360: raise ValueError("Azimuth must be between 0 and 360 degrees")
        if position.pan is None: raise ValueError("Camera did not report a pan coordinate")
        with self.store.locked():
            state = self.store.read_unlocked({"points": []}); state.setdefault("points", [])
            point = {"id": str(uuid4()), "recorded_at": local_iso(datetime.now(timezone.utc)), "azimuth_degrees": azimuth, "pan": position.pan, "tilt": position.tilt, "zoom": position.zoom, "note": note, "method": method or "onvif-current-position"}
            state["points"].append(point); self.store.write_unlocked(state); return point
    def remove(self, point_id: str) -> bool:
        with self.store.locked():
            state = self.store.read_unlocked({"points": []}); points = state.get("points", [])
            kept = [point for point in points if point.get("id") != point_id]
            if len(kept) == len(points): return False
            state["points"] = kept; self.store.write_unlocked(state); return True
    def fit(self, warning_degrees: float, max_rms_degrees: float, pan_minimum: float | None = None, pan_maximum: float | None = None, pan_is_circular: bool = False) -> tuple[bool, dict[str, Any]]:
        if pan_minimum is None or pan_maximum is None or pan_minimum >= pan_maximum:
            raise FitError("A camera-reported pan range is required to fit calibration")
        with self.store.locked():
            state = self.store.read_unlocked({"points": []}); state.setdefault("points", [])
            previous = state.get("model")
            try:
                result = fit(state["points"], warning_degrees, max_rms_degrees)
            except FitError as exc:
                state["last_fit"] = {"valid": False, "error": str(exc)}; self.store.write_unlocked(state); return False, state
            result["model"]["pan_range"] = {"minimum": pan_minimum, "maximum": pan_maximum}
            result["model"]["pan_is_circular"] = pan_is_circular
            state["last_fit"] = result
            if result["model"]["valid"]: state["model"] = result["model"]
            elif previous is not None: state["model"] = previous
            self.store.write_unlocked(state); return result["model"]["valid"], state
    def resolve(self, azimuth: float, pan_minimum: float | None = None, pan_maximum: float | None = None) -> dict[str, Any]:
        state = self.list(); model = state.get("model")
        if not isinstance(model, dict): raise FitError("No persisted calibration model; run ptz calibration-fit first")
        # Backward-compatible bounds reconstruction for models saved before v1 added them.
        if "unwrapped_min_degrees" not in model or "unwrapped_max_degrees" not in model:
            diagnostics = state.get("last_fit", {}).get("points", [])
            values = [point.get("unwrapped_azimuth_degrees") for point in diagnostics if isinstance(point.get("unwrapped_azimuth_degrees"), (int, float))]
            if values: model = {**model, "unwrapped_min_degrees": min(values), "unwrapped_max_degrees": max(values)}
        stored_range = model.get("pan_range")
        if isinstance(stored_range, dict):
            pan_minimum, pan_maximum = stored_range.get("minimum"), stored_range.get("maximum")
        if pan_minimum is None or pan_maximum is None:
            raise FitError("Saved calibration model has no camera pan range; run ptz calibration-fit again")
        return resolve(model, azimuth, pan_minimum, pan_maximum)
