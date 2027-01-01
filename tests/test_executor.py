from datetime import datetime, timedelta
import fcntl
from astro_ptz.cli import executor_text
from astro_ptz.executor import Executor
from astro_ptz.ptz.apply_current import MoveVerificationError

class Store:
    def __init__(self, value): self.value = value
    def read(self, default): return self.value
class Astronomy:
    def __init__(self, state, events): self.state, self.events = state, events
    def initialize(self): self.events.append("initialize"); return self.state
    def refresh(self): self.events.append("refresh"); return True, {"last_error": None}
class Schedule:
    def __init__(self, value, events): self.store, self.events = Store(value), events
    def build(self): self.events.append("build"); return True, {}
def subject(config, astronomy_state=None, schedule_state=None, paused=False):
    events=[]; astronomy_state = astronomy_state if astronomy_state is not None else {"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": datetime.now().astimezone().isoformat()}
    schedule_state = schedule_state if schedule_state is not None else {"valid": True}
    move = lambda state: events.append("move") or {"moved": True, "within_tolerance": True, "axes": "all"}
    service = Executor(config, astronomy_factory=lambda c: Astronomy(astronomy_state, events), schedule_factory=lambda c: Schedule(schedule_state, events), move=move)
    if paused: service.pause()
    return service, events

def test_run_moves_before_due_refresh_and_persists_status(config):
    service, events = subject(config, {"days": {}, "stale": True, "missing_dates": ["x"], "last_refresh": None})
    result = service.run()
    assert events == ["move", "initialize", "refresh", "build"]
    state = service.status(); assert state["last_move_success"] and state["last_refresh_success"] and state["last_schedule_build_result"]
    assert "example.test" not in str(state)

def test_pause_is_persistent_idempotent_and_allows_maintenance(config):
    service, events = subject(config, {"days": {}, "stale": True, "missing_dates": ["x"]}, paused=True)
    assert service.pause()["paused"] and service.pause()["paused"]
    result = service.run(); assert result["paused"] and events == ["initialize", "refresh", "build"]
    assert not service.resume()["paused"] and not service.resume()["paused"]

def test_fresh_state_skips_refresh_and_invalid_schedule_rebuilds(config):
    fresh = {"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": datetime.now().astimezone().isoformat()}
    service, events = subject(config, fresh, {"valid": False}); service.run()
    assert "refresh" not in events and events == ["move", "initialize", "build"]

