"""Trust boundary, date range, duplicate detection and execution semantics."""
import contextlib
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import quality
from scripts.workbook import Section, materialize


def section(body, part=1, title="练习"):
    return Section(date(2018, 1, 1), part, title, f"### {title}\n\n{body}\n",
                   "notes/2018/01.md", sha256(body.encode()).hexdigest())


class LessonsTests(unittest.TestCase):
    start = date(2018, 1, 1)
    end = date(2018, 1, 7)

    def test_week_is_executable_and_independent(self):
        data = quality.audit(self.start, self.end, run_examples=True)
        self.assertEqual(data["days"], 7)
        self.assertEqual(data["sections"], data["unique_bodies"])
        self.assertEqual(data["examples_run"], 16)
        self.assertEqual(data["assertions_passed"], 28)
        self.assertEqual(data["review"], {})

    def test_cli_is_static_by_default(self):
        messages = StringIO()
        with contextlib.redirect_stdout(messages), patch.object(quality, "_run") as execute:
            quality.main(["--start", "2018-01-01", "--end", "2018-01-01"])
            execute.assert_not_called()
        data = json.loads(messages.getvalue())
        self.assertEqual(data["python_blocks"], 1)
        self.assertEqual(data["assertions"], 2)
        self.assertEqual(data["examples_run"], 0)
        self.assertEqual(data["assertions_passed"], 0)

    def test_check_exact_subrange_only(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target = root / "notes/2018/01.md"
            target.parent.mkdir(parents=True)
            rows = materialize([date(2018, 1, d) for d in range(1, 8)])
            raw = "".join(row.text for row in rows)
            target.write_text(raw.replace("## 2018-01-01", "## outside scope"))
            result = quality.audit(date(2018, 1, 2), date(2018, 1, 5), check_files=True, root=root)
            self.assertEqual(result["days"], 4)
            self.assertEqual(result["files_checked"], 1)
            for changed in (raw + "\n", raw.replace("## 2018-01-02", "## missing"), raw + raw):
                target.write_text(changed)
                with self.assertRaises(ValueError):
                    quality.audit(self.start, self.end, check_files=True, root=root)

    def test_no_execution_of_markdown_from_disk(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "notes/2018/01.md"
            path.parent.mkdir(parents=True)
            path.write_text("\n## 2018-01-01\n\n```python\nraise ValueError('unexpected')\n```\n")
            with self.assertRaisesRegex(ValueError, "Note text differs"), patch.object(quality, "_run") as run:
                quality.audit(self.start, self.start, root=Path(name), check_files=True, run_examples=True)
            run.assert_not_called()

    def test_assertion_execution_count_and_failure(self):
        source = "for i in range(4):\n    assert i < 4\nif False:\n    assert False\n"
        self.assertEqual(quality._run([("loop", source)]), 4)
        with self.assertRaisesRegex(ValueError, "AssertionError"):
            quality._run([("example", "assert False")])
        with self.assertRaisesRegex(ValueError, "NameError"):
            quality._run([("first", "x = 3"), ("second", "assert x == 3")])

    @patch.object(quality, "selected_month", return_value={start: 2})
    def test_duplicate_body_ignores_title(self, _selection):
        with patch.object(quality, "materialize", return_value=[section("same"), section("same", 2, "other")]):
            with self.assertRaisesRegex(ValueError, "Duplicate section"):
                quality.audit(self.start, self.start)

    @patch.object(quality, "selected_month", return_value={start: 2})
    def test_keyword_and_limited_variation_are_review_hints(self, _selection):
        first = "MCP 示例 1\n```python\nassert 1 == 1\n```"
        second = first.replace("1", "2")
        with patch.object(quality, "materialize", return_value=[section(first), section(second, 2)]):
            data = quality.audit(self.start, self.start)
        self.assertEqual(data["review"], {
            "short_explanation": 2, "timeline": 2, "number_only_variation": 1,
        })
        self.assertEqual(data["unique_python"], 2)
        self.assertEqual(data["python_shapes"], 1)
        self.assertEqual(data["largest_shape_group"], 2)

    def test_invalid_syntax_or_unclosed_fence_fails_before_runtime(self):
        for text in ("```python\nx =\n```", "```python\nreturn 1\n```", "```python\nx = 1", "```python\n# empty\n```"):
            with patch.object(quality, "materialize", return_value=[section(text)]):
                with self.assertRaises((SyntaxError, ValueError)):
                    quality.audit(self.start, self.start)

    def test_intermediate_git_snapshot_and_partial_month(self):
        day = date(2018, 1, 2)
        rows = materialize([day])
        records = [dict(day=str(r.day), part=r.part, path=r.path, title=r.title,
                        sha=str(r.part) * 40) for r in rows]
        data = "".join(r.text for r in materialize([self.start])).encode()
        blobs = []
        for row in rows:
            data += row.text.encode()
            # Compute expected Git blob IDs without writing any objects.
            oid = subprocess.run(["git", "hash-object", "--stdin"], input=data, capture_output=True,
                                 check=True).stdout.decode().strip()
            blobs.append(f"{oid} blob {len(data)}")
        with patch.object(quality.subprocess, "run") as git:
            git.return_value.stdout = "\n".join(blobs)
            quality._compare_history(".", rows, records)
            self.assertEqual(git.call_count, 1)
            self.assertEqual(git.call_args.args[0][-2:], ["cat-file", "--batch-check"])
            git.return_value.stdout = "\n".join([blobs[-1], *blobs[1:]])
            with self.assertRaisesRegex(ValueError, "Git note content mismatch"):
                quality._compare_history(".", rows, records)
            with self.assertRaisesRegex(ValueError, "order"):
                quality._compare_history(".", rows, records[::-1])
            with self.assertRaisesRegex(ValueError, "Found"):
                quality._compare_history(".", rows, records[1:])


class SparseTests(unittest.TestCase):
    @staticmethod
    def plan(year, month):
        return {date(year, month, day): 1 for day in (4, 11, 20)} if month != 2 else {}

    @staticmethod
    def render(days):
        rows = []
        for day in days:
            prefix = f"# {day:%Y-%m} 练习\n\n" if day.day == 4 else "\n"
            title = f"Example {day}"
            body = f"一段用于验证生成结果和日期范围的示例正文 {day}"
            rows.append(Section(day, 1, title, prefix + f"## {day}\n\n### {title}\n\n{body}\n",
                                day.strftime("notes/%Y/%m.md"), sha256(body.encode()).hexdigest()))
        return rows

    def setUp(self):
        for key, value in (("selected_month", self.plan), ("materialize", self.render)):
            mock = patch.object(quality, key, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_scheduled_day_boundaries_and_month_heading(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = self.render(self.plan(2018, 1))
            path = root / rows[0].path
            path.parent.mkdir(parents=True)
            raw = "".join(r.text for r in rows)
            path.write_text(raw)
            for first, last, expected in ((1, 31, 3), (1, 10, 1), (11, 18, 1), (13, 27, 1), (5, 10, 0)):
                stats = quality.audit(date(2018, 1, first), date(2018, 1, last), root=root, check_files=True)
                self.assertEqual(stats["days"], expected)
                self.assertEqual(stats["files_checked"], int(expected > 0))
            path.write_text(raw.replace("练习", "wrong heading"))
            with self.assertRaisesRegex(ValueError, "Note text differs"):
                quality.audit(date(2018, 1, 4), date(2018, 1, 4), root=root, check_files=True)
            quality.audit(date(2018, 1, 11), date(2018, 1, 11), root=root, check_files=True)
            path.write_text(raw.replace("## 2018-01-11", "## 2018-01-08\n\n## 2018-01-11"))
            with self.assertRaisesRegex(ValueError, "Note text differs"):
                quality.audit(date(2018, 1, 1), date(2018, 1, 31), root=root, check_files=True)

    def test_empty_month_does_not_read_git_or_files(self):
        with patch.object(quality, "_history") as git, patch.object(quality, "check_file") as disk:
            result = quality.audit(date(2020, 2, 1), date(2020, 2, 29), check_history=True, check_files=True)
            self.assertEqual(result["months"], 1)
            self.assertEqual(result["days"], 0)
            self.assertEqual(result["sections"], 0)
            self.assertEqual(result["history_checked"], 0)
            git.assert_not_called()
            disk.assert_not_called()

    def test_incomplete_or_extra_day_in_generator_is_rejected(self):
        with patch.object(quality, "materialize", return_value=self.render([date(2018, 1, 7)])):
            with self.assertRaisesRegex(ValueError, "Missing or unscheduled"):
                quality.audit(date(2018, 1, 1), date(2018, 1, 31))

    def test_sparse_history_prefix_and_new_month_reset(self):
        jan = self.render(self.plan(2018, 1))
        mar = self.render(self.plan(2018, 3))
        selected = jan[1:] + mar[:2]
        records = [dict(day=str(r.day), part=r.part, title=r.title, path=r.path, sha="a" * 40)
                   for r in selected]
        blobs = []
        for group in (jan[:2], jan, mar[:1], mar[:2]):
            source = "".join(r.text for r in group).encode()
            oid = subprocess.run(["git", "hash-object", "--stdin"], input=source, capture_output=True,
                                 check=True).stdout.decode().strip()
            blobs.append(f"{oid} blob {len(source)}")
        with patch.object(quality.subprocess, "run") as git:
            git.return_value.stdout = "\n".join(blobs)
            quality._compare_history(".", selected, records)
            self.assertEqual(git.call_count, 1)
        stats = quality.audit(date(2018, 1, 8), date(2018, 3, 11))
        self.assertEqual(stats["days"], 4)
        self.assertEqual(stats["months"], 3)


if __name__ == "__main__":
    unittest.main()
