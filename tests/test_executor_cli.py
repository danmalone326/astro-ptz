from astro_ptz.cli import executor_text

DETAIL = {"paused": False, "stale": False, "last_run": "2026-08-15T09:30:14-07:00", "last_result": "ok", "last_move_success": True, "last_move_result": {"plan": {"calibration": "verbose"}, "requested_target": {"pan": .1, "tilt": .2, "zoom": .3}, "final_pan": .1, "within_tolerance": True}}
def test_pause_resume_and_status_text_are_concise():
    assert executor_text("pause", DETAIL) == "executor paused"
    assert executor_text("resume", DETAIL) == "executor resumed"
    status = executor_text("status", DETAIL)
    assert "last_move_result" not in status and "calibration" not in status and "executor: active" in status
def test_run_text_handles_success_pause_overlap_and_retains_json_detail():
    text = executor_text("run", DETAIL)
    assert "desired_pan: 0.1" in text and "plan" not in text
    assert "move: skipped" in executor_text("run", {"paused": True})
    assert executor_text("run", {"already_running": True}) == "executor run: already_running"
    assert DETAIL["last_move_result"]["plan"]
