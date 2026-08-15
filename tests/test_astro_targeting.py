import pytest
from astro_ptz.ptz.astro_targeting import AstroTargetAzimuthPreference
from astro_ptz.ptz.circular_pan import shortest_circular_delta
from astro_ptz.ptz.fitting import fit, resolve
def test_linear_preference_clips_and_preserves_source_semantics():
    preference = AstroTargetAzimuthPreference(0, 215)
    assert preference.apply(72) == (72, False)
    assert preference.apply(287.52) == (215, True)
    assert AstroTargetAzimuthPreference(50, 215).apply(20) == (50, True)
@pytest.mark.parametrize("minimum,maximum", [(216, 215), (-1, 215), (0, 360), (float('nan'), 215)])
def test_invalid_preference_rejected(minimum, maximum):
    with pytest.raises(ValueError): AstroTargetAzimuthPreference(minimum, maximum)

def test_preferred_moonrise_sunset_and_overnight_endpoints_use_shortest_pan_paths():
    points = [{"id": str(i), "azimuth_degrees": a, "pan": p} for i, (a, p) in enumerate([(8,.801972210),(53,-.946416676),(105,-.658972204),(204,-.107722223),(320,.560361087),(353,.760999978)])]
    model = fit(points, 4, 8)["model"]; preference = AstroTargetAzimuthPreference(0, 215)
    moon, sunset, sunrise = (preference.apply(value)[0] for value in (93.99, 287.52, 72.0))
    moon_pan, sunset_pan, sunrise_pan = (resolve(model, value)["resolved_pan"] for value in (moon, sunset, sunrise))
    assert sunset == 215 and moon == 93.99 and sunrise == 72.0
    # Both legs use the existing shortest circular displacement from preferred endpoints.
    assert abs(shortest_circular_delta(moon_pan, sunset_pan, -1, 1)) <= 1
    assert abs(shortest_circular_delta(sunset_pan, sunrise_pan, -1, 1)) <= 1
