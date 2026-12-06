"""The processing pipeline: syntax → envelope → MIG structure/format → AHB → business view."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.ahb.conditions import BUILTIN_CONDITIONS, ConditionEvaluator, ConditionRegistry
from app.ahb.context import EvaluationContext
from app.ahb.general_rules import check_partner_consistency
from app.ahb.rules import UseCase
from app.ahb.validator import AhbValidator
from app.edifact.interchange import Interchange, RawMessage, split_interchange
from app.edifact.syntax import EdifactSyntaxError, tokenize
from app.masterdata.model import MasterData
from app.mig.formats import FormatValidator
from app.mig.structure import StructureParser
from app.mig.tree import GroupNode
from app.mscons.datetimes import as_utc, parse_dtm
from app.rules.model import RuleSet
from app.rules.store import RuleSetStore
from app.validation_issues import Issue, Level, Severity, Stage, has_errors

Clock = Callable[[], datetime]
"""Returns the current time (UTC). Injected so tests can freeze it."""


@dataclass(frozen=True)
class ProcessedMessage:
    """One message after processing: its segments, group tree, rule set and use case."""

    raw: RawMessage
    """The message's segments, UNH ... UNT."""
    tree: GroupNode | None
    """Group tree from the structure parser; ``None`` if no rule set was found."""
    rule_set: RuleSet | None
    """The MIG/AHB release used, chosen by UNH version and DTM+137 date."""
    use_case: UseCase | None
    """The AHB table used, chosen by RFF+Z13; ``None`` if unknown."""


@dataclass(frozen=True)
class ProcessingResult:
    """Everything the pipeline found for one interchange."""

    interchange: Interchange | None
    """The parsed envelope; ``None`` if syntax or UNB already failed."""
    messages: tuple[ProcessedMessage, ...]
    """Each message's processing result, in order."""
    issues: tuple[Issue, ...]
    """Every issue from every stage and message."""

    @property
    def valid(self) -> bool:
        """True if the interchange was read and no issue is an ``ERROR``."""
        return self.interchange is not None and not has_errors(self.issues)


