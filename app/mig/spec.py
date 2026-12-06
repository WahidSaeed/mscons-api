"""MIG specification model: the message grammar, loaded from the rule store."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class MigStatus(StrEnum):
    """Status of a segment, group or data element in the MIG (Message Implementation Guide)."""

    MANDATORY = "M"
    """Mandatory: must be present."""
    REQUIRED = "R"
    """Required by BDEW although conditional in UN/EDIFACT."""
    CONDITIONAL = "C"
    """Conditional in UN/EDIFACT: may be present."""
    DEPENDENT = "D"
    """Depends on the use case: the AHB decides."""
    OPTIONAL = "O"
    """Optional."""
    NOT_USED = "N"
    """Must not be used."""

    @property
    def is_mandatory(self) -> bool:
        """True for ``M`` (Muss, mandatory) and ``R`` (required by BDEW)."""
        return self in (MigStatus.MANDATORY, MigStatus.REQUIRED)


@dataclass(frozen=True)
class SegmentSpec:
    """One segment in the MIG grammar, e.g. ``LOC`` with status M and max 1."""

    tag: str
    """Segment tag, e.g. ``QTY``."""
    status: MigStatus
    """MIG status: M (mandatory), R, C, D, O or N."""
    max_repeat: int
    """BDEW maximum number of repetitions at this position."""
    name: str = ""
    """English name for messages, e.g. ``Quantity``."""

    @property
    def trigger_tag(self) -> str:
        """The tag that matches this spec: the segment's own tag."""
        return self.tag

    @property
    def label(self) -> str:
        """Name used in error messages: the tag."""
        return self.tag


@dataclass(frozen=True)
class GroupSpec:
    """A segment group. Its first child is the trigger segment that opens each repetition.

    ``numbered``: the trigger's first data element counts the repetitions 1, 2, 3 ... within
    the parent group (e.g. LIN 1082 per reporting point, MIG p29)."""

    name: str
    """Group name, e.g. ``SG6``; the root group is ``MESSAGE``."""
    status: MigStatus
    """MIG status of the whole group."""
    max_repeat: int
    """BDEW maximum repetitions of the group, e.g. SG6 = 2 (MIG p3)."""
    children: tuple[SegmentSpec | GroupSpec, ...]
    """Segments and nested groups in MIG order; the first one is the trigger."""
    numbered: bool = False
    """The trigger's first element must count 1, 2, 3 ... (e.g. LIN 1082)."""

    @property
    def trigger_tag(self) -> str:
        """Tag of the segment that opens a repetition of this group, e.g. ``LOC`` for SG6."""
        return self.children[0].trigger_tag

    @property
    def label(self) -> str:
        """Name used in error messages, e.g. ``SG6 (LOC)``."""
        return f"{self.name} ({self.trigger_tag})"


@dataclass(frozen=True)
class ComponentFormat:
    """Format of one data element / component, e.g. DTM C507 2380 ``an..35``."""

    element: int
    """0-based data element index (segment tag excluded)."""
    component: int
    """0-based component index inside the data element."""
    name: str
    """Data element number and name, e.g. ``6060 Quantity``."""
    format: str
    """EDIFACT representation: ``a`` letters, ``n`` digits, ``an`` both; ``..`` = up to."""
    status: MigStatus
    """MIG status of this component (mandatory, conditional, not used ...)."""


@dataclass(frozen=True)
class MigSpec:
    """The MIG for one message type and version: group tree plus data element formats."""

    message: GroupSpec
    """Root of the group tree (``MESSAGE``), with SG1 ... SG10 nested inside."""
    formats: Mapping[str, tuple[ComponentFormat, ...]]
    """Formats per segment tag, e.g. ``formats["QTY"]`` lists 6063, 6060 and 6411."""
