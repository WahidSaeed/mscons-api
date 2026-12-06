"""Turns a rule-set document (YAML/JSON) into a validated ``RuleSet``.

A rule set is a folder under ``rules/``: ``ruleset.yaml``, ``mig.yaml`` and ``use-cases/*.yaml``.
A new BDEW release is a new folder, so it needs no code change and no deployment.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.ahb.expression import ExpressionSyntaxError, parse
from app.ahb.rules import CodeRule, ElementRule, RuleStatus, SegmentRule, UseCase
from app.mig.spec import ComponentFormat, GroupSpec, MigSpec, MigStatus, SegmentSpec
from app.rules.model import RuleSet

RULE_SET_FILE = "ruleset.yaml"
MIG_FILE = "mig.yaml"
USE_CASE_DIR = "use-cases"
ROOT_GROUP = "MESSAGE"

Document = Mapping[str, Any]
"""A YAML mapping as loaded by ``yaml.safe_load``."""


class RuleSetFormatError(ValueError):
    """A rule-set folder is invalid: unreadable YAML, a missing key or a bad expression."""

    pass


def load_directory(directory: Path) -> dict[str, Any]:
    """Merge ``ruleset.yaml``, ``mig.yaml`` and ``use-cases/*.yaml`` into one document."""
    document: dict[str, Any] = _read_yaml(directory / RULE_SET_FILE)
    document["mig"] = _read_yaml(directory / MIG_FILE)
    document["use_cases"] = [
        _read_yaml(path) for path in sorted((directory / USE_CASE_DIR).glob("*.yaml"))
    ]
    document.setdefault("source", str(directory.name))
    return document


def parse_document(document: Document) -> RuleSet:
    """Build a ``RuleSet`` from the merged document; any problem becomes ``RuleSetFormatError``."""
    try:
        return _RuleSetParser().parse(document)
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, RuleSetFormatError):
            raise
        raise RuleSetFormatError(f"Invalid rule set document: {error!r}") from error


def _read_yaml(path: Path) -> dict[str, Any]:
    """Read one YAML file that must contain a mapping; errors name the file."""
    try:
        with path.open(encoding="utf-8") as file:
            content = yaml.safe_load(file)
    except OSError as error:
        raise RuleSetFormatError(f"{path.name} cannot be read: {error.strerror}") from error
    except yaml.YAMLError as error:
        raise RuleSetFormatError(f"{path.name} is not valid YAML: {error}") from error
    if not isinstance(content, dict):
        raise RuleSetFormatError(f"{path} must contain a mapping")
    return content


class _RuleSetParser:
    """Turns the plain YAML dictionaries into the typed rule-set objects."""

    def parse(self, document: Document) -> RuleSet:
        """Build the ``RuleSet``: metadata, MIG tree and formats, use cases, packages, texts."""
        meta = document["rule_set"]
        mig = document["mig"]
        return RuleSet(
            message_type=str(meta["message_type"]),
            mig_version=str(meta["mig_version"]),
            ahb_version=str(meta["ahb_version"]),
            valid_from=_date(meta["valid_from"]),
            valid_to=_date(meta["valid_to"]) if meta.get("valid_to") else None,
            mig=MigSpec(
                message=GroupSpec(
                    ROOT_GROUP, MigStatus.MANDATORY, 1, self._nodes(mig["structure"])
                ),
                formats=self._formats(mig.get("formats", {})),
            ),
            use_cases={
                str(uc["pruefidentifikator"]): self._use_case(uc)
                for uc in document.get("use_cases", [])
            },
            packages={int(k): _expression(v) for k, v in document.get("packages", {}).items()},
            conditions={str(k): str(v) for k, v in document.get("conditions", {}).items()},
            source=str(document.get("source", "")),
        )

    # -- MIG ------------------------------------------------------------------------------
    def _nodes(self, entries: list[Document]) -> tuple[SegmentSpec | GroupSpec, ...]:
        """Build the children of a group from the nested ``structure`` list in ``mig.yaml``."""
        if not entries:
            raise RuleSetFormatError("A segment group needs at least one child")
        return tuple(self._node(entry) for entry in entries)

    def _node(self, entry: Document) -> SegmentSpec | GroupSpec:
        """One entry: a ``group:`` becomes a ``GroupSpec`` (recursively), else a ``SegmentSpec``."""
        status, max_repeat = MigStatus(entry["status"]), int(entry["max"])
        if "group" in entry:
            return GroupSpec(
                str(entry["group"]),
                status,
                max_repeat,
                self._nodes(entry["children"]),
                numbered=bool(entry.get("numbered", False)),
            )
        return SegmentSpec(str(entry["segment"]), status, max_repeat, str(entry.get("name", "")))

    @staticmethod
    def _formats(formats: Document) -> dict[str, tuple[ComponentFormat, ...]]:
        """Data element formats per segment tag, e.g. ``QTY → (6063 an..3, 6060 n..35, ...)``."""
        return {
            str(tag): tuple(
                ComponentFormat(
                    *_address(spec["at"]),
                    name=str(spec["name"]),
                    format=str(spec["format"]),
                    status=MigStatus(spec.get("status", "C")),
                )
                for spec in specs
            )
            for tag, specs in formats.items()
        }

    # -- AHB ------------------------------------------------------------------------------
    def _use_case(self, document: Document) -> UseCase:
        """One ``use-cases/<pruefi>.yaml`` file → ``UseCase``."""
        return UseCase(
            pruefidentifikator=str(document["pruefidentifikator"]),
            name=str(document["name"]),
            rules=tuple(self._segment_rule(rule) for rule in document["rules"]),
            obis_codes=frozenset(str(code) for code in document.get("obis_codes", [])),
        )

    def _segment_rule(self, rule: Document) -> SegmentRule:
        """One entry of ``rules:`` → ``SegmentRule``; expressions are syntax-checked here."""
        return SegmentRule(
            scope=str(rule["scope"]),
            path=str(rule["segment"]),
            name=str(rule.get("name", "")),
            status=RuleStatus(rule["status"]),
            qualifier=_optional_str(rule.get("qualifier")),
            condition=_optional_expression(rule.get("condition")),
            max_repeat=int(rule["max"]) if rule.get("max") is not None else None,
            elements=tuple(self._element_rule(e) for e in rule.get("elements", [])),
        )

    @staticmethod
    def _element_rule(element: Document) -> ElementRule:
        """One entry of ``elements:`` → ``ElementRule`` with its allowed codes."""
        codes = element.get("codes") or {}
        return ElementRule(
            *_address(element["at"]),
            name=str(element.get("name", element["at"])),
            status=RuleStatus(element["status"]) if element.get("status") else None,
            condition=_optional_expression(element.get("condition")),
            check=_optional_expression(element.get("check")),
            codes=tuple(_code(code, spec) for code, spec in codes.items()),
            forbidden=bool(element.get("forbidden", False)),
        )


def _code(code: Any, spec: Any) -> CodeRule:
    """``"67": {condition: "[35]", meaning: "Substitute value"}`` or ``"220": "True value"``."""
    if isinstance(spec, Mapping):
        return CodeRule(
            str(code), _optional_expression(spec.get("condition")), str(spec.get("meaning", ""))
        )
    return CodeRule(str(code), None, str(spec or ""))


def _address(text: Any) -> tuple[int, int]:
    """``"1.2"`` = 2nd data element, 3rd component (0-based, segment tag excluded)."""
    element, _, component = str(text).partition(".")
    return int(element), int(component or 0)


def _date(value: Any) -> date:
    """A YAML date, or an ISO string such as ``2026-04-01``, as ``date``."""
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _optional_str(value: Any) -> str | None:
    """``str(value)``, keeping ``None`` as ``None``."""
    return None if value is None else str(value)


def _optional_expression(value: Any) -> str | None:
    """A syntax-checked expression, or ``None`` if empty."""
    return None if value in (None, "") else _expression(value)


def _expression(value: Any) -> str:
    """Check that ``value`` parses as a condition expression and return it as text.

    This makes a typo in a YAML condition fail at load time, not during a request.
    """
    text = str(value)
    try:
        parse(text)
    except ExpressionSyntaxError as error:
        raise RuleSetFormatError(f"Invalid condition expression '{text}': {error}") from error
    return text
