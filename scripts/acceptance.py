"""Track repository evidence separately from authenticated counts and visitor-visible days."""
from collections import Counter
from datetime import date, datetime
import csv
import io
import subprocess

from scripts import config as cfg
from scripts.checkpoint import load, save, timestamp, write_text
from scripts.contribution_planner import level
from scripts.syllabus import ORIGINAL


def audit_year(year, through, records, head, *, pilot=False, verify_remote=True):
    from scripts.github_verifier import fetch_repo_days, fetch_year, verify_commits
    rows = [r for r in records if r["day"].startswith(str(year) + "-") and r["day"] <= str(through)]
    if not rows:
        raise ValueError(f"No repository commits for {year}")
    expected = {r["sha"]: r["day"] for r in rows}
    location = cfg.AUDIT / ("pilot" if pilot else "years-v2")
    if verify_remote:
        evidence = verify_commits(cfg.GITHUB_USERNAME, cfg.REPOSITORY, expected, cfg.DEFAULT_BRANCH, head)
        if expected.keys() != evidence.keys():
            raise ValueError("Missing remote commit metadata")
        for row in rows:
            for kind in ("author_date", "committer_date"):
                def instant(value):
                    return datetime.fromisoformat(value.replace("Z", "+00:00"))
                if instant(row[kind]) != instant(evidence[row["sha"]][kind]):
                    raise ValueError(f"Remote timestamp mismatch on {row['sha']}")
        save(location / f"{year}-remote.json", evidence)
    else:
        evidence = load(location / f"{year}-remote.json", {})
        if expected.keys() != evidence.keys():
            raise ValueError("Refresh remote metadata before rechecking the calendar")
    actual = fetch_year(cfg.GITHUB_USERNAME, year, through)
    repo_days = fetch_repo_days(cfg.GITHUB_USERNAME, cfg.REPOSITORY, year, through)
    base = load(cfg.AUDIT / "baseline" / f"{year}.json", {})
    for key in actual:
        base.setdefault(key, {"count":ORIGINAL.get(date.fromisoformat(key),0)})
    counts = Counter(r["day"] for r in rows)
    extra = maintenance(head, records)
    result = summarize_window(actual,repo_days,base,counts,extra)
    result.update(checked_at=timestamp(), branch_head=head, remote_commits=len(evidence),
                  through=str(through), first_sha=rows[0]["sha"], last_sha=rows[-1]["sha"])
    save(location / f"{year}.json", result)
    return result


def maintenance(head, records):
    """Account separately for ordinary material published on actual author dates."""
    ledger = {r["sha"] for r in records}
    raw = subprocess.run(["git","log","--format=%H %aI %ae",head,"--"],
                         cwd=cfg.ROOT, text=True, capture_output=True, check=True).stdout
    result = Counter()
    for line in raw.splitlines():
        sha, at, email = line.split(" ", 2)
        if sha not in ledger and email == cfg.GIT_AUTHOR_EMAIL:
            result[at[:10]] += 1
    return result


def summarize_window(actual, repo, base, counts, ordinary):
    """Audit every calendar cell, including the dates taken out of the first edition."""
    result = assess(actual, repo, base, counts)
    errors = {name:[] for name in ("unexpected_repo_dates","unexpected_public_dates",
                                  "lost_baseline_dates","stale_first_edition","missing_maintenance")}
    for key, cell in actual.items():
        expected = counts.get(key,0)
        other = ordinary.get(key,0)
        prior = base.get(key,{}).get("count",0)
        baseline_api = base.get(key,{}).get("api_count",0)
        if not expected:
            result["days"][key] = {**cell, "repo":repo[key], "archive":0,
                                    "before":prior, "credited":False, "displayed":False}
        result["days"][key]["maintenance"] = other
        if repo[key] != expected + other:
            errors["unexpected_repo_dates"].append(key)
        if not expected and not prior and not other and cell["count"]:
            errors["unexpected_public_dates"].append(key)
        if prior and cell["count"] < prior:
            errors["lost_baseline_dates"].append(key)
        if other and (cell["count"] < prior + other + expected
                      or cell["api_count"] < baseline_api + other + expected):
            errors["missing_maintenance"].append(key)
        # The first five months had no earlier contributions in either view.
        if "2018-01-01" <= key <= "2018-05-31" and (
            cell["count"] != prior + expected or cell["api_count"] != baseline_api + expected
            or repo[key] != expected
        ):
            errors["stale_first_edition"].append(key)
    result.update(errors)
    result["days"] = dict(sorted(result["days"].items()))
    palette = Counter(cell["level"] for cell in actual.values())
    result["colors"] = [palette[i] for i in range(5)]
    result["public_active"] = len(actual)-palette[0]
    result["pending"] = sorted(set(result["pending"]).union(*errors.values()))
    return result


def assess(actual, repo, base, counts):
    api, public, pending, cells = [], [], [], {}
    colors = Counter()
    for key in sorted(counts):
        n = counts[key]
        if n != level(date.fromisoformat(key)):
            raise ValueError(f"Incomplete archive on {key}")
        cell, before = actual[key], base.get(key, {})
        # Allow unrelated activity since capture. Compare each source to its own prior value.
        credited = (repo[key] >= n and cell["api_count"] >= before.get("api_count", 0) + n
                    and cell["api_level"] > 0)
        displayed = cell["count"] >= before.get("count", 0) + n and cell["level"] > 0
        if credited:
            api.append(key)
        if displayed:
            public.append(key)
        if not (credited and displayed):
            pending.append(key)
        colors[cell["level"]] += 1
        cells[key] = {**cell, "repo": repo[key], "archive": n,
                      "before": before.get("count"), "credited": credited, "displayed": displayed}
    return dict(verified=len(api), displayed=len(public), pending=pending, days=cells,
                colors=[colors[x] for x in range(5)])


def require_pilot(records):
    from scripts.calendar_generator import dates
    proof = load(cfg.AUDIT / "pilot/2018.json", {})
    expected = [str(d) for d in dates(cfg.PILOT_START, cfg.PILOT_END)]
    n = sum(level(date.fromisoformat(k)) for k in expected)
    valid = (proof.get("pending") == [] and list(proof.get("days", {})) == expected
             and len(records) >= n and proof.get("last_sha") == records[n-1]["sha"]
             and proof.get("first_sha") == records[0]["sha"]
             and proof.get("remote_commits") == n and proof.get("verified") == len(expected)
             and proof.get("displayed") == len(expected)
             and all(proof["days"][k]["repo"] == level(date.fromisoformat(k))
                     and proof["days"][k]["credited"] and proof["days"][k]["displayed"]
                     for k in expected))
    if not valid:
        raise RuntimeError("Verify pilot attribution, repository counts and all seven public cells first")


def export_public(year, result, root=None):
    from scripts.heatmap import render
    root = root or cfg.ROOT / "docs" / "calendar"
    days = result["days"]
    data = io.StringIO()
    writer = csv.writer(data, lineterminator="\n")
    # No viewer-only activity, API counts, or unrelated repository details in the export.
    fields = ("date", "before", "archive", "maintenance", "repo", "count", "level", "credited", "displayed")
    writer.writerow(fields)
    for key, cell in days.items():
        writer.writerow([key, *[cell[f] for f in fields[1:]]])
    write_text(root / f"{year}.csv", data.getvalue())
    write_text(root / f"{year}.svg", render(year, days, f"{year} · GitHub 公开贡献日历"))
