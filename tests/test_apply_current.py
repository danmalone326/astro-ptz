from dataclasses import replace
from datetime import datetime
import pytest

from astro_ptz.ptz.apply_current import ApplyCurrentError, ApplyCurrentService
from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.fitting import fit
from astro_ptz.ptz.models import Capabilities, Position, PtzStatus, Range

REAL = [(8, .801972210), (53, -.946416676), (105, -.658972204), (204, -.107722223), (320, .560361087), (353, .760999978)]
def schedule(): return {"segments": [{"id":"capture","type":"capture","purpose":"hold","start_time":"2026-08-14T12:00:00-07:00","end_time":"2026-08-14T12:10:00-07:00","start_timestamp":1786734000000,"end_timestamp":1786734600000,"start_position":{"kind":"sunrise","azimuth":40},"end_position":{"kind":"sunrise","azimuth":40}}, {"id":"transition","type":"transition","purpose":"move","start_time":"2026-08-14T12:10:00-07:00","end_time":"2026-08-14T12:20:00-07:00","start_timestamp":1786734600000,"end_timestamp":1786735200000,"start_position":{"kind":"sunrise","azimuth":40},"end_position":{"kind":"sunset","azimuth":50}}]}
def at(milliseconds): return datetime.fromtimestamp(milliseconds / 1000).astimezone()

class FakeClock:
    def __init__(self): self.value = 0.0; self.sleeps = []
    def __call__(self): return self.value
    def sleep(self, seconds): self.sleeps.append(seconds); self.value += seconds

class FakeAdapter:
    def __init__(self, initial=Position(.9, .2, .3), polls=(), statuses=(), fail_move=False, failures=()):
        self.current, self.polls, self.statuses = initial, list(polls), list(statuses)
        self.fail_move, self.failures = fail_move, list(failures)
        self.moves, self.position_reads, self.status_reads = [], 0, 0
    def position(self): self.position_reads += 1; return self.current
    def status(self):
        self.status_reads += 1
        if self.failures and self.failures.pop(0): raise RuntimeError("temporary camera read")
        if self.polls: self.current = self.polls.pop(0)
        state = self.statuses.pop(0) if self.statuses else "unsupported"
        return PtzStatus(self.current, state)
    def capabilities(self): return Capabilities(pan=Range(-1, 1), tilt=Range(-.5, .5), zoom=Range(0, 1), absolute_move=True)
    def send_absolute_move(self, pan, tilt, zoom=None):
        if self.fail_move: raise RuntimeError("move failed")
        self.moves.append((pan, tilt, zoom))

def service(config, adapter, clock=None):
    calibration = CalibrationService(config)
    calibration.store.write({"model": fit([{"id":str(i), "azimuth_degrees":a, "pan":p} for i,(a,p) in enumerate(REAL)], 4, 8)["model"], "points": []})
    return ApplyCurrentService(config, calibration, adapter, clock=clock, sleeper=clock.sleep if clock else None)
def target(config): return service(config, FakeAdapter()).apply(schedule(), at(1786734900000))["desired_pan"]

def test_default_apply_is_read_only_and_reports_circular_error(config):
    adapter = FakeAdapter(initial=Position(.99, .2, .3)); result = service(config, adapter).apply(schedule(), at(1786734900000))
    assert not result["moved"] and not adapter.moves and result["camera_queried"]
    assert result["error"]["absolute_pan"] < 1

def test_move_waits_for_progress_then_verifies_once(config):
    desired = target(config); clock = FakeClock()
    adapter = FakeAdapter(polls=[Position(-.76, .2, .3), Position(desired, .2, .3)], statuses=["moving", "idle"])
    result = service(config, adapter, clock).apply(schedule(), at(1786734900000), move=True)
    assert len(adapter.moves) == 1 and adapter.moves[0][1:] == (.2, .3)
    assert result["within_tolerance"] and result["move_wait"]["poll_count"] == 2
    assert result["move_wait"]["move_status_supported"] and clock.sleeps == [config.ptz_move_poll_interval_seconds]

def test_position_polling_handles_unavailable_or_unknown_move_status(config):
    desired = target(config)
    for status in ("unsupported", "unknown"):
        clock = FakeClock(); adapter = FakeAdapter(polls=[Position(desired, .2, .3)], statuses=[status])
        result = service(config, adapter, clock).apply(schedule(), at(1786734900000), move=True)
        assert result["within_tolerance"] and result["move_wait"]["move_status_supported"] == (status != "unsupported")

