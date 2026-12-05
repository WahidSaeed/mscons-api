"""Use cases of the API: receive a message, or validate it without storing (dry run)."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.processor import MsconsProcessor
from app.services.report import ProcessingReport, build_report
from app.storage import DuplicateInterchangeError, MessageRepository, StoredDocument


@dataclass(frozen=True)
class Accepted:
    stored: StoredDocument


@dataclass(frozen=True)
class Rejected:
    report: ProcessingReport


@dataclass(frozen=True)
class Duplicate:
    existing_id: str


IngestOutcome = Accepted | Rejected | Duplicate


class MessageService:
    def __init__(self, processor: MsconsProcessor, messages: MessageRepository) -> None:
        self._processor = processor
        self._messages = messages

    def ingest(self, text: str) -> IngestOutcome:
        """Store the interchange only if it passes every check (like a positive CONTRL)."""
        result = self._processor.process(text)
        report = build_report(result)
        if not result.valid or result.interchange is None:
            return Rejected(report)
        try:
            stored = self._messages.add(
                result.interchange.sender_id or "",
                result.interchange.control_reference or "",
                report.model_dump(mode="json", by_alias=True),
            )
        except DuplicateInterchangeError as duplicate:
            return Duplicate(duplicate.existing_id)
        return Accepted(stored)

    def validate(self, text: str) -> ProcessingReport:
        """Dry run: always returns the full report, never stores anything."""
        return build_report(self._processor.process(text))
