"""AHB 3.2, Prüfidentifikator 13017 (meter reading, electricity), pages 24-29."""

from collections.abc import Callable

import pytest

from app.services.processor import ProcessingResult
from app.validation_issues import Level
from tests.conftest import UNB, VALID_BODY, codes, interchange, replace

Process = Callable[[str], ProcessingResult]

SUBSTITUTE_VALUE = replace(VALID_BODY, "QTY", "QTY+67:12345.6")
SUBSTITUTE_VALUE = replace(SUBSTITUTE_VALUE, "DTM+9")
SUBSTITUTE_VALUE = replace(SUBSTITUTE_VALUE, "STS+Z33", "STS+Z32++Z88", "STS+Z40++Z74")


def messages(result: ProcessingResult) -> str:
    return " | ".join(issue.message for issue in result.issues)


def test_valid_true_value(process: Process) -> None:
    result = process(interchange())

    assert result.valid, messages(result)


def test_substitute_value_from_metering_operator_is_valid(process: Process) -> None:
    result = process(interchange(SUBSTITUTE_VALUE))

    assert result.valid, messages(result)


def test_substitute_value_needs_method_and_reason(process: Process) -> None:
    body = replace(SUBSTITUTE_VALUE, "STS+Z32")
    body = replace(body, "STS+Z40")

    result = process(interchange(body))

    assert codes(result) == ["SEGMENT_MISSING", "SEGMENT_MISSING"]
    assert "STS+Z32" in messages(result) and "STS+Z40" in messages(result)


def test_reading_date_is_not_allowed_for_substitute_values(process: Process) -> None:
    body = replace(SUBSTITUTE_VALUE, "DTM+7", "DTM+9:20261101:102", "DTM+7:202610312300?+00:303")

    result = process(interchange(body))

    assert codes(result) == ["SEGMENT_NOT_ALLOWED"]
    assert "[93]" in messages(result)


def test_substitute_value_from_supplier_is_not_allowed(process: Process) -> None:
    unb = UNB.replace("9900000000001:500+9900000000002", "9900000000002:500+9900000000001")
    body = replace(SUBSTITUTE_VALUE, "NAD+MS", "NAD+MS+9900000000002::293")
    body = replace(body, "NAD+MR", "NAD+MR+9900000000001::293")

    result = process(interchange(body, unb=unb))

    assert codes(result) == ["CODE_CONDITION_VIOLATED"]
    assert "code '67'" in messages(result)


def test_substitute_method_is_not_allowed_for_true_values(process: Process) -> None:
    body = [*VALID_BODY, "STS+Z32++Z88"]

    assert codes(process(interchange(body))) == ["SEGMENT_NOT_ALLOWED"]


def test_customer_self_reading_only_for_true_values(process: Process) -> None:
    body = [*SUBSTITUTE_VALUE, "STS+Z33++Z83"]

    result = process(interchange(body))

    assert codes(result) == ["CODE_CONDITION_VIOLATED"]
    assert "Z83" in messages(result)


def test_unknown_status_code_is_rejected(process: Process) -> None:
    body = replace(VALID_BODY, "STS", "STS+Z33++Z99")

    assert codes(process(interchange(body))) == ["CODE_NOT_ALLOWED"]


@pytest.mark.parametrize(
    ("segment", "violated"),
    [
        ("DTM+7:202610312200?+00:303", "[UB1]"),  # 23:00 German time, not midnight
        ("DTM+7:202610292300?+00:303", "[133]"),  # three days before the reading date
        ("DTM+7:202611012300?+00:303", "[495]"),  # after the message date
    ],
)
def test_usage_time_rules(process: Process, segment: str, violated: str) -> None:
    result = process(interchange(replace(VALID_BODY, "DTM+7", segment)))

    assert codes(result) == ["CONDITION_VIOLATED"]
    assert violated in messages(result)


def test_usage_time_in_summer_is_22_utc(process: Process) -> None:
    body = replace(VALID_BODY, "DTM+137", "DTM+137:202607010600?+00:303")
    body = replace(body, "DTM+9", "DTM+9:20260701:102")
    body = replace(body, "DTM+7", "DTM+7:202606302200?+00:303")

    result = process(interchange(body))

    assert result.valid, messages(result)


def test_reading_date_after_message_date_is_rejected(process: Process) -> None:
    body = replace(VALID_BODY, "DTM+9", "DTM+9:20261102:102")

    assert "[135]" in messages(process(interchange(body)))


def test_message_date_must_be_utc(process: Process) -> None:
    body = replace(VALID_BODY, "DTM+137", "DTM+137:202611010700?+01:303")

    assert "[931]" in messages(process(interchange(body)))


