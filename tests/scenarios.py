"""Catalogue of MSCONS 13017 test scenarios: what a reviewer is likely to send.

Each scenario says what the BDEW documents expect (accept, or reject at CONTRL/APERAK level)
and which issue codes must appear. ``tests/test_scenarios.py`` runs them all.
The same scenarios, with a catalogue, are in ``samples/scenarios/``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from tests.conftest import UNB, VALID_BODY, interchange, replace

ACCEPT = "accept"
CONTRL = "CONTRL"
APERAK = "APERAK"


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    expect: str  # ACCEPT, CONTRL or APERAK
    text: str
    codes: tuple[str, ...] = ()  # error codes that must be reported
    mentions: str = ""  # text that must appear in an issue message (e.g. "[UB1]")
    reference: str = ""  # where the rule comes from


def body(*edits: tuple[str, ...], base: Sequence[str] = VALID_BODY) -> list[str]:
    """Apply ``(prefix, *replacements)`` edits to a message body, in order."""
    result = list(base)
    for prefix, *replacements in edits:
        result = replace(result, prefix, *replacements)
    return result


def two_messages() -> str:
    first = ["UNH+MSG01+MSCONS:D:04B:UN:2.5", *VALID_BODY]
    second = ["UNH+MSG02+MSCONS:D:04B:UN:2.5", *VALID_BODY]
    second[1] = "BGM+7+DOC-2026-000124+9"
    segments = [
        UNB,
        *first,
        f"UNT+{len(first) + 1}+MSG01",
        *second,
        f"UNT+{len(second) + 1}+MSG02",
        "UNZ+2+IC20261101001",
    ]
    return "UNA:+.? '\n" + "".join(f"{s}'\n" for s in segments)


def group_counts_demo() -> str:
    """2 SG1, 10 SG2, 15 SG5/SG6, 5 SG7, 6 SG8, 10 SG9, 20 SG10 (totals in one message)."""
    segments = [
        "UNH+MSG01+MSCONS:D:04B:UN:2.5",
        "BGM+7+DOC-2026-000123+9",
        "DTM+137:202611010600?+00:303",
        "RFF+AGI:ORDERS0000001",  # SG1 #1: request number of an ORDERS
        "RFF+Z13:13017",  # SG1 #2: Prüfidentifikator
        "NAD+MS+9900000000001::293",  # SG2 #1: sender
        "NAD+MR+9900000000002::293",  # SG2 #2: recipient
        *(f"NAD+MR+99000000000{n:02d}::293" for n in range(3, 11)),  # SG2 #3-10
        "UNS+D",
    ]
    for location in range(1, 16):  # 15 x SG5, each with exactly one SG6
        segments += ["NAD+DP", f"LOC+172+DE{location:031d}"]
        if location <= 5:  # SG7 at locations 1-5
            meter = "TESTMETER0001" if location == 1 else f"METER{location:08d}"
            segments.append(f"RFF+MG:{meter}")
        if location <= 6:  # SG8 at locations 1-6
            segments.append("CCI+Z23")
        if location <= 10:  # SG9 at locations 1-10, each with two SG10 readings
            segments += [
                "LIN+1",
                "PIA+5+1-0?:1.8.0:SRW",
                f"QTY+220:{10000 + location * 111}.5",
                "DTM+9:20261101:102",
                "DTM+7:202610312300?+00:303",
                f"QTY+220:{9000 + location * 111}.5",
                "DTM+9:20260930:102",
                "DTM+7:202609302200?+00:303",
            ]
    segments.append(f"UNT+{len(segments) + 1}+MSG01")
    unb = UNB.replace("IC20261101001", "IC20261101099")
    return "UNA:+.? '\n" + "".join(f"{s}'\n" for s in [unb, *segments, "UNZ+1+IC20261101099"])


def two_positions(first: str, second: str) -> list[str]:
    """Two registers (HT 1.8.1, NT 1.8.2) at one location, with the given LIN segments."""
    return body(
        ("LOC", f"LOC+172+{OTHER_LOCATION}"),
        ("LIN", first),
        ("PIA", "PIA+5+1-0?:1.8.1:SRW"),
        (
            "STS+Z33",
            "STS+Z33++Z83",
            second,
            "PIA+5+1-0?:1.8.2:SRW",
            "QTY+220:5432.1",
            "DTM+9:20261101:102",
            "DTM+7:202610312300?+00:303",
        ),
    )


SUBSTITUTE = body(
    ("QTY", "QTY+67:12345.6"),
    ("DTM+9",),
    ("STS+Z33", "STS+Z32++Z88", "STS+Z40++Z74"),
)

DEVICE_CHANGE = body(
    ("DTM+137", "DTM+137:202611050600?+00:303"),
    ("DTM+9",),
    ("DTM+7", "DTM+7:202611012300?+00:303", "DTM+60:202611011000?+00:303"),
    ("STS",),
)

# A metering location that is not in the demo master data: master-data checks are "unknown".
OTHER_LOCATION = "DE0000000000000000000000000000002"
SUPPLIER_SENDS = UNB.replace("9900000000001:500+9900000000002", "9900000000002:500+9900000000001")
GS1_UNB = UNB.replace("9900000000001:500+9900000000002:500", "4012345000016:14+4012345000023:14")

SCENARIOS: list[Scenario] = [
    # ------------------------------------------------------------------ valid (201 Created)
    Scenario(
        "V01",
        "Challenge file with corrected UNT (true value, self-reading)",
        ACCEPT,
        interchange(),
        reference="AHB p24-29",
    ),
    Scenario(
        "V02",
        "Summer time: usage time 22:00 UTC = 00:00 German time",
        ACCEPT,
        interchange(
            body(
                ("DTM+137", "DTM+137:202607010600?+00:303"),
                ("DTM+9", "DTM+9:20260701:102"),
                ("DTM+7", "DTM+7:202606302200?+00:303"),
            )
        ),
        reference="[UB1], AHB ch. 4",
    ),
    Scenario(
        "V03",
        "Reading date as date-time (format 303)",
        ACCEPT,
        interchange(body(("DTM+9", "DTM+9:202611010530?+00:303"))),
        reference="[134] [130] MIG p34",
    ),
    Scenario(
        "V04",
        "Reading date equal to the UTC date of the usage time (0 days)",
        ACCEPT,
        interchange(body(("DTM+9", "DTM+9:20261031:102"))),
        reference="[133] 0 or 1 day, compared on CCYYMMDD as written",
    ),
    Scenario(
        "V05",
        "Substitute value (67) with method Z32 and reason Z40",
        ACCEPT,
        interchange(SUBSTITUTE),
        reference="[92] [4P] MIG p40, p44",
    ),
    Scenario(
        "V06",
        "Substitute value by interpolation after a grid outage",
        ACCEPT,
        interchange(
            body(("STS+Z32", "STS+Z32++Z92"), ("STS+Z40", "STS+Z40++Z76"), base=SUBSTITUTE)
        ),
        reference="MIG p40, p44",
    ),
    Scenario(
        "V07",
        "True value without any STS segment",
        ACCEPT,
        interchange(body(("STS",))),
        reference="STS is optional for 220",
    ),
    Scenario(
        "V08",
        "Plausibility note: vacancy (Z33 Z84)",
        ACCEPT,
        interchange(body(("STS", "STS+Z33++Z84"))),
        reference="[5P] MIG p38",
    ),
    Scenario(
        "V09",
        "Device change: DTM+60 instead of a reading date",
        ACCEPT,
        interchange(DEVICE_CHANGE),
        reference="[128] [129] AHB 13.4",
    ),
    Scenario(
        "V10",
        "Device change across the clock change (24.5 h gap, < 25 h)",
        ACCEPT,
        interchange(
            body(
                ("DTM+7", "DTM+7:202610252300?+00:303"),
                ("DTM+60", "DTM+60:202610242230?+00:303"),
                base=DEVICE_CHANGE,
            )
        ),
        reference="[130] AHB ch. 4",
    ),
    Scenario(
        "V11",
        "Two registers HT/NT (1.8.1, 1.8.2) at a location not in master data",
        ACCEPT,
        interchange(
            body(
                ("LOC", f"LOC+172+{OTHER_LOCATION}"),
                ("LIN", "LIN+1"),
                ("PIA", "PIA+5+1-0?:1.8.1:SRW"),
                (
                    "STS+Z33",
                    "STS+Z33++Z83",
                    "LIN+2",
                    "PIA+5+1-0?:1.8.2:SRW",
                    "QTY+220:5432.1",
                    "DTM+9:20261101:102",
                    "DTM+7:202610312300?+00:303",
                ),
            )
        ),
        reference="SG9 repeats, [501]",
    ),
    Scenario(
        "V12",
        "Feed-in register 2.8.0 at a location not in master data",
        ACCEPT,
        interchange(body(("LOC", f"LOC+172+{OTHER_LOCATION}"), ("PIA", "PIA+5+1-0?:2.8.0:SRW"))),
        reference="[501]",
    ),
    Scenario(
        "V13",
        "Two messages (UNH) in one interchange, UNZ+2",
        ACCEPT,
        two_messages(),
        reference="UNZ 0036",
    ),
    Scenario(
        "V14",
        "No UNA service string (default separators)",
        ACCEPT,
        interchange().removeprefix("UNA:+.? '\n"),
        reference="ISO 9735",
    ),
    Scenario(
        "V15",
        "Whole interchange on one line",
        ACCEPT,
        interchange().replace("\n", ""),
        reference="ISO 9735",
    ),
    Scenario(
        "V16",
        "Windows line endings (CRLF)",
        ACCEPT,
        interchange().replace("\n", "\r\n"),
        reference="ISO 9735",
    ),
    Scenario(
        "V17",
        "Escaped + in the document number (DOC?+2026-000123)",
        ACCEPT,
        interchange(body(("BGM", "BGM+7+DOC?+2026-000123+9"))),
        reference="release character ?",
    ),
    Scenario(
        "V18",
        "Test interchange (UNB 0035 = 1)",
        ACCEPT,
        interchange(unb=UNB + "++++1"),
        reference="[155] S",
    ),
    Scenario(
        "V19",
        "GS1 market partner IDs (code lists 14 / 9)",
        ACCEPT,
        interchange(
            body(("NAD+MS", "NAD+MS+4012345000016::9"), ("NAD+MR", "NAD+MR+4012345000023::9")),
            unb=GS1_UNB,
        ),
        reference="UNB 0007, [117]",
    ),
    Scenario(
        "V20",
        "Quantity zero",
        ACCEPT,
        interchange(body(("QTY", "QTY+220:0"))),
        reference="[902] >= 0",
    ),
    Scenario(
        "V21",
        "Integer quantity / exactly 3 decimals",
        ACCEPT,
        interchange(body(("QTY", "QTY+220:12345.678"))),
        reference="[906]",
    ),
    # ------------------------------------------------- CONTRL level (interchange is broken)
    Scenario(
        "C01",
        "Original challenge file: UNT says 16, message has 17",
        CONTRL,
        interchange().replace("UNT+17", "UNT+16"),
        ("UNT_COUNT_MISMATCH",),
        reference="UNT 0074",
    ),
    Scenario(
        "C02",
        "UNT reference differs from UNH",
        CONTRL,
        interchange().replace("UNT+17+MSG01", "UNT+17+MSG02"),
        ("UNT_REFERENCE_MISMATCH",),
        reference="UNT 0062",
    ),
    Scenario(
        "C03",
        "UNZ message count wrong",
        CONTRL,
        interchange().replace("UNZ+1", "UNZ+2"),
        ("UNZ_COUNT_MISMATCH",),
        reference="UNZ 0036",
    ),
    Scenario(
        "C04",
        "UNZ reference differs from UNB",
        CONTRL,
        interchange().replace("UNZ+1+IC20261101001", "UNZ+1+IC20261101009"),
        ("UNZ_REFERENCE_MISMATCH",),
        reference="UNZ 0020",
    ),
    Scenario(
        "C05",
        "UNZ missing",
        CONTRL,
        interchange().replace("UNZ+1+IC20261101001'\n", ""),
        ("UNZ_MISSING",),
    ),
    Scenario(
        "C06", "UNB missing", CONTRL, interchange().replace(UNB + "'\n", ""), ("UNB_MISSING",)
    ),
    Scenario(
        "C07",
        "UNT missing",
        CONTRL,
        interchange().replace("UNT+17+MSG01'\n", ""),
        ("UNT_MISSING",),
    ),
    Scenario(
        "C08",
        "Last segment has no terminator",
        CONTRL,
        interchange().rstrip("'\n"),
        ("SYNTAX_ERROR",),
    ),
    Scenario(
        "C09",
        "Lower-case segment tag (qty)",
        CONTRL,
        interchange(body(("QTY", "qty+220:12345.6"))),
        ("SYNTAX_ERROR",),
    ),
    Scenario(
        "C10",
        "Release character ? at the very end",
        CONTRL,
        interchange().rstrip("\n") + "?",
        ("SYNTAX_ERROR",),
    ),
    Scenario(
        "C11",
        "Segment order: DTM+137 before BGM",
        CONTRL,
        interchange([VALID_BODY[1], VALID_BODY[0], *VALID_BODY[2:]]),
        ("SEGMENT_NOT_ALLOWED_HERE",),
        reference="MIG p3",
    ),
    Scenario(
        "C12",
        "Mandatory BGM missing",
        CONTRL,
        interchange(body(("BGM",))),
        ("MANDATORY_MISSING",),
        reference="MIG p3",
    ),
    Scenario(
        "C13",
        "Mandatory UNS missing",
        CONTRL,
        interchange(body(("UNS",))),
        ("MANDATORY_MISSING",),
        reference="MIG p17",
    ),
    Scenario(
        "C14",
        "PIA twice in one line item (max 1)",
        CONTRL,
        interchange(body(("PIA", "PIA+5+1-0?:1.8.0:SRW", "PIA+5+1-0?:1.8.0:SRW"))),
        ("MAX_REPEAT_EXCEEDED",),
        reference="MIG p3 MaxWdh",
    ),
    Scenario(
        "C15",
        "Segment that MSCONS does not have (FTX)",
        CONTRL,
        interchange(body(("UNS", "FTX+AAI+++Hello", "UNS+D"))),
        ("SEGMENT_NOT_ALLOWED_HERE",),
        reference="MIG p3",
    ),
    Scenario(
        "C16",
        "Quantity is not numeric",
        CONTRL,
        interchange(body(("QTY", "QTY+220:12A45"))),
        ("INVALID_FORMAT",),
        reference="QTY 6060 n..35",
    ),
    Scenario(
        "C17",
        "UNB preparation date too short (YYMM)",
        CONTRL,
        interchange(unb=UNB.replace("261101:0600", "2611:0600")),
        ("INVALID_FORMAT",),
        reference="UNB 0017 n6",
    ),
    Scenario(
        "C18",
        "Document number longer than 35 characters",
        CONTRL,
        interchange(body(("BGM", "BGM+7+" + "X" * 36 + "+9"))),
        ("INVALID_FORMAT",),
        reference="BGM 1004 an..35",
    ),
    Scenario(
        "C19",
        "Quantity qualifier empty",
        CONTRL,
        interchange(body(("QTY", "QTY+:12345.6"))),
        ("MANDATORY_ELEMENT",),
        reference="QTY 6063 M",
    ),
    Scenario(
        "C20",
        "Unsupported MIG version (UNH ...:2.4)",
        CONTRL,
        interchange().replace(":2.5'", ":2.4'"),
        ("NO_RULE_SET",),
        reference="UNH 0057",
    ),
    Scenario(
        "C21",
        "Segment between UNT and UNZ",
        CONTRL,
        interchange().replace("UNZ+1", "DTM+137:202611010600?+00:303'\nUNZ+1"),
        ("SEGMENT_OUTSIDE_MESSAGE",),
    ),
    Scenario(
        "C22",
        "Three market partners in SG2 (BDEW allows 2)",
        CONTRL,
        interchange(body(("NAD+MR", "NAD+MR+9900000000002::293", "NAD+MR+9900000000003::293"))),
        ("MAX_REPEAT_EXCEEDED",),
        reference="MIG p3 SG2 BDEW MaxWdh 1+1",
    ),
    Scenario(
        "C23",
        "Group-count demo: 2 SG1, 10 SG2, 15 SG6, 5 SG7, 6 SG8, 10 SG9, 20 SG10",
        CONTRL,
        group_counts_demo(),
        ("MAX_REPEAT_EXCEEDED", "SEGMENT_REPEATED", "SEGMENT_NOT_IN_USE_CASE"),
        reference="MIG p3 BDEW MaxWdh, [2001], [131]",
    ),
    Scenario(
        "C24",
        "Position number with a letter (LIN+A)",
        CONTRL,
        interchange(body(("LIN", "LIN+A"))),
        ("INVALID_FORMAT",),
        reference="MIG p29 LIN 1082 BDEW n..6",
    ),
    Scenario(
        "C25",
        "Position numbers skip one (LIN+1, then LIN+3)",
        CONTRL,
        interchange(two_positions("LIN+1", "LIN+3")),
        ("POSITION_NUMBER_OUT_OF_SEQUENCE",),
        reference="MIG p29 (Positionsnummer wird hochgezählt)",
    ),
    Scenario(
        "C26",
        "Position number repeated (LIN+1 twice)",
        CONTRL,
        interchange(two_positions("LIN+1", "LIN+1")),
        ("POSITION_NUMBER_OUT_OF_SEQUENCE",),
        reference="MIG p29 (Positionsnummer wird hochgezählt)",
    ),
    Scenario(
        "C27",
        "Numbering starts at 0 (LIN+0)",
        CONTRL,
        interchange(body(("LIN", "LIN+0"))),
        ("POSITION_NUMBER_OUT_OF_SEQUENCE",),
        reference="MIG p29, AHB [908] (1 bis n)",
    ),
    # ----------------------------------------------- APERAK level (business content wrong)
    Scenario(
        "A01",
        "Prüfidentifikator 13018 (not 13017)",
        APERAK,
        interchange(body(("RFF+Z13", "RFF+Z13:13018"))),
        ("USE_CASE_NOT_SUPPORTED",),
        reference="Challenge scope: only 13017",
    ),
    Scenario(
        "A02",
        "Substitute value without method and reason",
        APERAK,
        interchange(body(("STS+Z32",), ("STS+Z40",), base=SUBSTITUTE)),
        ("SEGMENT_MISSING",),
        "STS+Z32",
        "[92] MIG p40",
    ),
    Scenario(
        "A03",
        "Substitute value without reason (Z40)",
        APERAK,
        interchange(body(("STS+Z40",), base=SUBSTITUTE)),
        ("SEGMENT_MISSING",),
        "STS+Z40",
        "[92] MIG p44",
    ),
    Scenario(
        "A04",
        "Substitute method on a true value",
        APERAK,
        interchange([*VALID_BODY, "STS+Z32++Z88"]),
        ("SEGMENT_NOT_ALLOWED",),
        reference="[92]",
    ),
    Scenario(
        "A05",
        "Reading date on a substitute value",
        APERAK,
        interchange(
            body(("DTM+7", "DTM+9:20261101:102", "DTM+7:202610312300?+00:303"), base=SUBSTITUTE)
        ),
        ("SEGMENT_NOT_ALLOWED",),
        "[93]",
        "DTM+9 [93]",
    ),
    Scenario(
        "A06",
        "Substitute value sent by a supplier",
        APERAK,
        interchange(
            body(
                ("NAD+MS", "NAD+MS+9900000000002::293"),
                ("NAD+MR", "NAD+MR+9900000000001::293"),
                base=SUBSTITUTE,
            ),
            unb=SUPPLIER_SENDS,
        ),
        ("CODE_CONDITION_VIOLATED",),
        "code '67'",
        "QTY 67 [35] ∨ ([32] ∧ [77])",
    ),
    Scenario(
        "A07",
        "Customer self-reading (Z83) on a substitute value",
        APERAK,
        interchange([*SUBSTITUTE, "STS+Z33++Z83"]),
        ("CODE_CONDITION_VIOLATED",),
        "Z83",
        "[5P]",
    ),
    Scenario(
        "A08",
        "Unknown status code Z99",
        APERAK,
        interchange(body(("STS", "STS+Z33++Z99"))),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A09",
        "Quantity type 201 (proposed value) not in 13017",
        APERAK,
        interchange(body(("QTY", "QTY+201:12345.6"))),
        ("CODE_NOT_ALLOWED",),
        reference="QTY 6063",
    ),
    Scenario(
        "A10",
        "Provisional value (Z18) without configuration ID",
        APERAK,
        interchange(body(("QTY", "QTY+Z18:12345.6"), ("DTM+9",), ("STS",))),
        ("CODE_CONDITION_VIOLATED",),
        "Z18",
        "[35] ∧ [113]",
    ),
    Scenario(
        "A11",
        "Negative quantity",
        APERAK,
        interchange(body(("QTY", "QTY+220:-1"))),
        ("CONDITION_VIOLATED",),
        "[902]",
    ),
    Scenario(
        "A12",
        "Four decimal places",
        APERAK,
        interchange(body(("QTY", "QTY+220:12345.6789"))),
        ("CONDITION_VIOLATED",),
        "[906]",
    ),
    Scenario(
        "A13",
        "Unit given in QTY (KWH)",
        APERAK,
        interchange(body(("QTY", "QTY+220:12345.6:KWH"))),
        ("ELEMENT_NOT_ALLOWED",),
    ),
    Scenario(
        "A14",
        "Usage time 23:00 German time instead of 00:00",
        APERAK,
        interchange(body(("DTM+7", "DTM+7:202610312200?+00:303"))),
        ("CONDITION_VIOLATED",),
        "[UB1]",
    ),
    Scenario(
        "A15",
        "Usage time three days before the reading date",
        APERAK,
        interchange(body(("DTM+7", "DTM+7:202610292300?+00:303"))),
        ("CONDITION_VIOLATED",),
        "[133]",
    ),
    Scenario(
        "A15b",
        "Reading date two days after the usage time's CCYYMMDD",
        APERAK,
        interchange(
            body(("DTM+137", "DTM+137:202611030600?+00:303"), ("DTM+9", "DTM+9:20261102:102"))
        ),
        ("CONDITION_VIOLATED",),
        "[133]",
        "[133]: 20261031 (UTC) vs 20261102 = 2 days",
    ),
    Scenario(
        "A16",
        "Usage time after the message date",
        APERAK,
        interchange(body(("DTM+7", "DTM+7:202611012300?+00:303"))),
        ("CONDITION_VIOLATED",),
        "[495]",
    ),
    Scenario(
        "A17",
        "Usage time (DTM+7) missing",
        APERAK,
        interchange(body(("DTM+7",))),
        ("SEGMENT_MISSING",),
        "DTM+7",
    ),
    Scenario(
        "A18",
        "Message date in the future",
        APERAK,
        interchange(body(("DTM+137", "DTM+137:202712010600?+00:303"))),
        mentions="[494]",
    ),
    Scenario(
        "A19",
        "Message date not in UTC (+01)",
        APERAK,
        interchange(body(("DTM+137", "DTM+137:202611010700?+01:303"))),
        mentions="[931]",
    ),
    Scenario(
        "A20",
        "Reading date after the message date",
        APERAK,
        interchange(body(("DTM+9", "DTM+9:20261102:102"))),
        mentions="[135]",
    ),
    Scenario(
        "A21",
        "Reading date and device-change time together",
        APERAK,
        interchange([*DEVICE_CHANGE, "DTM+9:20261102:102"]),
        ("SEGMENT_NOT_ALLOWED",),
    ),
    Scenario(
        "A22",
        "Device change more than 24 h from the usage time",
        APERAK,
        interchange(body(("DTM+60", "DTM+60:202610312230?+00:303"), base=DEVICE_CHANGE)),
        mentions="[130]",
    ),
    Scenario(
        "A23",
        "Metering location ID in the wrong format",
        APERAK,
        interchange(body(("LOC", "LOC+172+DE123"))),
        mentions="[951]",
    ),
    Scenario(
        "A24",
        "Meter number (RFF+MG) missing",
        APERAK,
        interchange(body(("RFF+MG",))),
        ("SEGMENT_MISSING",),
        "RFF+MG",
        "[131]",
    ),
    Scenario(
        "A25",
        "OBIS code not in master data of the location",
        APERAK,
        interchange(body(("PIA", "PIA+5+1-0?:2.8.0:SRW"))),
        ("CONDITION_VIOLATED",),
        "[566]",
    ),
    Scenario(
        "A26",
        "OBIS code not in the 13017 code list (1-0:3.8.0)",
        APERAK,
        interchange(body(("LOC", f"LOC+172+{OTHER_LOCATION}"), ("PIA", "PIA+5+1-0?:3.8.0:SRW"))),
        mentions="[501]",
    ),
    Scenario(
        "A27",
        "PIA code type not SRW",
        APERAK,
        interchange(body(("PIA", "PIA+5+1-0?:1.8.0:XYZ"))),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A28",
        "Sender in NAD+MS differs from UNB",
        APERAK,
        interchange(body(("NAD+MS", "NAD+MS+9900000000003::293"))),
        ("PARTNER_MISMATCH",),
        reference="AHB ch. 2 p7",
    ),
    Scenario(
        "A29",
        "MP-ID with 12 digits",
        APERAK,
        interchange(
            body(("NAD+MR", "NAD+MR+990000000002::293")),
            unb=UNB.replace("9900000000002:500", "990000000002:500"),
        ),
        mentions="[117]",
    ),
    Scenario(
        "A30",
        "UNB application reference not VL",
        APERAK,
        interchange(unb=UNB.replace("++VL", "++EM")),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A31",
        "UNB control reference in lower case",
        APERAK,
        interchange(unb=UNB.replace("IC20261101001", "ic20261101001")),
        mentions="[918]",
    ),
    Scenario(
        "A32",
        "UNB character set UNOA instead of UNOC",
        APERAK,
        interchange(unb=UNB.replace("UNOC", "UNOA")),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A33",
        "CCI segment (not used in 13017)",
        APERAK,
        interchange(body(("LIN", "CCI+Z23", "LIN+1"))),
        ("SEGMENT_NOT_IN_USE_CASE",),
    ),
    Scenario(
        "A34",
        "Two delivery points (SG5) in one message",
        APERAK,
        interchange([*VALID_BODY, *VALID_BODY[6:]]),
        ("SEGMENT_REPEATED",),
        reference="[2001]",
    ),
    Scenario(
        "A35",
        "BGM message function 1 instead of 9",
        APERAK,
        interchange(body(("BGM", "BGM+7+DOC-2026-000123+1"))),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A36",
        "BGM document type Z34 instead of 7",
        APERAK,
        interchange(body(("BGM", "BGM+Z34+DOC-2026-000123+9"))),
        ("CODE_NOT_ALLOWED",),
    ),
    Scenario(
        "A37",
        "Message date in format 102 instead of 303",
        APERAK,
        interchange(body(("DTM+137", "DTM+137:20261101:102"))),
        ("CODE_NOT_ALLOWED",),
    ),
]
