from types import SimpleNamespace as NS
import pytest
from astro_ptz.ptz.calibration import CalibrationService
from astro_ptz.ptz.onvif_adapter import OnvifPtzAdapter, PtzError

class Ptz:
    def __init__(self): self.moves = []
    def operations(self): return ["GetStatus", "AbsoluteMove"]
    def GetStatus(self, profile_token): return NS(Position=NS(PanTilt=NS(x=0.2, y=-0.1), Zoom=NS(x=0.3)))
    def GetConfigurationOptions(self, configuration_token):
        return NS(Spaces=NS(AbsolutePanTiltPositionSpace=[NS(URI="urn:ptz", XRange=NS(Min=-1, Max=1), YRange=NS(Min=-.5, Max=.5))], AbsoluteZoomPositionSpace=[NS(URI="urn:zoom", XRange=NS(Min=0, Max=1))]))
    def AbsoluteMove(self, profile_token, position): self.moves.append((profile_token, position))
class Camera:
    def __init__(self): self.ptz_service = Ptz()
    def media(self): return NS(GetProfiles=lambda: [NS(token="video", Name="Video", PTZConfiguration=NS(token="ptz-config")), NS(token="still", Name="Still", PTZConfiguration=None)])
    def ptz(self): return self.ptz_service

def adapter(config):
    config = config.__class__(**{**config.__dict__, "camera_host": "192.0.2.10", "camera_username": "user", "camera_password": "secret"})
    camera = Camera(); return OnvifPtzAdapter(config, lambda *args: camera), camera

def test_inspection_normalizes_without_movement(config):
    subject, camera = adapter(config)
    assert subject.selected_profile().token == "video"
    assert subject.position().pan == .2
    assert subject.status().move_status == "unsupported"
    caps = subject.capabilities(); assert caps.pan.minimum == -1 and caps.tilt.maximum == .5 and caps.zoom.maximum == 1
    assert camera.ptz_service.moves == []

def test_status_normalizes_optional_onvif_move_status(config):
    subject, _ = adapter(config)
    class Moving(Ptz):
        def GetStatus(self, profile_token):
            return NS(Position=NS(PanTilt=NS(x=.2, y=-.1), Zoom=NS(x=.3)), MoveStatus=NS(PanTilt="MOVING"))
    subject.client_factory = lambda *args: NS(media=lambda: NS(GetProfiles=lambda: [NS(token="video", Name="Video", PTZConfiguration=NS(token="ptz-config"))]), ptz=lambda: Moving())
    assert subject.status().move_status == "moving"

def test_absolute_move_is_explicit_and_range_checked(config):
    subject, camera = adapter(config)
    with pytest.raises(PtzError): subject.move_absolute(2, 0)
    assert camera.ptz_service.moves == []
    subject.move_absolute(.4, .1, .5)
    assert camera.ptz_service.moves[0][1]["PanTilt"]["x"] == .4

def test_onvif_option_errors_are_concise(config):
    subject, _ = adapter(config)
    class Broken(Ptz):
        def GetConfigurationOptions(self, configuration_token): raise ValueError("library detail")
    subject.client_factory = lambda *args: NS(media=lambda: NS(GetProfiles=lambda: [NS(token="video", Name="Video", PTZConfiguration=NS(token="ptz-config"))]), ptz=lambda: Broken())
    with pytest.raises(PtzError, match="Unable to read PTZ configuration options: ValueError"):
        subject.capabilities()

def test_calibration_persists_add_list_remove(config):
    service = CalibrationService(config)
    point = service.add(123.4, adapter(config)[0].position(), "marker")
    assert service.list()["points"][0]["pan"] == .2
    assert service.remove(point["id"])
    assert service.list()["points"] == []

def test_no_ptz_profile_is_a_safe_error(config):
    subject, _ = adapter(config)
    subject.client_factory = lambda *args: NS(media=lambda: NS(GetProfiles=lambda: [NS(token="x", Name="x", PTZConfiguration=None)]), ptz=lambda: Ptz())
    with pytest.raises(PtzError): subject.selected_profile()
