"""Maps the parsed group tree to the business view. Labels come from the rule store."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.ahb.rules import UseCase
from app.edifact.interchange import Interchange
from app.edifact.syntax import Segment
from app.mig.tree import GroupNode
from app.mscons.datetimes import GERMAN_TIME, parse_dtm, parse_unb_timestamp
from app.mscons.model import (
    Code,
    InterchangeHeader,
    LineItem,
    Location,
    MeterValue,
    MsconsMessage,
    Party,
    Reference,
    SegmentView,
    StatusInfo,
    TimeValue,
)

_VALUE_TIME_FIELDS = {
    "7": "usage_time",
    "9": "reading_date",
    "60": "execution_time",
    "163": "period_start",
    "164": "period_end",
}


class _Labels:
    """Looks up meanings of qualifiers and codes in the use case, if one is known."""

    def __init__(self, use_case: UseCase | None) -> None:
        """Meanings come from ``use_case``; without one every meaning is ``None``."""
        self._use_case = use_case

    def qualifier(self, tag: str, qualifier: str | None) -> Code | None:
        """A qualifier with its meaning, e.g. DTM ``9`` → ``Reading date``."""
        if qualifier is None:
            return None
        meaning = self._use_case.qualifier_name(tag, qualifier) if self._use_case else None
        return Code(code=qualifier, meaning=meaning)

    def code(self, tag: str, qualifier: str | None, code: str | None) -> Code | None:
        """A code with its meaning, e.g. QTY ``220`` → ``True value``."""
        if code is None:
            return None
        meaning = self._use_case.code_meaning(tag, qualifier, code) if self._use_case else None
        return Code(code=code, meaning=meaning)


def map_interchange(interchange: Interchange, use_case: UseCase | None) -> InterchangeHeader:
    """The UNB header as ``InterchangeHeader`` (parties, time in UTC, control reference)."""
    prepared = parse_unb_timestamp(interchange.prepared_date, interchange.prepared_time)
    return InterchangeHeader(
        sender=Party(id=interchange.sender_id, code_list=interchange.sender_code_list),
        recipient=Party(id=interchange.recipient_id, code_list=interchange.recipient_code_list),
        prepared_at=prepared.isoformat() if prepared else None,
        control_reference=interchange.control_reference,
        application_reference=_Labels(use_case).code(
            "UNB", None, interchange.application_reference
        ),
        test=interchange.is_test,
    )


def map_segments(tree: GroupNode) -> list[SegmentView]:
    """Generic segment view: every segment with its group path and elements, in order."""
    return [
        SegmentView(
            position=segment.position,
            tag=segment.tag,
            group=group or None,
            elements=[list(element) for element in segment.elements],
        )
        for group, segment in tree.walk()
    ]


class MessageMapper:
    """Builds the business view of one message from its group tree.

    message → locations (SG6) → line items (SG9) → values (SG10); codes get their meanings.
    """

    def __init__(self, use_case: UseCase | None, decimal_mark: str = ".") -> None:
        """``use_case`` supplies code meanings; ``decimal_mark`` comes from UNA."""
        self._labels = _Labels(use_case)
        self._use_case = use_case
        self._decimal_mark = decimal_mark  # from UNA; may be "," instead of "."

    def map(self, tree: GroupNode) -> MsconsMessage:
        """The business view of one message: header, parties, references, locations."""
        header = tree.first("UNH")
        document = tree.first("BGM")
        message_date = tree.first("DTM", "137")
        pruefi = tree.find_first("SG1/RFF", "Z13")
        delivery_points = tree.groups("SG5")
        return MsconsMessage(
            reference=header.value(0) if header else None,
            message_type=header.value(1, 0) if header else None,
            version=header.value(1, 4) if header else None,
            pruefidentifikator=pruefi.value(0, 1) if pruefi else None,
            use_case=self._use_case.name if self._use_case else None,
            document_type=self._labels.code("BGM", None, document.value(0)) if document else None,
            document_number=document.value(1) if document else None,
            document_function=self._labels.code("BGM", None, document.value(2))
            if document
            else None,
            message_date=self._time(message_date) if message_date else None,
            sender=self._party(tree, "MS"),
            recipient=self._party(tree, "MR"),
            references=[self._reference(s) for s in tree.find("SG1/RFF")],
            delivery_point_count=len(delivery_points),
            locations=[
                self._location(location)
                for point in delivery_points
                for location in point.groups("SG6")
            ],
        )

    def _party(self, tree: GroupNode, qualifier: str) -> Party:
        """Sender or recipient from ``SG2 NAD+<qualifier>``."""
        segment = tree.find_first("SG2/NAD", qualifier)
        if segment is None:
            return Party(id=None)
        return Party(id=segment.value(1, 0), code_list=segment.value(1, 2))

    def _reference(self, segment: Segment) -> Reference:
        """One SG1 RFF as ``Reference``."""
        return Reference(
            qualifier=self._labels.qualifier("RFF", segment.qualifier) or Code(code=""),
            value=segment.value(0, 1),
        )

    def _location(self, group: GroupNode) -> Location:
        """One SG6: MeLo (LOC), meter (RFF+MG), configuration (RFF+AGK), line items."""
        loc = group.first("LOC")
        meter = group.find_first("SG7/RFF", "MG")
        configuration = group.find_first("SG7/RFF", "AGK")
        return Location(
            location_id=loc.value(1, 0) if loc else None,
            qualifier=self._labels.qualifier("LOC", loc.qualifier) if loc else None,
            meter_number=meter.value(0, 1) if meter else None,
            configuration_id=configuration.value(0, 1) if configuration else None,
            times=[self._time(s) for s in group.segments("DTM")],
            line_items=[self._line_item(item) for item in group.groups("SG9")],
        )

    def _line_item(self, group: GroupNode) -> LineItem:
        """One SG9: position (LIN) and OBIS code (PIA+5), plus its values."""
        line = group.first("LIN")
        product = group.first("PIA", "5")
        return LineItem(
            position=line.value(0) if line else None,
            obis_code=product.value(1, 0) if product else None,
            values=[self._value(quantity) for quantity in group.groups("SG10")],
        )

    def _value(self, group: GroupNode) -> MeterValue:
        """One SG10: quantity (QTY), its times (DTM) and statuses (STS)."""
        quantity = group.first("QTY")
        times = [self._time(s) for s in group.segments("DTM")]
        named_times = {
            _VALUE_TIME_FIELDS[t.qualifier.code]: t.value
            for t in times
            if t.qualifier.code in _VALUE_TIME_FIELDS
        }
        return MeterValue(
            type=self._labels.code("QTY", None, quantity.qualifier) if quantity else None,
            quantity=_decimal(quantity.value(0, 1), self._decimal_mark) if quantity else None,
            unit=quantity.value(0, 2) if quantity else None,
            times=times,
            statuses=[self._status(s) for s in group.segments("STS")],
            **named_times,
        )

    def _status(self, segment: Segment) -> StatusInfo:
        """One STS as category plus code, both with meanings."""
        category = segment.qualifier
        return StatusInfo(
            category=self._labels.qualifier("STS", category) or Code(code=""),
            code=self._labels.code("STS", category, segment.value(2, 0)),
        )

    def _time(self, segment: Segment) -> TimeValue:
        """One DTM, parsed to ISO 8601 UTC plus German local time and the raw text."""
        raw, date_format = segment.value(0, 1), segment.value(0, 2)
        parsed = parse_dtm(raw, date_format)
        return TimeValue(
            qualifier=self._labels.qualifier("DTM", segment.qualifier) or Code(code=""),
            value=parsed.isoformat() if parsed is not None else raw,
            format=date_format,
            german_local_time=_german_time(parsed),
            raw=raw,
        )


def _german_time(moment: date | datetime | None) -> str | None:
    """``moment`` in German legal time (ISO 8601), or ``None`` for a plain date."""
    if isinstance(moment, datetime):
        return moment.astimezone(GERMAN_TIME).isoformat()
    return None


def _decimal(value: str | None, decimal_mark: str = ".") -> Decimal | None:
    """Text as an exact ``Decimal`` using the UNA decimal mark; ``None`` if not a number."""
    if value is None:
        return None
    try:
        return Decimal(value.replace(decimal_mark, "."))
    except InvalidOperation:
        return None
