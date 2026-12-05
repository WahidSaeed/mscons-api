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


@dataclass(frozen=True)
class ProcessedMessage:
    raw: RawMessage
    tree: GroupNode | None
    rule_set: RuleSet | None
    use_case: UseCase | None


@dataclass(frozen=True)
class ProcessingResult:
    interchange: Interchange | None
    messages: tuple[ProcessedMessage, ...]
    issues: tuple[Issue, ...]

    @property
    def valid(self) -> bool:
        return self.interchange is not None and not has_errors(self.issues)


class MsconsProcessor:
    def __init__(
        self,
        rule_sets: RuleSetStore,
        master_data: MasterData,
        conditions: ConditionRegistry = BUILTIN_CONDITIONS,
        clock: Clock = lambda: datetime.now(UTC),
    ) -> None:
        self._rule_sets = rule_sets
        self._master_data = master_data
        self._conditions = conditions
        self._clock = clock

    def process(self, text: str) -> ProcessingResult:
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
        formats = FormatValidator(rule_set.mig.formats, interchange.delimiters.decimal)
        segments = [interchange.header] + ([interchange.trailer] if interchange.trailer else [])
        return [issue for segment in segments for issue in formats.validate(segment)]
