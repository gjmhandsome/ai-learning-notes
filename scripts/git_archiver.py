"""Append a retrospective lesson to Git. Only push an explicitly named branch.

The Git log is the durable ledger. A small local journal covers the interval
between placing a lesson in the worktree and committing that exact addition.
Unrelated unstaged files are never included. Requires Python 3.9 and Git.
"""
from contextlib import contextmanager
from datetime import date, datetime, time as clock
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from zoneinfo import ZoneInfo


ZONE = ZoneInfo("Asia/Shanghai")
FORMAT = ("%x1e%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%s"
          "%x1f%(trailers:key=Archive-Date,valueonly,separator=%x2C)"
          "%x1f%(trailers:key=Archive-Part,valueonly,separator=%x2C)")
SHA = re.compile(r"[0-9a-f]{40}")


def _atomic(path, data):
    """Replace a generated regular file in one filesystem operation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        if path.suffix == ".md":
            os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _note_path(day):
    return day.strftime("notes/%Y/%m.md")


def _subject(day, part):
    return f"Retrospective · {day}/{part} · "


class Archiver:
    def __init__(self, root: Path, username: str, name: str, email: str,
                 repository: str, branch: str):
        self.root = Path(root).resolve()
        self.username, self.name, self.email = username, name, email
        self.repo = repository if "/" in repository else f"{username}/{repository}"
        if (not re.fullmatch(r"[A-Za-z0-9-]+", username)
                or not re.fullmatch(re.escape(username) + r"/[\w.-]+", self.repo)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch)
                or not re.fullmatch(r"[1-9]\d*\+" + re.escape(username)
                                    + r"@users\.noreply\.github\.com", email)):
            raise ValueError("Expected a GitHub owner, repository, branch and ID-based noreply address")
        self.branch = branch
        self.url = f"https://github.com/{self.repo}.git"
        self.gitdir = self.root / ".git"
        self.journal = self.gitdir / "retrospective.pending.json"
        self._head = None
        self._records = {}
        self._paths = set()
        self._checked = False
        self._online = False

    def _run(self, *args, stdin=None, network=False, expected_push=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(LC_ALL="C", TZ="Asia/Shanghai", GIT_TERMINAL_PROMPT="0", GH_HOST="github.com")
        if network:
            # Small monthly packs should not leave an interrupted batch blocked for minutes.
            env.update(GIT_HTTP_LOW_SPEED_LIMIT="1", GIT_HTTP_LOW_SPEED_TIME="20")
        for attempt in range(5 if network else 1):
            try:
                result = subprocess.run(args, cwd=self.root, env=env, input=stdin,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        timeout=30 if network else 60)
                if result.returncode == 0:
                    return result.stdout.decode("utf-8")
                if not network:
                    details = result.stderr.decode("utf-8", "replace").strip()
                    raise RuntimeError(f"{args[0]} {args[1]} failed: {details[:300]}")
                if any(mark in result.stderr.lower() for mark in
                       (b"non-fast-forward", b"[rejected]", b"permission denied", b"403 forbidden")):
                    break
            except subprocess.TimeoutExpired:
                if not network:
                    raise
            if expected_push:
                # A dropped response may hide a successful write. Never retry it blindly.
                observed = self.remote_head()
                if observed == expected_push:
                    return ""
                if observed:
                    self._git("merge-base", "--is-ancestor", observed, expected_push)
                elif self._git("for-each-ref", "--format=%(objectname)",
                               f"refs/remotes/origin/{self.branch}").strip():
                    raise RuntimeError("Remote branch disappeared during push")
            if attempt < 4:
                time.sleep(2 ** attempt)
        # Keep credential-helper diagnostics out of public progress files.
        raise RuntimeError(f"{args[0]} {args[1]} could not confirm {self.repo}/{self.branch}")

    def _git(self, *args, **kwargs):
        return self._run("git", *args, **kwargs)

    def _check_origin(self):
        for opts in ((), ("--push",)):
            if self._git("remote", "get-url", *opts, "--all", "origin").splitlines() != [self.url]:
                raise RuntimeError("Unexpected origin or additional destination")

    def verify_identity(self):
        """Validate the effective Git identity and repository without network I/O."""
        if (not self.gitdir.is_dir() or self.gitdir.is_symlink()
                or Path(self._git("rev-parse", "--show-toplevel").strip()).resolve() != self.root):
            raise RuntimeError("Expected a standalone Git worktree")
        if self._git("symbolic-ref", "HEAD").strip() != f"refs/heads/{self.branch}":
            raise RuntimeError("Unexpected branch")
        self._check_origin()
        for who in ("AUTHOR", "COMMITTER"):
            if not self._git("var", f"GIT_{who}_IDENT").startswith(f"{self.name} <{self.email}> "):
                raise RuntimeError(f"Unexpected Git {who.lower()} identity")
        self._checked = True

    def _status(self):
        raw = self._git("--no-optional-locks", "status", "--porcelain=v2", "--no-renames",
                        "--branch", "--untracked-files=no", "-z")
        changed = set()
        head = branch = None
        for line in raw.split("\0"):
            if line.startswith("# branch.oid "):
                head = line.split()[-1]
            elif line.startswith("# branch.head "):
                branch = line.split()[-1]
            elif line and not line.startswith("#"):
                if not line.startswith("1 ."):
                    raise RuntimeError("Resolve staged or conflicted changes first")
                changed.add(line.split(" ", 8)[-1])
        if branch != self.branch or head is None:
            raise RuntimeError("Unexpected branch or HEAD")
        return "" if head == "(initial)" else head, changed

    def _read_log(self, head, latest=False):
        raw = self._git("log", "--no-show-signature", "--no-renames", "--numstat",
                        f"--format={FORMAT}", "-1" if latest else "--reverse", head, "--")
        for block in raw.split("\x1e")[1:]:
            metadata, _, files = block.partition("\n")
            sha, parents, an, ae, authored, cn, ce, committed, subject, day, part = metadata.split("\x1f")
            if not day and not part:
                continue
            stamp = date.fromisoformat(day)
            path = _note_path(stamp)
            prefix = _subject(day, part)
            if (part not in ("1", "2", "3", "4") or len(parents.split()) > 1
                    or not subject.startswith(prefix) or not subject[len(prefix):].strip()
                    or (an, ae, cn, ce) != (self.name, self.email, self.name, self.email)
                    or not authored.startswith(day + "T") or not authored.endswith("+08:00")
                    or datetime.fromisoformat(authored) > datetime.fromisoformat(committed)
                    or not re.fullmatch(r"[1-9]\d*\t0\t" + re.escape(path), files.strip())):
                raise RuntimeError(f"Invalid archive metadata or changes in {sha}")
            yield dict(sha=sha, day=day, part=int(part), path=path, title=subject[len(prefix):],
                       author_date=authored, committer_date=committed, parent=parents)

    def _refresh(self, head):
        if head == self._head:
            return
        records, paths = {}, set()
        for entry in self._read_log(head) if head else ():
            day, part = entry["day"], entry["part"]
            if (day, part) in records or (part > 1 and (day, part - 1) not in records):
                raise RuntimeError(f"Duplicate or incomplete archive sequence at {day}/{part}")
            records[day, part] = entry
            paths.add(entry["path"])
        self._head, self._records, self._paths = head, records, paths

    def inspect(self):
        """Return verified archived entries, ignoring ordinary maintenance commits."""
        self._refresh(self._status()[0])
        return [record.copy() for record in self._records.values()]

    @contextmanager
    def _lock(self):
        with (self.gitdir / "retrospective.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def _recover(self, transaction):
        if not self.journal.exists():
            return False
        old = json.loads(self.journal.read_text(encoding="utf-8"))
        if old == transaction:
            return True
        entry = self._records.get((old["day"], old["part"]))
        if (entry and entry["parent"] == old["head"] and entry["path"] == old["path"]
                and hashlib.sha256(self._blob(entry)).hexdigest() == old["after"]):
            self.journal.unlink()
            return False
        raise RuntimeError("Unresolved local transaction. Resume the same lesson first")

    def pending_write(self, path: str, before: str) -> bool:
        """Recognize an interruption between writing a lesson and making its commit."""
        if not self.journal.exists():
            return False
        item = json.loads(self.journal.read_text(encoding="utf-8"))
        target = self.root / path
        return (path == item["path"] == _note_path(date.fromisoformat(item["day"]))
                and target.resolve() == target and target.is_file()
                and item["head"] == self._status()[0]
                and item["before"] == hashlib.sha256(before.encode()).hexdigest()
                and item["after"] == hashlib.sha256(target.read_bytes()).hexdigest())

    def _blob(self, entry):
        return self._git("show", f'{entry["sha"]}:{entry["path"]}').encode()

    def archive(self, day: date, part: int, title: str, path: str, before: str, after: str) -> str:
        """Apply a single append-only lesson, or return its already-verified SHA."""
        now = datetime.now(ZONE).replace(microsecond=0)
        if (type(day) is not date or day > now.date() or type(part) is not int
                or part not in (1, 2, 3, 4) or path != _note_path(day)
                or not title.strip() or title != title.strip() or any(ord(c) < 32 for c in title)):
            raise ValueError("Invalid lesson date, part, title or path")
        addition = after[len(before):].strip()
        if (not after.startswith(before) or not addition or addition in before
                or (before and not before.endswith("\n")) or not after.endswith("\n")
                or "\0" in after or "\r" in after):
            raise ValueError("Lesson must append new non-empty text with LF line endings")
        if not self._checked:
            self.verify_identity()
        target = self.root / path
        if any(p.is_symlink() for p in (target, target.parent, target.parent.parent)):
            raise RuntimeError("Unsafe notebook path")
        key = (day.isoformat(), part)
        data = after.encode()
        with self._lock():
            head, changed = self._status()
            self._refresh(head)
            if key in self._records:
                entry = self._records[key]
                if entry["title"] != title or self._blob(entry) != data:
                    raise RuntimeError("Existing lesson differs from the requested revision")
                return entry["sha"]
            if part > 1 and (key[0], part - 1) not in self._records:
                raise ValueError("Missing preceding lesson")
            tx = dict(head=head, day=key[0], part=part, path=path,
                      before=hashlib.sha256(before.encode()).hexdigest(),
                      after=hashlib.sha256(data).hexdigest())
            resuming = self._recover(tx)
            current = target.read_bytes() if target.exists() else b""
            if (bool(before) != (path in self._paths)
                    or not resuming and (path in changed or (not before and target.exists()))
                    or current != before.encode() and not (resuming and current == data)):
                raise RuntimeError(f"Unexpected local changes to {path}")
            if not resuming:
                _atomic(self.journal, json.dumps(tx).encode())
            if current != data:
                _atomic(target, data)
            if not before:
                self._git("add", "--intent-to-add", "--", path)
            authored = min(datetime.combine(day, clock(12, part), ZONE), now)
            message = (f"{_subject(day, part)}{title}\n\n"
                       "The author date indexes the study topic. The committer date records "
                       "when this retrospective was assembled.\n\n"
                       f"Archive-Date: {day}\nArchive-Part: {part}\n")
            self._git("commit", "--quiet", "--only", f"--date={authored.isoformat()}",
                      "-F", "-", "--", path, stdin=message.encode())
            entries = list(self._read_log("HEAD", latest=True))
            if (len(entries) != 1 or entries[0]["parent"] != head
                    or (entries[0]["day"], entries[0]["part"]) != key
                    or entries[0]["title"] != title or target.read_bytes() != data):
                raise RuntimeError("Commit validation failed")
            self._head = entries[0]["sha"]
            self._records[key] = entries[0]
            self._paths.add(path)
            self.journal.unlink()
            return self._head

    def verify_github(self):
        """Confirm account, GitHub noreply identity and writable public repository."""
        query = """query($repo:String!){viewer{login databaseId repository(name:$repo){
          nameWithOwner isPrivate isFork isArchived isEmpty viewerPermission defaultBranchRef{name}
        }}}"""
        response = self._run("gh", "api", "graphql", "-f", "query=" + query, "-f",
                             "repo=" + self.repo.split("/")[1], network=True)
        viewer = json.loads(response)["data"]["viewer"]
        repo = viewer["repository"]
        if (viewer["login"] != self.username
                or self.email != f'{viewer["databaseId"]}+{self.username}@users.noreply.github.com'
                or not repo or repo["nameWithOwner"] != self.repo
                or repo["isPrivate"] or repo["isFork"] or repo["isArchived"]
                or repo["viewerPermission"] not in ("ADMIN", "MAINTAIN", "WRITE")
                or not repo["isEmpty"] and repo["defaultBranchRef"]["name"] != self.branch):
            raise RuntimeError("Account, attribution, branch or repository mismatch")
        self._online = True

    def remote_head(self) -> str:
        self._check_origin()
        ref = f"refs/heads/{self.branch}"
        output = self._git("ls-remote", "--refs", "origin", ref, network=True).strip()
        if not output:
            return ""
        sha, name = output.split("\t")
        if name != ref or not SHA.fullmatch(sha):
            raise RuntimeError("Unexpected remote ref")
        return sha

    def push(self) -> str:
        self.verify_identity()
        if not self._online:
            self.verify_github()
        with self._lock():
            head, changed = self._status()
            self._refresh(head)
            if not head or changed.intersection(self._paths):
                raise RuntimeError("Expected committed notebooks")
            if self.journal.exists():
                self._recover({})
            self._git("push", "--porcelain", "--no-follow-tags", "origin",
                      f"{head}:refs/heads/{self.branch}", network=True, expected_push=head)
            if self.remote_head() != head:
                raise RuntimeError("Remote branch does not match the pushed commit")
            return head
