"""Whole-window checks, including superseded authorship and real maintenance."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from unittest import TestCase

from scripts.acceptance import export_public, summarize_window


def observation(public, api):
    return dict(count=public,level=min(public,4),api_count=api,api_level=min(api,4))


class CalendarEvidence(TestCase):
    def test_old_edition_can_hide_behind_the_expected_total(self):
        keep, gap = "2018-01-08", "2018-01-09"
        profile = {keep:observation(3,3),gap:observation(1,1)}
        new = Counter({keep:1})
        old = Counter({keep:3,gap:1})
        result = summarize_window(profile,old,{},new,Counter())
        self.assertEqual(result["displayed"],1)
        self.assertEqual(result["pending"],[keep,gap])
        self.assertEqual(result["stale_first_edition"],[keep,gap])
        self.assertEqual(result["unexpected_public_dates"],[gap])

    def test_only_public_page_is_stale(self):
        gap = "2018-01-09"
        result = summarize_window({gap:observation(2,0)},{gap:0},{},{},Counter())
        self.assertEqual(result["pending"],[gap])
        self.assertEqual(result["unexpected_repo_dates"],[])

    def test_handle_real_maintenance_and_source_disagreement(self):
        day = "2026-12-30"
        base = {day:dict(count=54,api_count=53)}
        result = summarize_window({day:observation(57,56)},{day:3},base,{},Counter({day:3}))
        self.assertEqual(result["pending"],[])
        self.assertEqual(result["days"][day]["maintenance"],3)
        changed = summarize_window({day:observation(57,56)},{day:3},base,{},Counter({day:4}))
        self.assertEqual(changed["missing_maintenance"],[day])
        self.assertEqual(changed["pending"],[day])

    def test_losing_an_original_day_cannot_be_hidden_by_lighting_another(self):
        a,b = "2024-09-09","2024-09-12"
        obs = {a:observation(0,0), b:observation(1,1)}
        result = summarize_window(obs,{a:0,b:0},{a:{"count":1}},{},Counter())
        self.assertEqual(result["public_active"],1)
        self.assertEqual(result["lost_baseline_dates"],[a])
        self.assertEqual(result["pending"],[a,b])

    def test_export_is_visitor_only(self):
        k = "2023-10-30"
        obs = {k:observation(1,9341)}
        result = summarize_window(obs,{k:0},{k:{"count":1}},Counter(),Counter())
        with TemporaryDirectory() as directory:
            root = Path(directory)
            export_public(2023,result,root)
            for p in root.iterdir():
                self.assertNotIn("9341",p.read_text())
                self.assertNotIn("api_count",p.read_text())
            ElementTree.parse(root/"2023.svg")
