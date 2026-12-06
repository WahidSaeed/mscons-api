"""Composition root: builds and wires every object once at startup."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.config import Settings
from app.db import Database
from app.masterdata.store import YamlMasterData
from app.rules.store import RuleSetStore
from app.services.message_service import MessageService
from app.services.processor import MsconsProcessor
from app.storage import MessageRepository


class Container:
    """Composition root: creates every service once at startup and injects its dependencies.

    One per app (singletons by wiring); tests build their own with a temporary database and a fixed
    clock.
    """

    def __init__(self, settings: Settings, clock: Callable[[], datetime] | None = None) -> None:
        """Build and wire the services. ``clock`` defaults to the current UTC time."""
        self.settings = settings
        clock = clock or (lambda: datetime.now(UTC))  # tests inject a fixed time
        self.database = Database(settings.database_path)
        self.rule_sets = RuleSetStore(settings.rules_directory)  # YAML, hot-reloaded
        self.master_data = YamlMasterData(settings.master_data_file)  # YAML, hot-reloaded
        self.processor = MsconsProcessor(self.rule_sets, self.master_data, clock=clock)
        self.messages = MessageService(self.processor, MessageRepository(self.database))

    def start(self) -> None:
        """Create the database table and load the YAML, so invalid files fail at startup."""
        self.database.initialize()
        # Load the YAML now: invalid files fail at startup, not on the first request.
        self.rule_sets.list()
        self.master_data.load()

    def configuration_errors(self) -> dict[str, str]:
        """Edits that could not be loaded (the previous valid version is still active)."""
        self.rule_sets.list()  # check the files now, not only on the next message
        self.master_data.load()
        errors = {"rules": self.rule_sets.last_error, "masterData": self.master_data.last_error}
        return {name: error for name, error in errors.items() if error}
