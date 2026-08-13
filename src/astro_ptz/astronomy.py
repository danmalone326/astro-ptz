"""Rolling astronomy cache service."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from .astronomy_client import AstronomyClient, build_request_url
from .config import Config
from .state import JsonStateStore

ALIASES = ("yesterday", "today", "tomorrow", "day_after_tomorrow", "three_days_ahead")

def required_dates(today: date) -> list[str]: return [(today + timedelta(days=offset)).isoformat() for offset in range(-1, 4)]
def initial_state() -> dict[str, Any]:
    return {"days": {}, "aliases": {name: None for name in ALIASES}, "required_dates": [], "missing_dates": [], "stale": True,
            "refresh_in_progress": False, "last_attempt": None, "last_refresh": None, "last_request_url": None,
            "last_successful_request_url": None, "last_error": None}
def utc_now() -> datetime: return datetime.now(timezone.utc)


def local_iso(value: datetime) -> str:
    """Serialize generated metadata in the host's local, offset-aware timezone."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Clock returned a timezone-naive datetime")
    return value.astimezone().isoformat(timespec="seconds")

def normalize_state(state: dict[str, Any], today: date) -> dict[str, Any]:
    result = initial_state(); result.update(state)
    days = result.get("days", {})
    if not isinstance(days, dict): days = {}
    required = required_dates(today)
    result["days"] = {day: record for day, record in days.items() if day in required and isinstance(record, dict)}
    result["required_dates"] = required
    result["aliases"] = {alias: (day if day in result["days"] else None) for alias, day in zip(ALIASES, required)}
    result["missing_dates"] = [day for day in required if day not in result["days"]]
    result["stale"] = bool(result["missing_dates"])
    result["refresh_in_progress"] = False
    return result

class AstronomyService:
    def __init__(self, config: Config, client: AstronomyClient | None = None, now: Callable[[], datetime] = utc_now) -> None:
        self.config, self.client, self.now = config, client or AstronomyClient(config.http_timeout_seconds), now
        self.store = JsonStateStore(config.astronomy_state_path, config.lock_timeout_seconds)
    def _today(self) -> date: return self.now().astimezone().date()
    def initialize(self) -> dict[str, Any]:
        with self.store.locked():
            state = normalize_state(self.store.read_unlocked(initial_state()), self._today())
            self.store.write_unlocked(state); return state
    def refresh(self) -> tuple[bool, dict[str, Any]]:
        today = self._today(); window = required_dates(today)
        url = build_request_url(self.config.astronomy_api_base_url, self.config.latitude, self.config.longitude, window[0], window[-1])
        with self.store.locked():
            state = normalize_state(self.store.read_unlocked(initial_state()), today)
            state.update({"refresh_in_progress": True, "last_attempt": local_iso(self.now()), "last_request_url": url, "last_error": None})
            self.store.write_unlocked(state)
            try:
                records = self.client.fetch_days(url)
                for record in records: state["days"][record["date"]] = record
                state = normalize_state(state, today)
                state.update({"last_refresh": local_iso(self.now()), "last_successful_request_url": url, "last_error": None})
                self.store.write_unlocked(state); return True, state
            except Exception as exc:
                state = normalize_state(state, today); state["last_error"] = str(exc)
                self.store.write_unlocked(state); return False, state
