"""Small, serialization-friendly scheduling domain models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


def iso_time(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None: raise ValueError("datetime must be timezone-aware")
    return value.isoformat(timespec="seconds")

def epoch_ms(value: datetime) -> int: return int(value.timestamp() * 1000)

@dataclass(frozen=True)
class Position:
    kind: str
    azimuth: float
    def as_dict(self) -> dict[str, Any]: return {"kind": self.kind, "azimuth": self.azimuth}

@dataclass(frozen=True)
class Boundary:
    time: datetime; type: str; position: Position; source_date: str

@dataclass(frozen=True)
class Segment:
    id: str; type: str; purpose: str; start: datetime; end: datetime
    start_position: Position; end_position: Position
    source_start_boundary: str; source_end_boundary: str
    source_date: str
    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "purpose": self.purpose,
            "start_time": iso_time(self.start), "start_timestamp": epoch_ms(self.start),
            "end_time": iso_time(self.end), "end_timestamp": epoch_ms(self.end),
            "start_position": self.start_position.as_dict(), "end_position": self.end_position.as_dict(),
            "source_start_boundary": self.source_start_boundary,
            "source_end_boundary": self.source_end_boundary}
