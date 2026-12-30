"""Offline checks for generated lessons and their exact Markdown on disk.

Run as 'python3 -m scripts.quality --start YYYY-MM-DD --end YYYY-MM-DD'.
Add --check-files to compare the selected days in notes/YYYY/MM.md,
and --check-history to validate the file at every archived Git revision.
Use --run-examples only for trusted generator code. It executes the Python
extracted from the generator, never code read from Markdown on disk. A fresh
interpreter per month limits state sharing, but is not a security sandbox.
"""
import argparse
import ast
from collections import Counter
from datetime import date
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from scripts import config
from scripts.calendar_generator import monthly
from scripts.syllabus import selected_month
from scripts.workbook import materialize

_FENCE = re.compile(r"^```([a-zA-Z0-9_+-]*)[ \t]*\n(.*?)^```[ \t]*(?:\n|\Z)", re.M | re.S)
_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")

# Review hints based on publication or release dates. These checks cannot
# establish whether a historical description is correct in context.
MILESTONES = {
    "BERT": ("2018-10-11", "https://arxiv.org/abs/1810.04805"),
    "GPT-2": ("2019-02-14", "https://openai.com/index/better-language-models/"),
    "RAG": ("2020-05-22", "https://arxiv.org/abs/2005.11401"),
    "GPT-3": ("2020-05-28", "https://arxiv.org/abs/2005.14165"),
    "DDPM": ("2020-06-19", "https://arxiv.org/abs/2006.11239"),
    "CLIP": ("2021-01-05", "https://openai.com/index/clip/"),
    "LoRA": ("2021-06-17", "https://arxiv.org/abs/2106.09685"),
    "Stable Diffusion": ("2022-08-22", "https://stability.ai/news-updates/stable-diffusion-public-release"),
    "ChatGPT": ("2022-11-30", "https://openai.com/index/chatgpt/"),
    "GPT-4": ("2023-03-14", "https://openai.com/index/gpt-4-research/"),
    "LangGraph": ("2024-01-17", "https://www.langchain.com/blog/langgraph"),
    "MCP": ("2024-11-25", "https://www.anthropic.com/news/model-context-protocol"),
    "Model Context Protocol": ("2024-11-25", "https://www.anthropic.com/news/model-context-protocol"),
}
_TERMS = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, MILESTONES)) + r")(?![A-Za-z0-9])")


def check_file(root, rows):
    """Compare a run of scheduled days within one month, including its first heading."""
    if not rows:
        return
    root = Path(root).resolve()
    path = root / rows[0].path
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Missing or indirect note file {rows[0].path}")
    data = path.read_bytes().decode("utf-8")
    for day in sorted({r.day for r in rows}):
        if data.count(f"\n## {day}\n") != 1:
            raise ValueError(f"Missing or repeated date heading {day}")
    first, last = rows[0].day, rows[-1].day
    plan = selected_month(first.year, first.month)
    start = 0 if first == min(plan) else data.index(f"\n## {first}\n")
    after = next((d for d in plan if d > last), None)
    stop = data.find(f"\n## {after}\n", start) if after else -1
    actual = data[start:stop if stop >= 0 else None]
    if actual != "".join(row.text for row in rows):
        raise ValueError(f"Note text differs from generated content for {first} through {last}")


def _compare_history(root, selected, records):
    """Check GitHub's SHA-1 Git object IDs without writing or checking out objects."""
    if len(selected) != len(records):
        raise ValueError(f"Found {len(records)} archive commits for {len(selected)} sections")
    if not selected:
        return
    previous_path = None
    queries, expected = [], []
    for row, record in zip(selected, records):
        if (record["day"], record["part"], record["path"], record["title"]) != (
            str(row.day), row.part, row.path, row.title
        ):
            raise ValueError(f"Git section order, path or title mismatch at {row.day}/{row.part}")
        if previous_path != row.path:
            # At most one partial first month. Each new file starts from its
            # own first scheduled lesson, which can be any day of the month.
            earlier = [d for d in selected_month(row.day.year, row.day.month) if d < row.day]
            prefix = b"".join(item.text.encode() for item in materialize(earlier)) if earlier else b""
            previous_path = row.path
        prefix += row.text.encode("utf-8")
        header = f"blob {len(prefix)}\0".encode("ascii")
        oid = sha1(header + prefix, usedforsecurity=False).hexdigest()
        queries.append(f"{record['sha']}:{row.path}\n")
        expected.append(f"{oid} blob {len(prefix)}")
    actual = subprocess.run(
        ["git", "--no-optional-locks", "--no-replace-objects", "cat-file", "--batch-check"],
        cwd=root, input="".join(queries), text=True, capture_output=True, check=True, timeout=90,
    ).stdout.splitlines()
    if len(actual) != len(expected):
        raise ValueError("Incomplete Git object check")
    for row, got, wanted in zip(selected, actual, expected):
        if got != wanted:
            raise ValueError(f"Git note content mismatch at {row.day}/{row.part}")


def _history(root, start, end, selected):
    from scripts.git_archiver import Archiver
    ledger = Archiver(root, config.GITHUB_USERNAME, config.GIT_AUTHOR_NAME,
                      config.GIT_AUTHOR_EMAIL, config.REPOSITORY, config.DEFAULT_BRANCH)
    records = [r for r in ledger.inspect() if str(start) <= r["day"] <= str(end)]
    _compare_history(root, selected, records)