def test_due_rules_and_overlap_do_no_work(config):
    service, events = subject(config)
    assert service.refresh_due({}) and service.refresh_due({"days": {"x": {}}, "stale": True})
    old = (datetime.now().astimezone() - timedelta(minutes=config.astronomy_refresh_interval_minutes + 1)).isoformat()
    assert service.refresh_due({"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": old})
    config.state_directory.mkdir(parents=True, exist_ok=True)
    with (config.state_directory / "executor.run.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert service.run()["already_running"] and events == []

def test_systemd_units_are_oneshot_safe_and_generic():
    service = open("deploy/systemd/astro-ptz-executor.service").read(); timer = open("deploy/systemd/astro-ptz-executor.timer").read()
    assert "Type=oneshot" in service and "User=astro-ptz" in service and "executor run" in service and "OnUnitActiveSec=1min" in timer
    assert not any(secret in service + timer for secret in ("192.168.", "password", "username"))

def test_status_staleness_does_not_flag_paused_executor(config):
    service, _ = subject(config); service.store.write({"last_run": (datetime.now().astimezone() - timedelta(minutes=5)).isoformat()})
    assert service.status()["stale"]
    service.pause(); assert not service.status()["stale"]

def test_move_due_tolerance_and_old_state_compatibility(config):
    service, _ = subject(config); now = datetime.now().astimezone(); interval = config.ptz_move_interval_minutes * 60
    assert service.move_due({})
    assert not service.move_due({"last_move_cycle": (now - timedelta(seconds=interval - 6)).isoformat()})
    assert service.move_due({"last_move_cycle": (now - timedelta(seconds=interval - 5)).isoformat()})
    assert service.move_due({"last_move_cycle": (now - timedelta(seconds=interval + 1)).isoformat()})
    service.store.write({"configured_move_interval_seconds": 30}); assert service.status()["configured_move_interval_minutes"] == 1

def test_move_cycle_success_failure_no_active_and_not_due(config):
    fresh = {"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": datetime.now().astimezone().isoformat()}
    service, _ = subject(config, fresh); result = service.run(); assert result["last_move_cycle"] and result["last_move_attempt"]
    failed, _ = subject(config, fresh); failed.store.write({"current_move": result["current_move"]}); failed.move = lambda _: (_ for _ in ()).throw(RuntimeError())
    result = failed.run(); assert result["last_move_cycle"] and result["last_move_attempt"] and not result["last_move_success"]
    assert "current_move" not in result and "move: failed" in executor_text("run", result)
    inactive, _ = subject(config, fresh); inactive.store.write({}); inactive.move = lambda _: {"moved": False, "plan": {"active": False}}
    result = inactive.run(); assert result["last_move_cycle"] and "last_move_attempt" not in result
    inactive.store.write({"last_move_cycle": datetime.now().astimezone().isoformat()}); inactive.run(); assert "last_move_attempt" not in inactive.status()

def test_executor_logs_verification_timeout_when_no_position_could_be_read(config):
    service, events = subject(config)
    move = {
        "moved": True,
        "requested_target": {"pan": .1, "tilt": .2, "zoom": .3},
        "verification_performed": True,
        "within_tolerance": False,
        "move_wait": {"timed_out": True, "last_read_error": "TimeoutError"},
    }

    def unverified_move(_):
        events.append("move")
        raise MoveVerificationError("Unable to verify camera position after move", move)

    service.move = unverified_move
    result = service.run()
    log = executor_text("run", result)

    assert {
        "move: failed",
        "desired_tilt: 0.2",
        "final_pan: unavailable",
        "final_tilt: unavailable",
        "final_zoom: unavailable",
        "verification_timed_out: True",
        "verification_last_read_error: TimeoutError",
    } <= set(log.splitlines())
    assert service.status()["last_move_result"] == move
    next_run = service.run()
    assert next_run["last_move_cycle"] == result["last_move_cycle"]
    assert "verification_timed_out" not in executor_text("run", next_run)
    assert events.count("move") == 1

def test_pause_resume_and_not_due_do_not_contact_move_but_maintenance_runs(config):
    stale = {"days": {}, "stale": True, "missing_dates": ["x"], "last_refresh": None}
    service, events = subject(config, stale, paused=True); service.run(); assert "move" not in events and "refresh" in events and "last_move_cycle" not in service.status()
    service.resume(); assert service.move_due(service.status())
    fresh = {"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": datetime.now().astimezone().isoformat()}
    due, events = subject(config, stale); due.store.write({"last_move_cycle": datetime.now().astimezone().isoformat()}); due.run(); assert "move" not in events and "refresh" in events

def test_astronomy_minutes_tolerance_malformed_and_heartbeat_stale(config):
    service, _ = subject(config); now = datetime.now().astimezone(); interval = config.astronomy_refresh_interval_minutes * 60
    base = {"days": {"x": {}}, "stale": False, "missing_dates": []}
    assert not service.refresh_due({**base, "last_refresh": (now - timedelta(seconds=interval - 6)).isoformat()})
    assert service.refresh_due({**base, "last_refresh": (now - timedelta(seconds=interval - 5)).isoformat()})
    assert service.refresh_due({**base, "last_refresh": "bad"}) and service.refresh_due({**base, "missing_dates": ["x"]})
    large = config.__class__(**{**config.__dict__, "ptz_move_interval_minutes": 999}); health, _ = subject(large); health.store.write({"last_run": now.isoformat()}); assert not health.status()["stale"]

def test_second_heartbeat_reports_current_not_due_not_historical_move(config):
    fresh = {"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": datetime.now().astimezone().isoformat()}
    service, events = subject(config, fresh); first = service.run(); cycle, attempt = first["last_move_cycle"], first["last_move_attempt"]
    second = service.run(); assert second["move_result"] == "not_due" and not second["movement_due"]
    assert second["last_move_cycle"] == cycle and second["last_move_attempt"] == attempt and events.count("move") == 1
    service.store.write({"configured_move_interval_seconds": 30, "configured_astronomy_refresh_interval_seconds": 21600})
    assert "seconds" not in str(service.status())

def test_status_derives_astronomy_refresh_timing_from_authoritative_state(config):
    service, _ = subject(config); refresh = "2026-08-15T06:34:42-07:00"
    from astro_ptz.state import JsonStateStore
    JsonStateStore(config.astronomy_state_path).write({"last_refresh": refresh})
    status = service.status(); assert status["last_astronomy_refresh"] == refresh
    assert status["next_astronomy_refresh_due"] == "2026-08-15T12:34:42-07:00"
    JsonStateStore(config.astronomy_state_path).write({"last_refresh": "bad"}); assert service.status()["next_astronomy_refresh_due"] == "unknown"
