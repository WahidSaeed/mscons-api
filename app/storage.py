"""Persistence of accepted messages and validation reports (JSON documents in SQLite)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.db import Database

JsonDocument = dict[str, Any]


@dataclass(frozen=True)
class StoredDocument:
    id: str
    created_at: str
    document: JsonDocument


class DuplicateInterchangeError(Exception):
    def __init__(self, existing_id: str) -> None:
        super().__init__(f"Interchange already received as {existing_id}")
        self.existing_id = existing_id


class MessageRepository:
    def __init__(self, database: Database) -> None:
        self._db = database

    def add(self, sender_id: str, control_reference: str, document: JsonDocument) -> StoredDocument:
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
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT id FROM mscons_message WHERE sender_id = ? AND control_reference = ?",
                (sender_id, control_reference),
            ).fetchone()
        return row["id"] if row else None

    def get(self, message_id: str) -> StoredDocument | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM mscons_message WHERE id = ?", (message_id,)
            ).fetchone()
        return (
            StoredDocument(row["id"], row["received_at"], json.loads(row["document"]))
            if row
            else None
        )

    def list(self) -> list[StoredDocument]:
        with self._db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM mscons_message ORDER BY received_at DESC"
            ).fetchall()
        return [StoredDocument(r["id"], r["received_at"], json.loads(r["document"])) for r in rows]

    def delete(self, message_id: str) -> bool:
        with self._db.connect() as connection:
            cursor = connection.execute("DELETE FROM mscons_message WHERE id = ?", (message_id,))
        return cursor.rowcount > 0


class ValidationReportRepository:
    def __init__(self, database: Database) -> None:
        self._db = database

    def add(self, valid: bool, document: JsonDocument) -> StoredDocument:
        stored = StoredDocument(_new_id(), _now(), document)
        with self._db.connect() as connection:
            connection.execute(
                "INSERT INTO validation_report (id, created_at, valid, document) "
                "VALUES (?, ?, ?, ?)",
                (stored.id, stored.created_at, int(valid), json.dumps(document)),
            )
        return stored

    def get(self, report_id: str) -> StoredDocument | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM validation_report WHERE id = ?", (report_id,)
            ).fetchone()
        return (
            StoredDocument(row["id"], row["created_at"], json.loads(row["document"]))
            if row
            else None
        )


def _new_id() -> str:
    return str(uuid.uuid4())


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
