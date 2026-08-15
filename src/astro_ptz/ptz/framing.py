"""Static target-kind framing policy, separate from azimuth calibration."""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

REQUIRED_KINDS = ("sunrise", "sunset", "moonrise")
@dataclass(frozen=True)
class Framing:
    tilt: float; zoom: float
    def as_dict(self) -> dict[str, float]: return {"tilt": self.tilt, "zoom": self.zoom}
class FramingError(ValueError): pass
class FramingPolicy:
    def __init__(self, values: Mapping[str, Any]) -> None:
        if not isinstance(values, Mapping): raise FramingError("PTZ_FRAMING must be a mapping")
        self._values: dict[str, Framing] = {}
        for kind in REQUIRED_KINDS:
            item = values.get(kind)
            if not isinstance(item, Mapping): raise FramingError(f"PTZ_FRAMING requires {kind}")
            try: tilt, zoom = float(item["tilt"]), float(item["zoom"])
            except (KeyError, TypeError, ValueError) as exc: raise FramingError(f"PTZ_FRAMING {kind} requires numeric tilt and zoom") from exc
            if not isfinite(tilt) or not isfinite(zoom): raise FramingError(f"PTZ_FRAMING {kind} tilt and zoom must be finite")
            self._values[kind] = Framing(tilt, zoom)
    def get(self, kind: str) -> Framing:
        try: return self._values[kind]
        except KeyError as exc: raise FramingError(f"Unknown PTZ framing kind: {kind}") from exc
