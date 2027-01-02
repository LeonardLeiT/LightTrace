"""Atomic JSON files, per-key locks and timestamps for workspace storage."""

import json
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

INDENT = 2


def utc_now() -> datetime:
    """Return the current time in UTC.

    Returns:
        datetime: Timezone-aware UTC timestamp.
    """
    return datetime.now(timezone.utc)


def write_json(
    path: Path,
    data: dict[str, Any],
) -> None:
    """Replace a JSON file atomically.

    Args:
        path (Path): Target file, created if absent.
        data (dict): JSON-serializable content.

    Returns:
        None: The file holds the new content.

    Raises:
        OSError: If the temporary file cannot be written or moved.
        TypeError: If the content is not JSON-serializable.
    """
    text = json.dumps(data, ensure_ascii=False, indent=INDENT)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(
    path: Path,
) -> dict[str, Any]:
    """Read a JSON object.

    Args:
        path (Path): Source file.

    Returns:
        dict: Parsed content.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the content is not a JSON object.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not contain a JSON object")
    return data


class KeyedLocks:
    """One lock per key, created on first use."""

    def __init__(self) -> None:
        """Create an empty set of locks."""
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @contextmanager
    def acquire(
        self,
        key: str,
    ) -> Iterator[None]:
        """Hold the lock of one key for the duration of the block.

        Args:
            key (str): Lock name, usually the path of the file being changed.

        Yields:
            None: The key is locked while the block runs.
        """
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            yield
