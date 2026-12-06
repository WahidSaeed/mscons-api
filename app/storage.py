"""Persistence of accepted interchanges (JSON documents in SQLite), used to reject duplicates."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.db import Database

JsonDocument = dict[str, Any]
"""A JSON object as Python dict, e.g. the report of an accepted interchange."""


@dataclass(frozen=True)
class StoredDocument:
    """An accepted interchange as stored: its ID, when it arrived, and the report JSON."""

    id: str
    """UUID assigned when the interchange was accepted."""
    created_at: str
    """When it was accepted, ISO 8601 in UTC."""
    document: JsonDocument
    """The full report JSON (header, business view, segments)."""


class DuplicateInterchangeError(Exception):
    """The same sender already sent an interchange with this UNB control reference."""

    def __init__(self, existing_id: str) -> None:
        """``existing_id`` is the ID of the interchange stored earlier."""
        super().__init__(f"Interchange already received as {existing_id}")
        self.existing_id = existing_id


class MessageRepository:
    """Stores accepted interchanges and finds duplicates (sender + control reference)."""

    def __init__(self, database: Database) -> None:
        """Use ``database`` for every read and write."""
        self._db = database

    def add(self, sender_id: str, control_reference: str, document: JsonDocument) -> StoredDocument:
        """Store an accepted interchange; raise ``DuplicateInterchangeError`` if already there.

        The UNIQUE constraint also catches two parallel requests that both passed the first check.
        """
        existing = self.find_by_interchange(sender_id, control_reference)
        if existing is not None:
            raise DuplicateInterchangeError(existing)
        stored = StoredDocument(_new_id(), _now(), document)
        row = (stored.id, stored.created_at, sender_id, control_reference, json.dumps(document))
        try:
            with self._db.connect() as connection:
                connection.execute(
                    """INSERT INTO mscons_message
                       (id, received_at, sender_id, control_reference, document)
                       VALUES (?, ?, ?, ?, ?)""",
                    row,
                )
        except sqlite3.IntegrityError:
            # Another request stored the same interchange between our check and this insert;
            # the UNIQUE (sender_id, control_reference) constraint caught it.
            winner = self.find_by_interchange(sender_id, control_reference)
            if winner is None:
                raise
            raise DuplicateInterchangeError(winner) from None
        return stored

    def find_by_interchange(self, sender_id: str, control_reference: str) -> str | None:
        """ID of the stored interchange from this sender with this reference, or ``None``."""
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT id FROM mscons_message WHERE sender_id = ? AND control_reference = ?",
                (sender_id, control_reference),
            ).fetchone()
        return row["id"] if row else None


def _new_id() -> str:
    """A new random UUID as text."""
    return str(uuid.uuid4())


def _now() -> str:
    """The current time in UTC, ISO 8601 to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")
