"""Everything a condition function may look at while it is evaluated."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from app.ahb.rules import UseCase
from app.edifact.interchange import Interchange
from app.edifact.syntax import Segment
from app.masterdata.model import MarketRole, MasterData, MeteringLocation
from app.mig.tree import GroupNode
from app.mscons.datetimes import parse_dtm


@dataclass(frozen=True)
class EvaluationContext:
    """Everything a condition may look at: the message, master data, the clock and where we are.

    Immutable. ``within`` and ``at`` return extended copies while the validator walks the tree, so a
    sibling group can never see another's state.
    """

    interchange: Interchange
    """The whole interchange (UNB sender, recipient, delimiters ...)."""
    message: GroupNode
    """Root of this message's group tree."""
    use_case: UseCase
    """The AHB table being applied (e.g. 13017)."""
    master_data: MasterData
    """Known partners and metering locations from ``masterdata.yaml``."""
    now: datetime
    """Current time (UTC) from the injected clock; only [494] uses it."""
    lineage: Mapping[str, GroupNode] = field(default_factory=dict)
    """Enclosing group instances by name, e.g. ``{"SG5": ..., "SG6": ..., "SG9": ...}``."""
    segment: Segment | None = None
    """The segment whose element is being checked, if any."""
    value: str | None = None
    """The data element value being checked, if any."""

    # -- navigation -------------------------------------------------------------------
    def within(self, group_name: str, group: GroupNode) -> EvaluationContext:
        """Copy of the context one group deeper: ``group`` is added to the lineage."""
        return replace(self, lineage={**self.lineage, group_name: group})

    def at(self, segment: Segment, value: str | None = None) -> EvaluationContext:
        """Copy of the context pointing at one segment and value being checked."""
        return replace(self, segment=segment, value=value)

    def group(self, name: str) -> GroupNode | None:
        """The enclosing group instance with this name (e.g. ``"SG6"``), or ``None``."""
        return self.lineage.get(name)

    # -- frequently used facts --------------------------------------------------------
    @property
    def quantity_qualifier(self) -> str | None:
        """QTY 6063 of the current SG10: ``220`` true value, ``67`` substitute ..."""
        quantity = self.group("SG10")
        segment = quantity.first("QTY") if quantity else None
        return segment.qualifier if segment else None

    @property
    def message_date(self) -> date | datetime | None:
        """DTM+137 (Nachrichtendatum, message date), parsed; ``None`` if absent."""
        segment = self.message.first("DTM", "137")
        return parse_dtm(segment.value(0, 1), segment.value(0, 2)) if segment else None

    def party_id(self, qualifier: str) -> str | None:
        """MP-ID from ``SG2 NAD+<qualifier>``, e.g. ``MS`` sender or ``MR`` recipient."""
        segment = self.message.find_first("SG2/NAD", qualifier)
        return segment.value(1, 0) if segment else None

    def role_of(self, qualifier: str) -> MarketRole | None:
        """Market role (NB, MSB ...) of the partner in NAD+qualifier, from master data."""
        party = self.party_id(qualifier)
        partner = self.master_data.partner(party) if party else None
        return partner.role if partner else None

    def location_segment(self) -> Segment | None:
        """LOC of the current SG6 (Meldepunkt, reporting point), or ``None``."""
        location = self.group("SG6")
        return location.first("LOC") if location else None

    def configuration_reference(self) -> Segment | None:
        """RFF+AGK (configuration ID) in the current SG6, or ``None``."""
        location = self.group("SG6")
        return location.find_first("SG7/RFF", "AGK") if location else None

    def metering_location(self) -> MeteringLocation | None:
        """Master data of the current MeLo: by LOC ID, else by configuration ID."""
        loc = self.location_segment()
        melo_id = loc.value(1, 0) if loc else None
        if melo_id:
            return self.master_data.metering_location(melo_id)
        agk = self.configuration_reference()
        config_id = agk.value(0, 1) if agk else None
        return self.master_data.metering_location_by_configuration(config_id) if config_id else None
