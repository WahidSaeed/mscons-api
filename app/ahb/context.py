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
    interchange: Interchange
    message: GroupNode
    use_case: UseCase
    master_data: MasterData
    now: datetime
    lineage: Mapping[str, GroupNode] = field(default_factory=dict)
    segment: Segment | None = None
    value: str | None = None

    # -- navigation -------------------------------------------------------------------
    def within(self, group_name: str, group: GroupNode) -> EvaluationContext:
        return replace(self, lineage={**self.lineage, group_name: group})

    def at(self, segment: Segment, value: str | None = None) -> EvaluationContext:
        return replace(self, segment=segment, value=value)

    def group(self, name: str) -> GroupNode | None:
        return self.lineage.get(name)

    # -- frequently used facts --------------------------------------------------------
    @property
    def quantity_qualifier(self) -> str | None:
        quantity = self.group("SG10")
        segment = quantity.first("QTY") if quantity else None
        return segment.qualifier if segment else None

    @property
    def message_date(self) -> date | datetime | None:
        segment = self.message.first("DTM", "137")
        return parse_dtm(segment.value(0, 1), segment.value(0, 2)) if segment else None

    def party_id(self, qualifier: str) -> str | None:
        segment = self.message.find_first("SG2/NAD", qualifier)
        return segment.value(1, 0) if segment else None

    def role_of(self, qualifier: str) -> MarketRole | None:
        party = self.party_id(qualifier)
        partner = self.master_data.partner(party) if party else None
        return partner.role if partner else None

    def location_segment(self) -> Segment | None:
        location = self.group("SG6")
        return location.first("LOC") if location else None

    def configuration_reference(self) -> Segment | None:
        location = self.group("SG6")
        return location.find_first("SG7/RFF", "AGK") if location else None

    def metering_location(self) -> MeteringLocation | None:
        loc = self.location_segment()
        melo_id = loc.value(1, 0) if loc else None
        if melo_id:
            return self.master_data.metering_location(melo_id)
        agk = self.configuration_reference()
        config_id = agk.value(0, 1) if agk else None
        return self.master_data.metering_location_by_configuration(config_id) if config_id else None