def test_timeout_reports_last_position_and_never_corrects(config):
    config = config.__class__(**{**config.__dict__, "ptz_move_wait_timeout_seconds": .5, "ptz_move_poll_interval_seconds": .25})
    clock = FakeClock(); adapter = FakeAdapter(polls=[Position(-.7, .2, .3)] * 4, statuses=["idle"] * 4)
    result = service(config, adapter, clock).apply(schedule(), at(1786734900000), move=True)
    assert len(adapter.moves) == 1 and result["move_wait"]["timed_out"]
    assert not result["within_tolerance"] and result["final_pan"] == -.7 and result["move_wait"]["poll_count"] == 3

def test_failed_all_axis_verification_retains_reported_tilt_and_missing_zoom(config):
    config = replace(config, ptz_move_wait_timeout_seconds=.5)
    desired_pan = target(config)
    camera = FakeAdapter(polls=[Position(desired_pan, .4, None)])

    result = service(config, camera, FakeClock()).apply(schedule(), at(1786734900000), move=True, axes="all")

    assert len(camera.moves) == 1
    assert result["move_wait"]["timed_out"]
    assert result["final_pan"] == desired_pan
    assert result["final_tilt"] == .4
    assert result["final_zoom"] is None
    assert result["final_error"]["tilt"]["absolute"] == .4
    assert not result["final_error"]["zoom"]["within_tolerance"]

def test_no_wait_skips_all_post_move_reads_and_verification(config):
    adapter = FakeAdapter(); result = service(config, adapter).apply(schedule(), at(1786734900000), move=True, no_wait=True)
    assert len(adapter.moves) == 1 and adapter.status_reads == 0
    assert result["waited_for_completion"] is False and result["verification_performed"] is False and result["within_tolerance"] is None

def test_all_axes_uses_planned_framing_once_while_pan_mode_preserves_actual(config):
    config = config.__class__(**{**config.__dict__, "ptz_framing": {"sunrise": {"tilt": -.3, "zoom": .4}, "sunset": {"tilt": -.2, "zoom": .5}, "moonrise": {"tilt": -.1, "zoom": .6}}})
    all_axes = FakeAdapter(); result = service(config, all_axes).apply(schedule(), at(1786734900000), move=True, no_wait=True, axes="all")
    assert len(all_axes.moves) == 1 and all_axes.moves[0][1:] == (-.25, .45)
    pan = FakeAdapter(); service(config, pan).apply(schedule(), at(1786734900000), move=True, no_wait=True)
    assert pan.moves[0][1:] == (.2, .3)

def test_transient_read_failure_retries_but_permanent_failure_is_clear(config):
    desired = target(config); clock = FakeClock(); adapter = FakeAdapter(polls=[Position(desired, .2, .3)], failures=[True, False])
    result = service(config, adapter, clock).apply(schedule(), at(1786734900000), move=True)
    assert result["within_tolerance"] and result["move_wait"]["poll_count"] == 1 and len(adapter.moves) == 1
    failed = FakeAdapter(failures=[True] * 100); config = config.__class__(**{**config.__dict__, "ptz_move_wait_timeout_seconds": .25})
    with pytest.raises(ApplyCurrentError, match="Unable to verify camera position after move") as raised:
        service(config, failed, FakeClock()).apply(schedule(), at(1786734900000), move=True)
    assert raised.value.move_result["move_wait"]["timed_out"]
    assert raised.value.move_result["move_wait"]["last_read_error"] == "RuntimeError"
    assert len(failed.moves) == 1

def test_seam_error_tilt_missing_move_failure_and_inactive_are_safe(config):
    clock = FakeClock(); adapter = FakeAdapter(initial=Position(.99, .2, .3), polls=[Position(-.99, .2, .3)])
    result = service(config, adapter, clock).apply(schedule(), at(1786734900000), move=True)
    assert result["post_move_pan"] == -.99
    assert ApplyCurrentService._error(.99, -.99, -1, 1, 1)["crosses_seam"]
    with pytest.raises(ApplyCurrentError, match="tilt"):
        service(config, FakeAdapter(initial=Position(.2, None, .3))).apply(schedule(), at(1786734900000), move=True)
    with pytest.raises(RuntimeError): service(config, FakeAdapter(fail_move=True)).apply(schedule(), at(1786734900000), move=True)
    inactive = service(config, FakeAdapter()).apply(schedule(), at(1786735200000))
    assert not inactive["camera_queried"]
    with pytest.raises(ApplyCurrentError): service(config, FakeAdapter()).apply(schedule(), at(1786735200000), move=True)
