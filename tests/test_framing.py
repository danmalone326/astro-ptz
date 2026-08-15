import pytest
from astro_ptz.ptz.framing import FramingError, FramingPolicy

VALID = {"sunrise": {"tilt": -.9, "zoom": .2}, "sunset": {"tilt": -.8, "zoom": .3}, "moonrise": {"tilt": -.7, "zoom": .6}}
def test_framing_policy_validates_required_kinds_and_values():
    assert FramingPolicy(VALID).get("moonrise").zoom == .6
    for value in ({}, {"sunrise": VALID["sunrise"], "sunset": VALID["sunset"]}, {**VALID, "sunrise": {"tilt": 0}}, {**VALID, "sunset": {"tilt": "bad", "zoom": 0}}):
        with pytest.raises(FramingError): FramingPolicy(value)
    with pytest.raises(FramingError): FramingPolicy(VALID).get("unknown")
