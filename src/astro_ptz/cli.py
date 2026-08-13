"""Manual and cron-friendly command line interface."""
from __future__ import annotations
import argparse, json, sys
from .astronomy import AstronomyService
from .config import ConfigurationError, load_config
from .schedule_service import ScheduleService
from .state import JsonStateStore, StateError

def emit(value: object, as_json: bool) -> None:
    if as_json: print(json.dumps(value, indent=2, sort_keys=True))
    elif isinstance(value, dict):
        for key, item in value.items(): print(f"{key}: {item}")
    else: print(value)
def summary(state: dict, kind: str) -> dict:
    if kind == "astronomy": return {key: state.get(key) for key in ("last_refresh", "missing_dates", "stale", "last_error", "aliases")}
    return {key: state.get(key) for key in ("generated_at", "valid", "segment_count", "first_segment_start", "last_segment_end", "last_error")}
def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="astro-ptz"); root.add_argument("--config", help="Path to local Python config")
    commands = root.add_subparsers(dest="group", required=True)
    astronomy = commands.add_parser("astronomy"); a = astronomy.add_subparsers(dest="action", required=True)
    schedule = commands.add_parser("schedule"); s = schedule.add_subparsers(dest="action", required=True)
    for sub in (a.add_parser("refresh"), a.add_parser("show"), s.add_parser("build"), s.add_parser("show")):
        sub.add_argument("--json", action="store_true")
    commands.add_parser("status").add_argument("--json", action="store_true")
    return root
def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        config = load_config(args.config); astronomy = AstronomyService(config); schedule = ScheduleService(config)
        if args.group == "astronomy" and args.action == "refresh":
            ok, state = astronomy.refresh(); emit(summary(state, "astronomy") if not args.json else state, args.json); return 0 if ok else 1
        if args.group == "astronomy": emit(astronomy.initialize() if args.json else summary(astronomy.initialize(), "astronomy"), args.json); return 0
        if args.group == "schedule" and args.action == "build":
            ok, state = schedule.build(); emit(summary(state, "schedule") if not args.json else state, args.json); return 0 if ok else 1
        if args.group == "schedule":
            state = schedule.store.read({}); emit(state if args.json else summary(state, "schedule"), args.json); return 0
        astronomy_state = astronomy.initialize(); schedule_state = schedule.store.read({})
        value = {"astronomy": summary(astronomy_state, "astronomy"), "schedule": summary(schedule_state, "schedule")}
        emit(value, args.json); return 0
    except (ConfigurationError, StateError, OSError, ValueError) as exc:
        print(f"astro-ptz: {exc}", file=sys.stderr); return 2
if __name__ == "__main__": raise SystemExit(main())
