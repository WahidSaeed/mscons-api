"""Rules and master data are YAML files, held in memory, reloaded on change."""

import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.config import PROJECT_ROOT
from app.container import Container
from app.masterdata.store import MasterDataFormatError, YamlMasterData
from app.rules.loader import RuleSetFormatError, load_directory, parse_document
from app.rules.store import RuleSetStore
from tests.conftest import VALID_BODY, codes, interchange, replace

RULES = PROJECT_ROOT / "rules" / "mscons_mig-2.5_ahb-3.2"
RULE_SET_ID = "mscons_mig-2.5_ahb-3.2"
MELO = "DE0000000000000000000000000000001"


def use_case_file(container: Container, rule_set_id: str = RULE_SET_ID) -> Path:
    return container.settings.rules_directory / rule_set_id / "use-cases" / "13017.yaml"


def edit_yaml(path: Path, change: Any) -> None:
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(content)
    path.write_text(yaml.safe_dump(content, allow_unicode=True, sort_keys=False), "utf-8")


def drop_z83(use_case: dict[str, Any]) -> None:
    """Simulate a later AHB that no longer allows Z83 (customer self-reading)."""
    z33 = next(r for r in use_case["rules"] if r.get("qualifier") == "Z33")
    del z33["elements"][0]["codes"]["Z83"]


# -- rules ---------------------------------------------------------------------------------
def test_rule_set_is_loaded_from_the_yaml_files(container: Container) -> None:
    [stored] = container.rule_sets.list()
    expected = parse_document(load_directory(RULES))

    assert stored.id == RULE_SET_ID
    assert stored.mig == expected.mig
    assert stored.use_cases == expected.use_cases


def test_rule_set_is_selected_by_validity_date(container: Container) -> None:
    assert container.rule_sets.find_for("MSCONS", "2.5", date(2026, 3, 31)) is None
    assert container.rule_sets.find_for("MSCONS", "2.4", date(2026, 11, 1)) is None


def test_invalid_condition_expression_is_rejected() -> None:
    document = load_directory(RULES)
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


def test_new_release_is_a_new_folder_and_applies_by_date(container: Container) -> None:
    """AHB 3.3 valid from October: newer messages use it, older ones keep AHB 3.2."""
    rules = container.settings.rules_directory
    edit_yaml(rules / RULE_SET_ID / "ruleset.yaml", _valid_to("2026-09-30"))
    new_id = "mscons_mig-2.5_ahb-3.3"
    shutil.copytree(rules / RULE_SET_ID, rules / new_id)
    edit_yaml(rules / new_id / "ruleset.yaml", _release("3.3", "2026-10-01"))
    edit_yaml(use_case_file(container, new_id), drop_z83)

    november = container.processor.process(interchange())
    september_body = replace(VALID_BODY, "DTM+137", "DTM+137:202609010600?+00:303")
    september_body = replace(september_body, "DTM+9", "DTM+9:20260901:102")
    september_body = replace(september_body, "DTM+7", "DTM+7:202608312200?+00:303")
    september = container.processor.process(interchange(september_body))

    assert codes(november) == ["CODE_NOT_ALLOWED"]  # AHB 3.3 rules
    assert september.valid  # AHB 3.2 rules still apply to older messages


def _valid_to(day: str) -> Any:
    return lambda content: content["rule_set"].update(valid_to=day)


def _release(ahb_version: str, valid_from: str) -> Any:
    return lambda content: content["rule_set"].update(
        ahb_version=ahb_version, valid_from=valid_from, valid_to=None
    )


# -- master data ---------------------------------------------------------------------------
def test_edited_master_data_applies_without_restart(container: Container) -> None:
    """Condition [566]: only OBIS codes known from the master data exchange are allowed."""
    other_obis = interchange(replace(VALID_BODY, "PIA", "PIA+5+1-0?:2.8.0:SRW"))
    assert "CONDITION_VIOLATED" in codes(container.processor.process(other_obis))

    edit_yaml(container.settings.master_data_file, _allow_obis(MELO, "1-0:2.8.0"))

    assert container.processor.process(other_obis).valid


def test_broken_master_data_keeps_the_last_valid_version(container: Container) -> None:
    container.settings.master_data_file.write_text("metering_locations: [{}]", encoding="utf-8")

    assert container.processor.process(interchange()).valid
    assert container.master_data.last_error is not None


def test_invalid_master_data_at_startup_fails_fast(tmp_path: Path) -> None:
    path = tmp_path / "masterdata.yaml"
    path.write_text("market_partners: [{role: LF}]", encoding="utf-8")

    with pytest.raises(MasterDataFormatError):
        YamlMasterData(path).load()


def _allow_obis(melo_id: str, code: str) -> Any:
    def change(content: dict[str, Any]) -> None:
        location = next(m for m in content["metering_locations"] if m["melo_id"] == melo_id)
        location["obis_codes"].append(code)

    return change
