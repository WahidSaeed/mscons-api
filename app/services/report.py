"""Turns a ``ProcessingResult`` into the JSON document the API returns and stores."""

from __future__ import annotations

from app.mscons.mapper import MessageMapper, map_interchange, map_segments
from app.mscons.model import ApiModel, InterchangeHeader, MsconsMessage, SegmentView
from app.services.processor import ProcessingResult
from app.validation_issues import Issue, rejection_level


class IssueView(ApiModel):
    severity: str
    level: str  # CONTRL (interchange broken) or APERAK (business content breaks the AHB)
    stage: str
    code: str
    message: str
    rule: str | None = None
    segment: str | None = None
    position: int | None = None
    message_reference: str | None = None

    @classmethod
    def of(cls, issue: Issue) -> IssueView:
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
    business: MsconsMessage | None
    segments: list[SegmentView]


class ProcessingReport(ApiModel):
    valid: bool
    rejection_level: str | None = None  # CONTRL or APERAK; null when valid
    rule_set: str | None = None
    interchange: InterchangeHeader | None
    messages: list[MessageView]
    issues: list[IssueView]


def build_report(result: ProcessingResult) -> ProcessingReport:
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
