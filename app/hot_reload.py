"""A value loaded from YAML files that reloads itself when the files change.

Before every read the files' modification times and sizes are compared with the last load. If a
file was added, changed or removed, the value is loaded again, so an edit applies to the next
request without restarting the API. If the edited files are invalid, the last valid value stays
active and the error is logged and kept in ``last_error``. Invalid files at startup fail fast:
there is nothing valid to fall back to.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

logger = logging.getLogger(__name__)

Fingerprint = tuple[tuple[str, int, int], ...]


class HotReloaded[T]:
    """Holds a value loaded from files and reloads it when the files change.

    Call ``current()`` before every use. Thread-safe: requests run in worker threads.
    """

    def __init__(
        self,
        name: str,
        files: Callable[[], Iterable[Path]],
        load: Callable[[], T],
        errors: tuple[type[Exception], ...],
    ) -> None:
        """Set up the reloader; nothing is loaded until the first ``current()``.

        ``name`` appears in log and ``/health`` messages, ``files`` lists the files to watch,
        ``load`` builds the value from them, and ``errors`` are the exceptions that mean an invalid
        edit.
        """
        self._name = name
        self._files = files
        self._load = load
        self._errors = errors
        self._lock = threading.Lock()
        self._fingerprint: Fingerprint | None = None
        self._value: T | None = None
        self.last_error: str | None = None

    def current(self) -> T:
        """Return the value, reloading it first if any watched file changed.

        Raises on the first load if the files are invalid (fail fast at startup). Later invalid
        edits keep the previous value and set ``last_error``.
        """
        with self._lock:
            fingerprint = self._scan()
            if fingerprint != self._fingerprint:
                self._reload(fingerprint)
            assert self._value is not None  # the first load either succeeded or raised
            return self._value

    def _scan(self) -> Fingerprint:
        """Fingerprint of the watched files: (path, modified time in ns, size) for each, sorted."""
        stats = ((path, path.stat()) for path in sorted(self._files()))
        return tuple((str(path), stat.st_mtime_ns, stat.st_size) for path, stat in stats)

    def _reload(self, fingerprint: Fingerprint) -> None:
        """Load the value again; on a broken edit keep the old value and record the error."""
        first_load = self._fingerprint is None
        try:
            value = self._load()
        except self._errors as error:
            if first_load:
                raise
            self.last_error = f"{self._name} not reloaded, previous version still active: {error}"
            logger.error(self.last_error)
        else:
            self._value = value
            self.last_error = None
            if not first_load:
                logger.info("%s reloaded", self._name)
        self._fingerprint = fingerprint  # don't retry a broken edit on every request
