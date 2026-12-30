"""Choose topic days once, from frozen visitor-visible counts and each month's workbook.

The editorial budget below includes dates which were already visible. We never
use today's live graph as a new seed during resume. No private activity is stored.
"""
from calendar import monthrange
from csv import DictReader
from datetime import date
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from scripts.config import DAILY_CONTRIBUTION_LEVELS, PILOT_END
from scripts.lessons.course import units

# January to December. More calendar space goes to multi-stage chapters.
PUBLIC_BUDGET = {
    2018: (17, 12, 15, 14, 17, 16, 12, 14, 16, 11, 14, 17),
    2019: (14, 12, 17, 16, 13, 16, 19, 15, 13, 17, 12, 11),
    2020: (15, 13, 18, 12, 15, 19, 14, 17, 20, 18, 16, 15),
    2021: (13, 11, 16, 17, 15, 12, 17, 18, 16, 15, 12, 16),
    2022: ( 6,  5,  7,  8,  8,  6,  5,  9, 10, 11,  5,  8),
    2023: (10,  7, 10,  9, 13, 16, 12, 10,  8, 13,  9, 14),
    2024: (10,  9,  8, 11,  6,  8, 11,  7, 12, 10,  7, 12),
    2025: ( 8,  7,  8, 10,  9,  7, 10,  6, 11, 10,  6,  7),
    2026: (10,  9, 13, 11,  9, 12,  8, 10,  9, 11, 13, 11),
}

with Path(__file__).with_name("original-days.csv").open(encoding="utf-8") as _source:
    ORIGINAL = {date.fromisoformat(r["date"]): int(r["public_count"]) for r in DictReader(_source)}


def _allocation(size, mandatory, available, month):
    weights = DAILY_CONTRIBUTION_LEVELS
    if len(weights) != 4 or min(weights) <= 0 or sum(weights) != 100:
        raise ValueError("Four positive percentage weights totalling 100 are required")
    counts = [max(1, n) for n in mandatory]
    if sum(counts) > size or any(n > a for n,a in zip(counts,available)):
        raise ValueError("No room for the pilot and four types of exercises")
    while sum(counts) < size:
        choices = [i for i in range(4) if counts[i] < available[i]]
        if not choices:
            raise ValueError("Not enough unoccupied topic days")
        i = max(choices, key=lambda j: (size*weights[j]-100*counts[j], (month+j) % 4))
        counts[i] += 1
    return counts


@lru_cache(maxsize=108)
def selected_month(year, month):
    """Stable ordered mapping of archive dates to independent exercise counts."""
    if year not in PUBLIC_BUDGET or not 1 <= month <= 12:
        raise ValueError("Unsupported month")
    start = date(year,month,1)
    last = date(year,month,monthrange(year,month)[1])
    if year == 2026 and month == 12:
        last = date(2026,12,30)  # Freeze the editorial cutoff even if rechecked later.
    candidates = [start.replace(day=i) for i in range(1,last.day+1)]
    existing = set(candidates).intersection(ORIGINAL)
    size = PUBLIC_BUDGET[year][month-1] - len(existing)
    required = {d: units(d) for d in candidates
                if d not in existing and (d <= PILOT_END or (d.month,d.day) == (2,29))}
    buckets = [[d for d in candidates if d not in existing and units(d)==i] for i in range(1,5)]
    fixed = [list(required.values()).count(i) for i in range(1,5)]
    counts = _allocation(size, fixed, list(map(len,buckets)), month)
    chosen = dict(required)
    for i, pool in enumerate(buckets):
        # Selection is without replacement. A stable digest breaks ties within a workload class.
        ranked = sorted((d for d in pool if d not in required),
                        key=lambda d: sha256(f"workbook-v2/{d}".encode()).digest())
        for d in ranked[:counts[i]-fixed[i]]:
            chosen[d] = i+1
    if len(chosen)!=size or chosen.keys() & existing:
        raise ValueError(f"Invalid month selection for {start}")
    return dict(sorted(chosen.items()))
