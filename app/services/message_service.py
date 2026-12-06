"""Use cases of the API: receive a message, or validate it without storing (dry run)."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.processor import MsconsProcessor
from app.services.report import ProcessingReport, build_report
from app.storage import DuplicateInterchangeError, MessageRepository, StoredDocument


@dataclass(frozen=True)
class Accepted:
    """``ingest`` outcome: the interchange was valid and is stored."""

    stored: StoredDocument
    """The stored document, with its new ID."""


@dataclass(frozen=True)
class Rejected:
    """``ingest`` outcome: the interchange has errors; nothing was stored."""

    report: ProcessingReport
    """The full report with every issue."""


@dataclass(frozen=True)
class Duplicate:
    """``ingest`` outcome: this sender already sent this UNB control reference."""

    existing_id: str
    """ID of the interchange stored the first time."""


IngestOutcome = Accepted | Rejected | Duplicate


class MessageService:
    """The API's use cases: receive an interchange (``ingest``) or check it (``validate``).

    Returns typed outcomes, not HTTP codes; the routes map them to 201, 409 and 422.
    """

    def __init__(self, processor: MsconsProcessor, messages: MessageRepository) -> None:
        """``processor`` validates, ``messages`` stores accepted interchanges."""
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
        except Exception as ex:
            return Rejected(ex)
        return Accepted(stored)

    def validate(self, text: str) -> ProcessingReport:
        """Dry run: always returns the full report, never stores anything."""
        return build_report(self._processor.process(text))
