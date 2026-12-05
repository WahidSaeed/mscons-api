"""Business view of an MSCONS message: who, where (location), what (OBIS), how much, when."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class Code(ApiModel):
    code: str
    meaning: str | None = None


class Party(ApiModel):
    id: str | None
    code_list: str | None = None


class TimeValue(ApiModel):
    qualifier: Code
    value: str | None  # ISO 8601
    format: str | None
    german_local_time: str | None = None
    raw: str | None = None


class StatusInfo(ApiModel):
    category: Code
    code: Code | None


class MeterValue(ApiModel):
    type: Code | None
    quantity: Decimal | None
    unit: str | None = None
    usage_time: str | None = None
    reading_date: str | None = None
    execution_time: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    times: list[TimeValue] = []
    statuses: list[StatusInfo] = []


class LineItem(ApiModel):
    position: str | None
    obis_code: str | None
    values: list[MeterValue] = []


class Location(ApiModel):
    location_id: str | None
    qualifier: Code | None
    meter_number: str | None = None
    configuration_id: str | None = None
    times: list[TimeValue] = []
    line_items: list[LineItem] = []


class Reference(ApiModel):
    qualifier: Code
    value: str | None


class MsconsMessage(ApiModel):
    reference: str | None
    message_type: str | None
    version: str | None
    pruefidentifikator: str | None
    use_case: str | None
    document_type: Code | None
    document_number: str | None
    document_function: Code | None
    message_date: TimeValue | None
    sender: Party
    recipient: Party
    references: list[Reference] = []
    delivery_point_count: int = 0
    locations: list[Location] = []


class InterchangeHeader(ApiModel):
    sender: Party
    recipient: Party
    prepared_at: str | None
    control_reference: str | None
    application_reference: Code | None
    test: bool


class SegmentView(ApiModel):
    """Generic, use-case independent view of a segment."""

    position: int
    tag: str
    group: str | None
    elements: list[list[str]]
