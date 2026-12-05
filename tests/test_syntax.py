import pytest

from app.edifact.syntax import Delimiters, EdifactSyntaxError, tokenize


def test_release_character_escapes_service_characters() -> None:
    _, segments = tokenize("DTM+137:202611010600?+00:303'PIA+5+1-0?:1.8.0:SRW'")

    assert segments[0].value(0, 1) == "202611010600+00"
    assert segments[1].value(1, 0) == "1-0:1.8.0"
    assert segments[1].value(1, 1) == "SRW"


def test_una_declares_custom_service_characters() -> None:
    delimiters, segments = tokenize("UNA|*,# !UNH*1*MSCONS|D#!x!")

    assert delimiters == Delimiters("|", "*", ",", "#", " ", "!")
    assert segments[0].tag == "UNH"
    assert segments[0].value(1, 1) == "D!x"


def test_line_breaks_between_segments_are_ignored() -> None:
    _, segments = tokenize("UNA:+.? '\r\nUNB+UNOC:3'\nUNZ+0+X'\n")

    assert [s.tag for s in segments] == ["UNB", "UNZ"]
    assert [s.position for s in segments] == [1, 2]


def test_empty_components_are_kept_but_read_as_none() -> None:
    _, segments = tokenize("NAD+MS+9900000000001::293'")

    assert segments[0].elements[1] == ("9900000000001", "", "293")
    assert segments[0].value(1, 1) is None


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "empty"),
        ("UNB+UNOC:3", "no segment terminator"),
        ("UNB+X?", "Release character at end"),
        ("un1+X'", "Invalid segment tag"),
        ("UNA:+", "exactly 6"),
    ],
)
def test_malformed_input_raises(text: str, message: str) -> None:
    with pytest.raises(EdifactSyntaxError, match=message):
        tokenize(text)


def test_render_escapes_again() -> None:
    _, segments = tokenize("DTM+137:202611010600?+00:303'")

    assert segments[0].render() == "DTM+137:202611010600?+00:303'"
