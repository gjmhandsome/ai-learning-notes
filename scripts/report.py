"""Read-only GitHub recheck of the finished edition. Only writes under .audit/.

Run python3 -m scripts.report after the monthly batches. The default verifies
the saved public CSV files offline. --live collects fresh GitHub evidence for
the entire edition. Git objects are immutable, so previously checked authors
may be reused for the same IDs. --full-history reads all GitHub history pages.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime
from io import StringIO
import subprocess

from scripts import config as cfg
from scripts.acceptance import export_public, summarize_window
from scripts.calendar_generator import dates
from scripts.checkpoint import load, save, single_writer, timestamp, write_text
from scripts.contribution_planner import level
from scripts.github_verifier import fetch_repo_days, fetch_years, verify_commits
from scripts.syllabus import ORIGINAL, PUBLIC_BUDGET


def aggregate(period, cells, pending=()):
    """Keep public contribution events separate from repository commit counts."""
    colors = Counter()
    totals = Counter()
    for key, cell in cells.items():
        day = date.fromisoformat(key)
        n = level(day)
        if n != cell["archive"] or ORIGINAL.get(day, 0) != cell["before"]:
            raise ValueError(f"Plan or original activity mismatch on {key}")
        if (type(cell["level"]) is not int or not 0 <= cell["level"] <= 4
                or bool(cell["level"]) != bool(cell["count"])
                or any(type(cell[k]) is not int or cell[k] < 0
                       for k in ("before", "archive", "maintenance", "repo", "count"))):
            raise ValueError(f"Invalid observation on {key}")
        if not n and (cell["credited"] or cell["displayed"]):
            raise ValueError(f"Unexpected archive attribution on {key}")
        colors[cell["level"]] += 1
        target = bool(n or cell["before"])
        totals.update(target=target, prior=bool(cell["before"]), local=bool(n),
                      credited=bool(cell["credited"]), displayed=bool(cell["displayed"]),
                      missing=bool(target and not cell["count"]), archive_commits=n,
                      maintenance=cell["maintenance"], repository_commits=cell["repo"],
                      public_events=cell["count"])
        if (cell["repo"] != n + cell["maintenance"]
                or cell["count"] < cell["before"] + n + cell["maintenance"]
                or bool(cell["count"]) != target
                or n and not (cell["credited"] and cell["displayed"]) or key in pending):
            totals["pending"] += 1
    total = len(cells)
    public = total - colors[0]
    return dict(period=period, calendar=total, target=totals["target"], prior=totals["prior"],
                local=totals["local"], credited=totals["credited"], displayed=totals["displayed"],
                public=public, missing=totals["missing"], blank=colors[0],
                archive_commits=totals["archive_commits"], maintenance=totals["maintenance"],
                repository_commits=totals["repository_commits"], public_events=totals["public_events"],
                coverage=f"{public/total:.2%}", **{f"L{k}": colors[k] for k in range(1, 5)},
                pending=totals["pending"])


def tables(results, end):
    years, months = [], []
    for year, budget in PUBLIC_BUDGET.items():
        days = results[year]["days"]
        intended = list(map(str, dates(date(year, 1, 1), min(date(year, 12, 31), end))))
        if sorted(days) != intended:
            raise ValueError(f"Missing or unexpected calendar dates in {year}")
        pending = set(results[year].get("pending", []))
        annual = aggregate(str(year), days, pending)
        bounds = (0.45, 0.60) if year < 2022 else (0.20, 0.40)
        if not bounds[0] <= annual["target"]/len(days) <= bounds[1]:
            raise ValueError(f"Coverage target outside agreed range in {year}")
        years.append(annual)
        for m, target in enumerate(budget, 1):
            period = f"{year}-{m:02d}"
            rows = {k: v for k, v in days.items() if k.startswith(period)}
            summary = aggregate(period, rows, pending)
            if target != summary["target"] or not summary["local"]:
                raise ValueError(f"Missing archive or wrong budget for {period}")
            months.append(summary)
    return years, months


def _csv(rows):
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return data.getvalue()


def saved(folder, year):
    days = {}
    with (folder / f"{year}.csv").open(encoding="utf-8", newline="") as stream:
        for raw in csv.DictReader(stream):
            key = raw.pop("date")
            if key in days:
                raise ValueError(f"Duplicate public date {key}")
            flags = {f: {"True": True, "False": False}[raw.pop(f)] for f in ("credited", "displayed")}
            days[key] = {**{k: int(v) for k, v in raw.items()}, **flags}
    return {"days": days}


def _git(*args):
    return subprocess.run(["git", "--no-optional-locks", "--no-replace-objects", *args],
                          cwd=cfg.ROOT, check=True, capture_output=True, text=True).stdout.strip()


def check_history(records, head, full):
    """Verify authorship and both timestamps for archive and ordinary changes."""
    log = _git("log", "--reverse", "--format=%H%x09%P%x09%T%x09%aI%x09%cI%x09%ae%x09%ce", head, "--")
    local, prior, tree = {}, "", ""
    for line in log.splitlines():
        sha, parents, current, authored, committed, author, committer = line.split("\t")
        if (parents != prior or tree == current or author != cfg.GIT_AUTHOR_EMAIL
                or committer != cfg.GIT_AUTHOR_EMAIL):
            raise ValueError(f"Non-linear history, empty change or unexpected identity on {sha}")
        local[sha] = dict(author_date=authored, committer_date=committed)
        prior, tree = sha, current
    archive = {r["sha"] for r in records}
    if not archive <= local.keys() or prior != head:
        raise ValueError("Archive history changed during inspection")
    known = {}
    if not full:
        for y in PUBLIC_BUDGET:
            known.update(load(cfg.AUDIT / f"years-v2/{y}-remote.json", {}))
        known.update(load(cfg.AUDIT / "delivery/commits.json", {}))
    requested = {s: v["author_date"][:10] for s, v in local.items() if s not in known or s == head}
    known.update(verify_commits(cfg.GITHUB_USERNAME, cfg.REPOSITORY, requested, cfg.DEFAULT_BRANCH, head))
    ordinary = Counter()
    for sha, meta in local.items():
        for field in ("author_date", "committer_date"):
            if datetime.fromisoformat(meta[field]) != datetime.fromisoformat(known[sha][field].replace("Z", "+00:00")):
                raise ValueError(f"Timestamp mismatch on {sha}")
        if sha not in archive:
            if meta["author_date"] != meta["committer_date"]:
                raise ValueError(f"Unexpected maintenance timestamp on {sha}")
            ordinary[meta["author_date"][:10]] += 1
    save(cfg.AUDIT / "delivery/commits.json", {s: known[s] for s in local})
    return ordinary


def live(end, full):
    from scripts.main import archiver
    from scripts.quality import audit
    from scripts.heatmap import render
    ledger = archiver()
    head = _git("rev-parse", "HEAD")
    ledger.verify_identity()
    entries = ledger.inspect()
    windows = {y: min(date(y, 12, 31), end) for y in PUBLIC_BUDGET}
    # The branch remains read-only. Limit concurrent requests and validate the
    # same immutable Git tip at the beginning and end of this observation.
    with ThreadPoolExecutor(max_workers=4) as workers:
        history = workers.submit(check_history, entries, head, full)
        calendar = workers.submit(fetch_years, cfg.GITHUB_USERNAME, windows)
        repos = {y: workers.submit(fetch_repo_days, cfg.GITHUB_USERNAME, cfg.REPOSITORY, y, limit)
                 for y, limit in windows.items()}
        quality = audit(cfg.PILOT_START, end, check_files=True, check_history=True)
        actual, ordinary = calendar.result(), history.result()
    results = {}
    for y in windows:
        repo = repos[y].result()
        base = load(cfg.AUDIT / f"baseline/{y}.json", {})
        for key in actual[y]:
            base.setdefault(key, {"count": ORIGINAL.get(date.fromisoformat(key), 0)})
        counts = Counter(r["day"] for r in entries if r["day"].startswith(str(y)))
        results[y] = summarize_window(actual[y], repo, base, counts, ordinary)
    if _git("rev-parse", "HEAD") != head or ledger.remote_head() != head:
        raise ValueError("Remote or local main moved during audit")
    years, months = tables(results, end)
    folder = cfg.AUDIT / "delivery"
    save(folder / "evidence.json", results)
    for y, result in results.items():
        export_public(y, result, folder)
        plan = {k: dict(count=v["archive"], level=v["archive"]) for k, v in result["days"].items()}
        write_text(folder / f"plan/{y}.svg", render(y, plan, f"{y} · 归档小节计划"))
    for name, rows in (("annual", years), ("monthly", months)):
        write_text(folder / f"{name}.csv", _csv(rows))
    save(folder / "summary.json", dict(head=head, checked_at=timestamp(), through=str(end),
                                      quality=quality, years=years, months=months))
    return years, months


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Read GitHub and export only to .audit/delivery")
    parser.add_argument("--full-history", action="store_true", help="Recheck every SHA on GitHub")
    args = parser.parse_args()
    end = date.fromisoformat(load(cfg.ROOT / "progress.json")["end_date"])
    if args.live:
        with single_writer():
            years, months = live(end, args.full_history)
    else:
        if args.full_history:
            parser.error("--full-history requires --live")
        folder = cfg.ROOT / "docs/calendar"
        years, months = tables({y: saved(folder, y) for y in PUBLIC_BUDGET}, end)
        for name, rows in (("annual", years), ("monthly", months)):
            if (folder / f"{name}.csv").read_text(encoding="utf-8") != _csv(rows):
                raise ValueError(f"Published {name} summary does not match daily figures")
    print(_csv(years), end="")
    four = sum(all(row[f"L{i}"] for i in range(1, 5)) for row in months)
    print(f"Four public levels in {four} of {len(months)} months")
    return 3 if any(row["pending"] for row in years) else 0


if __name__ == "__main__":
    raise SystemExit(main())
