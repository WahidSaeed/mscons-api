"""AHB use-case rules (one table per Prüfidentifikator), loaded from the rule store."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

INTERCHANGE_SCOPE = "interchange"
MESSAGE_SCOPE = "message"


class RuleStatus(StrEnum):
    MUSS = "Muss"  # must be present (if the condition holds)
    SOLL = "Soll"  # must be present if the condition holds
    KANN = "Kann"  # may be present (if the condition holds)


@dataclass(frozen=True)
class CodeRule:
    code: str
    condition: str | None = None
    meaning: str = ""


@dataclass(frozen=True)
class ElementRule:
    """Rule for one data element / component of a segment, e.g. DTM C507 DE2380."""

    element: int
    component: int
    name: str
    status: RuleStatus | None = None
    condition: str | None = None
    check: str | None = None  # expression the value must satisfy (format conditions)
    codes: tuple[CodeRule, ...] = ()
    forbidden: bool = False

    @property
    def address(self) -> str:
        return f"{self.element}.{self.component}"


@dataclass(frozen=True)
class SegmentRule:
    """One AHB table row group, e.g. ``SG10 DTM+7 Muss [569]``.

    ``scope`` is the group whose every instance is checked (``SG10``: each quantity),
    ``path`` locates the segment relative to that scope (``SG7/RFF``, or just ``DTM``).
    """

    scope: str
    path: str
    name: str
    status: RuleStatus
    qualifier: str | None = None
    condition: str | None = None
    max_repeat: int | None = None
    elements: tuple[ElementRule, ...] = ()

    @property
    def tag(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def label(self) -> str:
        group = self.path.rsplit("/", 1)[0] if "/" in self.path else self.scope
        segment = f"{self.tag}+{self.qualifier}" if self.qualifier else self.tag
        return f"{group} {segment}" if group not in (MESSAGE_SCOPE, INTERCHANGE_SCOPE) else segment


@dataclass(frozen=True)
class UseCase:
    pruefidentifikator: str
    name: str
    rules: tuple[SegmentRule, ...]
    obis_codes: frozenset[str] = field(default_factory=frozenset)

    def covers(self, tag: str, qualifier: str | None) -> bool:
        return any(
            rule.tag == tag and (rule.qualifier is None or rule.qualifier == qualifier)
            for rule in self.rules
        )

    def qualifier_name(self, tag: str, qualifier: str | None) -> str | None:
        for rule in self.rules:
            if rule.tag == tag and rule.qualifier is not None and rule.qualifier == qualifier:
                return rule.name
        return None

    def code_meaning(self, tag: str, qualifier: str | None, code: str | None) -> str | None:
        """Meaning of a code in any element of the matching segment rule(s)."""
        if code is None:
            return None
        for rule in self.rules:
            if rule.tag != tag or rule.qualifier not in (None, qualifier):
                continue
            for element in rule.elements:
                for candidate in element.codes:
                    if candidate.code == code and candidate.meaning:
                        return candidate.meaning
        return None
