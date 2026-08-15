"""Automatic astronomical target azimuth preference, not a camera limit."""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite
@dataclass(frozen=True)
class AstroTargetAzimuthPreference:
    minimum: float; maximum: float
    def __post_init__(self):
        if not all(isfinite(x) for x in (self.minimum, self.maximum)) or not 0 <= self.minimum <= self.maximum < 360: raise ValueError("Astro target azimuth preference must satisfy 0 <= min <= max < 360")
    def apply(self, source: float) -> tuple[float, bool]:
        target = min(max(source, self.minimum), self.maximum); return target, target != source
