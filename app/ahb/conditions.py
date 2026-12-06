"""Condition registry: the *logic* behind AHB condition numbers.

The rule store says *which* conditions apply where (``[35] ∨ ([32] ∧ [77])``); this module
says *how* each numbered condition is decided. A new AHB release that only reshuffles
conditions is a data change; only a brand-new condition number needs a new function here.

Number ranges (BDEW Allgemeine Festlegungen):
* [1]-[499]   conditions          -> function below, or "unknown"
* [500]-[899] hints (Hinweise)    -> always true, unless a function makes them checkable
* [900]-[999] format conditions   -> function below
* [2000]+     repetition limits   -> enforced through ``max_repeat`` of the rule
* [nP..]      packages            -> the package prerequisite from the rule set
* [UBn]       sub-conditions      -> function below
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.ahb.context import EvaluationContext
from app.ahb.expression import Truth, parse, references
from app.masterdata.model import MarketRole
from app.mscons.datetimes import DateFormat, as_utc, is_german_midnight, max_gap, parse_dtm

ConditionFunction = Callable[[EvaluationContext], Truth]
"""Decides one condition for a context: True, False or None (unknown)."""

_PACKAGE = re.compile(r"^(\d+)P(?:(\d+)\.\.(\d+))?$")
_HINTS = range(500, 900)
_REPETITION_LIMITS_FROM = 2000


class ConditionRegistry:
    """Maps AHB condition numbers (``"566"``) to the Python functions that decide them."""

    def __init__(self) -> None:
        """Start with no conditions; functions are added with ``register``."""
        self._functions: dict[str, ConditionFunction] = {}

    def register(self, *keys: str) -> Callable[[ConditionFunction], ConditionFunction]:
        """Decorator: register a function under one or more condition numbers.

        ``@register("566")`` above a function makes ``[566]`` call it.
        """

        def decorator(function: ConditionFunction) -> ConditionFunction:
            for key in keys:
                self._functions[key] = function
            return function

        return decorator

    def get(self, key: str) -> ConditionFunction | None:
        """The function for a condition number, or ``None`` if none is registered."""
        return self._functions.get(key)

    def __contains__(self, key: str) -> bool:
        """Makes ``"566" in registry`` work."""
        return key in self._functions


class ConditionEvaluator:
    """Evaluates expressions for one rule set (its packages and condition texts)."""

    def __init__(
        self,
        registry: ConditionRegistry,
        packages: Mapping[int, str],
        texts: Mapping[str, str],
    ) -> None:
        """Bind the registry to one rule set's packages and condition texts.

        ``unresolved`` collects condition numbers that had no function during this message.
        """
        self._registry = registry
        self._packages = packages
        self._texts = texts
        self.unresolved: set[str] = set()

    def evaluate(self, expression: str | None, context: EvaluationContext) -> Truth:
        """Truth of an expression for ``context``; an empty expression is True."""
        if not expression:
            return True
        return parse(expression).evaluate(lambda key: self._resolve(key, context))

    def explain(self, expression: str, context: EvaluationContext) -> str:
        """Human-readable list of the referenced conditions that are not met."""
        failed = [
            f"[{key}] {self._texts.get(key, '')}".strip()
            for key in dict.fromkeys(references(parse(expression)))
            if self._resolve(key, context) is False
        ]
        return "; ".join(failed) if failed else expression

    def _resolve(self, key: str, context: EvaluationContext) -> Truth:
        """Truth of one condition key.

        In order: a registered function; a package ``[nP]`` (its prerequisite); a hint (500-899) or
        repetition limit (2000+) → True; anything else → None (unknown) and added to ``unresolved``.
        """
        function = self._registry.get(key)
        if function is not None:
            return function(context)
        package = _PACKAGE.match(key)
        if package and int(package[1]) in self._packages:
            return self.evaluate(self._packages[int(package[1])], context)
        if key.isdigit() and (int(key) in _HINTS or int(key) >= _REPETITION_LIMITS_FROM):
            return True
        self.unresolved.add(key)
        return None


BUILTIN_CONDITIONS = ConditionRegistry()
"""Every condition implemented in this module, registered by AHB number."""
register = BUILTIN_CONDITIONS.register


# ---------------------------------------------------------------------------------------
# Facts we cannot know from the message alone -> "unknown" (rule is not enforced)
# ---------------------------------------------------------------------------------------
@register("1", "67", "126", "127", "155")
def _needs_process_history(_: EvaluationContext) -> Truth:
    """ORDERS history, plausibility notes, corrections, test purpose: outside this message."""
    return None


# ---------------------------------------------------------------------------------------
# Market roles of sender / recipient (master data)
# ---------------------------------------------------------------------------------------
def _role_is(qualifier: str, role: MarketRole) -> ConditionFunction:
    """Make a condition: the partner in ``NAD+<qualifier>`` has market role ``role`` (from master
    data).
    """

    def condition(context: EvaluationContext) -> Truth:
        actual = context.role_of(qualifier)
        return None if actual is None else actual is role

    return condition


register("32")(_role_is("MS", MarketRole.NB))  # sender is grid operator
register("35")(_role_is("MS", MarketRole.MSB))  # sender is metering point operator
register("77")(_role_is("MR", MarketRole.RB_HKNR))  # recipient is the HKN register


# ---------------------------------------------------------------------------------------
# Quantity type (also package prerequisites [4P]...[8P])
# ---------------------------------------------------------------------------------------
def _quantity_is(qualifier: str) -> ConditionFunction:
    """Make a condition: the current SG10's QTY 6063 equals ``qualifier``."""

    def condition(context: EvaluationContext) -> Truth:
        actual = context.quantity_qualifier
        return None if actual is None else actual == qualifier

    return condition


