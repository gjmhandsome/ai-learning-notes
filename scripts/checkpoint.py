"""Atomic local checkpoints. Never grant permission to publish based on a progress counter."""
import json
import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from scripts.config import AUDIT, END_DATE, ROOT, START_DATE, ZONE


def timestamp():
    return datetime.now(ZONE).isoformat(timespec="seconds")


def write_text(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8",
                            suffix=".tmp") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def save(path, value):
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def load(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


@contextmanager
def single_writer():
    import fcntl
    AUDIT.mkdir(exist_ok=True)
    with (AUDIT / "archive.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("An archive writer is already active") from exc
        yield


STATUS = ROOT / "progress.json"


def initial():
    from scripts.calendar_generator import dates
    from scripts.contribution_planner import active
    target_days = len(active(dates()))
    return {
        "stage": "pilot_preparation", "start_date": str(START_DATE), "end_date": str(END_DATE),
        "timezone": "Asia/Shanghai", "current_year": 2018, "current_month": 1,
        "last_completed_date": None, "completed_days": 0, "target_archive_days": target_days, "remaining_days": target_days,
        "archive_commits": 0, "pushed_archive_commits": 0, "github_verified_days": 0,
        "public_display_days_verified": 0, "pending_dates": [], "failed_tasks": [],
        "last_successful_checkpoint": None, "next_action": "Verify the first week on the public profile",
        "monthly": {}, "updated_at": timestamp(),
    }


def update(state, **changes):
    state.update(changes, updated_at=timestamp())
    save(STATUS, state)
