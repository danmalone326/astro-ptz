"""Manual command line interface."""
from __future__ import annotations
import argparse, json, sys
from importlib.metadata import version
from datetime import datetime
from .astronomy import AstronomyService
from .config import ConfigurationError, load_config
from .schedule_service import ScheduleService
from .state import JsonStateStore, StateError
from .ptz.calibration import CalibrationService
from .ptz.onvif_adapter import OnvifPtzAdapter, PtzError
from .ptz.fitting import FitError
from .ptz.schedule_resolution import SchedulePtzResolver, ScheduleResolutionError
from .ptz.current_schedule import CurrentScheduleService, CurrentScheduleError
from .ptz.apply_current import ApplyCurrentService, ApplyCurrentError
from .executor import Executor
from .ptz.astro_targeting import AstroTargetAzimuthPreference

def emit(value: object, as_json: bool) -> None:
    if as_json: print(json.dumps(value, indent=2, sort_keys=True))
    elif isinstance(value, dict):
        for key, item in value.items(): print(f"{key}: {item}")
    else: print(value)
def summary(state: dict, kind: str) -> dict:
    if kind == "astronomy": return {key: state.get(key) for key in ("last_refresh", "missing_dates", "stale", "last_error", "aliases")}
    return {key: state.get(key) for key in ("generated_at", "valid", "segment_count", "first_segment_start", "last_segment_end", "last_error")}


def _verification_failure_lines(move: dict) -> list[str]:
    wait = move["move_wait"]
    errors = move.get("final_error", {})
    lines = []
    for axis, error_key, label in (
        ("pan", "absolute_degrees", "pan_error_degrees"),
        ("tilt", "absolute", "tilt_error"),
        ("zoom", "absolute", "zoom_error"),
    ):
        position = move.get(f"final_{axis}")
        lines.append(f"final_{axis}: {position if position is not None else 'unavailable'}")
        error = errors.get(axis, {}).get(error_key) if position is not None else None
        lines.append(f"{label}: {error if error is not None else 'unavailable'}")
    lines.append(f"verification_timed_out: {wait['timed_out']}")
    if "last_read_error" in wait:
        lines.append(f"verification_last_read_error: {wait['last_read_error']}")
    return lines


def executor_text(action: str, value: dict) -> str:
    if action == "pause": return "executor paused"
    if action == "resume": return "executor resumed"
    if action == "run":
        if value.get("already_running"): return "executor run: already_running"
        lines = ["executor run: ok", f"paused: {value.get('paused', False)}"]
        move = value.get("current_move")
        if value.get("move_result") in ("paused", "not_due", "no_active_segment"): lines += ["move: skipped", f"reason: {value['move_result']}"]
        elif isinstance(move, dict):
            lines.append("move: success" if value.get("last_move_success") else "move: failed")
            target = move.get("requested_target", {})
            for key in ("pan", "tilt", "zoom"):
                if key in target: lines.append(f"desired_{key}: {target[key]}")
            if move.get("verification_performed") and move.get("within_tolerance") is False:
                lines.extend(_verification_failure_lines(move))
            elif "final_pan" in move:
                lines.append(f"final_pan: {move['final_pan']}")
            if "within_tolerance" in move:
                lines.append(f"within_tolerance: {move['within_tolerance']}")
        elif value.get("move_result") == "failed":
            lines.append("move: failed")
        else: lines += ["move: skipped", "reason: not_due"]
        lines.append("astronomy_refresh: " + ("success" if value.get("last_refresh_success") else "skipped"))
        lines.append("schedule_build: " + ("success" if value.get("last_schedule_build_result") else "skipped"))
        return "\n".join(lines)
    lines = [f"executor: {'paused' if value.get('paused') else 'active'}"]
    for key in ("paused", "stale", "last_run", "last_result", "last_move_cycle", "last_move_attempt", "last_move_success", "last_refresh_success", "last_schedule_build", "configured_move_interval_minutes", "last_astronomy_refresh", "next_astronomy_refresh_due", "configured_astronomy_refresh_interval_minutes"):
        if key in value: lines.append(f"{key.replace('configured_', '').replace('_', ' ')}: {value[key]}")
    return "\n".join(lines)
