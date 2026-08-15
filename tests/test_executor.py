from datetime import datetime, timedelta
import fcntl
from astro_ptz.executor import Executor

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
    old = (datetime.now().astimezone() - timedelta(seconds=config.astronomy_refresh_interval_seconds + 1)).isoformat()
    assert service.refresh_due({"days": {"x": {}}, "stale": False, "missing_dates": [], "last_refresh": old})
    config.state_directory.mkdir(parents=True, exist_ok=True)
    with (config.state_directory / "executor.run.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert service.run()["already_running"] and events == []

def test_systemd_units_are_oneshot_safe_and_generic():
    service = open("deploy/systemd/astro-ptz-executor.service").read(); timer = open("deploy/systemd/astro-ptz-executor.timer").read()
    assert "Type=oneshot" in service and "executor run" in service and "OnUnitActiveSec=30s" in timer
    assert not any(secret in service + timer for secret in ("192.168.", "password", "username"))

def test_status_staleness_does_not_flag_paused_executor(config):
    service, _ = subject(config); service.store.write({"last_run": (datetime.now().astimezone() - timedelta(minutes=5)).isoformat()})
    assert service.status()["stale"]
    service.pause(); assert not service.status()["stale"]
