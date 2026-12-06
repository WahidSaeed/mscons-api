"""AHB use-case rules (one table per Prüfidentifikator), loaded from the rule store."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

INTERCHANGE_SCOPE = "interchange"
MESSAGE_SCOPE = "message"


class RuleStatus(StrEnum):
    """AHB status of a segment or data element (German as in the AHB tables).

    With a condition: true → required (Muss/Soll) or allowed (Kann); false → must not be present.
    """

    MUSS = "Muss"
    """Must be present; with a condition only if it holds."""
    SOLL = "Soll"
    """Should: must be present if the condition holds."""
    KANN = "Kann"
    """May be present; with a false condition it must not be."""


@dataclass(frozen=True)
class CodeRule:
    """One allowed code of a data element, e.g. ``220`` (true value) for QTY 6063."""

    code: str
    """The code as it appears in the message, e.g. ``220`` or ``Z18``."""
    condition: str | None = None
    """Expression that must not be false for the code to be allowed, e.g. ``[35] ∧ [113]``."""
    meaning: str = ""
    """English meaning shown in the business view, e.g. ``True value``."""


@dataclass(frozen=True)
class ElementRule:
    """Rule for one data element / component of a segment, e.g. DTM C507 DE2380."""

    element: int
    """0-based data element index (segment tag excluded)."""
    component: int
    """0-based component index inside the data element."""
    name: str
    """Data element number and name, e.g. ``7140 OBIS code``."""
    status: RuleStatus | None = None
    """Muss / Soll / Kann, or ``None`` if only codes or a check are given."""
    condition: str | None = None
    """Expression deciding whether the element is required or forbidden."""
    check: str | None = None
    """Expression the value must satisfy, e.g. ``[501] ∧ [566]`` or ``[902] ∧ [906]``."""
    codes: tuple[CodeRule, ...] = ()
    """Allowed codes; any other value is ``CODE_NOT_ALLOWED``. Empty = any value."""
    forbidden: bool = False
    """The element must not be used in this use case (e.g. QTY 6411 unit)."""

    @property
    def address(self) -> str:
        """``element.component`` as in the YAML ``at:`` key, e.g. ``1.0``."""
        return f"{self.element}.{self.component}"


@dataclass(frozen=True)
class SegmentRule:
    """One AHB table row group, e.g. ``SG10 DTM+7 Muss [569]``.

    ``scope`` is the group whose every instance is checked (``SG10``: each quantity),
    ``path`` locates the segment relative to that scope (``SG7/RFF``, or just ``DTM``).
    """

    scope: str
    """Group whose every instance is checked: ``interchange``, ``message``, ``SG5`` ..."""
    path: str
    """Segment path relative to the scope, e.g. ``SG7/RFF`` or ``DTM``."""
    name: str
    """English name, e.g. ``Reading date``; also the qualifier's meaning in output."""
    status: RuleStatus
    """Muss / Soll / Kann for the segment."""
    qualifier: str | None = None
    """Required qualifier (first component), e.g. ``9`` for DTM+9; ``None`` = any."""
    condition: str | None = None
    """Expression deciding whether the segment is required or forbidden."""
    max_repeat: int | None = None
    """Maximum occurrences per scope instance, or ``None`` for no AHB limit."""
    elements: tuple[ElementRule, ...] = ()
    """Rules for the segment's data elements."""

    @property
    def tag(self) -> str:
        """Segment tag: the last part of ``path``, e.g. ``RFF`` for ``SG7/RFF``."""
        return self.path.rsplit("/", 1)[-1]

    @property
    def label(self) -> str:
        """Name used in error messages, e.g. ``SG7 RFF+AGK`` or ``DTM+137``."""
        group = self.path.rsplit("/", 1)[0] if "/" in self.path else self.scope
        segment = f"{self.tag}+{self.qualifier}" if self.qualifier else self.tag
        return f"{group} {segment}" if group not in (MESSAGE_SCOPE, INTERCHANGE_SCOPE) else segment


@dataclass(frozen=True)
class UseCase:
    """One Prüfidentifikator's AHB table, e.g. 13017 Zählerstand (meter reading, electricity).

    Loaded from ``use-cases/<pruefi>.yaml``; chosen per message by ``RFF+Z13``.
    """

    pruefidentifikator: str
    """The five-digit Prüfidentifikator (check identifier), e.g. ``13017``."""
    name: str
    """English name of the use case, e.g. ``Meter reading (electricity)``."""
    rules: tuple[SegmentRule, ...]
    """Segment rules in AHB order."""
    obis_codes: frozenset[str] = field(default_factory=frozenset)
    """OBIS codes allowed for this Prüfidentifikator, used by condition [501]."""

    def covers(self, tag: str, qualifier: str | None) -> bool:
        """True if any rule names this segment (tag and qualifier), i.e. the AHB uses it."""
        return any(
            rule.tag == tag and (rule.qualifier is None or rule.qualifier == qualifier)
            for rule in self.rules
        )

    def qualifier_name(self, tag: str, qualifier: str | None) -> str | None:
        """Meaning of a qualifier: the ``name`` of the rule for that segment, e.g. DTM+9 → ``Reading
        date``.
        """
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
