"""Pure circular-azimuth linear regression for approximate calibration observations."""
from __future__ import annotations
from datetime import datetime, timezone
from math import sqrt
from typing import Any
from ..time_utils import local_iso

class FitError(ValueError): pass
def normalize(azimuth: float) -> float: return azimuth % 360.0
def _regression(values: list[tuple[dict[str, Any], float]]) -> tuple[float, float]:
    count = len(values); mean_x = sum(value for _, value in values) / count; mean_y = sum(float(point["pan"]) for point, _ in values) / count
    denominator = sum((value - mean_x) ** 2 for _, value in values)
    if denominator < 1e-9: raise FitError("Calibration points do not contain distinct azimuths")
    slope = sum((value - mean_x) * (float(point["pan"]) - mean_y) for point, value in values) / denominator
    if abs(slope) < 1e-9: raise FitError("Fitted calibration slope is too close to zero")
    return slope, mean_y - slope * mean_x

def fit(points: list[dict[str, Any]], warning_degrees: float, max_rms_degrees: float) -> dict[str, Any]:
    usable: list[dict[str, Any]] = []
    for point in points:
        try:
            azimuth, pan = float(point["azimuth_degrees"]), float(point["pan"])
            if not 0 <= azimuth <= 360: raise ValueError
            usable.append({**point, "azimuth_degrees": normalize(azimuth), "pan": pan})
        except (KeyError, TypeError, ValueError): raise FitError("Calibration point has invalid azimuth or pan")
    if len(usable) < 2: raise FitError("At least two calibration points are required")
    starts = sorted({point["azimuth_degrees"] for point in usable})
    candidates: list[tuple[float, float, float, list[tuple[dict[str, Any], float]]]] = []
    for start in starts:
        values = [(point, point["azimuth_degrees"] if point["azimuth_degrees"] >= start else point["azimuth_degrees"] + 360.0) for point in usable]
        try: slope, intercept = _regression(values)
        except FitError: continue
        squared = sum((float(point["pan"]) - (slope * unwrapped + intercept)) ** 2 for point, unwrapped in values)
        candidates.append((squared, slope, intercept, values))
    if not candidates: raise FitError("Cannot fit a usable circular calibration model")
    _, slope, intercept, values = min(candidates, key=lambda candidate: candidate[0])
    diagnostics = []
    for point, unwrapped in values:
        predicted = slope * unwrapped + intercept; residual_pan = float(point["pan"]) - predicted; residual_degrees = residual_pan / slope
        diagnostics.append({"id": point.get("id"), "azimuth_degrees": point["azimuth_degrees"], "unwrapped_azimuth_degrees": unwrapped, "observed_pan": point["pan"], "predicted_pan": predicted, "residual_pan": residual_pan, "residual_degrees": residual_degrees, "warning": abs(residual_degrees) > warning_degrees})
    rms = sqrt(sum(item["residual_degrees"] ** 2 for item in diagnostics) / len(diagnostics)); maximum = max(abs(item["residual_degrees"]) for item in diagnostics)
    start = min(item["unwrapped_azimuth_degrees"] for item in diagnostics)
    model = {"type": "linear-circular-azimuth", "version": 1, "slope": slope, "intercept": intercept, "unwrap_start_degrees": start % 360.0, "unwrapped_min_degrees": min(item["unwrapped_azimuth_degrees"] for item in diagnostics), "unwrapped_max_degrees": max(item["unwrapped_azimuth_degrees"] for item in diagnostics), "point_count": len(diagnostics), "rms_residual_degrees": rms, "max_abs_residual_degrees": maximum, "fit_at": local_iso(datetime.now(timezone.utc)), "valid": rms <= max_rms_degrees, "outlier_count": sum(item["warning"] for item in diagnostics), "outlier_warning_degrees": warning_degrees, "max_rms_error_degrees": max_rms_degrees}
    return {"model": model, "points": diagnostics}

def resolve(model: dict[str, Any], azimuth: float, pan_minimum: float | None = None, pan_maximum: float | None = None) -> dict[str, Any]:
    if not model.get("valid"): raise FitError("No valid persisted calibration model")
    normalized = normalize(float(azimuth)); start = float(model["unwrap_start_degrees"])
    lower, upper = float(model.get("unwrapped_min_degrees", start)), float(model.get("unwrapped_max_degrees", start + 360.0))
    equivalents = (normalized - 360.0, normalized, normalized + 360.0)
    def distance(value: float) -> float: return lower - value if value < lower else value - upper if value > upper else 0.0
    unwrapped = min(equivalents, key=distance)
    raw_pan = float(model["slope"]) * unwrapped + float(model["intercept"]); pan = raw_pan
    if pan_minimum is not None and not pan_minimum <= pan <= pan_maximum:
        if model.get("pan_is_circular"):
            width = pan_maximum - pan_minimum
            if width <= 0: raise FitError("Camera-reported pan range is invalid")
            pan = ((pan - pan_minimum) % width) + pan_minimum
        else: raise FitError("Resolved pan is outside the camera-reported pan range")
    return {"requested_azimuth_degrees": azimuth, "normalized_azimuth_degrees": normalized, "unwrapped_azimuth_degrees": unwrapped, "raw_resolved_pan": raw_pan, "resolved_pan": pan, "pan_wrapped": pan != raw_pan, "model_slope": model["slope"], "model_intercept": model["intercept"], "rms_residual_degrees": model["rms_residual_degrees"], "max_abs_residual_degrees": model["max_abs_residual_degrees"]}
