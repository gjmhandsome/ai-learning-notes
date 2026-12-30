"""Prioritize study sections by workload. The full month fixes partial-month order."""
from calendar import monthrange
from datetime import date
from functools import lru_cache
from hashlib import sha256

from scripts.config import DAILY_CONTRIBUTION_LEVELS

PILOT = (1, 3, 2, 4, 1, 2, 3)


def quotas(year, month):
    days = monthrange(year, month)[1]
    weights = DAILY_CONTRIBUTION_LEVELS
    if len(weights) != 4 or min(weights) <= 0 or sum(weights) != 100:
        raise ValueError("Four positive percentage weights totalling 100 are required")
    # Distribute monthly rounding over the year. A normal year has 110/109/91/55 days.
    if weights == (30, 30, 25, 15):
        if days == 30:
            return (10, 9, 7, 4) if month in (4, 9) else (9, 10, 7, 4)
        return {31: (9, 9, 8, 5), 28: (9, 8, 7, 4), 29: (9, 9, 7, 4)}[days]
    counts = [days * w // 100 for w in weights]
    for i in sorted(range(4), key=lambda j: -(days * weights[j] % 100))[:days - sum(counts)]:
        counts[i] += 1
    return tuple(counts)


def course(day):
    if day.year <= 2021:
        from scripts import content_generator as unit
    else:
        from scripts import modern as unit
    return unit


@lru_cache(maxsize=108)
def month_plan(year, month):
    amounts = list(quotas(year, month))
    days = [date(year, month, d) for d in range(1, 1 + sum(amounts))]
    levels = {}
    if (year, month) == (2018, 1):
        for day, count in zip(days, PILOT):
            levels[day] = count
            amounts[count - 1] -= 1
    if min(amounts) < 0:
        raise ValueError("Configured distribution would discard a pilot lesson")
    def key(day):
        return course(day).weight(day), sha256(str(day).encode()).digest()
    remaining = sorted((d for d in days if d not in levels), key=key)
    counts = [i for i, n in enumerate(amounts, 1) for _ in range(n)]
    levels.update(zip(remaining, counts))
    return levels


def level(day):
    if (day.year, day.month) == (2018, 1) and day.day <= len(PILOT):
        return PILOT[day.day - 1]
    return month_plan(day.year, day.month)[day]
