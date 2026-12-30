"""Exercise the writer against temporary repositories, never the user's remote."""
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.git_archiver import Archiver, ZONE


class ArchiverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "notebook"
        self.home.mkdir()
        env = patch.dict(os.environ, {"HOME": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.writer = self.new_writer()
        self.git("init", "--initial-branch=main", "--quiet")
        self.git("config", "user.name", "Notebook Author")
        self.git("config", "user.email", self.writer.email)
        self.git("remote", "add", "origin", self.writer.url)
        self.day = date(2018, 1, 1)
        self.path = "notes/2018/01.md"
        self.first = "# Python\n\n空数组需要定义默认值。\n"
        self.args = (self.day, 1, "空数组", self.path, "", self.first)

    def new_writer(self):
        return Archiver(self.home, "tester", "Notebook Author",
                        "123+tester@users.noreply.github.com", "notebook", "main")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.home, text=True).strip()

    def test_round_trip_and_idempotence(self):
        readme = self.home / "README.md"
        readme.write_text("Retrospective\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "Introduce the workbook")
        readme.write_text("Draft change\n")
        start = datetime.now(ZONE).replace(microsecond=0)
        with patch.dict(os.environ, {"GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
                                     "GIT_AUTHOR_EMAIL": "unrelated@example.invalid"}):
            first_sha = self.writer.archive(*self.args)
        self.assertEqual(self.git("status", "--porcelain"), "M README.md")
        more = self.first + "\n断言默认值不改变原列表。\n"
        second = self.writer.archive(self.day, 2, "断言", self.path, self.first, more)
        writer = self.new_writer()
        self.assertEqual(writer.archive(*self.args), first_sha)
        self.assertEqual(self.git("rev-parse", "HEAD"), second)
        rows = writer.inspect()
        self.assertEqual([x["sha"] for x in rows], [first_sha, second])
        self.assertEqual(rows[0]["author_date"], "2018-01-01T12:01:00+08:00")
        self.assertGreaterEqual(datetime.fromisoformat(rows[0]["committer_date"]), start)
        self.assertEqual(self.git("show", f"HEAD:{self.path}"), more.strip())
        with self.assertRaises(RuntimeError):
            writer.archive(*self.args[:-1], "Conflicting content\n")

    def test_resume_after_interrupted_write(self):
        original = self.writer._git

        def stop(command, *args, **kwargs):
            if command == "commit":
                raise InterruptedError()
            return original(command, *args, **kwargs)

        with patch.object(self.writer, "_git", side_effect=stop):
            with self.assertRaises(InterruptedError):
                self.writer.archive(*self.args)
        self.assertTrue(self.writer.journal.exists())
        resumed = self.new_writer()
        self.assertTrue(resumed.pending_write(self.path, ""))
        self.assertFalse(resumed.pending_write(self.path, "Different starting point"))
        resumed.archive(*self.args)
        self.assertFalse(resumed.journal.exists())
        self.assertEqual(len(resumed.inspect()), 1)

    def test_resume_after_commit_before_checkpoint(self):
        with patch.object(self.writer, "_read_log", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.writer.archive(*self.args)
        self.assertTrue(self.writer.journal.exists())
        resumed = self.new_writer()
        resumed.archive(self.day, 2, "测试", self.path, self.first, self.first + "assert all([])\n")
        self.assertEqual(len(resumed.inspect()), 2)
        self.assertFalse(resumed.journal.exists())

    def test_refuse_unexpected_changes(self):
        self.writer.archive(*self.args)
        target = self.home / self.path
        target.write_text("An uncommitted note\n")
        with self.assertRaises(RuntimeError):
            self.writer.archive(self.day, 2, "测试", self.path, self.first, self.first + "More\n")
        self.assertEqual(target.read_text(), "An uncommitted note\n")
        self.git("add", self.path)
        with self.assertRaises(RuntimeError):
            self.writer.archive(date(2018, 2, 1), 1, "矩阵", "notes/2018/02.md", "", "Matrix\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), self.path)

    def test_reject_unsafe_input(self):
        tomorrow = datetime.now(ZONE).date() + timedelta(days=1)
        for day, part, path, content in (
                (tomorrow, 1, tomorrow.strftime("notes/%Y/%m.md"), self.first),
                (self.day, 1, "../notes/2018/01.md", self.first),
                (self.day, 1, self.path, "  \n"),
                (self.day, 2, self.path, self.first)):
            with self.subTest(day=day, part=part, path=path, content=content):
                with self.assertRaises(ValueError):
                    self.writer.archive(day, part, "Example", path, "", content)
        (self.home / "notes").symlink_to(self.root)
        with self.assertRaises(RuntimeError):
            self.writer.archive(*self.args)

    def test_reject_wrong_identity_or_origin(self):
        self.git("config", "user.email", "unrelated@example.invalid")
        with self.assertRaises(RuntimeError):
            self.writer.verify_identity()
        self.git("config", "user.email", self.writer.email)
        self.git("remote", "set-url", "--push", "origin", "https://example.invalid/repo")
        with self.assertRaises(RuntimeError):
            self.writer.verify_identity()

    def test_push_and_verify_bare_remote(self):
        remote = str(self.root / "bare.git")
        self.git("init", "--bare", "--initial-branch=main", "-q", remote)
        self.git("remote", "set-url", "origin", remote)
        self.writer.url = remote
        self.assertEqual(self.writer.remote_head(), "")
        sha = self.writer.archive(*self.args)
        with patch.object(self.writer, "verify_github"):
            self.assertEqual(self.writer.push(), sha)
            self.assertEqual(self.writer.push(), sha)
        self.assertEqual(self.writer.remote_head(), sha)

    def test_uncertain_push_probes_before_resending(self):
        head = "a" * 40
        lost = subprocess.TimeoutExpired("git push", 30)
        with patch("subprocess.run", side_effect=lost) as request:
            with patch.object(self.writer, "remote_head", return_value=head) as check:
                self.writer._git("push", "origin", f"{head}:refs/heads/main",
                                 network=True, expected_push=head)
            request.assert_called_once()
            check.assert_called_once()

    def test_no_retry_when_remote_read_fails(self):
        lost = subprocess.TimeoutExpired("git push", 30)
        with patch("subprocess.run", side_effect=lost) as request:
            with patch.object(self.writer, "remote_head", side_effect=RuntimeError("offline")):
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    self.writer._git("push", "origin", "HEAD:refs/heads/main",
                                     network=True, expected_push="b" * 40)
            request.assert_called_once()
