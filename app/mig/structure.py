"""MIG structure check: segment order, groups, mandatory segments and maximum repeats.

The algorithm is the classic EDIFACT group matcher: inside a group we only move forward
through the specification; a segment that matches no later child closes the group and is
handed back to the parent. Each group's trigger segment may appear only once per repetition.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.edifact.syntax import Segment
from app.mig.spec import GroupSpec, SegmentSpec
from app.mig.tree import GroupNode
from app.validation_issues import Issue, Stage

ROOT_GROUP = "MESSAGE"


class _Cursor:
    def __init__(self, segments: Sequence[Segment]) -> None:
        self._segments = segments
        self._index = 0

    def peek(self) -> Segment | None:
        return self._segments[self._index] if self._index < len(self._segments) else None

    def advance(self) -> Segment:
        segment = self._segments[self._index]
        self._index += 1
        return segment

    @property
    def last_position(self) -> int | None:
        return self._segments[self._index - 1].position if self._index else None


class StructureParser:
    def __init__(self, message_spec: GroupSpec) -> None:
        self._spec = message_spec

    def parse(self, segments: Sequence[Segment]) -> tuple[GroupNode, list[Issue]]:
        issues: list[Issue] = []
        tree = self._parse_group(self._spec, _Cursor(segments), issues, is_root=True)
        return tree, issues

    def _parse_group(
        self, spec: GroupSpec, cursor: _Cursor, issues: list[Issue], is_root: bool = False
    ) -> GroupNode:
        node = GroupNode(spec.name)
        counts = [0] * len(spec.children)
        current = 0

        while (segment := cursor.peek()) is not None:
            match = self._next_matching_child(spec, counts, current, segment.tag)
            if match is None:
                if not is_root:
                    break  # segment belongs to a parent group
                issues.append(_unexpected(segment, spec))
                cursor.advance()
                continue

            self._report_missing(spec, counts, current, match, segment.position, issues)
            current = match
            child = spec.children[match]
            counts[match] += 1
            if counts[match] == child.max_repeat + 1:
                issues.append(_too_many(child, segment))

            if isinstance(child, SegmentSpec):
                node.children.append(cursor.advance())
            else:
                if child.numbered:
                    _check_number(child, spec, segment, counts[match], issues)
                node.children.append(self._parse_group(child, cursor, issues))

        self._report_missing(
            spec, counts, current, len(spec.children), cursor.last_position, issues
        )
        return node

    @staticmethod
    def _next_matching_child(
        spec: GroupSpec, counts: list[int], current: int, tag: str
    ) -> int | None:
        # The trigger (child 0) opens a repetition; seeing it again means a new repetition.
        start = max(current, 1) if counts[0] else current
        for index in range(start, len(spec.children)):
            if spec.children[index].trigger_tag == tag:
                return index
        return None

    @staticmethod
    def _report_missing(
        spec: GroupSpec,
        counts: list[int],
        start: int,
        stop: int,
        position: int | None,
        issues: list[Issue],
    ) -> None:
        for index in range(start, stop):
            child = spec.children[index]
            if counts[index] == 0 and child.status.is_mandatory:
                issues.append(
                    Issue(
                        stage=Stage.STRUCTURE,
                        code="MANDATORY_MISSING",
                        message=f"Mandatory {child.label} is missing in {_where(spec)}",
                        position=position,
                        segment=child.trigger_tag,
                        rule=f"MIG {spec.name}",
                    )
                )


def _where(spec: GroupSpec) -> str:
    return "the message" if spec.name == ROOT_GROUP else spec.name


def _unexpected(segment: Segment, spec: GroupSpec) -> Issue:
    return Issue(
        stage=Stage.STRUCTURE,
        code="SEGMENT_NOT_ALLOWED_HERE",
        message=f"{segment.label} is not allowed at this position (MIG segment order)",
        position=segment.position,
        segment=segment.label,
        rule=f"MIG {spec.name}",
    )


def _check_number(
    spec: GroupSpec, parent: GroupSpec, trigger: Segment, expected: int, issues: list[Issue]
) -> None:
    """Positions count up 1, 2, 3 ... per parent group. A non-numeric value is left to the
    format check, so the same mistake is not reported twice."""
    number = trigger.value(0, 0) or ""
    if number.isdigit() and int(number) != expected:
        issues.append(
            Issue(
                stage=Stage.STRUCTURE,
                code="POSITION_NUMBER_OUT_OF_SEQUENCE",
                message=f"{trigger.tag} position number {number} should be {expected}: "
                f"positions count up 1, 2, 3 ... within each {_where(parent)}",
                position=trigger.position,
                segment=trigger.label,
                rule=f"MIG {spec.name} ({trigger.tag} numbering)",
            )
        )


def _too_many(child: SegmentSpec | GroupSpec, segment: Segment) -> Issue:
    return Issue(
        stage=Stage.STRUCTURE,
        code="MAX_REPEAT_EXCEEDED",
        message=f"{child.label} may occur at most {child.max_repeat} time(s)",
        position=segment.position,
        segment=segment.label,
        rule=f"MIG {child.label}",
    )