register("92")(_quantity_is("67"))  # substitute value
register("93")(_quantity_is("220"))  # true value
register("94")(_quantity_is("201"))
register("95")(_quantity_is("20"))
register("96")(_quantity_is("Z18"))  # provisional value


# ---------------------------------------------------------------------------------------
# Identification of the reporting point
# ---------------------------------------------------------------------------------------
@register("113")
def _configuration_id_present(context: EvaluationContext) -> Truth:
    """[113] SG7 RFF+AGK (configuration ID) is present in the current SG6."""
    return None if context.group("SG6") is None else context.configuration_reference() is not None


@register("131")
def _configuration_id_absent(context: EvaluationContext) -> Truth:
    """[131] RFF+AGK (configuration ID) is not present in the current SG6."""
    present = _configuration_id_present(context)
    return None if present is None else not present


@register("132")
def _location_id_absent(context: EvaluationContext) -> Truth:
    """[132] LOC+172 has no location ID (DE3225)."""
    location = context.location_segment()
    return None if location is None else location.value(1, 0) is None


# ---------------------------------------------------------------------------------------
# Reason of the reading: inferred from DTM+60 (execution / change time)
# ---------------------------------------------------------------------------------------
def _has_change_time(context: EvaluationContext) -> bool | None:
    """True if the current SG10 has DTM+60 (execution / change time); None outside SG10."""
    quantity = context.group("SG10")
    return None if quantity is None else quantity.first("DTM", "60") is not None


@register("129")
def _reading_due_to_device_change(context: EvaluationContext) -> Truth:
    """True if DTM+60 is present; otherwise we cannot tell (needs the process trigger)."""
    return True if _has_change_time(context) else None


@register("128")
def _reading_not_due_to_device_change(context: EvaluationContext) -> Truth:
    """[128] Not a device-change reading: False if DTM+60 is present, else unknown."""
    return False if _has_change_time(context) else None


# ---------------------------------------------------------------------------------------
# DTM rules
# ---------------------------------------------------------------------------------------
def _same_segment_format_is(date_format: DateFormat) -> ConditionFunction:
    """Make a condition: the DTM being checked uses format ``date_format`` (2379)."""

    def condition(context: EvaluationContext) -> Truth:
        if context.segment is None:
            return None
        return context.segment.value(0, 2) == date_format

    return condition


register("111")(_same_segment_format_is(DateFormat.DATE_TIME_ZONE))
register("134")(_same_segment_format_is(DateFormat.DATE))


def _current_moment(context: EvaluationContext) -> datetime | None:
    """The DTM value being checked, parsed and in UTC; None if it cannot be parsed."""
    if context.segment is None:
        return None
    parsed = parse_dtm(context.value, context.segment.value(0, 2))
    return as_utc(parsed) if parsed is not None else None


@register("494")
def _not_after_creation(context: EvaluationContext) -> Truth:
    """[494] The date is the document's creation time or earlier: not after ``now``."""
    moment = _current_moment(context)
    return None if moment is None else moment <= context.now


@register("495")
def _not_after_message_date(context: EvaluationContext) -> Truth:
    """[495] The time is not after DTM+137 (message date)."""
    moment, message_date = _current_moment(context), context.message_date
    if moment is None or message_date is None:
        return None
    return moment <= as_utc(message_date)


@register("135")
def _date_part_not_after_message_date(context: EvaluationContext) -> Truth:
    """[135] The CCYYMMDD part is not after the CCYYMMDD part of DTM+137."""
    message_date = context.message.first("DTM", "137")
    reference = message_date.value(0, 1) if message_date else None
    if not context.value or not reference:
        return None
    return context.value[:8] <= reference[:8]


@register("UB1")
def _german_midnight(context: EvaluationContext) -> Truth:
    """Assumption: [UB1] (defined in the BDEW general rules, not in this AHB) requires the
    usage time to be 00:00 German legal time, i.e. 22:00 UTC (summer) / 23:00 UTC (winter)."""
    moment = _current_moment(context)
    return None if moment is None else is_german_midnight(moment)


