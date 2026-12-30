"""Tiny standalone worked examples. Sources are printed, never evaluated here."""
from calendar import monthrange
from datetime import date
from textwrap import dedent
from typing import NamedTuple, Sequence

from .course import units


class Example(NamedTuple):
    title: str
    note: str
    setup: str
    expression: str
    answer: str

    def render(self):
        source = self.setup + "\n" if self.setup else ""
        source += "result = %s\nassert result == %s" % (self.expression, self.answer)
        return self.title, self.note + "\n\n```python\n" + source + "\n```"


def lab(setup: str, questions: str) -> tuple:
    """Give related problems the same input, but make each example self-contained."""
    examples = []
    setup = dedent(setup).strip()
    for question in questions.strip().splitlines():
        title, note, check = question.strip().split("|", 2)
        expression, answer = check.split(" => ")
        examples.append(Example(title, note, setup, expression, answer))
    return tuple(examples)


def select(day: date, level: int, examples: Sequence[Example]):
    """Keep existing workbook offsets and pack new labs only on selected dates."""
    if (day.year == 2018 and day.month <= 9) or (day.year == 2022 and day.month <= 3):
        # The pilot week has a separate, hand-written source.
        first = 8 if (day.year, day.month) == (2018, 1) else 1
        last = monthrange(day.year, day.month)[1]
        days = (day.replace(day=d) for d in range(first, last + 1))
        plan = {d: units(d) for d in days}
    else:
        from scripts.syllabus import selected_month
        plan = selected_month(day.year, day.month)
    if day not in plan or level != plan[day]:
        raise ValueError(f"Unexpected worksheet date or section count: {day}, {level}")
    expected = sum(plan.values())
    if len(examples) != expected:
        raise ValueError(f"{day:%Y-%m}: expected {expected} questions, found {len(examples)}")
    pos = sum(n for d, n in plan.items() if d < day)
    return [ex.render() for ex in examples[pos:pos + level]]


def contrast(a, b, tasks):
    """Solve a family of questions, then change an assumption and explain why.

    Both interpretations are authored separately. The expected answers are
    reference values, so readers can run a cell without installing a library.
    """
    first, second = [], []
    for line in tasks.strip().splitlines():
        title, expr, x, y, note, counterpoint = line.strip().split("|")
        first.append(Example(a[0] + " · " + title, note + "。", dedent(a[1]).strip(), expr, x))
        second.append(Example(b[0] + " · " + title, counterpoint + "。", dedent(b[1]).strip(), expr, y))
    return (*first, *second)
