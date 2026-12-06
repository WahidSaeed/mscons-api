"""EDIFACT date/time formats (DE2379) and German legal time helpers."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta, timezone
from enum import StrEnum
from zoneinfo import ZoneInfo

GERMAN_TIME = ZoneInfo("Europe/Berlin")
"""German legal time: CET (UTC+1) in winter, CEST (UTC+2) in summer."""
_FORMAT_303 = re.compile(r"^(\d{12})([+-]\d{2})$")
NORMAL_MAX_GAP = timedelta(hours=24)


class DateFormat(StrEnum):
    """DTM DE2379 date/time format codes used by BDEW."""

    DATE = "102"
    """CCYYMMDD, e.g. ``20261101``."""
    DATE_TIME = "203"
    """CCYYMMDDHHMM."""
    DATE_TIME_ZONE = "303"
    """CCYYMMDDHHMMZZZ; ZZZ = offset in hours (BDEW: ``+00``)."""


def parse_dtm(value: str | None, date_format: str | None) -> date | datetime | None:
    """Parse DTM C507 2380 according to 2379. Returns ``None`` if it does not fit."""
    if value is None:
        return None
    try:
        if date_format == DateFormat.DATE:
            return datetime.strptime(value, "%Y%m%d").date()
        if date_format == DateFormat.DATE_TIME:
            return datetime.strptime(value, "%Y%m%d%H%M").replace(tzinfo=UTC)
        if date_format == DateFormat.DATE_TIME_ZONE:
            match = _FORMAT_303.match(value)
            if match is None:
                return None
            offset = timezone(timedelta(hours=int(match[2])))
            return datetime.strptime(match[1], "%Y%m%d%H%M").replace(tzinfo=offset)
    except ValueError:
        return None
    return None


def parse_unb_timestamp(yymmdd: str | None, hhmm: str | None) -> datetime | None:
    """UNB S004 (JJMMTT + HHMM). The MIG names no time zone; read as UTC (assumption), like every
    other BDEW time ([931]) and matching DTM+137 in the challenge file."""
    if not yymmdd or not hhmm:
        return None
    try:
        return datetime.strptime(yymmdd + hhmm, "%y%m%d%H%M").replace(tzinfo=UTC)
    except ValueError:
        return None


def is_german_midnight(moment: datetime) -> bool:
    """00:00 German legal time = 22:00 UTC in summer (CEST) or 23:00 UTC in winter (CET)."""
    local = moment.astimezone(GERMAN_TIME)
    return (local.hour, local.minute) == (0, 0)


def max_gap(earlier: datetime, later: datetime) -> timedelta:
    """AHB [130]: < 24 h, but < 25 h across summer→winter and < 23 h across winter→summer."""
    shift = earlier.astimezone(GERMAN_TIME).utcoffset() or timedelta()
    shift -= later.astimezone(GERMAN_TIME).utcoffset() or timedelta()
    return NORMAL_MAX_GAP + shift


def as_utc(moment: date | datetime) -> datetime:
    """``moment`` in UTC; a plain date becomes midnight UTC of that day."""
    if isinstance(moment, datetime):
        return moment.astimezone(UTC)
    return datetime(moment.year, moment.month, moment.day, tzinfo=UTC)
