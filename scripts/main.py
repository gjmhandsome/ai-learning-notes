#!/usr/bin/env python3
"""Preview, archive or recheck the learning notebook. Default is a dry run."""
import argparse
import os
import sys
from datetime import date
from pathlib import Path

if sys.version_info < (3, 9):
    system = "/usr/bin/python3"
    if sys.platform == "darwin" and Path(system).exists() and not os.path.samefile(sys.executable, system):
        os.execv(system, [system, str(Path(__file__).resolve()), *sys.argv[1:]])
    raise SystemExit("Use Python 3.9 or newer")
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collections import Counter
from scripts import config as cfg
from scripts.acceptance import audit_year, export_public, require_pilot
from scripts.calendar_generator import dates, monthly
from scripts.checkpoint import STATUS, initial, load, save, single_writer, timestamp, update, write_text
from scripts.contribution_planner import active, level
from scripts.workbook import materialize, check_prefix


def archiver():
    from scripts.git_archiver import Archiver
    return Archiver(cfg.ROOT, cfg.GITHUB_USERNAME, cfg.GIT_AUTHOR_NAME,
                    cfg.GIT_AUTHOR_EMAIL, cfg.REPOSITORY, cfg.DEFAULT_BRANCH)


def preview(start, end, *, contents=False, export=False):
    """No Git or network actions. Explicit export only writes to the ignored preview area."""
    stats, seen, years = {}, set(), {}
    for name, batch in monthly(start, end):
        selected = active(batch)
        counts = Counter(level(d) for d in selected)
        total = sum(k * v for k, v in counts.items())
        if contents:
            rows = materialize(batch)
            for item in rows:
                if item.digest in seen:
                    raise ValueError(f"Duplicate content {item.key}")
                seen.add(item.digest)
            if export and rows:
                write_text(cfg.AUDIT / "preview" / rows[0].path, "".join(x.text for x in rows))
        year = batch[0].year
        data = years.setdefault(year, {})
        data.update({str(d): {"count": level(d), "level": level(d)} for d in batch})
        stats[name] = {"days": len(selected), "calendar_days":len(batch), "sections": total, "levels": [counts[i] for i in range(1,5)]}
    for year, cells in years.items():
        denominations = Counter(v["count"] for v in cells.values())
        print(year, "archive days", len(cells)-denominations[0], "sections", sum(i*n for i,n in denominations.items()),
              "planned levels", [denominations[i] for i in range(1,5)])
        if export:
            from scripts.heatmap import render
            write_text(cfg.AUDIT / f"preview/{year}.svg", render(year, cells, f"{year} · 小节数量计划"))
    if export:
        save(cfg.AUDIT / "preview/plan.json", stats)
    return stats


def _verified_dates(records):
    keys = set(r["day"] for r in records)
    api, visible, anomalies = set(), set(), set()
    # A later annual check supersedes provisional pilot observations.
    for year in sorted(set(k[:4] for k in keys)):
        proof = load(cfg.AUDIT / f"years-v2/{year}.json") or {}
        if year == "2018" and not proof:
            proof = load(cfg.AUDIT / "pilot/2018.json", {})
        anomalies.update(proof.get("pending",[]))
        for k, cell in proof.get("days", {}).items():
            if k in keys and cell["credited"]:
                api.add(k)
            if k in keys and cell["displayed"]:
                visible.add(k)
    return api, visible, anomalies


def sync(state, records, complete, *, pushed=None, **changes):
    api, visible, anomalies = _verified_dates(records)
    all_days = len(active(dates(cfg.START_DATE,cfg.END_DATE)))
    if pushed is not None:
        state["pushed_archive_commits"] = pushed
    update(state, start_date=str(cfg.START_DATE), end_date=str(cfg.END_DATE),
           target_archive_days=all_days, last_completed_date=max(complete, default=None), completed_days=len(complete),
           remaining_days=all_days - len(complete), archive_commits=len(records),
           github_verified_days=len(complete & api), public_display_days_verified=len(complete & visible),
           pending_dates=sorted((complete - (api & visible)) | anomalies), **changes)


