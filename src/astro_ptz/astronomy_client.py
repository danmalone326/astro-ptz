"""HTTP range client; astronomy calculations remain in the external API."""
from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen


class AstronomyClientError(RuntimeError): pass

def build_request_url(base_url: str, latitude: float, longitude: float, start: str, end: str) -> str:
    separator = "&" if "?" in base_url else "?"
    query = urlencode({"lat": f"{latitude:.5f}", "lng": f"{longitude:.5f}", "date_start": start, "date_end": end, "time_format": "iso8601"})
    return base_url + separator + query

class AstronomyClient:
    def __init__(self, timeout_seconds: float = 20.0) -> None: self.timeout_seconds = timeout_seconds
    def fetch_days(self, url: str) -> list[dict[str, Any]]:
        try:
            with urlopen(url, timeout=self.timeout_seconds) as response:
                if not 200 <= response.status < 300: raise AstronomyClientError(f"HTTP {response.status}")
                raw = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise AstronomyClientError(f"Astronomy request failed: {exc}") from exc
        try: payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc: raise AstronomyClientError(f"Invalid JSON response: {exc}") from exc
        days = payload.get("days") if isinstance(payload, dict) else None
        if not isinstance(days, list): raise AstronomyClientError("Response does not contain a days array")
        validated: list[dict[str, Any]] = []
        for day in days:
            if not isinstance(day, dict) or not isinstance(day.get("date"), str):
                raise AstronomyClientError("Response contains malformed day record")
            validated.append(day)
        return validated
