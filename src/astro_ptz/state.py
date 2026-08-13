"""Linux advisory-locked, atomically replaced JSON files."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Iterator


class StateError(RuntimeError): pass
class StateCorruptionError(StateError): pass
class StateLockTimeout(StateError): pass


class JsonStateStore:
    def __init__(self, path: Path, lock_timeout: float = 10.0) -> None:
        self.path, self.lock_timeout = path, lock_timeout
        self.lock_path = path.with_suffix(path.suffix + ".lock")

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+") as lock_file:
            deadline = time.monotonic() + self.lock_timeout
            while True:
                try:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise StateLockTimeout(f"Timed out acquiring {self.lock_path}")
                    time.sleep(0.05)
            try: yield
            finally: fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def read_unlocked(self, default: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.path.exists(): return dict(default or {})
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StateCorruptionError(f"Cannot read valid JSON state {self.path}: {exc}") from exc
        if not isinstance(value, dict): raise StateCorruptionError(f"State {self.path} must be a JSON object")
        return value

    def read(self, default: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.locked(): return self.read_unlocked(default)

    def write_unlocked(self, data: dict[str, Any]) -> None:
        try: payload = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        except (TypeError, ValueError) as exc: raise StateError(f"State is not JSON serializable: {exc}") from exc
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, self.path)
            directory_fd = os.open(self.path.parent, os.O_DIRECTORY)
            try: os.fsync(directory_fd)
            finally: os.close(directory_fd)
        except Exception:
            try: os.unlink(temporary)
            except FileNotFoundError: pass
            raise

    def write(self, data: dict[str, Any]) -> None:
        with self.locked(): self.write_unlocked(data)