@register("130")
def _usage_time_close_to_other_times(context: EvaluationContext) -> Truth:
    """Usage time vs. DTM+60 / DTM+9 (with time) must be < 24 h (25 h / 23 h on DST days)."""
    quantity, usage = context.group("SG10"), _current_moment(context)
    if quantity is None or usage is None:
        return None
    others = [s for s in (quantity.first("DTM", "60"), quantity.first("DTM", "9")) if s]
    if any(s.value(0, 2) == DateFormat.DATE for s in others) and len(others) == 1:
        return False  # a date-only reading date is governed by [133]
    for other in others:
        parsed = parse_dtm(other.value(0, 1), other.value(0, 2))
        if not isinstance(parsed, datetime):
            continue
        earlier, later = sorted((usage, as_utc(parsed)))
        if later - earlier >= max_gap(earlier, later):
            return False
    return True


@register("133")
def _usage_date_close_to_reading_date(context: EvaluationContext) -> Truth:
    """With DTM+9 in format 102 the CCYYMMDD parts must differ by exactly 0 or 1 day."""
    quantity = context.group("SG10")
    reading = quantity.first("DTM", "9") if quantity else None
    if reading is None or reading.value(0, 2) != DateFormat.DATE or not context.value:
        return False
    reading_date = parse_dtm(reading.value(0, 1), DateFormat.DATE)
    usage_date = parse_dtm(context.value[:8], DateFormat.DATE)
    if reading_date is None or usage_date is None:
        return None
    return abs((reading_date - usage_date).days) in (0, 1)


# ---------------------------------------------------------------------------------------
# Checks against reference data (hints that become verifiable with master data)
# ---------------------------------------------------------------------------------------
@register("501")
def _obis_in_code_list(context: EvaluationContext) -> Truth:
    """[501] The OBIS code is in this Prüfidentifikator's list (``obis_codes`` in the YAML)."""
    codes = context.use_case.obis_codes
    return None if not codes or not context.value else context.value in codes


@register("566")
def _obis_in_master_data(context: EvaluationContext) -> Truth:
    """[566] The OBIS code is configured for this metering location in master data.

    Unknown (not enforced) if the MeLo or its OBIS list is not in master data.
    """
    location = context.metering_location()
    if location is None or not location.obis_codes or not context.value:
        return None
    return context.value in location.obis_codes


@register("567")
def _configuration_id_known(context: EvaluationContext) -> Truth:
    """[567] The configuration ID is known from master data; unknown otherwise."""
    if not context.value:
        return None
    known = context.master_data.metering_location_by_configuration(context.value)
    return True if known else None


# ---------------------------------------------------------------------------------------
# Formats [9xx] and identifiers
# ---------------------------------------------------------------------------------------
@register("117")
def _electricity_market_partner_id(context: EvaluationContext) -> Truth:
    """13-digit MP-ID. BDEW codes (list 293) for electricity start with 99 (gas: 98)."""
    value = context.value or ""
    if not re.fullmatch(r"\d{13}", value):
        return False
    code_list = context.segment.value(1, 2) if context.segment else None
    return value.startswith("99") if code_list == "293" else True


def _decimal(context: EvaluationContext) -> Decimal | None:
    """The value being checked as a ``Decimal``, honouring the UNA decimal mark; None if not a
    number.
    """
    if not context.value:
        return None
    try:
        return Decimal(context.value.replace(context.interchange.delimiters.decimal, "."))
    except InvalidOperation:
        return None


@register("902")
def _not_negative(context: EvaluationContext) -> Truth:
    """[902] Format: the value is ≥ 0."""
    number = _decimal(context)
    return False if number is None else number >= 0


@register("906")
def _max_three_decimals(context: EvaluationContext) -> Truth:
    """[906] Format: at most three decimal places."""
    number = _decimal(context)
    if number is None:
        return False
    exponent = number.as_tuple().exponent
    return isinstance(exponent, int) and exponent >= -3


@register("908")
def _positive_integer(context: EvaluationContext) -> Truth:
    """[908] Format: a whole number 1 ... n."""
    return bool(context.value and context.value.isdigit() and int(context.value) >= 1)


@register("918")
def _uppercase_only(context: EvaluationContext) -> Truth:
    """[918] Format: letters in upper case only."""
    return bool(context.value) and context.value == (context.value or "").upper()


@register("931")
def _utc_offset(context: EvaluationContext) -> Truth:
    """[931] Format: the time-zone part ZZZ is ``+00`` (UTC)."""
    return bool(context.value and context.value.endswith("+00"))


@register("951")
def _metering_point_designation(context: EvaluationContext) -> Truth:
    """33 characters: country code DE + 31 alphanumerics (Zählpunktbezeichnung)."""
    return bool(context.value and re.fullmatch(r"DE[0-9A-Z]{31}", context.value))
