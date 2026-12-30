"""Retrospective learning notes for 2018 through 2021. No I/O on import."""
from datetime import date
from importlib import import_module
from typing import List, Tuple

from .lessons.course import SUBJECTS, units
from .lessons.pilot import EXTENSIONS, WEEK


def _pilot(day: date) -> bool:
    return date(2018, 1, 1) <= day <= date(2018, 1, 7)


def _curriculum(day: date):
    if not 2018 <= day.year <= 2021:
        raise ValueError("The introductory curriculum covers 2018–2021.")
    return import_module(".lessons.y%d" % day.year, package=__package__)


def topic(day: date) -> str:
    """Return the monthly subject without adding dates or Markdown."""
    return SUBJECTS[day.year][day.month - 1]


def weight(day: date) -> int:
    """Return an editorial workload score, independent of the current time."""
    return 10 * units(day)


def sections(day: date, level: int) -> List[Tuple[str, str]]:
    """Return independent title/body pairs for a selected day of the workbook."""
    if level not in (1, 2, 3, 4):
        raise ValueError("Expected between one and four sections.")
    if _pilot(day):
        i = day.day - 1
        return list((WEEK[i] + EXTENSIONS[i])[:level])
    return _curriculum(day).sections(day, level)
