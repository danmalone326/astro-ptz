from astro_ptz.boundaries import extract_boundaries
from astro_ptz.schedule import build_base_schedule, insert_moonrises, moon_candidates
from astro_ptz.validation import validate_schedule

def test_solar_schedule_and_august_moonrise_regression(days):
    boundaries = extract_boundaries(days); base = build_base_schedule(boundaries)
    assert boundaries == sorted(boundaries, key=lambda value: value.time)
    assert {segment.type for segment in base} == {"capture", "transition"}
    segments, candidates = insert_moonrises(base, moon_candidates(days, 5, 20)); assert not validate_schedule(segments)
    assert next(c for c in candidates if c["source_date"] == "2026-08-03")["included"]
    after = next(s for s in segments if s.purpose == "moonrise_capture_end_to_morning_blue_begin")
    assert after.as_dict()["start_time"] == "2026-08-03T23:03:19-07:00" and after.as_dict()["end_time"] == "2026-08-04T05:46:12-07:00" and after.end_position.azimuth == 68.25

def test_moonrise_rejected_when_capture_overlap(days):
    days["2026-08-03"]["moonrise"] = "2026-08-03T06:45:00-07:00"
    base = build_base_schedule(extract_boundaries(days)); _, candidates = insert_moonrises(base, moon_candidates(days, 5, 20))
    assert not next(c for c in candidates if c["source_date"] == "2026-08-03")["included"]

def test_validator_detects_gap(days):
    schedule = build_base_schedule(extract_boundaries(days)); segment = schedule[1]
    schedule[1] = segment.__class__(**{**segment.__dict__, "start": segment.start.replace(minute=segment.start.minute + 1)})
    assert validate_schedule(schedule)
