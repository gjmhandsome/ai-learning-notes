"""Keep every exercise from the first edition, including unselected topic days."""
from collections import Counter
import re

from scripts import config
from scripts.calendar_generator import monthly
from scripts.checkpoint import write_text
from scripts.contribution_planner import course, level
from scripts.lessons.course import units
from scripts.workbook import materialize


def practice(batch):
    module = course(batch[0])
    title = module.topic(batch[0])
    entries = []
    for day in batch:
        if not level(day):
            for name, text in module.sections(day, units(day)):
                entries.append(f"### {name}\n\n{text.strip()}\n")
    intro = (f"# {batch[0]:%Y-%m} · {title} · 补充练习\n\n"
             f"[同月讲义](../2018/{batch[0]:%m}.md) · [目录](../../README.md)\n\n"
             "初版讲义中的这些例题保留在补充册中。它们不再单独分配历史主题日。\n")
    return intro + "\n" + "\n".join(entries)


def section_bodies(text):
    return Counter(s.strip() for s in re.findall(r"^### (.*?)(?=^## |^### |\Z)",text,re.M|re.S))


def verify_original(batch, original, bonus):
    regular = "".join(r.text for r in materialize(batch))
    if section_bodies(original) != section_bodies(regular) + section_bodies(bonus):
        raise ValueError("An exercise from the first edition was lost or changed")


def generate(root=config.ROOT):
    from datetime import date
    for name, batch in monthly(config.PILOT_START, date(2018,5,31)):
        text = practice(batch)
        output = root / "notes/practice" / f"{name}.md"
        if output.exists() and output.read_text(encoding="utf-8") != text:
            raise ValueError(f"Local changes to {output}")
        if not output.exists():
            write_text(output,text)


if __name__ == "__main__":
    generate()
