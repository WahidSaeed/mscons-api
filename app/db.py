"""SQLite access: master data, received messages and validation reports.

Rules are not stored here; they are YAML files under ``rules/`` (see ``app/rules/store.py``)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
-- master data (normally from UTILMD) --------------------------------------------------
CREATE TABLE IF NOT EXISTS market_partner (
    mp_id  TEXT PRIMARY KEY,
    role   TEXT NOT NULL,
    name   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS metering_location (
    melo_id           TEXT PRIMARY KEY,
    meter_number      TEXT,
    configuration_id  TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS metering_location_obis (
    melo_id    TEXT NOT NULL REFERENCES metering_location(melo_id) ON DELETE CASCADE,
    obis_code  TEXT NOT NULL,
    PRIMARY KEY (melo_id, obis_code)
);

-- received messages and validation reports --------------------------------------------
CREATE TABLE IF NOT EXISTS mscons_message (
    id                 TEXT PRIMARY KEY,
    received_at        TEXT NOT NULL,
    sender_id          TEXT NOT NULL,
    control_reference  TEXT NOT NULL,
    document           TEXT NOT NULL,
    UNIQUE (sender_id, control_reference)
);

CREATE TABLE IF NOT EXISTS validation_report (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    valid       INTEGER NOT NULL,
    document    TEXT NOT NULL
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
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