def _audit(state, records, complete, head, through, *, pilot=False, refresh=True):
    year = through.year
    update(state, stage="pilot_verification" if pilot else "annual_verification",
           next_action=f"Check GitHub through {through}")
    result = audit_year(year, through, records, head, pilot=pilot, verify_remote=refresh)
    if not pilot:
        export_public(year, result)
    if not pilot:
        for month,info in state["monthly"].items():
            if month.startswith(str(year)+"-") and info["through"] <= str(through):
                info["pushed_through"] = info["through"]
                info.setdefault("remote_sha", head)
                info["verified_archive_days"] = sum(
                    key.startswith(month) and c["credited"] and c["displayed"] and key not in result["pending"]
                    for key,c in result["days"].items())
    waiting = len(result["pending"])
    stage = ("pilot_pending" if waiting else "pilot_verified") if pilot else (
        "calendar_pending" if waiting else "year_verified")
    action = "Recheck open calendar dates" if waiting else "Continue with the next unarchived date"
    sync(state, records, complete, stage=stage, failed_tasks=[],
         last_successful_checkpoint=f"{stage} {through} {head}", next_action=action)
    print(f"{through} remote={result['remote_commits']} credited={result['verified']} "
          f"displayed={result['displayed']} active={result['public_active']} levels={result['colors'][1:]} pending={waiting}", flush=True)
    return not waiting


def _remote_count(records, remote):
    """Identify the published prefix without trusting an editable checkpoint."""
    import subprocess
    if not remote or not records:
        return 0
    for i in range(len(records) - 1, -1, -1):
        if records[i]["sha"] == remote:
            return i + 1
    # Ordinary documentation commits may occur between archive batches.
    history = subprocess.run(["git", "rev-list", remote], cwd=cfg.ROOT,
                             text=True, capture_output=True, check=True).stdout.splitlines()
    shas = set(history)
    return sum(r["sha"] in shas for r in records)


def _prefix(records, until, pending_write=None):
    if not records:
        return {}, set()
    last = date.fromisoformat(records[-1]["day"])
    if last > until:
        raise ValueError(f"History already extends to {last}. Use verify or a later cutoff.")
    return check_prefix(cfg.ROOT, records, (materialize(batch) for _, batch in monthly(cfg.START_DATE, last)),
                        pending_write=pending_write)


