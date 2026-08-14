import pytest
from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.fitting import FitError, fit, resolve
from astro_ptz.ptz.models import Position

def points(values): return [{"id": str(index), "azimuth_degrees": azimuth, "pan": pan} for index, (azimuth, pan) in enumerate(values)]

def test_fits_north_crossing_realistic_regression():
    result = fit(points([(53, -.946416676), (105, -.658972204), (204, -.107722223), (320, .560361087), (353, .760999978), (8, .801972210)]), 4, 8)
    model = result["model"]
    assert model["valid"] and model["unwrap_start_degrees"] == 53
    eight = next(point for point in result["points"] if point["azimuth_degrees"] == 8)
    assert eight["unwrapped_azimuth_degrees"] == 368

def test_order_duplicate_and_resolver_behavior():
    result = fit(points([(270, 2.7), (0, 0), (90, .9), (359, 3.59), (0, 0)]), 4, 8)
    assert result["model"]["valid"]
    assert resolve(result["model"], 360)["normalized_azimuth_degrees"] == 0
    assert resolve(result["model"], -1)["normalized_azimuth_degrees"] == 359

def test_resolver_chooses_nearest_fitted_unwrap_branch():
    result = fit(points([(53, -.946), (204, -.108), (320, .560), (353, .761), (8, .802)]), 4, 8)
    assert resolve(result["model"], 40)["unwrapped_azimuth_degrees"] == 40
    assert resolve(result["model"], 0)["unwrapped_azimuth_degrees"] == 360

def test_insufficient_or_zero_slope_rejected():
    with pytest.raises(FitError): fit(points([(1, .2)]), 4, 8)
    with pytest.raises(FitError): fit(points([(1, .2), (2, .2)]), 4, 8)

def test_outlier_stats_and_range_rejection():
    result = fit(points([(0, 0), (90, .9), (180, 1.8), (270, 10)]), 1, 100)
    assert result["model"]["outlier_count"] and result["model"]["max_abs_residual_degrees"] >= result["model"]["rms_residual_degrees"]
    with pytest.raises(FitError, match="outside"): resolve(result["model"], 270, -1, 1)

def test_failed_refit_retains_valid_persisted_model(config):
    service = CalibrationService(config)
    for azimuth, pan in [(0, 0), (90, .9), (180, 1.8)]: service.add(azimuth, Position(pan))
    ok, state = service.fit(4, 8, -10, 10); previous = state["model"]
    service.add(270, Position(100))
    ok, state = service.fit(4, .1, -10, 10)
    assert not ok and state["model"] == previous and state["last_fit"]["model"]["valid"] is False
    assert service.resolve(45)["resolved_pan"] == pytest.approx(.45)

def test_fit_requires_and_persists_camera_pan_range(config):
    service = CalibrationService(config)
    service.add(0, Position(0)); service.add(90, Position(.9))
    with pytest.raises(FitError, match="pan range"): service.fit(4, 8)
    ok, state = service.fit(4, 8, -1, 1)
    assert ok and state["model"]["pan_range"] == {"minimum": -1, "maximum": 1}
    assert service.resolve(45)["resolved_pan"] == pytest.approx(.45)

def test_circular_pan_wraps_instead_of_rejecting():
    model = fit(points([(53, -.946), (204, -.108), (320, .560), (353, .761), (8, .802)]), 4, 8)["model"]
    model.update({"pan_range": {"minimum": -1, "maximum": 1}, "pan_is_circular": True})
    resolved = resolve(model, 40, -1, 1)
    assert resolved["pan_wrapped"] and resolved["raw_resolved_pan"] < -1 and -1 <= resolved["resolved_pan"] <= 1
