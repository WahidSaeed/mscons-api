"""Use cases of the API: receive a message, validate without storing, read, delete."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.processor import MsconsProcessor
from app.services.report import ProcessingReport, build_report
from app.storage import (
    DuplicateInterchangeError,
    MessageRepository,
    StoredDocument,
    ValidationReportRepository,
)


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
    def __init__(
        self,
        processor: MsconsProcessor,
        messages: MessageRepository,
        reports: ValidationReportRepository,
    ) -> None:
        self._processor = processor
        self._messages = messages
        self._reports = reports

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
                _document(report),
            )
        except DuplicateInterchangeError as duplicate:
            return Duplicate(duplicate.existing_id)
        return Accepted(stored)

    def validate(self, text: str) -> StoredDocument:
        """Dry run: always produces a report, never stores the message itself."""
        report = build_report(self._processor.process(text))
        return self._reports.add(report.valid, _document(report))

    def get(self, message_id: str) -> StoredDocument | None:
        return self._messages.get(message_id)

    def list(self) -> list[StoredDocument]:
        return self._messages.list()

    def delete(self, message_id: str) -> bool:
        return self._messages.delete(message_id)

    def get_report(self, report_id: str) -> StoredDocument | None:
        return self._reports.get(report_id)


def _document(report: ProcessingReport) -> dict[str, object]:
    return report.model_dump(mode="json", by_alias=True)