def execute(mode, until, push, refresh=True):
    pilot = mode in ("pilot", "verify-pilot")
    verify_only = mode in ("verify", "verify-pilot")
    if cfg.START_DATE != cfg.PILOT_START:
        raise ValueError("This repository's contiguous history must start at 2018-01-01")
    if pilot and cfg.END_DATE < cfg.PILOT_END:
        raise ValueError("The configuration excludes part of the pilot")
    state = load(STATUS) or initial()
    git = archiver()
    git.verify_identity()
    records = git.inspect()
    if not verify_only and not cfg.RESUME and records:
        raise ValueError("Archive exists and RESUME is disabled")
    if mode == "monthly":
        require_pilot(records)
    if push:
        git.verify_github()
    remote = git.remote_head() if push or verify_only else ""
    published = _remote_count(records, remote) if push or verify_only else min(state.get("pushed_archive_commits",0),len(records))
    rendered, complete = _prefix(records, cfg.END_DATE if verify_only or pilot else until,
                                 None if verify_only else git.pending_write)
    sync(state, records, complete, pushed=published)
    if verify_only:
        if published != len(records):
            raise ValueError("Cannot validate unpublished archive commits")
        if pilot:
            return _audit(state, records, complete, remote, cfg.PILOT_END, pilot=True, refresh=refresh)
        if any(str(d) not in complete for d in active(dates(cfg.START_DATE,until))):
            raise ValueError("The requested cutoff has not been archived")
        return _audit(state, records, complete, remote, until, refresh=refresh)
    if pilot and records and records[-1]["day"] > str(cfg.PILOT_END):
        require_pilot(records)
        print("The verified pilot is already included in a longer archive.")
        return True
    done = {(r["day"], r["part"]) for r in records}
    update(state, stage="pilot_archive" if pilot else "monthly_archive",
           failed_tasks=[], next_action="Finish and validate the current batch")
    for month, calendar_days in monthly(cfg.START_DATE, until):
        batch = active(calendar_days)
        if not batch:
            continue
        first, end = batch[0], batch[-1]
        cutoff = calendar_days[-1]
        info = state["monthly"].get(month, {})
        if str(end) in complete and (not push or info.get("pushed_through", "") >= str(end)
                                     and published >= info.get("cumulative_archive_commits", len(records))):
            continue
        # A dropped checkpoint never justifies replaying work already accepted by Git.
        if records and records[-1]["day"] > str(end):
            continue
        group = materialize(batch)
        entries = [i for i in group if i.key not in done]
        if len(entries) > cfg.BATCH_SIZE:
            raise ValueError(f"Increase BATCH_SIZE to cover the intact month of {month}")
        update(state, current_year=first.year, current_month=first.month,
               stage="pilot_archive" if pilot else "monthly_archive")
        available = {k: v for k, v in rendered.items() if k == group[0].path}
        for item in entries:
            before = available.get(item.path, "")
            after = before + item.text
            sha = git.archive(item.day, item.part, item.title, item.path, before, after)
            available[item.path] = after
            done.add(item.key)
            records.append(dict(sha=sha, day=str(item.day), part=item.part, path=item.path))
            if item.part == level(item.day):
                complete.add(str(item.day))
        rendered.update(available)
        if not all(str(day) in complete for day in batch):
            raise ValueError(f"Missing days after writing {month}")
        expected = "".join(i.text for i in group)
        if (cfg.ROOT / group[0].path).read_bytes() != expected.encode():
            raise ValueError(f"Unexpected archive text in {month}")
        if not all(item.key in done for item in group):
            raise ValueError(f"Missing sections after writing {month}")
        state["monthly"][month] = dict(days=len(batch), calendar_through=str(cutoff), archive_commits=len(group),
                                        through=str(end), cumulative_archive_commits=len(records),
                                        last_sha=records[-1]["sha"])
        sync(state, records, complete, stage="local_batch_verified", next_action="Confirm remote branch")
        if push:
            remote = git.push()
            published = len(records)
            state["monthly"][month].update(remote_sha=remote, pushed_through=str(end))
            sync(state, records, complete, pushed=published, stage="batch_pushed",
                 last_successful_checkpoint=f"{end} {remote}", next_action="Verify contributions on GitHub")
        print(f"{month} days={len(batch)} sections={len(group)} new={len(entries)} "
              f"pushed={published} head={remote[:10] if push else 'local'}", flush=True)
        if push and not pilot and (cutoff.month == 12 and cutoff.day == 31 or cutoff == until):
            records = git.inspect()
            _audit(state, records, complete, remote, cutoff)
    if pilot and push:
        return _audit(state, git.inspect(), complete, remote, cfg.PILOT_END, pilot=True)
    if push and not pilot and all(str(d) in complete for d in active(dates(cfg.START_DATE,until))):
        pending = state["pending_dates"]
        sync(state, records, complete, stage="calendar_pending" if pending else "range_verified",
             next_action="Recheck pending dates" if pending else (
                 "Continue with the next selected month" if until < cfg.END_DATE else
                 "Check the final public profile and publish the report"))
        return not pending
    return True


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["plan","preview","pilot","monthly","verify-pilot","verify"])
    parser.add_argument("--through", type=date.fromisoformat, default=cfg.END_DATE)
    parser.add_argument("--export", action="store_true", help="Save preview under .audit/")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--apply", action="store_true", help="Authorize archive writes")
    actions.add_argument("--dry-run", action="store_true", help="Never write to Git")
    parser.add_argument("--push", action="store_true", help="Push after validation")
    parser.add_argument("--calendar-only", action="store_true", help="Reuse previously verified remote SHAs")
    args = parser.parse_args(argv)
    until = cfg.PILOT_END if args.mode in ("pilot", "verify-pilot") else args.through
    if not cfg.START_DATE <= until <= cfg.END_DATE:
        parser.error("Cutoff outside the permitted interval")
    if args.mode in ("plan","preview") or args.dry_run or (
            args.mode in ("pilot","monthly") and cfg.DRY_RUN and not args.apply):
        preview(cfg.START_DATE, until, contents=args.mode != "plan", export=args.export)
        return 0
    with single_writer():
        try:
            complete = execute(args.mode, until, args.push or cfg.AUTO_PUSH, not args.calendar_only)
        except (Exception, KeyboardInterrupt) as exc:
            state = load(STATUS, initial())
            # Deliberately avoid saving subprocess output and potential authentication details.
            issue = dict(stage=state["stage"], error=type(exc).__name__, time=timestamp())
            update(state, failed_tasks=[issue], next_action="Inspect the reported error and resume from Git history")
            raise
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(cli())
