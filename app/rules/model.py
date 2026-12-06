"""A rule set = one MIG version + one AHB version, valid for a period of time."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from app.ahb.rules import UseCase
from app.mig.spec import MigSpec


@dataclass(frozen=True)
class RuleSet:
    """One BDEW release for one message type: MIG + AHB, valid for a period of time.

    Loaded from one folder under ``rules/``; chosen per message by UNH version and DTM+137 date.
    """

    message_type: str
    """Message type, e.g. ``MSCONS``."""
    mig_version: str
    """MIG version, matched against UNH DE0057, e.g. ``2.5``."""
    ahb_version: str
    """AHB version, e.g. ``3.2``."""
    valid_from: date
    """First day the release applies (by message date)."""
    valid_to: date | None
    """Last day it applies, or ``None`` if open-ended."""
    mig: MigSpec
    """The MIG: group tree and data element formats."""
    use_cases: Mapping[str, UseCase]
    """AHB tables by Prüfidentifikator, e.g. ``use_cases["13017"]``."""
    packages: Mapping[int, str] = field(default_factory=dict)
    """Package prerequisites: ``{5: "[93]"}`` means [5P] applies if [93] holds."""
    conditions: Mapping[str, str] = field(default_factory=dict)
    """AHB text per condition number, used in error messages."""
    source: str = ""
    """Where the rule set came from (the folder name)."""
    id: str | None = None
    """Folder name under ``rules/``, e.g. ``mscons_mig-2.5_ahb-3.2``."""

    def is_valid_on(self, day: date) -> bool:
        """True if ``day`` lies within ``valid_from ... valid_to``."""
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)

    @property
    def name(self) -> str:
        """Readable name, e.g. ``MSCONS MIG 2.5 / AHB 3.2``."""
        return f"{self.message_type} MIG {self.mig_version} / AHB {self.ahb_version}"
