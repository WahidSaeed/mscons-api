"""The single result type every validation stage produces."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class Severity(StrEnum):
    """How serious an issue is. Only ``ERROR`` rejects the interchange."""

    ERROR = "error"
    """Message is rejected."""
    WARNING = "warning"
    """Accepted, but something looks wrong."""
    INFO = "info"
    """Something could not be checked (e.g. needs data we do not have)."""


class Stage(StrEnum):
    """The pipeline stage that found an issue. It also decides the ``Level`` (CONTRL or APERAK)."""

    SYNTAX = "syntax"
    """EDIFACT characters / segments (ISO 9735)."""
    ENVELOPE = "envelope"
    """UNB/UNZ, UNH/UNT counts and references."""
    STRUCTURE = "structure"
    """MIG segment order, groups, repeats."""
    FORMAT = "format"
    """MIG data element formats (an..35, n..6, ...)."""
    AHB = "ahb"
    """AHB use-case rules (Prüfidentifikator)."""
    RULE_SET = "rule-set"
    """No rule set / use case available."""


class Level(StrEnum):
    """Which market-communication response would report the issue (background, not sent).

    CONTRL: the interchange itself is broken (syntax, envelope, MIG structure/format).
    APERAK: the interchange is technically fine, but the business content breaks the AHB.
    """

    CONTRL = "CONTRL"
    """Rejected by the receiver's syntax check: the interchange itself is broken."""
    APERAK = "APERAK"
    """Rejected by the receiver's application: readable, but the business content is wrong."""


_LEVEL_BY_STAGE = {
    Stage.SYNTAX: Level.CONTRL,
    Stage.ENVELOPE: Level.CONTRL,
    Stage.STRUCTURE: Level.CONTRL,
    Stage.FORMAT: Level.CONTRL,
    Stage.RULE_SET: Level.CONTRL,  # message type/version not supported
    Stage.AHB: Level.APERAK,
}


@dataclass(frozen=True)
class Issue:
    """One problem found in a message: what, where, how serious, and which rule says so.

    Every stage returns a list of these, so the report can show all problems at once.
    """

    stage: Stage
    """The pipeline stage that found it (SYNTAX, ENVELOPE, STRUCTURE, FORMAT, RULE_SET, AHB)."""
    code: str
    """Stable machine-readable code, e.g. ``UNT_COUNT_MISMATCH`` or ``SEGMENT_MISSING``."""
    message: str
    """Human-readable explanation, e.g. which value broke which rule."""
    severity: Severity = Severity.ERROR
    """``ERROR`` rejects the interchange; ``WARNING`` and ``INFO`` do not."""
    position: int | None = None
    """1-based segment number in the interchange, if the issue points at a segment."""
    segment: str | None = None
    """Segment label such as ``QTY+220``, if the issue points at a segment."""
    rule: str | None = None
    """Where the rule comes from, e.g. ``AHB 13017`` or ``MIG p31``."""
    message_reference: str | None = None
    """UNH reference of the message it belongs to; ``None`` for the envelope."""
    level: Level | None = None
    """CONTRL or APERAK; derived from ``stage`` unless given explicitly."""

    def __post_init__(self) -> None:
        """Fill ``level`` from the stage when it was not given (CONTRL for stages 1-5, APERAK for
        AHB).
        """
        if self.level is None:
            object.__setattr__(self, "level", _LEVEL_BY_STAGE[self.stage])

    def for_message(self, reference: str | None) -> Issue:
        """Return a copy that belongs to the message with UNH reference ``reference``."""
        return replace(self, message_reference=reference)


def has_errors(issues: list[Issue] | tuple[Issue, ...]) -> bool:
    """True if any issue has severity ``ERROR``, i.e. the interchange is rejected."""
    return any(issue.severity is Severity.ERROR for issue in issues)


def rejection_level(issues: list[Issue] | tuple[Issue, ...]) -> Level | None:
    """The first level that rejects the interchange: CONTRL is checked before APERAK."""
    levels = {issue.level for issue in issues if issue.severity is Severity.ERROR}
    for level in (Level.CONTRL, Level.APERAK):
        if level in levels:
            return level
    return None
