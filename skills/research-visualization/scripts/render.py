"""Render one JSON figure as outlined SVG and a 2x PNG of the same paths."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from datetime import date
import json
from pathlib import Path

import pymupdf
from figkit import C, Fig, INK, contrast, tw
from survey_timeline import survey_timeline
from layout import CH_H, CH_SZ, cell_fill, place_tags

HUES = ["blue", "purple", "teal", "orange", "pink", "green", "slate"]


def timeline(f, spec, top):
    ticks = spec["ticks"]
    dates = [date.fromisoformat(t["date"]) for t in ticks]
    if len(dates) < 2 or dates != sorted(set(dates)):
        raise ValueError("Provide at least two strictly increasing ticks")
    left, right = 12, f.W - 12
    step = (right - left) / (len(ticks) - 1)

    def position(day):
        if not dates[0] <= day <= dates[-1]:
            raise ValueError(f"Date outside tick range: {day}")
        i = min(bisect_right(dates, day) - 1, len(dates) - 2)
        return left + step * (i + (day - dates[i]) / (dates[i + 1] - dates[i]))

    for i, lane in enumerate(spec["lanes"]):
        hue = lane.get("hue", HUES[i % len(HUES)])
        groups = defaultdict(list)
        for event in lane["events"]:
            groups[position(date.fromisoformat(event["date"]))].append((event["label"], False))
        placed = place_tags(sorted(groups.items()), right, left)
        above = max([0] + [-p[1] for p in placed])
        below = max([0] + [p[1] for p in placed])
        rail = top + 20 + above
        bottom = rail + below + 9
        wash = C(hue, "wash")
        f.rect(5, top, f.W - 10, bottom - top, wash, rx=4)
        f.text(left, top + 10, lane["name"], 7.5, C(hue, "ink"), 700, bg=wash)
        for j in range(1, len(ticks) - 1):
            x = left + step * j
            f.line(x, top + 12, x, bottom, "#FFFFFF", 1)
        f.line(left, rail, right, rail, C(hue), 1.5)
        for x, dy, start, widths, items, _, on_right in placed:
            y = rail + dy
            edge = start if on_right else start + sum(widths) + 2.2 * (len(items) - 1)
            f.poly([(x, rail), (x, y), (edge, y)], C(hue), 0.65)
            f.circle(x, rail, 2, "#FFFFFF", C(hue), 1)
            for (name, _), width in zip(items, widths):
                f.chip(start, y, name, h=CH_H, size=CH_SZ, padx=2.6,
                       stroke=C(hue), color=C(hue, "ink"))
                start += width + 2.2
        top = bottom + 3
    previous = 0
    for j, tick in enumerate(ticks):
        x = left + j * step
        label = tick["label"]
        width = tw(label, 6)
        start = min(max(x - width / 2, 5), f.W - 5 - width)
        if start < previous:
            raise ValueError("Tick labels overlap. Shorten labels or increase width.")
        f.text(start, top + 7, label, 6)
        previous = start + width + 2
    return top + 13


def taxonomy_group(group, x, top, right, headings, chips):
    """Lay out one branch and return the bottom of its content."""
    name = group["name"]
    if x + tw(name, 8, 700) > right:
        raise ValueError(f"Taxonomy heading too wide at this depth: {name}")
    headings.append((x, top + 10, name))
    if ("children" in group) == ("items" in group):
        raise ValueError(f"Taxonomy group needs exactly one of children or items: {name}")
    if "children" in group:
        if not group["children"]:
            raise ValueError(f"Taxonomy branch has no children: {name}")
        y = top + 5
        for child in group["children"]:
            y = taxonomy_group(child, x + 12, y + 10, right, headings, chips)
        return y

    left = x
    y = top + 23
    for label in group["items"]:
        width = tw(label, 7) + 7
        if width > right - left:
            raise ValueError(f"Taxonomy item too wide at this depth: {label}")
        if x + width > right:
            x, y = left, y + 15
        chips.append((x, y, label))
        x += width + 4
    return y


def taxonomy(f, spec, top):
    for i, group in enumerate(spec["groups"]):
        hue = group.get("hue", HUES[i % len(HUES)])
        wash = C(hue, "wash")
        headings, chips = [], []
        bottom = taxonomy_group(group, 12, top, f.W - 12, headings, chips)
        f.rect(5, top, f.W - 10, bottom + 10 - top, wash, rx=4)
        for x, y, name in headings:
            f.text(x, y, name, 8, C(hue, "ink"), 700, bg=wash)
        for x, y, label in chips:
            f.chip(x, y, label, h=11, size=7, padx=3.5, stroke=C(hue), color=C(hue, "ink"))
        top = bottom + 14
    return top


def heatmap(f, spec, top):
    cols, rows = spec["columns"], spec["rows"]
    left = max(tw(r["name"], 7) for r in rows) + 18
    width = (f.W - left - 6) / len(cols)
    values = [v for r in rows for v in r["values"] if v is not None]
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("Heatmap expects nonnegative counts or null")
    maximum = max(values, default=0) or 1
    for j, col in enumerate(cols):
        if tw(col, 7, 700) + 6 > width:
            raise ValueError("Column too narrow. Shorten label or increase width.")
        f.text(left + (j + 0.5) * width, top + 8, col, 7, INK, 700, anchor="middle")
    y = top + 13
    for row in rows:
        if len(row["values"]) != len(cols):
            raise ValueError("Row length must match columns")
        f.text(8, y + 13, row["name"], 7)
        for j, value in enumerate(row["values"]):
            bg = "#F2F2F2" if value is None else cell_fill(value, maximum)
            ink = max([INK, "#FFFFFF"], key=lambda c: contrast(c, bg))
            f.rect(left + j * width, y, width - 2, 19, bg, rx=2)
            f.text(left + (j + 0.5) * width - 1, y + 13, "—" if value is None else str(value),
                   8, ink, 700, anchor="middle", bg=bg)
        y += 21
    return y + 4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("outdir", type=Path)
    args = parser.parse_args()
    spec = json.loads(args.input.read_text(encoding="utf-8"))
    f = Fig(args.input.stem, w=spec.get("width", 500))
    top = f.title(spec["title"], spec.get("subtitle"))
    f.H = {"survey-timeline": survey_timeline, "timeline": timeline, "taxonomy": taxonomy, "heatmap": heatmap}[spec["type"]](f, spec, top)
    # Verify measured text extents, including mixed Chinese and Latin labels.
    for el in f.els:
        if not isinstance(el, tuple):
            continue
        t = el[1]
        width = sum(tw(s, t["size"], t["weight"], t["style"]) for s, _ in t["spans"])
        start = t["x"] - width * {"start": 0, "middle": 0.5, "end": 1}[t["anchor"]]
        if start < 0 or start + width > f.W:
            raise ValueError(f"Text exceeds canvas: {t['spans']}")
    if f.check_contrast():
        raise ValueError(f"Insufficient contrast: {f.check_contrast()}")
    svg, _, _ = f.svg(paths=True)
    with pymupdf.open(stream=svg.encode(), filetype="svg") as doc:
        png = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    args.outdir.mkdir(parents=True, exist_ok=True)
    (args.outdir / (f.name + ".svg")).write_text(svg, encoding="utf-8")
    (args.outdir / (f.name + ".png")).write_bytes(png)


if __name__ == "__main__":
    main()
