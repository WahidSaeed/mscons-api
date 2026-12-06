"""Turns a ``ProcessingResult`` into the JSON document the API returns and stores."""

from __future__ import annotations

from app.mscons.mapper import MessageMapper, map_interchange, map_segments
from app.mscons.model import ApiModel, InterchangeHeader, MsconsMessage, SegmentView
from app.services.processor import ProcessingResult
from app.validation_issues import Issue, rejection_level


class IssueView(ApiModel):
    """An ``Issue`` as JSON in the report."""

    severity: str
    """``error``, ``warning`` or ``info``."""
    level: str
    """``CONTRL`` (interchange broken) or ``APERAK`` (business content breaks the AHB)."""
    stage: str
    """Pipeline stage that found it, e.g. ``structure`` or ``ahb``."""
    code: str
    """Machine-readable code, e.g. ``SEGMENT_MISSING``."""
    message: str
    """Human-readable explanation."""
    rule: str | None = None
    """Where the rule comes from, e.g. ``AHB SG10 QTY``."""
    segment: str | None = None
    """Segment label it points at, e.g. ``QTY+220``."""
    position: int | None = None
    """1-based segment number in the interchange."""
    message_reference: str | None = None
    """UNH reference of the message it belongs to."""

    @classmethod
    def of(cls, issue: Issue) -> IssueView:
        """Convert an internal ``Issue`` to its JSON view."""
        return cls(
            severity=issue.severity.value,
            level=str(issue.level),
            stage=issue.stage.value,
            code=issue.code,
            message=issue.message,
            rule=issue.rule,
            segment=issue.segment,
            position=issue.position,
            message_reference=issue.message_reference,
        )


class MessageView(ApiModel):
    """One message in the report: business view plus generic segment view."""

    business: MsconsMessage | None
    """Location, OBIS, quantity and time, as the business sees them."""
    segments: list[SegmentView]
    """Every segment with its group path and elements (lossless)."""


class ProcessingReport(ApiModel):
    """The JSON report for one interchange: verdict, header, messages and every issue."""

    valid: bool
    """True if no issue is an error."""
    rejection_level: str | None = None
    """``CONTRL`` or ``APERAK``: the first level that rejects; ``null`` when valid."""
    rule_set: str | None = None
    """Name of the rule set used, e.g. ``MSCONS MIG 2.5 / AHB 3.2``."""
    interchange: InterchangeHeader | None
    """The UNB header in readable form; ``null`` if it could not be read."""
    messages: list[MessageView]
    """One entry per message that got a group tree."""
    issues: list[IssueView]
    """Every issue found, from all stages and messages."""


def build_report(result: ProcessingResult) -> ProcessingReport:
    """Turn the pipeline result into the JSON report (business view, segments, issues)."""
    decimal_mark = result.interchange.delimiters.decimal if result.interchange else "."
    first_use_case = next((m.use_case for m in result.messages if m.use_case), None)
    first_rule_set = next((m.rule_set for m in result.messages if m.rule_set), None)
    return ProcessingReport(
        valid=result.valid,
        rejection_level=level.value if (level := rejection_level(result.issues)) else None,
        rule_set=first_rule_set.name if first_rule_set else None,
        interchange=map_interchange(result.interchange, first_use_case)
        if result.interchange
        else None,
        messages=[
            MessageView(
                business=MessageMapper(message.use_case, decimal_mark).map(message.tree),
                segments=map_segments(message.tree),
            )
            for message in result.messages
            if message.tree is not None
        ],
        issues=[IssueView.of(issue) for issue in result.issues],
    )
