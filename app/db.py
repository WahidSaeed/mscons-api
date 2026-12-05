"""SQLite holds only accepted interchanges, so the same interchange is not accepted twice.

Rules and master data are not stored here: they are YAML files, held in memory and reloaded on
change (``app/rules/store.py``, ``app/masterdata/store.py``)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS mscons_message (
    id                 TEXT PRIMARY KEY,
    received_at        TEXT NOT NULL,
    sender_id          TEXT NOT NULL,
    control_reference  TEXT NOT NULL,
    document           TEXT NOT NULL,
    UNIQUE (sender_id, control_reference)
);
"""


class Database:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def initialize(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
