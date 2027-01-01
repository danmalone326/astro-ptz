"""Short-lived autonomous orchestration; invoked by a timer, never a daemon."""
from __future__ import annotations
from datetime import datetime, timedelta
from pathlib import Path
import fcntl
from typing import Any, Callable
from .config import Config
from .state import JsonStateStore
from .astronomy import AstronomyService
from .schedule_service import ScheduleService
from .ptz.apply_current import ApplyCurrentService, MoveVerificationError
from .ptz.calibration import CalibrationService
from .ptz.onvif_adapter import OnvifPtzAdapter

def now() -> str: return datetime.now().astimezone().isoformat(timespec="seconds")
EXECUTOR_DUE_TOLERANCE_SECONDS = 5
EXECUTOR_HEARTBEAT_STALE_SECONDS = 180
class Executor:
    def __init__(self, config: Config, *, astronomy_factory: Callable[[Config], Any] = AstronomyService, schedule_factory: Callable[[Config], Any] = ScheduleService, move: Callable[[dict[str, Any]], dict[str, Any]] | None = None) -> None:
        self.config = config; self.store = JsonStateStore(config.executor_state_path, config.lock_timeout_seconds)
        self.astronomy_factory, self.schedule_factory, self.move = astronomy_factory, schedule_factory, move
    def pause(self) -> dict[str, Any]:
        self.config.state_directory.mkdir(parents=True, exist_ok=True); self.config.executor_pause_path.touch(exist_ok=True); return self.status()
    def resume(self) -> dict[str, Any]:
        self.config.executor_pause_path.unlink(missing_ok=True); return self.status()
    def status(self) -> dict[str, Any]:
        value = self.store.read({}); value.pop("configured_move_interval_seconds", None); value.pop("configured_astronomy_refresh_interval_seconds", None); paused = self.config.executor_pause_path.exists()
        value.update({"paused": paused, "configured_move_interval_minutes": self.config.ptz_move_interval_minutes, "configured_astronomy_refresh_interval_minutes": self.config.astronomy_refresh_interval_minutes})
        try: stale = not paused and (datetime.now().astimezone() - datetime.fromisoformat(value["last_run"].replace("Z", "+00:00"))).total_seconds() > EXECUTOR_HEARTBEAT_STALE_SECONDS
        except (KeyError, TypeError, ValueError): stale = not paused
        value["stale"] = stale
        astronomy = JsonStateStore(self.config.astronomy_state_path, self.config.lock_timeout_seconds).read({})
        refresh = astronomy.get("last_refresh")
        value["last_astronomy_refresh"] = refresh or None
        if not refresh:
            value["next_astronomy_refresh_due"] = "now"
        else:
            try:
                value["next_astronomy_refresh_due"] = (datetime.fromisoformat(str(refresh).replace("Z", "+00:00")) + timedelta(minutes=self.config.astronomy_refresh_interval_minutes)).isoformat(timespec="seconds")
            except (TypeError, ValueError): value["next_astronomy_refresh_due"] = "unknown"
        return value
    def run(self) -> dict[str, Any]:
        self.config.state_directory.mkdir(parents=True, exist_ok=True)
        with (self.config.state_directory / "executor.run.lock").open("a+") as lock:
            try: fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: return {"already_running": True, "paused": self.config.executor_pause_path.exists()}
            prior = self.store.read({}); prior.pop("configured_move_interval_seconds", None); prior.pop("configured_astronomy_refresh_interval_seconds", None)
            result: dict[str, Any] = {**prior, "last_run": now(), "paused": self.config.executor_pause_path.exists(), "configured_move_interval_minutes": self.config.ptz_move_interval_minutes, "configured_astronomy_refresh_interval_minutes": self.config.astronomy_refresh_interval_minutes}
            result["movement_due"] = self.move_due(prior); result["move_result"] = "paused" if result["paused"] else "not_due"
            astronomy, schedule = self.astronomy_factory(self.config), self.schedule_factory(self.config)
            if not result["paused"] and result["movement_due"]:
                try:
                    state = schedule.store.read({}); move = self.move(state) if self.move else ApplyCurrentService(self.config, CalibrationService(self.config), OnvifPtzAdapter(self.config)).apply(state, datetime.now().astimezone(), True, False, "all")
                    result.update({"last_move_cycle": now(), "last_move_result": move})
                    if move.get("moved"): result.update({"last_move_attempt": now(), "last_move_success": bool(move.get("within_tolerance", False)), "move_result": "success" if move.get("within_tolerance") else "failed", "current_move": move})
                    else: result.update({"move_result": "no_active_segment", "current_move": move})
                except Exception as exc:
                    result.update({"last_move_cycle": now(), "last_move_attempt": now(), "last_move_success": False, "last_error": f"move: {type(exc).__name__}", "move_result": "failed"})
                    result.pop("current_move", None)
                    if isinstance(exc, MoveVerificationError):
                        result.update({"current_move": exc.move_result, "last_move_result": exc.move_result})
            ast = astronomy.initialize(); due = self.refresh_due(ast)
            if due:
                ok, refresh = astronomy.refresh(); result.update({"last_refresh_attempt": now(), "last_refresh_success": ok, "last_refresh_result": refresh.get("last_error")})
                if ok:
                    built, built_state = schedule.build(); result.update({"last_schedule_build": now(), "last_schedule_build_result": built})
            elif (not schedule.store.read({}).get("valid")) and ast.get("days"):
                built, built_state = schedule.build(); result.update({"last_schedule_build": now(), "last_schedule_build_result": built})
            result["last_result"] = "ok"; self.store.write(result); return result
    def refresh_due(self, astronomy_state: dict[str, Any]) -> bool:
        if not astronomy_state.get("days") or astronomy_state.get("stale") or astronomy_state.get("missing_dates"): return True
        stamp = astronomy_state.get("last_refresh")
        try: return (datetime.now().astimezone() - datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))).total_seconds() >= self.config.astronomy_refresh_interval_minutes * 60 - EXECUTOR_DUE_TOLERANCE_SECONDS
        except (TypeError, ValueError): return True
    def move_due(self, status: dict[str, Any]) -> bool:
        try: elapsed = (datetime.now().astimezone() - datetime.fromisoformat(status["last_move_cycle"].replace("Z", "+00:00"))).total_seconds()
        except (KeyError, TypeError, ValueError): return True
        return elapsed >= self.config.ptz_move_interval_minutes * 60 - EXECUTOR_DUE_TOLERANCE_SECONDS