# Record successful assertion executions separately from static assert counts.
# Fresh globals for each block catch accidental dependencies on prior examples.
_WORKER = """
import ast, contextlib, io, json, sys

class CountChecks(ast.NodeTransformer):
    def visit_Assert(self, node):
        tick = ast.parse('__quality_tick__()').body[0]
        return [node, ast.copy_location(tick, node)]

executed = 0
def tick():
    global executed
    executed += 1

for label, source in json.load(sys.stdin):
    env = {'__name__': '__main__', '__quality_tick__': tick}
    tree = CountChecks().visit(ast.parse(source, filename=label))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        exec(compile(tree, label, 'exec', optimize=0), env)
print(executed)
"""


def _run(examples):
    if not examples:
        return 0
    with tempfile.TemporaryDirectory() as work:
        process = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", _WORKER],
            input=json.dumps(examples), capture_output=True, text=True, timeout=45,
            cwd=work, env={"LC_ALL": "C", "TZ": "Asia/Shanghai"},
        )
    if process.returncode or not process.stdout.strip().isdecimal():
        raise ValueError(f"Example check failed in {examples[0][0][:7]}\n{process.stderr[-800:]}")
    return int(process.stdout)


def _fingerprint(text):
    return sha256(text.encode("utf-8")).digest()


def _python(source, label):
    tree = ast.parse(source, filename=label)
    compile(tree, label, "exec", optimize=0)
    if not tree.body:
        raise ValueError(f"Empty Python example at {label}")
    checks = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
    exact = _fingerprint(ast.dump(tree))
    for item in ast.walk(tree):
        if isinstance(item, ast.Constant):
            item.value = type(item.value).__name__
    return checks, exact, _fingerprint(ast.dump(tree))


def audit(start, end, *, check_files=False, check_history=False, run_examples=False, root=config.ROOT):
    """Return aggregate measurements. Similar structures are review hints."""
    counts = Counter()
    bodies, titles, code, shapes, numeric = {}, set(), set(), Counter(), {}
    flags, samples = Counter(), []
    revisions = []

    def review(reason, label):
        flags[reason] += 1
        if len(samples) < 12:
            samples.append(f"{reason} {label}")

    for _, batch in monthly(start, end):
        plan = selected_month(batch[0].year, batch[0].month)
        scheduled = [day for day in batch if day in plan]
        counts["months"] += 1
        if not scheduled:
            continue
        rows = materialize(scheduled)
        expected = [(day, part) for day in scheduled for part in range(1, plan[day] + 1)]
        if [(r.day, r.part) for r in rows] != expected:
            raise ValueError(f"Missing or unscheduled sections in {scheduled[0]:%Y-%m}")
        if check_history:
            revisions.extend(rows)
        if check_files:
            check_file(root, rows)
            counts["files_checked"] += 1
        counts.update(days=len(scheduled), sections=len(rows))
        examples = []
        for row in rows:
            label = f"{row.day}/{row.part}"
            body = row.text.split(f"### {row.title}\n\n", 1)[1].strip()
            titles.add(row.title)
            if row.digest in bodies:
                raise ValueError(f"Duplicate section bodies at {bodies[row.digest]} and {label}")
            bodies[row.digest] = label
            key = _fingerprint(_NUMBER.sub("#", " ".join(body.split())))
            if key in numeric:
                review("number_only_variation", f"{numeric[key]} and {label}")
            else:
                numeric[key] = label
            prose = _FENCE.sub("", body).strip()
            if len(re.sub(r"\s", "", prose)) < 16:
                review("short_explanation", label)
            for term in sorted(set(_TERMS.findall(row.title + " " + prose))):
                if str(row.day) < MILESTONES[term][0]:
                    review("timeline", f"{label} {term}")
            blocks = _FENCE.findall(body)
            if len(blocks) * 2 != body.count("```"):
                raise ValueError(f"Unrecognized Markdown code fence at {label}")
            for index, (lang, source) in enumerate(blocks, 1):
                if lang.lower() not in {"python", "py", "python3"}:
                    counts["other_blocks"] += 1
                    continue
                name = f"{label} block {index}"
                assertions, exact, shape = _python(source, name)
                code.add(exact)
                shapes[shape] += 1
                counts.update(python_blocks=1, assertions=assertions)
                if run_examples:
                    examples.append((name, source))
        if run_examples:
            counts["assertions_passed"] += _run(examples)
            counts["examples_run"] += len(examples)
    if check_history and revisions:
        _history(root, start, end, revisions)
    return {
        "start": str(start), "end": str(end), "history_checked": len(revisions),
        **{k: counts[k] for k in ("months", "days", "sections", "files_checked", "python_blocks",
                                   "other_blocks", "assertions", "examples_run", "assertions_passed")},
        "unique_bodies": len(bodies), "unique_titles": len(titles), "unique_python": len(code),
        "python_shapes": len(shapes), "largest_shape_group": max(shapes.values(), default=0),
        "review": dict(flags), "samples": samples,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=config.START_DATE)
    parser.add_argument("--end", "--through", type=date.fromisoformat, default=config.END_DATE)
    parser.add_argument("--check-files", action="store_true", help="Compare existing notes to the generated range")
    parser.add_argument("--check-history", action="store_true", help="Compare each Git revision with its generated prefix")
    parser.add_argument("--run-examples", action="store_true", help="Execute trusted generated Python examples")
    args = parser.parse_args(argv)
    result = audit(args.start, args.end, check_files=args.check_files, check_history=args.check_history,
                   run_examples=args.run_examples)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
