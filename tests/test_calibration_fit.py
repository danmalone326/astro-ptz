import pytest
from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.fitting import FitError, fit, resolve
from astro_ptz.ptz.models import Position

def points(values): return [{"id": str(index), "azimuth_degrees": azimuth, "pan": pan} for index, (azimuth, pan) in enumerate(values)]
REAL = [(8, .801972210), (53, -.946416676), (105, -.658972204), (204, -.107722223), (320, .560361087), (353, .760999978)]

def test_real_points_fit_with_pan_unwrap_and_no_azimuth_seam():
    result = fit(points(list(reversed(REAL))), 4, 8); model = result["model"]
    assert model["type"] == "linear-circular-pan" and model["version"] == 2 and model["valid"]
    eight = next(point for point in result["points"] if point["azimuth_degrees"] == 8)
    assert eight["unwrapped_observed_pan"] == pytest.approx(.801972210)
    fifty_three = next(point for point in result["points"] if point["azimuth_degrees"] == 53)
    assert fifty_three["unwrapped_observed_pan"] == pytest.approx(1.053583324)
    assert model["slope"] == pytest.approx(.0056651103) and model["intercept"] == pytest.approx(.7502520159)
    assert "unwrapped_azimuth_degrees" not in eight

def test_resolver_normalizes_azimuth_and_wraps_pan():
    model = fit(points(REAL), 4, 8)["model"]; results = {value: resolve(model, value) for value in (359, 0, 5, 20, 40, 50, 53, 365, -1)}
    assert results[359]["normalized_azimuth_degrees"] == 359 and results[0]["normalized_azimuth_degrees"] == 0
    assert results[5]["normalized_azimuth_degrees"] == results[365]["normalized_azimuth_degrees"] == 5 and results[-1]["normalized_azimuth_degrees"] == 359
    assert all("unwrapped_azimuth_degrees" not in result for result in results.values())
    assert results[50]["pan_wrapped"] and -1 <= results[50]["resolved_pan"] <= 1

def test_circular_residual_is_shortest_difference():
    result = fit(points(REAL), 4, 8)
    assert max(abs(point["residual_pan"]) for point in result["points"]) < .05 and result["model"]["rms_residual_degrees"] < 8

def test_insufficient_zero_slope_and_old_model_rejected():
    with pytest.raises(FitError): fit(points([(1, .2)]), 4, 8)
    with pytest.raises(FitError): fit(points([(1, .2), (2, .2)]), 4, 8)
    with pytest.raises(FitError, match="obsolete"): resolve({"type": "linear-circular-azimuth", "version": 1, "valid": True}, 1)

def test_failed_refit_retains_valid_persisted_model(config):
    service = CalibrationService(config)
    for azimuth, pan in REAL: service.add(azimuth, Position(pan))
    ok, state = service.fit(4, 8, -1, 1); previous = state["model"]
    service.add(270, Position(100)); ok, state = service.fit(4, .1, -1, 1)
    assert not ok and state["model"] == previous and state["last_fit"]["model"]["valid"] is False
    assert service.resolve(45)["normalized_azimuth_degrees"] == 45

def test_fit_requires_range_and_persists_model(config):
    service = CalibrationService(config); service.add(0, Position(0)); service.add(90, Position(.9))
    with pytest.raises(FitError, match="pan range"): service.fit(4, 8)
    ok, state = service.fit(4, 8, -1, 1)
    assert ok and state["model"]["pan_range"] == {"minimum": -1, "maximum": 1}

def test_persisted_resolver_is_pure_and_does_not_need_onvif(config):
    service = CalibrationService(config)
    for azimuth, pan in REAL: service.add(azimuth, Position(pan))
    ok, _ = service.fit(4, 8, -1, 1)
    assert ok and service.resolve(365)["normalized_azimuth_degrees"] == 5
