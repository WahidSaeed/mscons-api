"""Envelope layer: UNB ... UNZ around messages UNH ... UNT, with their control counts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.edifact.syntax import Delimiters, Segment
from app.validation_issues import Issue, Stage

INTERCHANGE_HEADER = "UNB"
INTERCHANGE_TRAILER = "UNZ"
MESSAGE_HEADER = "UNH"
MESSAGE_TRAILER = "UNT"


@dataclass(frozen=True)
class RawMessage:
    """Segments UNH ... UNT (inclusive) of one message."""

    segments: tuple[Segment, ...]
    """All segments of the message, UNH first and UNT last (if present)."""

    @property
    def header(self) -> Segment:
        """The UNH segment (message header)."""
        return self.segments[0]

    @property
    def reference(self) -> str | None:
        """UNH DE0062 message reference number, e.g. ``MSG01``; UNT must repeat it."""
        return self.header.value(0)

    @property
    def message_type(self) -> str | None:
        """UNH S009 DE0065 message type, e.g. ``MSCONS``."""
        return self.header.value(1, 0)

    @property
    def association_version(self) -> str | None:
        """UNH S009 DE0057, e.g. ``2.5`` = BDEW MIG version."""
        return self.header.value(1, 4)


@dataclass(frozen=True)
class Interchange:
    """One interchange (Übertragungsdatei): UNB ... UNZ, carrying one or more messages UNH ... UNT.

    The properties read the UNB (interchange header) fields by position.
    """

    delimiters: Delimiters
    """Service characters from UNA, or the UNOC defaults."""
    header: Segment
    """The UNB segment (interchange header)."""
    trailer: Segment | None
    """The UNZ segment (interchange trailer), or ``None`` if it is missing."""
    messages: tuple[RawMessage, ...] = field(default=())
    """The messages found between UNB and UNZ, in order."""

    @property
    def sender_id(self) -> str | None:
        """UNB DE0004: the sender's MP-ID (Marktpartner-ID, market partner ID)."""
        return self.header.value(1, 0)

    @property
    def sender_code_list(self) -> str | None:
        """UNB DE0007 for the sender: code list of the ID, ``500`` = BDEW, ``14`` = GS1."""
        return self.header.value(1, 1)

    @property
    def recipient_id(self) -> str | None:
        """UNB DE0010: the recipient's MP-ID."""
        return self.header.value(2, 0)

    @property
    def recipient_code_list(self) -> str | None:
        """UNB DE0007 for the recipient: ``500`` = BDEW, ``14`` = GS1."""
        return self.header.value(2, 1)

    @property
    def prepared_date(self) -> str | None:
        """UNB DE0017: preparation date, ``YYMMDD``."""
        return self.header.value(3, 0)

    @property
    def prepared_time(self) -> str | None:
        """UNB DE0019: preparation time, ``HHMM``."""
        return self.header.value(3, 1)

    @property
    def control_reference(self) -> str | None:
        """UNB DE0020: the interchange control reference (Datenaustauschreferenz).

        UNZ must repeat it; together with the sender it identifies a duplicate (409).
        """
        return self.header.value(4, 0)

    @property
    def application_reference(self) -> str | None:
        """UNB DE0026: application reference, e.g. ``VL`` (Verbrauchslast, metered values)."""
        return self.header.value(6, 0)

    @property
    def is_test(self) -> bool:
        """UNB DE0035 = ``1``: the interchange is a test transmission."""
        return self.header.value(10, 0) == "1"


def split_interchange(
    delimiters: Delimiters, segments: Sequence[Segment]
) -> tuple[Interchange | None, list[Issue]]:
    """Group segments into messages and verify all envelope control values."""
    if not segments or segments[0].tag != INTERCHANGE_HEADER:
        first = segments[0] if segments else None
        return None, [
            _error(
                "UNB_MISSING",
                "Interchange must start with UNB",
                first,
            )
        ]

    header = segments[0]
    trailer = segments[-1] if segments[-1].tag == INTERCHANGE_TRAILER else None
    issues: list[Issue] = []
    if trailer is None:
        issues.append(_error("UNZ_MISSING", "Interchange must end with UNZ", segments[-1]))

    body = segments[1:-1] if trailer else segments[1:]
    messages = _MessageSplitter(issues).split(body)
    interchange = Interchange(delimiters, header, trailer, tuple(messages))
    if trailer is not None:
        issues.extend(_check_trailer(interchange, trailer))
    return interchange, issues


