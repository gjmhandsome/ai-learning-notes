"""Explicit defaults for the public archive. Authentication stays with gh and Git."""
from datetime import date, datetime
from os import environ
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TIMEZONE = environ.get("TIMEZONE", "Asia/Shanghai")
ZONE = ZoneInfo(TIMEZONE)
if TIMEZONE != "Asia/Shanghai":
    raise ValueError("This archive uses Asia/Shanghai calendar dates")
START_DATE = date.fromisoformat(environ.get("START_DATE", "2018-01-01"))
LIMIT = date(2026, 12, 31)
END_DATE = min(date.fromisoformat(environ.get("END_DATE", str(LIMIT))),
               datetime.now(ZONE).date(), LIMIT)
if not date(2018, 1, 1) <= START_DATE <= END_DATE:
    raise ValueError("No supported archive dates in requested period")
GITHUB_USERNAME = environ.get("GITHUB_USERNAME", "gjmhandsome")
GIT_AUTHOR_NAME = environ.get("GIT_AUTHOR_NAME", GITHUB_USERNAME)
GIT_AUTHOR_EMAIL = environ.get("GIT_AUTHOR_EMAIL", f"40262743+{GITHUB_USERNAME}@users.noreply.github.com")
REPOSITORY = environ.get("REPOSITORY", "ai-learning-notes")
DEFAULT_BRANCH = environ.get("DEFAULT_BRANCH", "main")
DAILY_CONTRIBUTION_LEVELS = (30, 30, 25, 15)
BATCH_SIZE = int(environ.get("BATCH_SIZE", "124"))  # maximum sections in one monthly batch
if BATCH_SIZE < 1:
    raise ValueError("BATCH_SIZE must be positive")


def flag(key, default):
    value = environ.get(key, str(default)).lower()
    if value not in {"1", "true", "yes", "0", "false", "no"}:
        raise ValueError(f"Invalid {key} flag")
    return value in {"1", "true", "yes"}


DRY_RUN = flag("DRY_RUN", True)
RESUME = flag("RESUME", True)
AUTO_PUSH = flag("AUTO_PUSH", False)
PILOT_START = date(2018, 1, 1)
PILOT_END = date(2018, 1, 7)
AUDIT = ROOT / ".audit"
