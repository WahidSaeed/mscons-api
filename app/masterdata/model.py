"""Master data the AHB refers to ("as transmitted in the previous master data exchange").

In production this comes from UTILMD; here it is `masterdata/masterdata.yaml` (`store.py`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class MarketRole(StrEnum):
    """Role of a market partner (Marktrolle) in the German energy market."""

    LF = "LF"
    """Lieferant (supplier)."""
    NB = "NB"
    """Netzbetreiber (grid operator)."""
    MSB = "MSB"
    """Messstellenbetreiber (metering point operator)."""
    UENB = "UENB"
    """Übertragungsnetzbetreiber (transmission system operator)."""
    BKV = "BKV"
    """Bilanzkreisverantwortlicher (balancing responsible party)."""
    RB_HKNR = "RB_HKNR"
    """Register of guarantees of origin (Herkunftsnachweisregister, HKN-R)."""


@dataclass(frozen=True)
class MarketPartner:
    """A company in the energy market, identified by its MP-ID."""

    mp_id: str
    """13-digit market partner ID (MP-ID); electricity BDEW IDs start with 99."""
    role: MarketRole
    """The partner's market role, e.g. ``MSB`` (metering point operator)."""
    name: str = ""
    """Company name, for display only."""


@dataclass(frozen=True)
class MeteringLocation:
    """A Messlokation (MeLo, metering location): where energy is measured."""

    melo_id: str
    """33-character MeLo ID, as sent in LOC+172, e.g. ``DE000...0001``."""
    meter_number: str | None = None
    """Gerätenummer (meter number), as sent in RFF+MG."""
    configuration_id: str | None = None
    """Configuration ID, as sent in RFF+AGK."""
    obis_codes: frozenset[str] = field(default_factory=frozenset)
    """OBIS codes the MSB configured for this MeLo; condition [566] checks them."""


class MasterData(Protocol):
    """What the AHB checks may ask about partners and metering locations.

    A ``Protocol``: any class with these methods works, e.g. the YAML store or a test fake.
    """

    def partner(self, mp_id: str) -> MarketPartner | None:
        """The market partner with this MP-ID, or ``None`` if unknown."""
        ...

    def metering_location(self, melo_id: str) -> MeteringLocation | None:
        """The metering location with this MeLo ID, or ``None`` if unknown."""
        ...

    def metering_location_by_configuration(self, configuration_id: str) -> MeteringLocation | None:
        """The metering location with this configuration ID (RFF+AGK), or ``None``."""
        ...