@pytest.mark.parametrize(
    ("quantity", "code"),
    [
        ("QTY+220:12345.6789", "CONDITION_VIOLATED"),  # [906] max 3 decimals
        ("QTY+220:-1", "CONDITION_VIOLATED"),  # [902] >= 0
        ("QTY+220:12345.6:KWH", "ELEMENT_NOT_ALLOWED"),  # unit is implied by OBIS
    ],
)
def test_quantity_rules(process: Process, quantity: str, code: str) -> None:
    assert codes(process(interchange(replace(VALID_BODY, "QTY", quantity)))) == [code]


def test_quantity_type_not_in_use_case(process: Process) -> None:
    result = process(interchange(replace(VALID_BODY, "QTY", "QTY+201:12345.6")))

    assert codes(result)[0] == "CODE_NOT_ALLOWED"
    assert "allowed: 220, 67, Z18" in messages(result)


def test_metering_location_id_format(process: Process) -> None:
    body = replace(VALID_BODY, "LOC", "LOC+172+DE123")

    assert "[951]" in messages(process(interchange(body)))


def test_meter_number_is_required_without_configuration_id(process: Process) -> None:
    result = process(interchange(replace(VALID_BODY, "RFF+MG")))

    assert codes(result) == ["SEGMENT_MISSING"]
    assert "RFF+MG" in messages(result)


def test_obis_code_must_be_known_from_master_data(process: Process) -> None:
    body = replace(VALID_BODY, "PIA", "PIA+5+1-0?:2.8.0:SRW")

    result = process(interchange(body))

    assert codes(result) == ["CONDITION_VIOLATED"]
    assert "[566]" in messages(result)


def test_sender_in_nad_must_match_unb(process: Process) -> None:
    body = replace(VALID_BODY, "NAD+MS", "NAD+MS+9900000000003::293")

    assert codes(process(interchange(body))) == ["PARTNER_MISMATCH"]


def test_application_reference_must_be_vl(process: Process) -> None:
    result = process(interchange(unb=UNB.replace("++VL", "++EM")))

    assert codes(result) == ["CODE_NOT_ALLOWED"]


def test_interchange_reference_must_be_uppercase(process: Process) -> None:
    result = process(interchange(unb=UNB.replace("IC20261101001", "ic20261101001")))

    assert "[918]" in messages(result)


def test_only_one_delivery_point_per_message(process: Process) -> None:
    body = [*VALID_BODY, *VALID_BODY[6:]]

    assert "SEGMENT_REPEATED" in codes(process(interchange(body)))


def test_segments_outside_the_use_case_are_rejected(process: Process) -> None:
    body = replace(VALID_BODY, "LIN", "CCI+Z23", "LIN+1")

    assert codes(process(interchange(body))) == ["SEGMENT_NOT_IN_USE_CASE"]


def test_unknown_pruefidentifikator(process: Process) -> None:
    body = replace(VALID_BODY, "RFF+Z13", "RFF+Z13:13999")

    result = process(interchange(body))

    assert codes(result) == ["USE_CASE_NOT_SUPPORTED"]
    assert result.issues[0].level == Level.APERAK  # interchange is fine, business case unknown


class TestDeviceChange:
    """A reading due to a device change carries DTM+60 and no reading date."""

    @staticmethod
    def body(change_time: str, usage_time: str) -> list[str]:
        body = replace(VALID_BODY, "DTM+137", "DTM+137:202611050600?+00:303")
        body = replace(body, "DTM+9")
        body = replace(
            body, "DTM+7", f"DTM+7:{usage_time}?+00:303", f"DTM+60:{change_time}?+00:303"
        )
        return replace(body, "STS")

    def test_within_24_hours_is_valid(self, process: Process) -> None:
        result = process(interchange(self.body("202611011000", "202611012300")))

        assert result.valid, messages(result)

    def test_more_than_24_hours_is_rejected(self, process: Process) -> None:
        result = process(interchange(self.body("202610312230", "202611012300")))

        assert "[130]" in messages(result)

    def test_25_hours_allowed_across_summer_to_winter_change(self, process: Process) -> None:
        # 2026-10-25: clocks go back. 24.5 h between the two times is allowed (< 25 h).
        result = process(interchange(self.body("202610242230", "202610252300")))

        assert result.valid, messages(result)

    def test_reading_date_not_allowed_with_device_change(self, process: Process) -> None:
        body = [*self.body("202611011000", "202611012300"), "DTM+9:20261102:102"]

        assert "SEGMENT_NOT_ALLOWED" in codes(process(interchange(body)))
