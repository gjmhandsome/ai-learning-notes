"""Editorial placement and integrity of the introductory problem sets."""
import calendar
from datetime import date
from hashlib import sha256
import unittest
from unittest.mock import patch

from scripts.contribution_planner import course
from scripts.lessons.course import units
from scripts.lessons.lab import Example, select
from scripts.syllabus import selected_month
from scripts.workbook import materialize


class WorkbookTests(unittest.TestCase):
    def test_selected_lessons_are_unique_and_complete(self):
        days = {d: count for year in range(2018, 2022)
                for month in range(1, 13)
                for d, count in selected_month(year, month).items()}
        rows = materialize(list(days))
        self.assertEqual([(r.day, r.part) for r in rows],
                         [(d, part) for d, n in days.items() for part in range(1, n+1)])
        self.assertEqual(len({r.title for r in rows}), len(rows))
        self.assertEqual(len({r.path for r in rows}), 48)
        self.assertEqual(sum(r.text.startswith("# ") for r in rows), 48)

    def test_original_day_to_exercise_mapping(self):
        # Capture both the date and the text. Merely counting sections would
        # miss an accidental shift when the set of published dates changes.
        for year, last, expected in [
            (2018, 9, "f1dfe7b8830923d7129a90cea21f7c2863b09d3e301ed4e6e9b00aa830f86f0d"),
            (2022, 3, "eb9e10959a472f5961f2358a84562cf9bc422358ced559583c9eb5ab4ab1491c"),
        ]:
            fingerprint = sha256()
            for month in range(1, last + 1):
                for d in range(1, 1 + calendar.monthrange(year, month)[1]):
                    day = date(year, month, d)
                    original = (course(day).sections(day, units(day)) if year == 2018 else
                                select(day, units(day),course(day).problems(year,month)))
                    for title, body in original:
                        fingerprint.update(str(day).encode() + title.encode() + body.encode())
            self.assertEqual(fingerprint.hexdigest(), expected)

    def test_sparse_offsets_and_invalid_inputs(self):
        first, second = date(2019, 2, 3), date(2019, 2, 21)
        pool = [Example(str(i), "Check", "", str(i), str(i)) for i in range(4)]
        with patch("scripts.syllabus.selected_month", return_value={first: 1, second: 2}):
            self.assertEqual(select(first, 1, pool[:3]), [pool[0].render()])
            self.assertEqual(select(second, 2, pool[:3]), [p.render() for p in pool[1:3]])
            for bad in [pool[:2], pool]:
                with self.assertRaisesRegex(ValueError, "expected 3 questions"):
                    select(first, 1, bad)
            with self.assertRaises(ValueError):
                select(second, 1, pool[:3])
            with self.assertRaises(ValueError):
                select(date(2019, 2, 1), 1, pool[:3])
