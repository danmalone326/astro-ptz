from astro_ptz.schedule_service import ScheduleService
from astro_ptz.time_utils import localize_metadata

def test_valid_schedule_is_persisted_and_invalid_rebuild_preserves_it(config, days):
    service = ScheduleService(config)
    service.astronomy = type("Astronomy", (), {"initialize": lambda self: {"days": days, "last_refresh": "2026-08-03T12:00:00+00:00", "last_successful_request_url": "https://example.test"}})()
    ok, saved = service.build()
    assert ok and saved["valid"] and saved["segment_count"]
    assert saved["generated_at"] == localize_metadata(saved["generated_at"])
    assert saved["source_astronomy_refresh"] == "2026-08-03T05:00:00-07:00"
    service.astronomy = type("Astronomy", (), {"initialize": lambda self: {"days": {}, "last_refresh": None, "last_successful_request_url": None}})()
    ok, failed = service.build()
    assert not ok
    stored = service.store.read()
    assert stored["valid"] and stored["segments"]
    assert stored["last_error"]
