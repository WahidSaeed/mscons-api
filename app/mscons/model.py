"""Business view of an MSCONS message: who, where (location), what (OBIS), how much, when."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """Base for every JSON output model: camelCase field names in JSON, immutable."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class Code(ApiModel):
    """A code from the message with its meaning, e.g. ``{code: "220", meaning: "True value"}``."""

    code: str
    """The code exactly as in the message."""
    meaning: str | None = None
    """English meaning from the use-case YAML; ``None`` if unknown."""


class Party(ApiModel):
    """A market partner as named in the message."""

    id: str | None
    """MP-ID (Marktpartner-ID), e.g. ``9900000000001``."""
    code_list: str | None = None
    """Code list of the ID: ``293`` / ``500`` = BDEW, ``9`` / ``14`` = GS1."""


class TimeValue(ApiModel):
    """One DTM segment, parsed: qualifier, ISO value, original format and raw text."""

    qualifier: Code
    """What the time means, e.g. ``9`` = Reading date (Ablesedatum)."""
    value: str | None
    """ISO 8601 in UTC (or a date); the raw text if it could not be parsed."""
    format: str | None
    """DE2379 format code: ``102`` date, ``203`` date-time, ``303`` with zone."""
    german_local_time: str | None = None
    """The same moment in German legal time (Europe/Berlin), if it has a time."""
    raw: str | None = None
    """The value exactly as in the message, e.g. ``202610312300+00``."""


class StatusInfo(ApiModel):
    """One STS segment: a status category and its code, e.g. plausibility note Z83."""

    category: Code
    """STS qualifier, e.g. ``Z33`` = plausibility note (Plausibilisierungshinweis)."""
    code: Code | None
    """The status code, e.g. ``Z83`` = customer self-reading (Kundenselbstablesung)."""


class MeterValue(ApiModel):
    """One SG10: a quantity with its times and statuses."""

    type: Code | None
    """QTY 6063: ``220`` true value (Wahrer Wert), ``67`` substitute (Ersatzwert) ..."""
    quantity: Decimal | None
    """QTY 6060 as an exact decimal, e.g. ``12345.6``."""
    unit: str | None = None
    """QTY 6411 unit; not used in 13017 (meter readings are kWh)."""
    usage_time: str | None = None
    """DTM+7: Nutzungszeitpunkt (usage time), ISO 8601."""
    reading_date: str | None = None
    """DTM+9: Ablesedatum (reading date), ISO 8601."""
    execution_time: str | None = None
    """DTM+60: Ausführungs-/Änderungszeitpunkt (execution / change time)."""
    period_start: str | None = None
    """DTM+163: start of the measuring period."""
    period_end: str | None = None
    """DTM+164: end of the measuring period."""
    times: list[TimeValue] = []
    """Every DTM of the SG10, including the ones above."""
    statuses: list[StatusInfo] = []
    """Every STS of the SG10."""


class LineItem(ApiModel):
    """One SG9: what was measured (OBIS code) and its values."""

    position: str | None
    """LIN 1082 position number: 1, 2, 3 ... within the location."""
    obis_code: str | None
    """PIA+5 OBIS code, e.g. ``1-0:1.8.0`` (active energy drawn from the grid)."""
    values: list[MeterValue] = []
    """One entry per SG10 (quantity)."""


class Location(ApiModel):
    """One SG6: a reporting point (Meldepunkt) with its meter and line items."""

    location_id: str | None
    """LOC+172 ID: the Messlokation (MeLo, metering location), 33 characters."""
    qualifier: Code | None
    """LOC qualifier, ``172`` = Meldepunkt (reporting point)."""
    meter_number: str | None = None
    """SG7 RFF+MG: Gerätenummer (meter number)."""
    configuration_id: str | None = None
    """SG7 RFF+AGK: configuration ID."""
    times: list[TimeValue] = []
    """DTM segments directly in SG6."""
    line_items: list[LineItem] = []
    """One entry per SG9 (line item)."""


class Reference(ApiModel):
    """One SG1 RFF reference, e.g. ``Z13`` = Prüfidentifikator ``13017``."""

    qualifier: Code
    """What is referenced, e.g. ``Z13`` = Prüfidentifikator."""
    value: str | None
    """The reference value, e.g. ``13017``."""


class MsconsMessage(ApiModel):
    """Business view of one MSCONS message: header, parties, references and locations."""

    reference: str | None
    """UNH message reference, e.g. ``MSG01``."""
    message_type: str | None
    """UNH message type, ``MSCONS``."""
    version: str | None
    """UNH association code: the MIG version, e.g. ``2.5``."""
    pruefidentifikator: str | None
    """RFF+Z13 Prüfidentifikator (check identifier), e.g. ``13017``."""
    use_case: str | None
    """Name of the use case, e.g. ``Meter reading (electricity)``."""
    document_type: Code | None
    """BGM 1001: document type code with meaning."""
    document_number: str | None
    """BGM 1004: document number, e.g. ``DOC-2026-000123``."""
    document_function: Code | None
    """BGM 1225: message function, e.g. ``9`` = original."""
    message_date: TimeValue | None
    """DTM+137: Nachrichtendatum (message date)."""
    sender: Party
    """SG2 NAD+MS: the sender (Absender)."""
    recipient: Party
    """SG2 NAD+MR: the recipient (Empfänger)."""
    references: list[Reference] = []
    """Every SG1 RFF."""
    delivery_point_count: int = 0
    """Number of SG5 groups (NAD+DP, delivery points)."""
    locations: list[Location] = []
    """Every SG6 of every SG5, in message order."""


class InterchangeHeader(ApiModel):
    """The UNB interchange header in readable form."""

    sender: Party
    """UNB sender MP-ID and code list."""
    recipient: Party
    """UNB recipient MP-ID and code list."""
    prepared_at: str | None
    """UNB preparation date and time, ISO 8601 (read as UTC)."""
    control_reference: str | None
    """UNB control reference (Datenaustauschreferenz)."""
    application_reference: Code | None
    """UNB application reference, e.g. ``VL``."""
    test: bool
    """True if UNB marks the interchange as a test."""


class SegmentView(ApiModel):
    """Generic, use-case independent view of a segment."""

    position: int
    """1-based segment number in the interchange."""
    tag: str
    """Segment tag, e.g. ``PIA``."""
    group: str | None
    """Group path, e.g. ``SG5/SG6/SG9``; ``None`` directly under the message."""
    elements: list[list[str]]
    """Data elements, each a list of components; escaping already resolved."""
