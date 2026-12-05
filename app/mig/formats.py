"""MIG data element checks: representation (a / n / an), length and presence."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from app.edifact.syntax import Segment
from app.mig.spec import ComponentFormat, MigStatus
from app.validation_issues import Issue, Stage

_FORMAT = re.compile(r"^(?P<kind>an|a|n)(?P<variable>\.\.)?(?P<length>\d+)$")


@dataclass(frozen=True)
class _Representation:
    kind: str
    max_length: int
    variable: bool

    @classmethod
    def parse(cls, text: str) -> _Representation:
        match = _FORMAT.match(text)
        if match is None:
            raise ValueError(f"Unknown EDIFACT format '{text}'")
        return cls(match["kind"], int(match["length"]), match["variable"] is not None)

    def violation(self, value: str, decimal_mark: str) -> str | None:
        length = len(value)
        if self.kind == "n":
            if not re.fullmatch(rf"-?\d*(\{decimal_mark}\d*)?", value) or not any(
                c.isdigit() for c in value
            ):
                return "must be numeric"
            length = sum(c.isdigit() for c in value)  # sign and decimal mark do not count
        elif self.kind == "a" and any(c.isdigit() for c in value):
            return "must be alphabetic"
        if self.variable and length > self.max_length:
            return f"is longer than {self.max_length} characters"
        if not self.variable and length != self.max_length:
            return f"must have exactly {self.max_length} characters"
        return None


class FormatValidator:
    def __init__(
        self, formats: Mapping[str, tuple[ComponentFormat, ...]], decimal_mark: str = "."
    ) -> None:
        self._formats = formats
        self._decimal_mark = decimal_mark

    def validate(self, segment: Segment) -> list[Issue]:
        specs = self._formats.get(segment.tag)
        if not specs:
            return []
        issues = self._check_shape(segment, specs)
        for spec in specs:
            issue = self._check_component(segment, spec)
            if issue is not None:
                issues.append(issue)
        return issues

    def _check_shape(self, segment: Segment, specs: tuple[ComponentFormat, ...]) -> list[Issue]:
        allowed: dict[int, int] = {}
        for spec in specs:
            allowed[spec.element] = max(allowed.get(spec.element, 0), spec.component + 1)
        issues: list[Issue] = []
        for index, element in enumerate(segment.elements):
            used = [i for i, value in enumerate(element) if value]
            if index not in allowed:
                if used:
                    issues.append(_issue(segment, f"data element {index + 1} is not defined"))
            elif used and max(used) >= allowed[index]:
                issues.append(_issue(segment, f"data element {index + 1} has too many components"))
        return issues

    def _check_component(self, segment: Segment, spec: ComponentFormat) -> Issue | None:
        value = segment.value(spec.element, spec.component)
        if value is None:
            if spec.status.is_mandatory:
                return _issue(segment, f"{spec.name} is mandatory", spec, "MANDATORY_ELEMENT")
            return None
        if spec.status is MigStatus.NOT_USED:
            return _issue(segment, f"{spec.name} must not be used", spec)
        problem = _Representation.parse(spec.format).violation(value, self._decimal_mark)
        if problem:
            return _issue(segment, f"{spec.name} '{value}' {problem} ({spec.format})", spec)
        return None


def _issue(
    segment: Segment,
    message: str,
    spec: ComponentFormat | None = None,
    code: str = "INVALID_FORMAT",
) -> Issue:
    return Issue(
        stage=Stage.FORMAT,
        code=code,
        message=f"{segment.label}: {message}",
        position=segment.position,
        segment=segment.label,
        rule=f"MIG {segment.tag} {spec.name}" if spec else f"MIG {segment.tag}",
    )
