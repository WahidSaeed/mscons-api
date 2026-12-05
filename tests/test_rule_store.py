"""Rules are data: YAML files, held in memory, reloaded on change, versioned by validity date."""

import copy
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.config import PROJECT_ROOT
from app.container import Container
from app.rules.loader import RuleSetFormatError, load_directory, parse_document
from app.rules.store import RuleSetStore
from tests.conftest import VALID_BODY, codes, interchange, replace

RULES = PROJECT_ROOT / "rules" / "mscons_mig-2.5_ahb-3.2"
RULE_SET_ID = "mscons_mig-2.5_ahb-3.2"


@pytest.fixture
def document() -> dict[str, Any]:
    return load_directory(RULES)


def use_case_file(container: Container) -> Path:
    return container.settings.rules_directory / RULE_SET_ID / "use-cases" / "13017.yaml"


def edit_yaml(path: Path, change: Any) -> None:
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(content)
    path.write_text(yaml.safe_dump(content, allow_unicode=True, sort_keys=False), "utf-8")


def drop_z83(use_case: dict[str, Any]) -> None:
    """Simulate a later AHB that no longer allows Z83 (customer self-reading)."""
    z33 = next(r for r in use_case["rules"] if r.get("qualifier") == "Z33")
    del z33["elements"][0]["codes"]["Z83"]


def test_rule_set_is_loaded_from_the_yaml_files(
    container: Container, document: dict[str, Any]
) -> None:
    stored = container.rule_sets.get(RULE_SET_ID)

    assert stored is not None
    assert stored.mig == parse_document(document).mig
    assert stored.use_cases == parse_document(document).use_cases


def test_rule_set_is_selected_by_validity_date(container: Container) -> None:
    assert container.rule_sets.find_for("MSCONS", "2.5", date(2026, 3, 31)) is None
    assert container.rule_sets.find_for("MSCONS", "2.4", date(2026, 11, 1)) is None


def test_invalid_condition_expression_is_rejected(document: dict[str, Any]) -> None:
    document["use_cases"][0]["rules"][0]["condition"] = "[1] ∧"

    with pytest.raises(RuleSetFormatError, match="Invalid condition expression"):
        parse_document(document)


def test_edited_yaml_applies_to_the_next_message_without_restart(container: Container) -> None:
    assert container.processor.process(interchange()).valid

    edit_yaml(use_case_file(container), drop_z83)

    assert codes(container.processor.process(interchange())) == ["CODE_NOT_ALLOWED"]


def test_broken_edit_keeps_the_last_valid_rules(container: Container) -> None:
    use_case_file(container).write_text("rules: [unclosed", encoding="utf-8")

    result = container.processor.process(interchange())

    assert result.valid  # still validated with the previous rules
    assert container.rule_sets.last_error is not None


def test_fixing_a_broken_edit_clears_the_error(container: Container) -> None:
    path = use_case_file(container)
    original = path.read_text(encoding="utf-8")
    path.write_text("rules: [unclosed", encoding="utf-8")
    container.processor.process(interchange())

    path.write_text(original + "\n", encoding="utf-8")

    assert container.processor.process(interchange()).valid
    assert container.rule_sets.last_error is None


def test_invalid_rules_at_startup_fail_fast(tmp_path: Path) -> None:
    folder = tmp_path / "broken"
    folder.mkdir()
    (folder / "ruleset.yaml").write_text("rule_set: {}", encoding="utf-8")

    with pytest.raises(RuleSetFormatError):
        RuleSetStore(tmp_path).list()


def test_new_release_changes_validation_without_code_changes(
    container: Container, document: dict[str, Any]
) -> None:
    """A later release valid from October replaces the rules for newer messages only."""
    assert container.rule_sets.delete(RULE_SET_ID)

    old_release = copy.deepcopy(document)
    old_release["rule_set"]["valid_to"] = "2026-09-30"
    new_release = copy.deepcopy(document)
    new_release["rule_set"].update(ahb_version="3.3", valid_from="2026-10-01")
    drop_z83(new_release["use_cases"][0])
    container.rule_sets.add(old_release)
    added = container.rule_sets.add(new_release)

    november = container.processor.process(interchange())
    september_body = replace(VALID_BODY, "DTM+137", "DTM+137:202609010600?+00:303")
    september_body = replace(september_body, "DTM+9", "DTM+9:20260901:102")
    september_body = replace(september_body, "DTM+7", "DTM+7:202608312200?+00:303")
    september = container.processor.process(interchange(september_body))

    assert added.id == "mscons_mig-2.5_ahb-3.3"
    assert (container.settings.rules_directory / added.id / "use-cases" / "13017.yaml").is_file()
    assert codes(november) == ["CODE_NOT_ALLOWED"]  # AHB 3.3 rules
    assert september.valid  # AHB 3.2 rules still apply to older messages


def test_delete_cannot_leave_the_rules_folder(container: Container) -> None:
    assert not container.rule_sets.delete("..")
    assert not container.rule_sets.delete("does-not-exist")
    assert container.rule_sets.get(RULE_SET_ID) is not None
