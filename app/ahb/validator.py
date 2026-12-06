"""AHB validation: applies one use case's rule table to a parsed message."""

from __future__ import annotations

from collections import defaultdict
from enum import Enum, auto

from app.ahb.conditions import ConditionEvaluator
from app.ahb.context import EvaluationContext
from app.ahb.expression import Truth
from app.ahb.rules import (
    INTERCHANGE_SCOPE,
    MESSAGE_SCOPE,
    ElementRule,
    RuleStatus,
    SegmentRule,
)
from app.edifact.syntax import Segment
from app.mig.tree import GroupNode
from app.validation_issues import Issue, Severity, Stage

_ENVELOPE_TAGS = frozenset({"UNH", "UNT"})

_ScopeInstance = tuple[EvaluationContext, GroupNode]


class Requirement(Enum):
    """What a status plus condition means for one segment or element."""

    REQUIRED = auto()
    """Must be present."""
    OPTIONAL = auto()
    """May be present (also when the condition is unknown)."""
    FORBIDDEN = auto()
    """Must not be present: the condition is false."""


def requirement(status: RuleStatus | None, condition: Truth) -> Requirement:
    """Muss/Soll: condition true -> required, false -> must not be present.
    Kann: condition false -> must not be present. Unknown -> not enforced."""
    if condition is False:
        return Requirement.FORBIDDEN
    if condition is True and status in (RuleStatus.MUSS, RuleStatus.SOLL):
        return Requirement.REQUIRED
    return Requirement.OPTIONAL