class _MessageSplitter:
    """Cuts the interchange body into messages and records envelope errors on the way."""

    def __init__(self, issues: list[Issue]) -> None:
        """Errors are appended to the caller's ``issues`` list."""
        self._issues = issues

    def split(self, body: Sequence[Segment]) -> list[RawMessage]:
        """Group the body into ``RawMessage``s: UNH opens a message, UNT closes it.

        Also reports UNB/UNZ inside the body, segments outside any UNH ... UNT, and a missing UNT. A
        message without UNT is still returned, so later stages can check it.
        """
        messages: list[RawMessage] = []
        current: list[Segment] | None = None

        for segment in body:
            if segment.tag in (INTERCHANGE_HEADER, INTERCHANGE_TRAILER):
                self._issues.append(
                    _error("ENVELOPE_UNEXPECTED", f"{segment.tag} is not allowed here", segment)
                )
            elif segment.tag == MESSAGE_HEADER:
                if current is not None:
                    self._issues.append(
                        _error("UNT_MISSING", "UNH found before UNT of previous message", segment)
                    )
                    messages.append(RawMessage(tuple(current)))
                current = [segment]
            elif current is None:
                self._issues.append(
                    _error("SEGMENT_OUTSIDE_MESSAGE", "Segment is outside UNH ... UNT", segment)
                )
            elif segment.tag == MESSAGE_TRAILER:
                current.append(segment)
                message = RawMessage(tuple(current))
                self._issues.extend(_check_message_trailer(message, segment))
                messages.append(message)
                current = None
            else:
                current.append(segment)

        if current is not None:
            self._issues.append(_error("UNT_MISSING", "Message has no UNT", current[-1]))
            messages.append(RawMessage(tuple(current)))
        return messages


def _check_message_trailer(message: RawMessage, trailer: Segment) -> list[Issue]:
    """UNT 0074 = segments from UNH to UNT inclusive; UNT 0062 = UNH 0062."""
    issues: list[Issue] = []
    declared, actual = trailer.value(0), len(message.segments)
    if declared != str(actual):
        issues.append(
            _error(
                "UNT_COUNT_MISMATCH",
                f"UNT declares {declared} segments, but message has {actual} (UNH to UNT)",
                trailer,
                message.reference,
            )
        )
    if trailer.value(1) != message.reference:
        issues.append(
            _error(
                "UNT_REFERENCE_MISMATCH",
                f"UNT reference '{trailer.value(1)}' differs from UNH '{message.reference}'",
                trailer,
                message.reference,
            )
        )
    return issues


def _check_trailer(interchange: Interchange, trailer: Segment) -> list[Issue]:
    """UNZ 0036 = number of messages; UNZ 0020 = UNB 0020."""
    issues: list[Issue] = []
    declared, actual = trailer.value(0), len(interchange.messages)
    if declared != str(actual):
        issues.append(
            _error(
                "UNZ_COUNT_MISMATCH",
                f"UNZ declares {declared} messages, but interchange has {actual}",
                trailer,
            )
        )
    if trailer.value(1) != interchange.control_reference:
        issues.append(
            _error(
                "UNZ_REFERENCE_MISMATCH",
                f"UNZ reference '{trailer.value(1)}' differs from UNB "
                f"'{interchange.control_reference}'",
                trailer,
            )
        )
    return issues


def _error(
    code: str, message: str, segment: Segment | None, message_reference: str | None = None
) -> Issue:
    """Build an ENVELOPE-stage ``Issue`` pointing at ``segment``."""
    return Issue(
        stage=Stage.ENVELOPE,
        code=code,
        message=message,
        position=segment.position if segment else None,
        segment=segment.label if segment else None,
        message_reference=message_reference,
    )
