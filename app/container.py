"""Composition root: builds and wires every object once at startup."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.config import Settings
from app.db import Database
from app.masterdata.repository import SqliteMasterData
from app.rules.store import RuleSetStore
from app.services.message_service import MessageService
from app.services.processor import MsconsProcessor
from app.storage import MessageRepository, ValidationReportRepository


class Container:
    def __init__(
        self, settings: Settings, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self.settings = settings
        self.database = Database(settings.database_path)
        self.rule_sets = RuleSetStore(settings.rules_directory)  # YAML, hot-reloaded
        self.master_data = SqliteMasterData(self.database)
        self.processor = MsconsProcessor(self.rule_sets, self.master_data, clock=clock)
        self.messages = MessageService(
            self.processor,
            MessageRepository(self.database),
            ValidationReportRepository(self.database),
        )

    def start(self) -> None:
        self.database.initialize()
        self.rule_sets.list()  # load the rules now: invalid files fail at startup, not later
        if self.settings.seed_on_startup:
            self._seed_master_data()

    def _seed_master_data(self) -> None:
        if self.master_data.is_empty() and self.settings.master_data_seed.exists():
            self.master_data.load_seed(self.settings.master_data_seed)
