"""Every scenario in ``tests/scenarios.py`` gives the documented outcome."""

from collections.abc import Callable

import pytest

from app.services.processor import ProcessingResult
from app.validation_issues import Severity, rejection_level
from tests.scenarios import ACCEPT, SCENARIOS, Scenario


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_scenario(process: Callable[[str], ProcessingResult], scenario: Scenario) -> None:
    result = process(scenario.text)
    errors = [issue for issue in result.issues if issue.severity is Severity.ERROR]
    summary = " | ".join(f"{i.code}: {i.message}" for i in errors)

    if scenario.expect == ACCEPT:
        assert result.valid, summary
        return
    assert rejection_level(result.issues) == scenario.expect, summary
    assert set(scenario.codes) <= {issue.code for issue in errors}, summary
    if scenario.mentions:
        assert any(scenario.mentions in issue.message for issue in errors), summary
