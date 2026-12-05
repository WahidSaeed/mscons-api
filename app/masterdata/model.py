"""Master data the AHB refers to ("as transmitted in the previous master data exchange").

In production this comes from UTILMD; here it is a small table that can be edited via the API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class MarketRole(StrEnum):
    LF = "LF"  # supplier (Lieferant)
    NB = "NB"  # grid operator (Netzbetreiber)
    MSB = "MSB"  # metering point operator (Messstellenbetreiber)
    UENB = "UENB"  # transmission system operator
    BKV = "BKV"  # balancing responsible party
    RB_HKNR = "RB_HKNR"  # register of guarantees of origin (HKN-R)


@dataclass(frozen=True)
class MarketPartner:
    mp_id: str
    role: MarketRole
    name: str = ""


@dataclass(frozen=True)
class MeteringLocation:
    melo_id: str
    meter_number: str | None = None
    configuration_id: str | None = None
    obis_codes: frozenset[str] = field(default_factory=frozenset)


class MasterData(Protocol):
    def partner(self, mp_id: str) -> MarketPartner | None: ...

    def metering_location(self, melo_id: str) -> MeteringLocation | None: ...

    def metering_location_by_configuration(
        self, configuration_id: str
    ) -> MeteringLocation | None: ...
