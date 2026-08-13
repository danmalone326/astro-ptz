"""Timezone-aware serialization helpers for generated state metadata."""
from __future__ import annotations

from datetime import datetime


def local_iso(value: datetime) -> str:
    """Serialize an aware instant using the host's local UTC offset."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    return value.astimezone().isoformat(timespec="seconds")


def localize_metadata(value: object) -> object:
    """Convert an existing valid ISO-8601 metadata timestamp to local time."""
    if not isinstance(value, str):
        return value
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return local_iso(parsed)
    except ValueError:
        # Preserve malformed legacy diagnostic data rather than masking it.
        return value
