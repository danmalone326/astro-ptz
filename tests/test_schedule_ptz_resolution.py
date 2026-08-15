from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.fitting import fit
from astro_ptz.ptz.schedule_resolution import SchedulePtzResolver, ScheduleResolutionError
from astro_ptz.ptz.circular_pan import shortest_circular_delta
from astro_ptz.schedule_service import ScheduleService

REAL = [(8, .801972210), (53, -.946416676), (105, -.658972204), (204, -.107722223), (320, .560361087), (353, .760999978)]
def points(): return [{"id": str(index), "azimuth_degrees": azimuth, "pan": pan} for index, (azimuth, pan) in enumerate(REAL)]

def prepared(config, days):
    schedule = ScheduleService(config)
    schedule.astronomy = type("Astronomy", (), {"initialize": lambda self: {"days": days, "last_refresh": "x", "last_successful_request_url": "x"}})()
    ok, state = schedule.build(); assert ok
    calibration = CalibrationService(config); calibration.store.write({"points": points(), "model": fit(points(), 4, 8)["model"]})
    return SchedulePtzResolver(calibration), state

def test_resolves_schedule_endpoints_moonrise_and_continuity(config, days):
    resolver, state = prepared(config, days); result = resolver.resolve(state)
    assert result["valid"] and result["segment_count"] == len(state["segments"])
    moon = next(segment for segment in result["segments"] if segment["purpose"] == "moonrise_capture_start_to_moonrise_capture_end")
    assert moon["start_ptz_target"]["source_kind"] == "moonrise"
    assert moon["start_ptz_target"]["pan"] == moon["end_ptz_target"]["pan"]
    assert all("raw_pan" in segment["start_ptz_target"] for segment in result["segments"])

def test_resolved_targets_use_per_kind_framing_without_camera_access(config, days):
    resolver, state = prepared(config, days)
    resolver = SchedulePtzResolver(resolver.calibration, {"sunrise": {"tilt": -.9, "zoom": .2}, "sunset": {"tilt": -.8, "zoom": .3}, "moonrise": {"tilt": -.7, "zoom": .6}})
    result = resolver.resolve(state); assert result["valid"]
    moon = next(segment for segment in result["segments"] if "moonrise_capture_start_to_moonrise_capture_end" == segment["purpose"])
    assert moon["start_ptz_target"]["tilt"] == -.7 and moon["end_ptz_target"]["zoom"] == .6

def test_resolve_segment_and_model_errors(config, days):
    resolver, state = prepared(config, days); segment_id = state["segments"][0]["id"]
    result = resolver.resolve(state, segment_id)
    assert result["valid"] and result["segment_count"] == 1
    try: resolver.resolve(state, "missing")
    except ScheduleResolutionError: pass
    else: assert False
    CalibrationService(config).store.write({"model": {"type": "linear-circular-azimuth", "version": 1, "valid": True}})
    invalid = resolver.resolve(state)
    assert not invalid["valid"] and "obsolete" in invalid["errors"][0]

def test_malformed_position_is_not_silently_skipped(config, days):
    resolver, state = prepared(config, days); state["segments"][0]["start_position"] = {"kind": "sunrise"}
    result = resolver.resolve(state)
    assert not result["valid"] and result["errors"]

def test_moonrise_and_cross_midnight_transition_legs_choose_independent_shortest_paths(config, days):
    resolver, state = prepared(config, days); result = resolver.resolve(state)
    transitions = [segment for segment in result["segments"] if segment["type"] == "transition"]
    moon_legs = [segment for segment in transitions if "moonrise" in segment["purpose"]]
    overnight = next(segment for segment in transitions if "evening_blue_end_to_morning_blue_begin" == segment["purpose"])
    for segment in moon_legs + [overnight]:
        delta = shortest_circular_delta(segment["start_ptz_target"]["pan"], segment["end_ptz_target"]["pan"], -1, 1)
        assert abs(delta) <= 1
    assert len(moon_legs) == 2
