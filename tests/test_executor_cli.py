from astro_ptz.cli import executor_text

DETAIL = {"paused": False, "stale": False, "last_run": "2026-08-15T09:30:14-07:00", "last_result": "ok", "last_move_success": True, "move_result": "success", "last_move_result": {"plan": {"calibration": "verbose"}, "requested_target": {"pan": .1, "tilt": .2, "zoom": .3}, "final_pan": .1, "within_tolerance": True}, "current_move": {"requested_target": {"pan": .1, "tilt": .2, "zoom": .3}, "final_pan": .1, "within_tolerance": True}}
def test_pause_resume_and_status_text_are_concise():
    assert executor_text("pause", DETAIL) == "executor paused"
    assert executor_text("resume", DETAIL) == "executor resumed"
    status = executor_text("status", DETAIL)
    assert "last_move_result" not in status and "calibration" not in status and "executor: active" in status
def test_run_text_handles_success_pause_overlap_and_retains_json_detail():
    text = executor_text("run", DETAIL)
    assert "desired_pan: 0.1" in text and "plan" not in text
    assert "final_tilt" not in text and "verification_timed_out" not in text
    assert "move: skipped" in executor_text("run", {"paused": True})
    assert executor_text("run", {"already_running": True}) == "executor run: already_running"
    assert DETAIL["last_move_result"]["plan"]

def test_failed_verification_text_reports_axis_errors_and_missing_readings():
    move = {
        **DETAIL["current_move"],
        "verification_performed": True,
        "within_tolerance": False,
        "final_tilt": .7,
        "final_zoom": None,
        "final_error": {
            "pan": {"absolute_degrees": 0.0},
            "tilt": {"absolute": .5},
            "zoom": {"absolute": float("inf")},
        },
        "move_wait": {"timed_out": True},
    }
    result = {**DETAIL, "current_move": move, "move_result": "failed", "last_move_success": False}

    text = executor_text("run", result)

    assert {
        "move: failed",
        "final_pan: 0.1",
        "final_tilt: 0.7",
        "final_zoom: unavailable",
        "pan_error_degrees: 0.0",
        "tilt_error: 0.5",
        "zoom_error: unavailable",
        "verification_timed_out: True",
    } <= set(text.splitlines())
    assert "plan" not in text

def test_run_text_uses_current_cycle_not_historical_move():
    value = {**DETAIL, "movement_due": False, "move_result": "not_due"}
    text = executor_text("run", value)
    assert "move: skipped" in text and "reason: not_due" in text
    assert "desired_pan" not in text and "final_pan" not in text

def test_status_text_includes_concise_astronomy_refresh_timing():
    text = executor_text("status", {"paused": False, "last_astronomy_refresh": "x", "next_astronomy_refresh_due": "y", "configured_astronomy_refresh_interval_minutes": 360})
    assert "last astronomy refresh: x" in text and "next astronomy refresh due: y" in text
