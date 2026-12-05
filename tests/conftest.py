from __future__ import annotations

import shutil
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings
from app.container import Container
from app.main import create_app
from app.services.processor import ProcessingResult

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

UNB = "UNB+UNOC:3+9900000000001:500+9900000000002:500+261101:0600+IC20261101001++VL"

# The challenge test file's message body (between UNH and UNT), valid for 13017. Its BGM document
# number differs from the UNH reference so the two IDs are easy to tell apart.
VALID_BODY = [
    "BGM+7+DOC-2026-000123+9",
    "DTM+137:202611010600?+00:303",
    "RFF+Z13:13017",
    "NAD+MS+9900000000001::293",
    "NAD+MR+9900000000002::293",
    "UNS+D",
    "NAD+DP",
    "LOC+172+DE0000000000000000000000000000001",
    "RFF+MG:TESTMETER0001",
    "LIN+1",
    "PIA+5+1-0?:1.8.0:SRW",
    "QTY+220:12345.6",
    "DTM+9:20261101:102",
    "DTM+7:202610312300?+00:303",
    "STS+Z33++Z83",
]


def interchange(body: Iterable[str] = VALID_BODY, unb: str = UNB) -> str:
    """Wrap a message body in UNA/UNB/UNH ... UNT/UNZ with correct control counts."""
    message = ["UNH+MSG01+MSCONS:D:04B:UN:2.5", *body]
    message.append(f"UNT+{len(message) + 1}+MSG01")
    reference = unb.split("+")[5]
    segments = [unb, *message, f"UNZ+1+{reference}"]
    return "UNA:+.? '\n" + "".join(f"{s}'\n" for s in segments)


def replace(body: list[str], prefix: str, *replacements: str) -> list[str]:
    """Replace the first segment starting with ``prefix`` by zero or more segments."""
    index = next(i for i, segment in enumerate(body) if segment.startswith(prefix))
    return body[:index] + list(replacements) + body[index + 1 :]


def codes(result: ProcessingResult) -> list[str]:
    return [issue.code for issue in result.issues if issue.severity == "error"]


def _copy_of_rules(tmp_path: Path) -> Path:
    """Tests may add, edit or delete rule files, so each test gets its own copy."""
    return Path(shutil.copytree(PROJECT_ROOT / "rules", tmp_path / "rules"))


def _copy_of_master_data(tmp_path: Path) -> Path:
    folder = tmp_path / "masterdata"
    folder.mkdir()
    return Path(shutil.copy(PROJECT_ROOT / "masterdata" / "masterdata.yaml", folder))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_path=tmp_path / "test.db",
        rules_directory=_copy_of_rules(tmp_path),
        master_data_file=_copy_of_master_data(tmp_path),
    )


@pytest.fixture
def container(settings: Settings) -> Container:
    app_container = Container(settings, clock=lambda: NOW)
    app_container.start()
    return app_container


@pytest.fixture
def process(container: Container) -> Callable[[str], ProcessingResult]:
    return container.processor.process


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings, clock=lambda: NOW))


@pytest.fixture
def original_test_file() -> str:
    return (FIXTURES / "mscons_test_original.txt").read_text(encoding="utf-8")