class AhbValidator:
    """Applies one use case's AHB table to a parsed message (stage AHB, APERAK level)."""

    def __init__(self, evaluator: ConditionEvaluator) -> None:
        """``evaluator`` resolves condition numbers like [566] for this rule set."""
        self._evaluator = evaluator

    def validate(self, context: EvaluationContext) -> list[Issue]:
        """All AHB issues of one message.

        Checks every rule in every instance of its scope, then reports segments the use case does
        not use and conditions without an implementation.
        """
        use_case = context.use_case
        issues: list[Issue] = []
        scopes = self._index_scopes(context)
        for rule in use_case.rules:
            for scope_context, scope_node in scopes.get(rule.scope, []):
                issues.extend(self._check_rule(rule, scope_context, scope_node))
        issues.extend(self._segments_outside_use_case(context))
        issues.extend(self._unresolved_conditions())
        return issues

    # -- scopes -----------------------------------------------------------------------
    def _index_scopes(self, context: EvaluationContext) -> dict[str, list[_ScopeInstance]]:
        """Every scope instance a rule can name, found in one walk of the tree.

        Keyed by scope (``interchange``, ``message``, ``SG5``, ``SG6`` ...); each entry holds
        the group and a context whose lineage remembers the enclosing groups, in message order.
        """
        envelope = GroupNode(INTERCHANGE_SCOPE, [context.interchange.header])
        index: dict[str, list[_ScopeInstance]] = defaultdict(list)
        index[INTERCHANGE_SCOPE].append((context, envelope))
        index[MESSAGE_SCOPE].append((context, context.message))
        self._collect_groups(context.message, context, index)
        return index

    def _collect_groups(
        self, node: GroupNode, context: EvaluationContext, index: dict[str, list[_ScopeInstance]]
    ) -> None:
        """Add every group below ``node`` to ``index`` under its name, with its lineage context."""
        for child in node.children:
            if isinstance(child, GroupNode):
                child_context = context.within(child.name, child)
                index[child.name].append((child_context, child))
                self._collect_groups(child, child_context, index)

    # -- segment rules ----------------------------------------------------------------
    def _check_rule(
        self, rule: SegmentRule, context: EvaluationContext, scope: GroupNode
    ) -> list[Issue]:
        """Check one segment rule inside one scope instance.

        Reports a missing required segment, a forbidden one that is present, too many repetitions,
        then checks each element of each matching segment.
        """
        matches = scope.find(rule.path, rule.qualifier)
        anchor = matches[0] if matches else _first_segment(scope)
        needed = requirement(rule.status, self._evaluator.evaluate(rule.condition, context))
        issues: list[Issue] = []

        if needed is Requirement.REQUIRED and not matches:
            issues.append(
                self._issue(
                    "SEGMENT_MISSING",
                    f"{rule.label} ({rule.name}) is required"
                    + self._because(rule.condition, context),
                    rule,
                    anchor,
                )
            )
        if needed is Requirement.FORBIDDEN and matches:
            issues.append(
                self._issue(
                    "SEGMENT_NOT_ALLOWED",
                    f"{rule.label} ({rule.name}) must not be present: "
                    + self._evaluator.explain(rule.condition or "", context),
                    rule,
                    anchor,
                )
            )
            return issues  # its content is irrelevant; avoid follow-up errors
        if rule.max_repeat is not None and len(matches) > rule.max_repeat:
            issues.append(
                self._issue(
                    "SEGMENT_REPEATED",
                    f"{rule.label} may occur at most {rule.max_repeat} time(s), "
                    f"found {len(matches)}",
                    rule,
                    matches[rule.max_repeat],
                )
            )

        for segment in matches:
            for element in rule.elements:
                issues.extend(self._check_element(rule, element, context, segment))
        return issues

    def _because(self, condition: str | None, context: EvaluationContext) -> str:
        """``" because [n] applies"`` for error messages, or an empty string."""
        return f" because {condition} applies" if condition else ""

    # -- element rules ----------------------------------------------------------------
    def _check_element(
        self,
        rule: SegmentRule,
        element: ElementRule,
        context: EvaluationContext,
        segment: Segment,
    ) -> list[Issue]:
        """Check one element of a segment: presence, allowed codes and the ``check`` expression."""
        value = segment.value(element.element, element.component)
        element_context = context.at(segment, value)
        name = f"{rule.label} {element.name}"

        if element.forbidden:
            return (
                [self._issue("ELEMENT_NOT_ALLOWED", f"{name} must not be used", rule, segment)]
                if value is not None
                else []
            )

        needed = requirement(
            element.status, self._evaluator.evaluate(element.condition, element_context)
        )
        if value is None:
            if needed is Requirement.REQUIRED:
                return [self._issue("ELEMENT_MISSING", f"{name} is required", rule, segment)]
            return []
        if needed is Requirement.FORBIDDEN:
            return [self._issue("ELEMENT_NOT_ALLOWED", f"{name} must not be used", rule, segment)]

        issues: list[Issue] = []
        if element.codes:
            issues.extend(self._check_code(rule, element, element_context, segment, value))
        if element.check and self._evaluator.evaluate(element.check, element_context) is False:
            reason = self._evaluator.explain(element.check, element_context)
            issues.append(
                self._issue("CONDITION_VIOLATED", f"{name} '{value}': {reason}", rule, segment)
            )
        return issues

    def _check_code(
        self,
        rule: SegmentRule,
        element: ElementRule,
        context: EvaluationContext,
        segment: Segment,
        value: str,
    ) -> list[Issue]:
        """The value must be a listed code, and that code's condition must not be false."""
        name = f"{rule.label} {element.name}"
        code = next((c for c in element.codes if c.code == value), None)
        if code is None:
            allowed = ", ".join(c.code for c in element.codes)
            return [
                self._issue(
                    "CODE_NOT_ALLOWED",
                    f"{name}: code '{value}' is not allowed (allowed: {allowed})",
                    rule,
                    segment,
                )
            ]
        if self._evaluator.evaluate(code.condition, context) is False:
            reason = self._evaluator.explain(code.condition or "", context)
            return [
                self._issue(
                    "CODE_CONDITION_VIOLATED",
                    f"{name}: code '{value}' is not allowed here: {reason}",
                    rule,
                    segment,
                )
            ]
        return []

    # -- whole-message checks -----------------------------------------------------------
    def _segments_outside_use_case(self, context: EvaluationContext) -> list[Issue]:
        """Issues for segments that no rule of the use case mentions."""
        use_case = context.use_case
        return [
            Issue(
                stage=Stage.AHB,
                code="SEGMENT_NOT_IN_USE_CASE",
                message=f"{segment.label} is not used in Prüfidentifikator "
                f"{use_case.pruefidentifikator}",
                position=segment.position,
                segment=segment.label,
                rule=f"AHB {use_case.pruefidentifikator}",
            )
            for segment in context.message.all_segments()
            if segment.tag not in _ENVELOPE_TAGS
            and not use_case.covers(segment.tag, segment.qualifier)
        ]

    def _unresolved_conditions(self) -> list[Issue]:
        """One INFO issue listing condition numbers that had no implementation."""
        if not self._evaluator.unresolved:
            return []
        keys = ", ".join(f"[{key}]" for key in sorted(self._evaluator.unresolved))
        return [
            Issue(
                stage=Stage.AHB,
                code="CONDITION_NOT_IMPLEMENTED",
                message=f"Conditions without implementation were treated as unknown: {keys}",
                severity=Severity.INFO,
            )
        ]

    @staticmethod
    def _issue(code: str, message: str, rule: SegmentRule, segment: Segment | None) -> Issue:
        """Build an AHB-stage ``Issue`` for ``rule``, pointing at ``segment`` if there is one."""
        return Issue(
            stage=Stage.AHB,
            code=code,
            message=message,
            position=segment.position if segment else None,
            segment=segment.label if segment else rule.label,
            rule=f"AHB {rule.label}",
        )


def _first_segment(node: GroupNode) -> Segment | None:
    """First segment in a group, used to point an error at a scope with no match."""
    return next(node.all_segments(), None)
