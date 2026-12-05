"""Persistence of received interchanges."""

from pathlib import Path

import pytest

from app.db import Database
from app.storage import DuplicateInterchangeError, MessageRepository


def test_duplicate_stored_by_a_parallel_request_is_reported_as_duplicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "test.db")
    database.initialize()
    repository = MessageRepository(database)
    first = repository.add("9900000000001", "IC20261101001", {})

    # Simulate the race: the pre-check runs before the other request's insert is visible.
    lookups = iter([None])
    original = repository.find_by_interchange
    monkeypatch.setattr(
        repository,
        "find_by_interchange",
        lambda sender, reference: next(lookups, None) or original(sender, reference),
    )

    with pytest.raises(DuplicateInterchangeError) as raised:
        repository.add("9900000000001", "IC20261101001", {})
    assert raised.value.existing_id == first.id