class MsconsProcessor:
    """The validation pipeline for one interchange. Stateless; one instance serves all requests.

    Stages: syntax → envelope → per message: rule set → structure → formats → use case → AHB.
    """

    def __init__(
        self,
        rule_sets: RuleSetStore,
        master_data: MasterData,
        conditions: ConditionRegistry = BUILTIN_CONDITIONS,
        clock: Clock = lambda: datetime.now(UTC),
    ) -> None:
        """Wire the pipeline's dependencies.

        ``clock`` gives the current UTC time; tests pass a fixed one. ``conditions`` defaults to
        every implemented AHB condition.
        """
        self._rule_sets = rule_sets
        self._master_data = master_data
        self._conditions = conditions
        self._clock = clock

    def process(self, text: str) -> ProcessingResult:
        """Run every stage on an interchange's text and collect all issues.

        Stops early only if the text cannot be tokenized or UNB is missing.
        """
        try:
            delimiters, segments = tokenize(text)
        except EdifactSyntaxError as error:
            issue = Issue(Stage.SYNTAX, "SYNTAX_ERROR", str(error), position=error.position)
            return ProcessingResult(None, (), (issue,))

        interchange, issues = split_interchange(delimiters, segments)
        if interchange is None:
            return ProcessingResult(None, (), tuple(issues))
        if not interchange.messages:
            issues.append(Issue(Stage.ENVELOPE, "NO_MESSAGES", "Interchange contains no message"))

        processed: list[ProcessedMessage] = []
        for raw in interchange.messages:
            message, message_issues = self._process_message(raw, interchange)
            processed.append(message)
            issues.extend(issue.for_message(raw.reference) for issue in message_issues)

        rule_set = next((m.rule_set for m in processed if m.rule_set), None)
        if rule_set is not None:
            issues.extend(self._envelope_formats(interchange, rule_set))
        return ProcessingResult(interchange, tuple(processed), tuple(issues))

    # -- one message ------------------------------------------------------------------
    def _process_message(
        self, raw: RawMessage, interchange: Interchange
    ) -> tuple[ProcessedMessage, list[Issue]]:
        """Run rule set, structure, formats, use case and AHB stages for one message."""
        rule_set, issues = self._select_rule_set(raw)
        if rule_set is None:
            return ProcessedMessage(raw, None, None, None), issues

        tree, structure_issues = StructureParser(rule_set.mig.message).parse(raw.segments)
        issues.extend(structure_issues)
        formats = FormatValidator(rule_set.mig.formats, interchange.delimiters.decimal)
        for segment in raw.segments:
            issues.extend(formats.validate(segment))

        use_case, use_case_issues = self._select_use_case(tree, rule_set)
        issues.extend(use_case_issues)
        if use_case is not None:
            issues.extend(self._validate_ahb(interchange, tree, rule_set, use_case))
        return ProcessedMessage(raw, tree, rule_set, use_case), issues

    def _validate_ahb(
        self, interchange: Interchange, tree: GroupNode, rule_set: RuleSet, use_case: UseCase
    ) -> list[Issue]:
        """Apply the use case's AHB table plus the general AHB rules (chapter 2)."""
        context = EvaluationContext(
            interchange=interchange,
            message=tree,
            use_case=use_case,
            master_data=self._master_data,
            now=self._clock(),
        )
        evaluator = ConditionEvaluator(self._conditions, rule_set.packages, rule_set.conditions)
        return AhbValidator(evaluator).validate(context) + check_partner_consistency(context)

    def _select_rule_set(self, raw: RawMessage) -> tuple[RuleSet | None, list[Issue]]:
        """The rule set for the message's UNH version, valid on its message date."""
        message_type, version = raw.message_type, raw.association_version
        day = self._message_day(raw)
        rule_set = (
            self._rule_sets.find_for(message_type, version, day)
            if message_type and version
            else None
        )
        if rule_set is not None:
            return rule_set, []
        return None, [
            Issue(
                Stage.RULE_SET,
                "NO_RULE_SET",
                f"No rule set for {message_type} version {version} valid on {day.isoformat()}",
                position=raw.header.position,
                segment=raw.header.label,
            )
        ]

    def _message_day(self, raw: RawMessage) -> date:
        """Rule sets are chosen by the message date (DTM+137), falling back to today."""
        for segment in raw.segments:
            if segment.tag == "DTM" and segment.qualifier == "137":
                parsed = parse_dtm(segment.value(0, 1), segment.value(0, 2))
                if parsed is not None:
                    return as_utc(parsed).date()
        return self._clock().date()

    @staticmethod
    def _select_use_case(tree: GroupNode, rule_set: RuleSet) -> tuple[UseCase | None, list[Issue]]:
        """The use case named by RFF+Z13 (Prüfidentifikator) in SG1."""
        reference = tree.find_first("SG1/RFF", "Z13")
        pruefi = reference.value(0, 1) if reference else None
        if pruefi is None:
            return None, [
                Issue(
                    Stage.AHB,
                    "PRUEFIDENTIFIKATOR_MISSING",
                    "RFF+Z13 (Prüfidentifikator) is missing; the use case cannot be determined",
                )
            ]
        use_case = rule_set.use_cases.get(pruefi)
        if use_case is None:
            return None, [
                Issue(
                    Stage.RULE_SET,
                    "USE_CASE_NOT_SUPPORTED",
                    f"Prüfidentifikator {pruefi} is not configured in {rule_set.name}",
                    severity=Severity.ERROR,
                    position=reference.position if reference else None,
                    segment=reference.label if reference else None,
                    level=Level.APERAK,  # the interchange is fine; the business case is unknown
                )
            ]
        return use_case, []

    @staticmethod
    def _envelope_formats(interchange: Interchange, rule_set: RuleSet) -> list[Issue]:
        """Format-check UNB and UNZ with the MIG formats of ``rule_set``."""
        formats = FormatValidator(rule_set.mig.formats, interchange.delimiters.decimal)
        segments = [interchange.header] + ([interchange.trailer] if interchange.trailer else [])
        return [issue for segment in segments for issue in formats.validate(segment)]
