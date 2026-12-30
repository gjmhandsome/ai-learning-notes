from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.acceptance import export_public
from scripts.calendar_generator import dates
from scripts.contribution_planner import level
from scripts.report import aggregate, saved, tables
from scripts.syllabus import ORIGINAL


def example(day):
    prior, n = ORIGINAL.get(day, 0), level(day)
    regular = 3 if day == date(2026, 12, 30) else 0
    count = prior + n + regular
    return dict(before=prior, count=count, level=min(count, 4), archive=n,
                maintenance=regular, repo=n + regular, credited=bool(n), displayed=bool(n))


class Report(unittest.TestCase):
    def test_maintenance_is_separate(self):
        day = date(2026, 12, 30)
        summary = aggregate("2026-12", {str(day): example(day)})
        self.assertEqual((summary["public"], summary["prior"], summary["local"]), (1, 1, 0))
        self.assertEqual((summary["archive_commits"], summary["repository_commits"]), (0, 3))
        self.assertEqual(summary["public_events"], ORIGINAL[day] + 3)
        self.assertEqual(summary["pending"], 0)

    def test_color_is_observed_and_not_inferred_from_count(self):
        day = date(2018, 1, 1)
        cell = example(day)
        cell["level"] = 3
        result = aggregate("2018", {str(day): cell})
        self.assertEqual((result["L1"], result["L3"], result["pending"]), (0, 1, 0))

    def test_gaps_are_separate_from_pending_or_missing(self):
        a, b = date(2018, 1, 1), date(2018, 1, 9)
        self.assertEqual(level(b), 0)
        cells = {str(d): example(d) for d in (a, b)}
        cells[str(a)].update(credited=False)
        row = aggregate("2018", cells)
        self.assertEqual((row["pending"], row["blank"], row["missing"]), (1, 1, 0))
        cells[str(a)].update(displayed=False, count=0, level=0)
        row = aggregate("2018", cells)
        self.assertEqual((row["pending"], row["blank"], row["missing"]), (1, 2, 1))

    def test_reject_changed_plan_and_duplicate_day(self):
        day = date(2018, 1, 1)
        row = example(day)
        with self.assertRaises(ValueError):
            aggregate("2018", {str(day): dict(row, archive=0)})
        result = {"days": {str(day): row}}
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            export_public(2018, result, folder)
            self.assertEqual(saved(folder, 2018), result)
            path = folder / "2018.csv"
            path.write_text(path.read_text() + path.read_text().splitlines()[-1] + "\n")
            with self.assertRaises(ValueError):
                saved(folder, 2018)

    def test_all_calendar_dates_required_including_gaps(self):
        end = date(2026, 12, 30)
        results = {y: {"days": {str(d): example(d) for d in dates(
            date(y, 1, 1), min(date(y, 12, 31), end))}} for y in range(2018, 2027)}
        years, months = tables(results, end)
        self.assertEqual((len(years), len(months)), (9, 108))
        self.assertEqual(sum(r["calendar"] for r in years), 3286)
        self.assertEqual(sum(r["public"] for r in months), 1275)
        self.assertEqual(sum(r["pending"] for r in years), 0)
        del results[2018]["days"]["2018-01-09"]
        with self.assertRaises(ValueError):
            tables(results, end)
