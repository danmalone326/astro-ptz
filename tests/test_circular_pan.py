import pytest
from astro_ptz.ptz.circular_pan import interpolate_circular_pan, shortest_circular_delta

def circular_distance(left, right, period=2): return abs(((left - right + period / 2) % period) - period / 2)

def test_shortest_path_without_seam_and_tie_rule():
    assert shortest_circular_delta(-.8, -.2, -1, 1) == pytest.approx(.6)
    assert shortest_circular_delta(-.5, .5, -1, 1) == 1
    assert shortest_circular_delta(.5, -.5, -1, 1) == -1

def test_shortest_path_crosses_seam_in_both_directions():
    forward = interpolate_circular_pan(.8, -.8, .5, -1, 1)
    reverse = interpolate_circular_pan(-.8, .8, .5, -1, 1)
    assert forward["signed_delta"] == pytest.approx(.4) and forward["crosses_seam"] and forward["pan"] == pytest.approx(-1)
    assert reverse["signed_delta"] == pytest.approx(-.4) and reverse["crosses_seam"] and reverse["pan"] == pytest.approx(-1)

def test_non_default_range_and_transition_endpoints():
    start, end = 10., 14.
    assert shortest_circular_delta(start, end, 10, 16) == pytest.approx(-2)
    initial = interpolate_circular_pan(start, end, 0, 10, 16)
    final = interpolate_circular_pan(start, end, .999999, 10, 16)
    assert initial["pan"] == start and abs(final["pan"] - end) < 1e-5

def test_no_extra_turns_and_progress_bounds():
    value = interpolate_circular_pan(.95, -.95, .5, -1, 1)
    assert abs(value["signed_delta"]) <= 1 and -1 <= value["pan"] < 1
    with pytest.raises(ValueError): interpolate_circular_pan(0, .1, 1, -1, 1)