def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="astro-ptz"); root.add_argument("--config", help="Path to local Python config"); root.add_argument("--version", action="version", version=f"%(prog)s {version('astro-ptz')}")
    commands = root.add_subparsers(dest="group", required=True)
    astronomy = commands.add_parser("astronomy"); a = astronomy.add_subparsers(dest="action", required=True)
    schedule = commands.add_parser("schedule"); s = schedule.add_subparsers(dest="action", required=True)
    ptz = commands.add_parser("ptz"); p = ptz.add_subparsers(dest="action", required=True)
    executor = commands.add_parser("executor"); e = executor.add_subparsers(dest="action", required=True)
    for name in ("run", "pause", "resume", "status"): e.add_parser(name).add_argument("--json", action="store_true")
    for sub in (a.add_parser("refresh"), a.add_parser("show"), s.add_parser("build"), s.add_parser("show")):
        sub.add_argument("--json", action="store_true")
    schedule_resolve = s.add_parser("resolve-ptz", help="Resolve stored schedule endpoints through calibration; never contacts the camera")
    schedule_resolve.add_argument("--segment-id"); schedule_resolve.add_argument("--json", action="store_true")
    schedule_current = s.add_parser("current", help="Show the desired planned PTZ target now; never contacts the camera")
    schedule_current.add_argument("--at", help="ISO-8601 evaluation timestamp with timezone offset")
    schedule_current.add_argument("--json", action="store_true")
    apply_current = s.add_parser("apply-current", help="Inspect or explicitly apply the current planned pan target")
    apply_current.add_argument("--at", help="ISO-8601 evaluation timestamp with timezone offset")
    apply_current.add_argument("--move", action="store_true", help="Perform exactly one absolute pan move")
    apply_current.add_argument("--axes", choices=("pan", "all"), default="pan", help="Axes to command with --move (default: pan)")
    apply_current.add_argument("--no-wait", action="store_true", help="Return after the one move without post-move verification")
    apply_current.add_argument("--allow-historical-time", action="store_true", help="Required with --move and --at")
    apply_current.add_argument("--json", action="store_true")
    commands.add_parser("status").add_argument("--json", action="store_true")
    for name in ("info", "profiles", "position", "capabilities", "calibration-show", "calibration-fit"):
        p.add_parser(name).add_argument("--json", action="store_true")
    move = p.add_parser("move-absolute", help="Explicitly send an absolute PTZ move")
    move.add_argument("--pan", type=float, required=True); move.add_argument("--tilt", type=float, required=True); move.add_argument("--zoom", type=float); move.add_argument("--json", action="store_true")
    add = p.add_parser("calibration-add", help="Record current camera position against an observed azimuth")
    add.add_argument("--azimuth", type=float, required=True); add.add_argument("--note"); add.add_argument("--json", action="store_true")
    remove = p.add_parser("calibration-remove", help="Remove a calibration point")
    remove.add_argument("point_id"); remove.add_argument("--json", action="store_true")
    resolve = p.add_parser("resolve-azimuth", help="Resolve an azimuth using the saved calibration model; does not move the camera")
    resolve.add_argument("azimuth", type=float); resolve.add_argument("--json", action="store_true")
    return root
