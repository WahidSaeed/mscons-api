"""The single result type every validation stage produces."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class Severity(StrEnum):
    ERROR = "error"  # message is rejected
    WARNING = "warning"  # accepted, but something looks wrong
    INFO = "info"  # something could not be checked (e.g. needs data we do not have)


class Stage(StrEnum):
    SYNTAX = "syntax"  # EDIFACT characters / segments (ISO 9735)
    ENVELOPE = "envelope"  # UNB/UNZ, UNH/UNT counts and references
    STRUCTURE = "structure"  # MIG segment order, groups, repeats
    FORMAT = "format"  # MIG data element formats (an..35, n..6, ...)
    AHB = "ahb"  # AHB use-case rules (Prüfidentifikator)
    RULE_SET = "rule-set"  # no rule set / use case available


class Level(StrEnum):
    """Which market-communication response would report the issue (background, not sent).

    CONTRL: the interchange itself is broken (syntax, envelope, MIG structure/format).
    APERAK: the interchange is technically fine, but the business content breaks the AHB.
    """

    CONTRL = "CONTRL"
    APERAK = "APERAK"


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
    stage: Stage
    code: str
    message: str
    severity: Severity = Severity.ERROR
    position: int | None = None
    segment: str | None = None
    rule: str | None = None
    message_reference: str | None = None
    level: Level | None = None  # derived from the stage unless given explicitly

    def __post_init__(self) -> None:
        if self.level is None:
            object.__setattr__(self, "level", _LEVEL_BY_STAGE[self.stage])

    def for_message(self, reference: str | None) -> Issue:
        return replace(self, message_reference=reference)


def has_errors(issues: list[Issue] | tuple[Issue, ...]) -> bool:
    return any(issue.severity is Severity.ERROR for issue in issues)


def rejection_level(issues: list[Issue] | tuple[Issue, ...]) -> Level | None:
    """The first level that rejects the interchange: CONTRL is checked before APERAK."""
    levels = {issue.level for issue in issues if issue.severity is Severity.ERROR}
    for level in (Level.CONTRL, Level.APERAK):
        if level in levels:
            return level
    return None
