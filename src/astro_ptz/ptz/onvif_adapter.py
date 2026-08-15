"""ONVIF-python adapter. Read-only methods never call a movement operation."""
from __future__ import annotations
from typing import Any, Callable
from ..config import Config
from .models import Capabilities, Position, Profile, PtzStatus, Range

class PtzError(RuntimeError): pass
def get(value: Any, name: str, default: Any = None) -> Any: return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)
def coordinate_range(space: Any, axis: str) -> Range | None:
    if space is None: return None
    value = get(space, axis)
    if value is None: return None
    try: return Range(float(get(value, "Min")), float(get(value, "Max")), get(space, "URI"))
    except (TypeError, ValueError): return None

class OnvifPtzAdapter:
    def __init__(self, config: Config, client_factory: Callable[..., Any] | None = None) -> None:
        self.config = config; self.client_factory = client_factory; self.client: Any = None
    def connect(self) -> None:
        if not self.config.camera_host: raise PtzError("Camera is not configured")
        try:
            if self.client_factory is None:
                from onvif import ONVIFClient
                self.client = ONVIFClient(self.config.camera_host, self.config.camera_port, self.config.camera_username, self.config.camera_password, timeout=int(self.config.http_timeout_seconds))
            else: self.client = self.client_factory(self.config.camera_host, self.config.camera_port, self.config.camera_username, self.config.camera_password)
        except Exception as exc: raise PtzError(f"Unable to connect to ONVIF camera: {type(exc).__name__}") from exc
    def _services(self) -> tuple[Any, Any]:
        if self.client is None: self.connect()
        try: return self.client.media(), self.client.ptz()
        except Exception as exc: raise PtzError(f"Unable to access ONVIF media/PTZ services: {type(exc).__name__}") from exc
    def profiles(self) -> list[Profile]:
        media, _ = self._services()
        try: items = media.GetProfiles()
        except Exception as exc: raise PtzError(f"Unable to read ONVIF media profiles: {type(exc).__name__}") from exc
        return [Profile(str(get(item, "token")), get(item, "Name"), get(get(item, "PTZConfiguration"), "token")) for item in items]
    def selected_profile(self) -> Profile:
        profiles = self.profiles(); wanted = self.config.camera_ptz_profile_token
        if wanted:
            found = next((profile for profile in profiles if profile.token == wanted), None)
            if found is None: raise PtzError("Configured PTZ profile token was not found")
            return found
        found = next((profile for profile in profiles if profile.ptz_configuration_token), None)
        if found is None: raise PtzError("Camera has no PTZ-enabled media profile")
        return found
    def position(self) -> Position:
        return self.status().position
    def status(self) -> PtzStatus:
        _, ptz = self._services(); profile = self.selected_profile()
        try: status = ptz.GetStatus(profile.token)
        except Exception as exc: raise PtzError(f"Unable to read current PTZ position: {type(exc).__name__}") from exc
        position = get(status, "Position")
        pan_tilt, zoom = get(position, "PanTilt"), get(position, "Zoom")
        return PtzStatus(
            Position(_number(get(pan_tilt, "x")), _number(get(pan_tilt, "y")), _number(get(zoom, "x"))),
            _move_status(get(status, "MoveStatus")),
        )
    def capabilities(self) -> Capabilities:
        _, ptz = self._services(); profile = self.selected_profile()
        if not profile.ptz_configuration_token: return Capabilities(ptz_service=True)
        try: options = ptz.GetConfigurationOptions(profile.ptz_configuration_token)
        except Exception as exc: raise PtzError(f"Unable to read PTZ configuration options: {type(exc).__name__}") from exc
        spaces = get(options, "Spaces"); absolute = get(spaces, "AbsolutePanTiltPositionSpace", []) or []
        pan = coordinate_range(absolute[0], "XRange") if absolute else None; tilt = coordinate_range(absolute[0], "YRange") if absolute else None
        zoom_spaces = get(spaces, "AbsoluteZoomPositionSpace", []) or []; zoom = coordinate_range(zoom_spaces[0], "XRange") if zoom_spaces else None
        operations = getattr(ptz, "operations", lambda: [])()
        return Capabilities(pan, tilt, zoom, "AbsoluteMove" in operations or pan is not None, True)
    def info(self) -> dict[str, Any]:
        profile = self.selected_profile(); capabilities = self.capabilities()
        return {"selected_profile": profile.as_dict(), "capabilities": capabilities.as_dict()}
    def send_absolute_move(self, pan: float, tilt: float, zoom: float | None = None) -> None:
        caps = self.capabilities(); self._validate(caps.pan, pan, "pan"); self._validate(caps.tilt, tilt, "tilt")
        if zoom is not None: self._validate(caps.zoom, zoom, "zoom")
        if not caps.absolute_move: raise PtzError("Camera does not report absolute PTZ movement")
        _, ptz = self._services(); profile = self.selected_profile(); position: dict[str, Any] = {"PanTilt": {"x": pan, "y": tilt}}
        if zoom is not None: position["Zoom"] = {"x": zoom}
        try: ptz.AbsoluteMove(profile.token, position)
        except Exception as exc: raise PtzError(f"Absolute PTZ move failed: {type(exc).__name__}") from exc
    def move_absolute(self, pan: float, tilt: float, zoom: float | None = None) -> Position:
        """Compatibility command: send one move, then take one immediate reading."""
        self.send_absolute_move(pan, tilt, zoom)
        return self.position()
    @staticmethod
    def _validate(space: Range | None, value: float, name: str) -> None:
        if space is None: raise PtzError(f"Camera did not report an absolute {name} range")
        if not space.contains(value): raise PtzError(f"Requested {name} is outside camera-reported range")
def _number(value: Any) -> float | None:
    try: return float(value) if value is not None else None
    except (TypeError, ValueError): return None

def _move_status(value: Any) -> str:
    """Normalize optional ONVIF MoveStatus without exposing library objects."""
    if value is None:
        return "unsupported"
    # ONVIF normally supplies MoveStatus.PanTilt as IDLE or MOVING.
    raw = get(value, "PanTilt", value)
    text = str(raw).strip().lower()
    if text in {"idle", "moving", "unknown"}:
        return text
    return "unknown"
