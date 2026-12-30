from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import config
from scripts.acceptance import assess, require_pilot
from scripts.calendar_generator import dates, gaps, last_day
from scripts.checkpoint import save
from scripts.contribution_planner import month_plan, quotas, level
from scripts.main import cli
from scripts.syllabus import ORIGINAL, PUBLIC_BUDGET, selected_month
from scripts.workbook import check_prefix, materialize


class Planning(unittest.TestCase):
    def test_range(self):
        days = list(dates(config.PILOT_START, config.END_DATE))
        self.assertEqual(len(days), len(set(days)))
        self.assertEqual(days[-1], config.END_DATE)
        self.assertEqual([str(d) for d in days if (d.month, d.day) == (2,29)],
                         ["2020-02-29", "2024-02-29"])
        self.assertEqual(gaps(days, days[:20]+days[21:]), [days[20]])
        with self.assertRaises(ValueError):
            list(dates(end=datetime.now(config.ZONE).date()+timedelta(days=1)))

    def test_every_full_month_is_stable(self):
        previous = {}
        for year in range(2018,2027):
            for m in range(1,13):
                levels = month_plan(year,m)
                self.assertEqual(len(levels), last_day(year,m).day)
                self.assertEqual(tuple(Counter(levels.values())[k] for k in range(1,5)), quotas(year,m))
                self.assertEqual(set(levels.values()), {0,1,2,3,4})
                selected = selected_month(year,m)
                prior = {d for d in levels if d in ORIGINAL}
                self.assertFalse(set(selected) & prior)
                self.assertEqual(len(selected) + len(prior), PUBLIC_BUDGET[year][m-1])
                previous.update(levels)
        month_plan.cache_clear()
        self.assertEqual(previous, {day:level(day) for day in previous})
        self.assertEqual(len(previous), 9*365+2)
        self.assertEqual(Counter(previous.values()), {0:2070, 1:359, 2:369, 3:302, 4:187})

    def test_syllabus_range_and_pilot(self):
        for year, targets in PUBLIC_BUDGET.items():
            size = (date(year+1,1,1)-date(year,1,1)).days
            lo, hi = (.45,.60) if year < 2022 else (.20,.40)
            self.assertTrue(lo <= sum(targets)/size <= hi)
        self.assertEqual([level(d) for d in dates(config.PILOT_START,config.PILOT_END)], [1,3,2,4,1,2,3])
        self.assertTrue(all(level(d)==0 for d in ORIGINAL))
        self.assertEqual(level(date(2026,12,31)),0)
        for year in (2020,2024):
            self.assertGreater(level(date(year,2,29)),0)

    def test_dry_run_uses_no_git(self):
        with patch("scripts.main.archiver", side_effect=AssertionError), patch("builtins.print"):
            self.assertEqual(cli(["pilot","--dry-run"]), 0)
            self.assertEqual(cli(["monthly","--dry-run","--through","2018-01-07","--push"]), 0)

    def test_restore_requires_exact_agreement(self):
        batch = materialize(dates(config.PILOT_START,config.PILOT_END))
        self.assertEqual(len(batch),16)
        records = [dict(day=str(x.day), part=x.part, sha=f"{i:040x}",path=x.path)
                   for i,x in enumerate(batch)]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / batch[0].path
            file.parent.mkdir(parents=True)
            file.write_text("".join(x.text for x in batch[:4]))
            _, complete = check_prefix(root,records[:4],[batch])
            self.assertEqual(complete, {"2018-01-01","2018-01-02"})
            with self.assertRaises(ValueError):
                check_prefix(root,[records[2],records[1]],[batch])
            with self.assertRaises(ValueError):
                check_prefix(root,records[:3],[batch])
            _, complete = check_prefix(root,records[:3],[batch],lambda p,s: s+batch[3].text==file.read_text())
            self.assertEqual(complete, {"2018-01-01"})
            with self.assertRaises(ValueError):
                check_prefix(root,records[:4],[batch,batch])

    def test_evidence_is_not_a_simple_nonzero_test(self):
        k = "2018-01-01"
        base = {k:dict(api_count=3,count=1)}
        profile = {k:dict(api_count=4,count=2,level=1,api_level=3)}
        self.assertEqual(assess(profile,{k:0},base,{k:1})["pending"],[k])
        self.assertEqual(assess(profile,{k:1},base,{k:1})["pending"],[])
        profile[k].update(count=1)
        result = assess(profile,{k:1},base,{k:1})
        self.assertEqual((result["verified"],result["displayed"]),(1,0))
        with self.assertRaises(ValueError):
            assess(profile,{k:1},base,{k:3})

    def test_no_monthly_execution_without_evidence(self):
        with TemporaryDirectory() as tmp, patch.object(config,"AUDIT",Path(tmp)):
            with self.assertRaises(RuntimeError):
                require_pilot([])
            save(config.AUDIT/"pilot/2018.json",dict(pending=[],verified=7,displayed=7))
            with self.assertRaises(RuntimeError):
                require_pilot([])
