"""Render lessons and compare the exact Git-tracked prefix before appending."""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
import re

from scripts.contribution_planner import course, first_topic, level


@dataclass(frozen=True)
class Section:
    day: date
    part: int
    title: str
    text: str
    path: str
    digest: str

    @property
    def key(self):
        return str(self.day), self.part


def filename(day):
    return day.strftime("notes/%Y/%m.md")


def render(day):
    n = level(day)
    if not n:
        return
    provider = course(day)
    parts = provider.sections(day, n)
    if len(parts) != n:
        raise ValueError(f"Planned {n} sections for {day}, received {len(parts)}")
    intro = ""
    if first_topic(day):
        intro = (f"# {day:%Y-%m} · {provider.topic(day)}\n\n"
                 "[返回目录](../../README.md) · [回顾性归档说明](../../docs/DECISIONS.md)\n\n"
                 "日期为主题日，实际整理时间见各次提交的 Committer Date。\n\n")
    for i, (title, body) in enumerate(parts, 1):
        title, body = title.strip(), body.strip()
        if not title or "\n" in title or len(title) > 140:
            raise ValueError(f"Invalid section title {day} #{i}")
        if len(body) < 24 or body.count("```") % 2 or "\x00" in body:
            raise ValueError(f"Empty or malformed section {day} #{i}")
        heading = f"## {day}\n\n" if i == 1 else ""
        text = (intro if intro and i == 1 else "\n") + heading + f"### {title}\n\n{body}\n"
        normalized = re.sub(r"\s+", " ", body)
        yield Section(day, i, title, text, filename(day), sha256(normalized.encode()).hexdigest())


def materialize(batch):
    """Build a complete batch in memory before allowing a single write."""
    output, seen = [], set()
    for day in batch:
        for section in render(day):
            if section.digest in seen:
                raise ValueError(f"Duplicate section {section.key}")
            seen.add(section.digest)
            output.append(section)
    return output


def check_prefix(root: Path, records, groups, pending_write=None):
    """Refuse unexpected or missing changes, including edits to the archived text."""
    rendered, committed, seen, offset = {}, set(), set(), 0
    for group in groups:
        for item in group:
            if item.digest in seen:
                raise ValueError(f"Repeated archived body at {item.key}")
            seen.add(item.digest)
            if offset >= len(records):
                continue
            record = records[offset]
            if (record["day"], record["part"], record["path"]) != (*item.key, item.path):
                raise ValueError(f"Unexpected record {record['sha']} at {item.key}")
            offset += 1
            rendered[item.path] = rendered.get(item.path, "") + item.text
            if item.part == level(item.day):
                committed.add(str(item.day))
    if offset != len(records):
        raise ValueError("Archive is ahead of the requested interval or has conflicting records")
    for path, text in rendered.items():
        file = root / path
        if (file.is_symlink() or not file.is_file() or
                file.read_bytes() != text.encode() and not (pending_write and pending_write(path, text))):
            raise ValueError(f"Archived file differs from its recorded content: {path}")
    return rendered, committed
