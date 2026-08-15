"""Project-owned normalized PTZ values; no ONVIF-library objects escape here."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Any

@dataclass(frozen=True)
class Range:
    minimum: float; maximum: float; uri: str | None = None
    def contains(self, value: float) -> bool: return self.minimum <= value <= self.maximum
@dataclass(frozen=True)
class Position:
    pan: float | None = None; tilt: float | None = None; zoom: float | None = None
    def as_dict(self) -> dict[str, Any]: return asdict(self)
@dataclass(frozen=True)
class PtzStatus:
    """A normalized PTZ status response, independent of the ONVIF client."""
    position: Position
    move_status: str = "unsupported"
    def as_dict(self) -> dict[str, Any]:
        return {"position": self.position.as_dict(), "move_status": self.move_status}
@dataclass(frozen=True)
class Profile:
    token: str; name: str | None; ptz_configuration_token: str | None
    def as_dict(self) -> dict[str, Any]: return asdict(self)
@dataclass(frozen=True)
class Capabilities:
    pan: Range | None = None; tilt: Range | None = None; zoom: Range | None = None
    absolute_move: bool = False; ptz_service: bool = False
    def as_dict(self) -> dict[str, Any]:
        return {"pan": asdict(self.pan) if self.pan else None, "tilt": asdict(self.tilt) if self.tilt else None, "zoom": asdict(self.zoom) if self.zoom else None, "absolute_move": self.absolute_move, "ptz_service": self.ptz_service}
@dataclass(frozen=True)
class ResolvedPtzTarget:
    source_kind: str; source_azimuth_degrees: float; pan: float
    raw_pan: float; pan_wrapped: bool; calibration_model_version: int; calibration_fit_at: str | None
    tilt: float | None = None; zoom: float | None = None
    target_azimuth_degrees: float | None = None; azimuth_preference_applied: bool = False
    def as_dict(self) -> dict[str, Any]: return asdict(self)
