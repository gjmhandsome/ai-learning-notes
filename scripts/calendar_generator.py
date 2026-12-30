"""Inclusive calendar ranges, without constructing future archive dates."""
import calendar
from datetime import date, datetime, timedelta
from itertools import groupby

from scripts.config import END_DATE, LIMIT, START_DATE, ZONE


def dates(start=START_DATE, end=END_DATE):
    if not date(2018, 1, 1) <= start <= end <= min(LIMIT, datetime.now(ZONE).date()):
        raise ValueError(f"Unsupported or future interval {start} through {end}")
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def monthly(start=START_DATE, end=END_DATE):
    for month, batch in groupby(dates(start, end), lambda d: d.strftime("%Y-%m")):
        yield month, list(batch)


def target(year, end=END_DATE):
    a, b = max(START_DATE, date(year, 1, 1)), min(date(year, 12, 31), end)
    return list(dates(a, b)) if a <= b else []


def last_day(year, month):
    return date(year, month, calendar.monthrange(year, month)[1])


def gaps(expected, observed):
    return sorted(set(expected) - set(observed))
