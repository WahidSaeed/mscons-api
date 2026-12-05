from collections.abc import Callable

from app.services.processor import ProcessingResult
from app.validation_issues import Issue, Level, Severity, Stage, rejection_level
from tests.conftest import UNB, VALID_BODY, codes, interchange, replace

Process = Callable[[str], ProcessingResult]


def test_challenge_file_is_rejected_only_for_its_wrong_unt_count(
    process: Process, original_test_file: str
) -> None:
    result = process(original_test_file)

    assert codes(result) == ["UNT_COUNT_MISMATCH"]
    assert "UNT declares 16 segments, but message has 17" in result.issues[0].message


def test_challenge_file_with_corrected_unt_is_valid(
    process: Process, original_test_file: str
) -> None:
    result = process(original_test_file.replace("UNT+16+", "UNT+17+"))

    assert result.valid, result.issues


def test_unz_count_and_reference_must_match(process: Process) -> None:
    text = interchange().replace("UNZ+1+IC20261101001", "UNZ+2+OTHER")

    assert codes(process(text)) == ["UNZ_COUNT_MISMATCH", "UNZ_REFERENCE_MISMATCH"]


def test_unt_reference_must_match_unh(process: Process) -> None:
    text = interchange().replace("+MSG01'\nUNZ", "+MSG99'\nUNZ")

    assert "UNT_REFERENCE_MISMATCH" in codes(process(text))


def test_interchange_must_start_with_unb(process: Process) -> None:
    result = process("UNH+1+MSCONS:D:04B:UN:2.5'UNT+2+1'")

    assert codes(result) == ["UNB_MISSING"]
    assert not result.valid


def test_syntax_error_is_reported_as_issue(process: Process) -> None:
    assert codes(process("UNB+UNOC:3+X")) == ["SYNTAX_ERROR"]


def test_segment_order_follows_the_mig(process: Process) -> None:
    body = [VALID_BODY[1], VALID_BODY[0], *VALID_BODY[2:]]  # DTM before BGM

    result = process(interchange(body))

    assert "SEGMENT_NOT_ALLOWED_HERE" in codes(result)


def test_missing_mandatory_segment_is_reported(process: Process) -> None:
    result = process(interchange(replace(VALID_BODY, "UNS")))

    assert "MANDATORY_MISSING" in codes(result)


def test_max_repeat_from_the_mig_is_enforced(process: Process) -> None:
    body = replace(VALID_BODY, "PIA", "PIA+5+1-0?:1.8.0:SRW", "PIA+5+1-0?:1.8.0:SRW")

    assert "MAX_REPEAT_EXCEEDED" in codes(process(interchange(body)))


def test_data_element_formats_are_checked(process: Process) -> None:
    text = interchange(unb=UNB.replace("261101:0600", "2611:0600"))

    result = process(text)

    assert "INVALID_FORMAT" in codes(result)
    assert any("0017 Date of preparation" in issue.message for issue in result.issues)


def test_issue_level_follows_the_stage() -> None:
    contrl = Issue(Stage.ENVELOPE, "UNT_COUNT_MISMATCH", "count")
    aperak = Issue(Stage.AHB, "SEGMENT_MISSING", "missing")
    warning = Issue(Stage.FORMAT, "X", "x", severity=Severity.WARNING)

    assert (contrl.level, aperak.level) == (Level.CONTRL, Level.APERAK)
    assert rejection_level([aperak, contrl]) is Level.CONTRL  # CONTRL is checked first
    assert rejection_level([aperak, warning]) is Level.APERAK
    assert rejection_level([warning]) is None
