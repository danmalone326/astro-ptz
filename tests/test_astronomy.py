from datetime import date
from astro_ptz.astronomy import AstronomyService, normalize_state, required_dates
from astro_ptz.astronomy_client import AstronomyClientError, build_request_url
import json
from pathlib import Path
from astro_ptz.schedule import build_base_schedule, moon_candidates, insert_moonrises
from astro_ptz.boundaries import extract_boundaries
from astro_ptz.validation import validate_schedule

class Client:
    def __init__(self, data=None, error=None): self.data, self.error = data, error
    def fetch_days(self, url):
        if self.error: raise self.error
        return list(self.data.values())

def test_window_and_url():
    assert required_dates(date(2026, 8, 3)) == ["2026-08-02", "2026-08-03", "2026-08-04", "2026-08-05", "2026-08-06"]
    assert "date_start=2026-08-02" in build_request_url("https://x", 35, -120, "2026-08-02", "2026-08-06")

def test_refresh_and_failure_preserves_cache(config, now, days):
    service = AstronomyService(config, Client(days), now); ok, state = service.refresh()
    assert ok and not state["stale"] and len(state["days"]) == 5
    assert state["last_attempt"] == now().astimezone().isoformat(timespec="seconds")
    assert state["last_refresh"] == now().astimezone().isoformat(timespec="seconds")
    service.client = Client(error=AstronomyClientError("offline")); ok, state = service.refresh()
    assert not ok and len(state["days"]) == 5 and state["last_error"] == "offline"

def test_midnight_aliases_missing(days):
    state = normalize_state({"days": {key: value for key, value in days.items() if key != "2026-08-06"}}, date(2026, 8, 3))
    assert state["aliases"]["today"] == "2026-08-03" and state["aliases"]["three_days_ahead"] is None and state["stale"]

def test_normalization_migrates_legacy_utc_metadata():
    state = normalize_state({"last_attempt": "2026-08-03T12:00:00Z", "last_refresh": "2026-08-03T12:00:00+00:00"}, date(2026, 8, 3))
    assert state["last_attempt"] == state["last_refresh"] == "2026-08-03T05:00:00-07:00"

def test_standard_v2_without_lunar_position_keeps_solar_schedule_usable(config, now):
    payload = json.loads((Path(__file__).parent / "fixtures" / "sunrise_sunset_v2_without_lunar_position.json").read_text())
    records = {day["date"]: day for day in payload["days"]}; service = AstronomyService(config, Client(records), now)
    ok, state = service.refresh(); assert ok and not state["stale"] and len(state["days"]) == 5
    base = build_base_schedule(extract_boundaries(state["days"])); segments, candidates = insert_moonrises(base, moon_candidates(state["days"], 5, 20))
    assert not validate_schedule(segments) and all(not c["included"] and "azimuth" in c["reason"].lower() for c in candidates)
