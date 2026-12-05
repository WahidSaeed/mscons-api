"""Rule sets live as YAML files under ``rules/`` and are held in memory.

Before every lookup the store compares the files' modification times and sizes with the last
load. If a file was added, changed or removed, all rule sets are reloaded, so an edited YAML
file applies to the next request without restarting the API. If the edited files are invalid,
the last valid rules stay active and the error is logged and kept in ``last_error``.

``add`` and ``delete`` write and remove rule-set folders, so the files stay the single source
of truth: whatever is imported through the API can be reviewed and committed like code.
"""

from __future__ import annotations

import logging
import shutil
import threading
from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.rules.loader import (
    MIG_FILE,
    RULE_SET_FILE,
    USE_CASE_DIR,
    RuleSetFormatError,
    load_directory,
    parse_document,
)
from app.rules.model import RuleSet

logger = logging.getLogger(__name__)

Fingerprint = tuple[tuple[str, int, int], ...]


class RuleSetAlreadyExistsError(Exception):
    def __init__(self, existing_id: str) -> None:
        super().__init__(f"Rule set already exists: {existing_id}")
        self.existing_id = existing_id


class RuleSetStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock = threading.RLock()
        self._fingerprint: Fingerprint | None = None
        self._rule_sets: dict[str, RuleSet] = {}
        self.last_error: str | None = None

    # -- queries --------------------------------------------------------------------------
    def list(self) -> list[RuleSet]:
        return list(self._current().values())

    def get(self, rule_set_id: str) -> RuleSet | None:
        return self._current().get(rule_set_id)

    def find_for(self, message_type: str, mig_version: str, day: date) -> RuleSet | None:
        """The newest rule set for this MIG version that is valid on ``day``."""
        candidates = [
            rule_set
            for rule_set in self._current().values()
            if rule_set.message_type == message_type
            and rule_set.mig_version == mig_version
            and rule_set.is_valid_on(day)
        ]
        return max(candidates, key=lambda r: r.valid_from, default=None)

    # -- commands -------------------------------------------------------------------------
    def add(self, document: Mapping[str, Any]) -> RuleSet:
        """Validate a rule-set document and save it as a new folder of YAML files."""
        rule_set = parse_document(document)
        with self._lock:
            for existing in self._current().values():
                if (existing.message_type, existing.mig_version, existing.ahb_version) == (
                    rule_set.message_type,
                    rule_set.mig_version,
                    rule_set.ahb_version,
                ):
                    raise RuleSetAlreadyExistsError(existing.id or "")
            folder = self._directory / folder_name(rule_set)
            if folder.exists():
                raise RuleSetAlreadyExistsError(folder.name)
            _write_folder(folder, document)
            added = self._current().get(folder.name)
        if added is None:
            raise RuleSetFormatError(self.last_error or "Saved rule set could not be loaded")
        return added

    def delete(self, rule_set_id: str) -> bool:
        with self._lock:
            folder = self._directory / rule_set_id
            if folder.parent != self._directory or not (folder / RULE_SET_FILE).is_file():
                return False  # unknown id, or a path such as ".." that leaves rules/
            shutil.rmtree(folder)
            self._current()
            return True

    # -- loading --------------------------------------------------------------------------
    def _current(self) -> dict[str, RuleSet]:
        with self._lock:
            fingerprint = self._scan()
            if fingerprint != self._fingerprint:
                self._reload(fingerprint)
            return self._rule_sets

    def _scan(self) -> Fingerprint:
        if not self._directory.is_dir():
            return ()
        files = []
        for path in sorted(self._directory.rglob("*.yaml")):
            stat = path.stat()
            files.append((str(path.relative_to(self._directory)), stat.st_mtime_ns, stat.st_size))
        return tuple(files)

    def _reload(self, fingerprint: Fingerprint) -> None:
        first_load = self._fingerprint is None
        try:
            loaded = self._load_all()
        except (RuleSetFormatError, yaml.YAMLError, OSError) as error:
            if first_load:
                raise  # nothing valid to fall back to: fail at startup
            self.last_error = f"Rules not reloaded, previous version still active: {error}"
            logger.error(self.last_error)
        else:
            self._rule_sets = loaded
            self.last_error = None
            if not first_load:
                logger.info("Rule sets reloaded: %s", ", ".join(loaded) or "none")
        self._fingerprint = fingerprint  # don't retry a broken edit on every request

    def _load_all(self) -> dict[str, RuleSet]:
        if not self._directory.is_dir():
            return {}
        return {
            folder.name: replace(parse_document(load_directory(folder)), id=folder.name)
            for folder in sorted(self._directory.iterdir())
            if (folder / RULE_SET_FILE).is_file()
        }


def folder_name(rule_set: RuleSet) -> str:
    """e.g. ``mscons_mig-2.5_ahb-3.2``, the same pattern as the shipped folder."""
    return f"{rule_set.message_type.lower()}_mig-{rule_set.mig_version}_ahb-{rule_set.ahb_version}"


def _write_folder(folder: Path, document: Mapping[str, Any]) -> None:
    """Split one document into ``ruleset.yaml``, ``mig.yaml`` and ``use-cases/<PI>.yaml``."""
    header = {k: v for k, v in document.items() if k not in ("mig", "use_cases", "source")}
    (folder / USE_CASE_DIR).mkdir(parents=True)
    _dump(folder / MIG_FILE, document["mig"])
    for use_case in document.get("use_cases", []):
        _dump(folder / USE_CASE_DIR / f"{use_case['pruefidentifikator']}.yaml", use_case)
    _dump(folder / RULE_SET_FILE, header)  # last: the folder counts as a rule set from here


def _dump(path: Path, content: Any) -> None:
    path.write_text(yaml.safe_dump(content, allow_unicode=True, sort_keys=False), encoding="utf-8")