def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        config = load_config(args.config); astronomy = AstronomyService(config); schedule = ScheduleService(config)
        if args.group == "executor":
            service = Executor(config); value = getattr(service, args.action)()
            if args.json: emit(value, True)
            else: print(executor_text(args.action, value))
            return 0
        if args.group == "ptz":
            calibration = CalibrationService(config)
            if args.action == "calibration-show":
                state = calibration.list(); emit(state if args.json else {"point_count": len(state["points"]), "points": state["points"]}, args.json); return 0
            if args.action == "calibration-fit":
                caps = OnvifPtzAdapter(config).capabilities()
                if caps.pan is None: raise PtzError("Camera did not report an absolute pan range")
                ok, state = calibration.fit(config.calibration_outlier_warning_degrees, config.calibration_max_rms_error_degrees, caps.pan.minimum, caps.pan.maximum)
                value = state.get("last_fit", state); emit(value, args.json); return 0 if ok else 1
            if args.action == "calibration-remove":
                removed = calibration.remove(args.point_id); emit({"removed": removed, "id": args.point_id}, args.json); return 0 if removed else 1
            adapter = OnvifPtzAdapter(config)
            if args.action == "resolve-azimuth":
                value = calibration.resolve(args.azimuth)
                emit(value, args.json); return 0
            if args.action == "info": value = adapter.info()
            elif args.action == "profiles": value = {"profiles": [profile.as_dict() for profile in adapter.profiles()], "selected_profile": adapter.selected_profile().as_dict()}
            elif args.action == "position": value = adapter.position().as_dict()
            elif args.action == "capabilities": value = adapter.capabilities().as_dict()
            elif args.action == "move-absolute": value = adapter.move_absolute(args.pan, args.tilt, args.zoom).as_dict()
            else: value = calibration.add(args.azimuth, adapter.position(), args.note)
            emit(value, args.json); return 0
        if args.group == "astronomy" and args.action == "refresh":
            ok, state = astronomy.refresh(); emit(summary(state, "astronomy") if not args.json else state, args.json); return 0 if ok else 1
        if args.group == "astronomy": emit(astronomy.initialize() if args.json else summary(astronomy.initialize(), "astronomy"), args.json); return 0
        if args.group == "schedule" and args.action == "build":
            ok, state = schedule.build(); emit(summary(state, "schedule") if not args.json else state, args.json); return 0 if ok else 1
        if args.group == "schedule" and args.action == "resolve-ptz":
            state = schedule.store.read({}); result = SchedulePtzResolver(CalibrationService(config), config.ptz_framing, AstroTargetAzimuthPreference(config.astro_target_azimuth_min_degrees, config.astro_target_azimuth_max_degrees)).resolve(state, args.segment_id)
            emit(result, args.json); return 0 if result["valid"] else 1
        if args.group == "schedule" and args.action == "current":
            if args.at:
                at = datetime.fromisoformat(args.at.replace("Z", "+00:00"))
                if at.tzinfo is None or at.utcoffset() is None: raise CurrentScheduleError("--at must include a timezone offset")
            else: at = datetime.now().astimezone()
            state = schedule.store.read({}); preference = AstroTargetAzimuthPreference(config.astro_target_azimuth_min_degrees, config.astro_target_azimuth_max_degrees); result = CurrentScheduleService(CalibrationService(config), config.ptz_framing, preference).get_desired_ptz_state(state, at)
            emit(result, args.json); return 0
        if args.group == "schedule" and args.action == "apply-current":
            if args.move and args.at and not args.allow_historical_time: raise ApplyCurrentError("--move with --at requires --allow-historical-time")
            if args.at:
                at = datetime.fromisoformat(args.at.replace("Z", "+00:00"))
                if at.tzinfo is None or at.utcoffset() is None: raise ApplyCurrentError("--at must include a timezone offset")
            else: at = datetime.now().astimezone()
            if args.no_wait and not args.move: raise ApplyCurrentError("--no-wait requires --move")
            state = schedule.store.read({}); result = ApplyCurrentService(config, CalibrationService(config), OnvifPtzAdapter(config)).apply(state, at, args.move, args.no_wait, args.axes)
            emit(result, args.json)
            return 1 if result.get("moved") and result.get("verification_performed") and not result.get("within_tolerance") else 0
        if args.group == "schedule":
            state = schedule.store.read({}); emit(state if args.json else summary(state, "schedule"), args.json); return 0
        astronomy_state = astronomy.initialize(); schedule_state = schedule.store.read({})
        value = {"astronomy": summary(astronomy_state, "astronomy"), "schedule": summary(schedule_state, "schedule")}
        emit(value, args.json); return 0
    except (ConfigurationError, StateError, PtzError, FitError, ScheduleResolutionError, CurrentScheduleError, ApplyCurrentError, OSError, ValueError) as exc:
        print(f"astro-ptz: {exc}", file=sys.stderr); return 2
if __name__ == "__main__": raise SystemExit(main())
