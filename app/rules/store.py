"""Rule sets live as YAML files under ``rules/`` (one folder per BDEW release), held in memory.

Edits apply to the next request without a restart (see ``app/hot_reload.py``). A new BDEW
release is a new folder with its own ``valid_from``; old messages still use the old folder.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import yaml

from app.hot_reload import HotReloaded
from app.rules.loader import RULE_SET_FILE, RuleSetFormatError, load_directory, parse_document
from app.rules.model import RuleSet


class RuleSetStore:
    """All rule sets under ``rules/``, held in memory and reloaded when a YAML file changes."""

    def __init__(self, directory: Path) -> None:
        """Watch every ``*.yaml`` under ``directory``; nothing is loaded until first use."""
        self._rule_sets = HotReloaded(
            "Rule sets",
            files=lambda: directory.rglob("*.yaml") if directory.is_dir() else (),
            load=lambda: _load_all(directory),
            errors=(RuleSetFormatError, yaml.YAMLError, OSError),
        )

    @property
    def last_error(self) -> str | None:
        """Why the last edit could not be loaded (old rules still active), or ``None``."""
        return self._rule_sets.last_error

    def list(self) -> list[RuleSet]:
        """Every loaded rule set, reloading first if a file changed."""
        return list(self._rule_sets.current().values())

    def find_for(self, message_type: str, mig_version: str, day: date) -> RuleSet | None:
        """The newest rule set for this MIG version that is valid on ``day``."""
        candidates = [
            rule_set
            for rule_set in self.list()
            if rule_set.message_type == message_type
            and rule_set.mig_version == mig_version
            and rule_set.is_valid_on(day)
        ]
        return max(candidates, key=lambda r: r.valid_from, default=None)


def _load_all(directory: Path) -> dict[str, RuleSet]:
    """Load every folder that has a ``ruleset.yaml``, keyed by folder name."""
    if not directory.is_dir():
        return {}
    return {
        folder.name: replace(parse_document(load_directory(folder)), id=folder.name)
        for folder in sorted(directory.iterdir())
        if (folder / RULE_SET_FILE).is_file()
    }
