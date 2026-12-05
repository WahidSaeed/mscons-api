"""A rule set = one MIG version + one AHB version, valid for a period of time."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from app.ahb.rules import UseCase
from app.mig.spec import MigSpec


@dataclass(frozen=True)
class RuleSet:
    message_type: str
    mig_version: str
    ahb_version: str
    valid_from: date
    valid_to: date | None
    mig: MigSpec
    use_cases: Mapping[str, UseCase]
    packages: Mapping[int, str] = field(default_factory=dict)
    conditions: Mapping[str, str] = field(default_factory=dict)  # number -> AHB text
    source: str = ""
    id: str | None = None  # folder name under rules/, e.g. mscons_mig-2.5_ahb-3.2

    def is_valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)

    @property
    def name(self) -> str:
        return f"{self.message_type} MIG {self.mig_version} / AHB {self.ahb_version}"
