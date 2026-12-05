"""Rules from AHB chapter 2 that hold for every use case."""

from __future__ import annotations

from app.ahb.context import EvaluationContext
from app.validation_issues import Issue, Stage


def check_partner_consistency(context: EvaluationContext) -> list[Issue]:
    """AHB ch. 2: the sender appears in UNB DE0004 and SG2 NAD+MS, the recipient in
    UNB DE0010 and SG2 NAD+MR, and each pair must name the same market partner."""
    issues: list[Issue] = []
    pairs = (
        ("MS", "sender", "DE0004", context.interchange.sender_id),
        ("MR", "recipient", "DE0010", context.interchange.recipient_id),
    )
    for qualifier, role, element, envelope_id in pairs:
        segment = context.message.find_first("SG2/NAD", qualifier)
        party_id = segment.value(1, 0) if segment else None
        if segment is not None and party_id != envelope_id:
            issues.append(
                Issue(
                    stage=Stage.AHB,
                    code="PARTNER_MISMATCH",
                    message=f"NAD+{qualifier} {role} '{party_id}' differs from "
                    f"UNB {element} '{envelope_id}'",
                    position=segment.position,
                    segment=segment.label,
                    rule="AHB ch. 2 (sender/recipient identification)",
                )
            )
    return issues
