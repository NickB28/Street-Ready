"""A small JSON cache on disk, with time-to-live rules and atomic writes."""

import hashlib
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from sgair.client import ApiError, SchemaError


class Cache:
    def __init__(self, directory: Path, clock: Callable[[], float] = time.time) -> None:
        self._dir = directory
        self._clock = clock

    def _path(self, key: str) -> Path:
        return self._dir / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")

    def read(self, key: str) -> tuple[Any, float] | None:
        """Return (value, age in seconds), or None if missing or corrupted."""
        try:
            saved = json.loads(self._path(key).read_text(encoding="utf-8"))
            return saved["value"], self._clock() - float(saved["saved_at"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def write(self, key: str, value: Any) -> None:
        """Write to a temp file, then swap it in, so a crash never leaves half a file."""
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._path(key)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"saved_at": self._clock(), "value": value}), encoding="utf-8")
        os.replace(tmp, path)


def ttl_for(date: str | None, today: str) -> float | None:
    """Seconds a cached answer stays fresh. None means it never goes stale."""
    if date is None:
        return 60.0
    if date[:10] < today:
        return None
    return 300.0


def cached(
    cache: Cache,
    key: str,
    ttl: float | None,
    fetch: Callable[[], Any],
    warn: Callable[[str], None],
) -> Any:
    hit = cache.read(key)
    if hit is not None and (ttl is None or hit[1] < ttl):
        return hit[0]
    try:
        value = fetch()
    except (httpx.HTTPError, ApiError, SchemaError):
        if hit is None:
            raise
        warn(f"warning: could not reach the API, showing data that is {hit[1]:.0f}s old")
        return hit[0]
    cache.write(key, value)
    return value
