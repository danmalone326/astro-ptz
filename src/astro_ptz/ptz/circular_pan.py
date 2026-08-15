"""Circular pan path planning independent of calibration and ONVIF transport."""
from __future__ import annotations
from .fitting import circular_wrap

EPSILON = 1e-9

def shortest_circular_delta(start: float, end: float, minimum: float, maximum: float) -> float:
    """Shortest signed circular displacement; exact half-period ties keep direct sign."""
    period = maximum - minimum
    if period <= 0: raise ValueError("Circular pan range is invalid")
    direct = end - start; half = period / 2
    if abs(abs(direct) - half) <= EPSILON: return half if direct >= 0 else -half
    delta = (direct + half) % period - half
    return delta

def interpolate_circular_pan(start: float, end: float, progress: float, minimum: float, maximum: float) -> dict[str, float | bool]:
    if not 0 <= progress < 1: raise ValueError("Transition progress must be in [0, 1)")
    delta = shortest_circular_delta(start, end, minimum, maximum)
    raw = start + progress * delta; pan = circular_wrap(raw, minimum, maximum)
    crosses = delta != 0 and (start + delta >= maximum or start + delta < minimum)
    return {"pan": pan, "raw_pan": raw, "signed_delta": delta, "pan_period": maximum - minimum, "crosses_seam": crosses, "pan_wrapped": pan != raw}
