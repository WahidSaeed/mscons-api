"""MIG specification model: the message grammar, loaded from the rule store."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class MigStatus(StrEnum):
    MANDATORY = "M"
    REQUIRED = "R"  # required by BDEW although conditional in UN/EDIFACT
    CONDITIONAL = "C"
    DEPENDENT = "D"  # depends on the use case (AHB)
    OPTIONAL = "O"
    NOT_USED = "N"

    @property
    def is_mandatory(self) -> bool:
        return self in (MigStatus.MANDATORY, MigStatus.REQUIRED)


@dataclass(frozen=True)
class SegmentSpec:
    tag: str
    status: MigStatus
    max_repeat: int
    name: str = ""

    @property
    def trigger_tag(self) -> str:
        return self.tag

    @property
    def label(self) -> str:
        return self.tag


@dataclass(frozen=True)
class GroupSpec:
    """A segment group. Its first child is the trigger segment that opens each repetition.

    ``numbered``: the trigger's first data element counts the repetitions 1, 2, 3 ... within
    the parent group (e.g. LIN 1082 per reporting point, MIG p29)."""

    name: str
    status: MigStatus
    max_repeat: int
    children: tuple[SegmentSpec | GroupSpec, ...]
    numbered: bool = False

    @property
    def trigger_tag(self) -> str:
        return self.children[0].trigger_tag

    @property
    def label(self) -> str:
        return f"{self.name} ({self.trigger_tag})"


@dataclass(frozen=True)
class ComponentFormat:
    """Format of one data element / component, e.g. DTM C507 2380 ``an..35``."""

    element: int
    component: int
    name: str
    format: str
    status: MigStatus


@dataclass(frozen=True)
class MigSpec:
    message: GroupSpec
    formats: Mapping[str, tuple[ComponentFormat, ...]]
