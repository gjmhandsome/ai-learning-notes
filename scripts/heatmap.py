"""Small standalone annual SVGs, with explicit observed or planned levels."""
from collections import Counter
from datetime import date
from html import escape

# Levels are input data. A contribution count alone cannot establish a GitHub color.
PALETTE = ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39")


def render(year: int, days: dict, title: str) -> str:
    """Return an annual grid. Leave dates outside the supplied range unpainted."""
    first = date(year, 1, 1)
    offset = (first.weekday() + 1) % 7  # GitHub puts Sunday in row zero.
    left, top, step = 58, 79, 16

    def position(day):
        week, weekday = divmod((day - first).days + offset, 7)
        return left + week * step, top + weekday * step

    if not days:
        raise ValueError("A heatmap needs at least one observation")
    colors, total, cells = Counter(), 0, []
    for key, data in sorted(days.items()):
        day = date.fromisoformat(key)
        count, level = data["count"], data["level"]
        if (day.year != year or key != day.isoformat() or type(level) is not int or not 0 <= level <= 4
                or type(count) is not int or count < 0 or bool(count) != bool(level)):
            raise ValueError(f"Invalid heatmap observation on {key}")
        x, y = position(day)
        colors[level] += 1
        total += count
        cells.append(
            f'<rect x="{x}" y="{y}" width="13" height="13" rx="3" fill="{PALETTE[level]}" '
            f'data-date="{key}" data-level="{level}" data-count="{count}">'
            f'<title>{key} · {count} 次 · L{level}</title></rect>'
        )
    active = len(days) - colors[0]
    label = f"{active} / {len(days)} 天有记录 · 共 {total:,} 次"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 948 246" '
        'width="948" height="246" role="img" aria-labelledby="title description" '
        'font-family="system-ui, sans-serif" font-size="13" fill="#425166">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="description">{min(days)} – {max(days)} · {label}。按周排列，空白表示未纳入。</desc>',
        '<rect width="946" height="244" x="1" y="1" rx="14" stroke="#d9e0e8" fill="#fff"/>',
        f'<text x="24" y="34" fill="#18283c" font-size="19" font-weight="650">{escape(title)}</text>',
        f'<text x="920" y="34" text-anchor="end" font-size="14">{label}</text>',
    ]
    for month in range(1, 13):
        x, _ = position(date(year, month, 1))
        svg.append(f'<text x="{x}" y="68">{month} 月</text>')
    for weekday, name in enumerate("日一二三四五六"):
        if weekday % 2:
            svg.append(f'<text x="25" y="{top + step * weekday + 11}">{name}</text>')
    svg.extend(cells)
    for level, color in enumerate(PALETTE):
        n = colors[level]
        x = left + level * 175
        svg.append(f'<rect x="{x}" y="210" width="13" height="13" rx="3" fill="{color}"/>')
        svg.append(f'<text x="{x+21}" y="221">L{level} · {n} 天 ({n / len(days):.1%})</text>')
    return "\n".join([*svg, "</svg>", ""])
