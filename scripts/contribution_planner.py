"""Read the selected days. A zero is an intentional gap, never an empty commit."""
from calendar import monthrange
from collections import Counter
from datetime import date
from functools import lru_cache

from scripts.syllabus import selected_month


def course(day):
    if day.year <= 2021:
        from scripts import content_generator as unit
    else:
        from scripts import modern as unit
    return unit


@lru_cache(maxsize=108)
def month_plan(year, month):
    selected = selected_month(year, month)
    days = [date(year, month, n) for n in range(1, monthrange(year,month)[1]+1)]
    return {d:selected.get(d,0) for d in days}


def quotas(year,month):
    counts = Counter(selected_month(year,month).values())
    return tuple(counts[k] for k in range(1,5))


def level(day):
    return selected_month(day.year,day.month).get(day,0)


def first_topic(day):
    return day == next(iter(selected_month(day.year,day.month)))


def active(days):
    return [d for d in days if level(d)]
