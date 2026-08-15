"""Bounded, read-only verification after a single explicit PTZ move."""
from __future__ import annotations

from dataclasses import dataclass
from time import monotonic, sleep
from typing import Any, Callable, Protocol

from .models import Position, PtzStatus


class StatusReader(Protocol):
    def position(self) -> Position: ...


@dataclass(frozen=True)
class MoveWaitResult:
    position: Position | None
    error: dict[str, float | bool] | None
    poll_count: int
    elapsed_seconds: float
    timed_out: bool
    move_status_supported: bool
    last_read_error: str | None = None
    last_move_status: str = "unsupported"

    @property
    def within_tolerance(self) -> bool:
        return self.error is not None and bool(self.error["within_tolerance"])

    def as_dict(self) -> dict[str, Any]:
        value: dict[str, Any] = {
            "poll_count": self.poll_count,
            "elapsed_seconds": self.elapsed_seconds,
            "timed_out": self.timed_out,
            "move_status_supported": self.move_status_supported,
            "last_move_status": self.last_move_status,
        }
        if self.last_read_error is not None:
            value["last_read_error"] = self.last_read_error
        return value


def read_status(adapter: StatusReader) -> PtzStatus:
    """Use richer adapter status when available, with a portable position fallback."""
    reader = getattr(adapter, "status", None)
    if callable(reader):
        status = reader()
        if isinstance(status, PtzStatus):
            return status
    return PtzStatus(adapter.position(), "unsupported")


def wait_for_completion(
    adapter: StatusReader,
    *,
    desired_pan: float,
    error_for: Callable[[float], dict[str, float | bool]],
    timeout_seconds: float,
    poll_interval_seconds: float,
    clock: Callable[[], float] = monotonic,
    sleeper: Callable[[float], None] = sleep,
) -> MoveWaitResult:
    """Poll after one move until position is verified or the bounded deadline passes.

    Position within tolerance is sufficient even if MoveStatus is unavailable or
    inaccurate. Read failures are retries, never movement retries.
    """
    started = clock()
    poll_count = 0
    supported = False
    last_position: Position | None = None
    last_error: dict[str, float | bool] | None = None
    last_read_error: str | None = None
    last_move_status = "unsupported"
    while True:
        try:
            status = read_status(adapter)
            poll_count += 1
            supported = supported or status.move_status != "unsupported"
            last_move_status = status.move_status
            if status.position.pan is not None:
                last_position = status.position
                last_error = error_for(status.position.pan)
                if bool(last_error["within_tolerance"]):
                    return MoveWaitResult(last_position, last_error, poll_count, clock() - started, False, supported, last_read_error, last_move_status)
            else:
                last_read_error = "Camera did not report pan during post-move verification"
        except Exception as exc:  # A transport failure is retried only until deadline.
            last_read_error = f"{type(exc).__name__}"

        elapsed = clock() - started
        if elapsed >= timeout_seconds:
            return MoveWaitResult(last_position, last_error, poll_count, elapsed, True, supported, last_read_error, last_move_status)
        sleeper(min(poll_interval_seconds, timeout_seconds - elapsed))
