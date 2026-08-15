"""Pure linear regression with circular ONVIF-pan unwrapping."""
from __future__ import annotations
from datetime import datetime, timezone
from math import sqrt
from typing import Any
from ..time_utils import local_iso

class FitError(ValueError): pass
def normalize(azimuth: float) -> float: return azimuth % 360.0
def circular_wrap(value: float, minimum: float, maximum: float) -> float:
    width = maximum - minimum
    if width <= 0: raise FitError("Camera-reported pan range is invalid")
    return ((value - minimum) % width) + minimum
def circular_difference(observed: float, predicted: float, period: float) -> float:
    return ((observed - predicted + period / 2) % period) - period / 2
def _unwrap_pans(points: list[dict[str, Any]], period: float) -> list[tuple[dict[str, Any], float]]:
    values: list[tuple[dict[str, Any], float]] = []; previous: float | None = None
    for point in points:
        raw = float(point["pan"]); unwrapped = raw if previous is None else raw + round((previous - raw) / period) * period
        values.append((point, unwrapped)); previous = unwrapped
    return values
def _regression(values: list[tuple[dict[str, Any], float]]) -> tuple[float, float]:
    count = len(values); mean_x = sum(float(point["azimuth_degrees"]) for point, _ in values) / count; mean_y = sum(pan for _, pan in values) / count
    denominator = sum((float(point["azimuth_degrees"]) - mean_x) ** 2 for point, _ in values)
    if denominator < 1e-9: raise FitError("Calibration points do not contain distinct azimuths")
    slope = sum((float(point["azimuth_degrees"]) - mean_x) * (pan - mean_y) for point, pan in values) / denominator
    if abs(slope) < 1e-9: raise FitError("Fitted calibration slope is too close to zero")
    return slope, mean_y - slope * mean_x
def fit(points: list[dict[str, Any]], warning_degrees: float, max_rms_degrees: float, pan_minimum: float = -1.0, pan_maximum: float = 1.0) -> dict[str, Any]:
    period = pan_maximum - pan_minimum
    if period <= 0: raise FitError("Camera-reported pan range is invalid")
    usable: list[dict[str, Any]] = []
    for point in points:
        try: usable.append({**point, "azimuth_degrees": normalize(float(point["azimuth_degrees"])), "pan": float(point["pan"])})
        except (KeyError, TypeError, ValueError): raise FitError("Calibration point has invalid azimuth or pan")
    if len(usable) < 2: raise FitError("At least two calibration points are required")
    values = _unwrap_pans(sorted(usable, key=lambda point: point["azimuth_degrees"]), period)
    slope, intercept = _regression(values); diagnostics = []
    for point, unwrapped_pan in values:
        predicted_raw = slope * point["azimuth_degrees"] + intercept; residual_pan = circular_difference(float(point["pan"]), predicted_raw, period); residual_degrees = residual_pan / slope
        diagnostics.append({"id": point.get("id"), "azimuth_degrees": point["azimuth_degrees"], "observed_pan": point["pan"], "unwrapped_observed_pan": unwrapped_pan, "predicted_raw_pan": predicted_raw, "predicted_pan": circular_wrap(predicted_raw, pan_minimum, pan_maximum), "residual_pan": residual_pan, "residual_degrees": residual_degrees, "warning": abs(residual_degrees) > warning_degrees})
    rms = sqrt(sum(item["residual_degrees"] ** 2 for item in diagnostics) / len(diagnostics)); maximum = max(abs(item["residual_degrees"]) for item in diagnostics)
    model = {"type": "linear-circular-pan", "version": 2, "slope": slope, "intercept": intercept, "pan_range": {"minimum": pan_minimum, "maximum": pan_maximum}, "pan_period": period, "pan_unwrap_method": "sorted-azimuth-nearest-continuation", "point_count": len(diagnostics), "rms_residual_degrees": rms, "max_abs_residual_degrees": maximum, "fit_at": local_iso(datetime.now(timezone.utc)), "valid": rms <= max_rms_degrees, "outlier_count": sum(item["warning"] for item in diagnostics), "outlier_warning_degrees": warning_degrees, "max_rms_error_degrees": max_rms_degrees}
    return {"model": model, "points": diagnostics}
def resolve(model: dict[str, Any], azimuth: float) -> dict[str, Any]:
    if model.get("type") != "linear-circular-pan" or model.get("version") != 2: raise FitError("Saved calibration model uses an obsolete representation; run ptz calibration-fit again")
    if not model.get("valid"): raise FitError("No valid persisted calibration model")
    try: minimum, maximum = float(model["pan_range"]["minimum"]), float(model["pan_range"]["maximum"])
    except (KeyError, TypeError, ValueError): raise FitError("Saved calibration model has no valid camera pan range")
    normalized = normalize(float(azimuth)); raw_pan = float(model["slope"]) * normalized + float(model["intercept"]); pan = circular_wrap(raw_pan, minimum, maximum)
    return {"requested_azimuth_degrees": azimuth, "normalized_azimuth_degrees": normalized, "raw_resolved_pan": raw_pan, "resolved_pan": pan, "pan_wrapped": pan != raw_pan, "model_slope": model["slope"], "model_intercept": model["intercept"], "rms_residual_degrees": model["rms_residual_degrees"], "max_abs_residual_degrees": model["max_abs_residual_degrees"]}
