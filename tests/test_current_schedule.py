from datetime import datetime
import pytest
from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.current_schedule import CurrentScheduleError, CurrentScheduleService, select_active_segment
from astro_ptz.ptz.fitting import fit
from astro_ptz.ptz.astro_targeting import AstroTargetAzimuthPreference

REAL = [(8, .801972210), (53, -.946416676), (105, -.658972204), (204, -.107722223), (320, .560361087), (353, .760999978)]
def model(): return fit([{"id": str(i), "azimuth_degrees": a, "pan": p} for i, (a, p) in enumerate(REAL)], 4, 8)["model"]
def schedule():
    return {"segments": [
        {"id":"capture","type":"capture","purpose":"hold","start_time":"2026-08-14T12:00:00-07:00","end_time":"2026-08-14T12:10:00-07:00","start_timestamp":1786734000000,"end_timestamp":1786734600000,"start_position":{"kind":"sunrise","azimuth":40},"end_position":{"kind":"sunrise","azimuth":40}},
        {"id":"seam","type":"transition","purpose":"move","start_time":"2026-08-14T12:10:00-07:00","end_time":"2026-08-14T12:20:00-07:00","start_timestamp":1786734600000,"end_timestamp":1786735200000,"start_position":{"kind":"sunrise","azimuth":40},"end_position":{"kind":"sunset","azimuth":50}}
    ]}
def service(config):
    calibration = CalibrationService(config); calibration.store.write({"model": model(), "points": []}); return CurrentScheduleService(calibration)
def at(ms): return datetime.fromtimestamp(ms / 1000).astimezone()

def test_half_open_selection_and_outside_schedule():
    data = schedule(); first = data["segments"][0]; second = data["segments"][1]
    assert select_active_segment(data["segments"], first["start_timestamp"])[0]["id"] == "capture"
    assert select_active_segment(data["segments"], first["end_timestamp"])[0]["id"] == "seam"
    assert select_active_segment(data["segments"], first["start_timestamp"] - 1)[0] is None
    assert select_active_segment(data["segments"], second["end_timestamp"])[0] is None

def test_capture_and_transition_current_targets(config):
    data = schedule(); current = service(config)
    capture = current.get_desired_ptz_state(data, at(1786734300000))
    assert capture["active"] and capture["segment_type"] == "capture" and capture["progress_fraction"] == .5
    assert capture["desired_ptz_target"]["pan"] == capture["start_ptz_target"]["pan"]
    transition = current.get_desired_ptz_state(data, at(1786734900000))
    assert transition["segment_type"] == "transition" and transition["progress_fraction"] == .5
    assert transition["desired_ptz_target"]["raw_pan"] == pytest.approx((transition["start_ptz_target"]["raw_pan"] + transition["end_ptz_target"]["raw_pan"]) / 2)
    assert transition["desired_ptz_target"]["pan_wrapped"]

def test_framing_is_fixed_for_capture_and_linear_for_transition(config):
    calibration = CalibrationService(config); calibration.store.write({"model": model(), "points": []})
    current = CurrentScheduleService(calibration, {"sunrise": {"tilt": -.9, "zoom": .2}, "sunset": {"tilt": -.7, "zoom": .6}, "moonrise": {"tilt": -.8, "zoom": .5}})
    capture = current.get_desired_ptz_state(schedule(), at(1786734300000)); transition = current.get_desired_ptz_state(schedule(), at(1786734900000))
    assert (capture["desired_ptz_target"]["tilt"], capture["desired_ptz_target"]["zoom"]) == (-.9, .2)
    assert transition["desired_ptz_target"]["tilt"] == pytest.approx(-.8)
    assert transition["desired_ptz_target"]["zoom"] == pytest.approx(.4)

def test_current_planner_inherits_configured_astro_targeting_preference(config):
    calibration = CalibrationService(config); calibration.store.write({"model": model(), "points": []})
    data = schedule(); data["segments"][1]["end_position"]["azimuth"] = 287.52
    current = CurrentScheduleService(calibration, preference=AstroTargetAzimuthPreference(0, 215))
    result = current.get_desired_ptz_state(data, at(1786734900000))
    end = result["end_ptz_target"]
    assert end["source_azimuth_degrees"] == 287.52 and end["target_azimuth_degrees"] == 215 and end["azimuth_preference_applied"]

def test_invalid_schedule_and_naive_time_rejected(config):
    with pytest.raises(CurrentScheduleError): select_active_segment([{ "id":"bad", "start_timestamp":2, "end_timestamp":2}], 2)
    with pytest.raises(CurrentScheduleError): service(config).get_desired_ptz_state(schedule(), datetime(2026, 8, 14, 12))
