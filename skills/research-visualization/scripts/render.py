"""Render one JSON figure as outlined SVG and a 2x PNG of the same paths."""
import argparse
from bisect import bisect_right
from calendar import monthrange
from datetime import date, timedelta
import json
from math import isfinite
from pathlib import Path

import pymupdf
from figkit import C, Fig, INK, contrast, tw, wrap
from survey_timeline import STAT_SIZE, draw_chip, draw_year_only, survey_timeline, timeline_groups
from layout import CHIP_GAP, Event, cell_fill, place_event_rows

HUES = ["blue", "purple", "teal", "orange", "pink", "green", "slate"]


def timeline(f, spec, top):
    ticks = spec["ticks"]
    dates = [date.fromisoformat(t["date"]) for t in ticks]
    if len(dates) < 2 or dates != sorted(set(dates)):
        raise ValueError("Provide at least two strictly increasing ticks")
    left, right = 12, f.W - 12
    step = (right - left) / (len(ticks) - 1)

    def position(event):
        d = event.day
        if event.precision == "month":
            end = d.replace(day=monthrange(d.year, d.month)[1])
            if end < dates[0] or d > dates[-1]:
                raise ValueError(f"Month outside tick range: {event.source_date}")
            start, end = max(d, dates[0]), min(end, dates[-1])
            d = start + timedelta(days=(end - start).days // 2)
        elif not dates[0] <= d <= dates[-1]:
            raise ValueError(f"Date outside tick range: {d}")
        i = min(bisect_right(dates, d) - 1, len(dates) - 2)
        return left + step * (i + (d - dates[i]) / (dates[i + 1] - dates[i]))

    for i, lane in enumerate(spec["lanes"]):
        hue = lane.get("hue", HUES[i % len(HUES)])
        events = [Event.parse(event) for event in lane["events"]]
        dated = [event for event in events if event.precision != "year"]
        name = lane["name"]
        for j, placed in enumerate(place_event_rows(dated, position, left, right, name, use_code=False)):
            heading = [] if j else wrap(name, 7.5, right - left, 700)
            above = max([0] + [-p[1] for p in placed])
            below = max([0] + [p[1] for p in placed])
            rail = top + 8 + 10 * len(heading) + above
            bottom = rail + below + 9
            wash = C(hue, "wash")
            f.rect(5, top, f.W - 10, bottom - top, wash, rx=4)
            for k, line in enumerate(heading):
                f.text(left, top + 10 + k * 10, line, 7.5, C(hue, "ink"), 700, bg=wash)
            for k in range(1, len(ticks) - 1):
                x = left + step * k
                f.line(x, top + 2 + 10 * len(heading), x, bottom, "#FFFFFF", 1)
            f.line(left, rail, right, rail, C(hue), 1.5)
            for x, dy, start, widths, items, _, on_right in placed:
                y = rail + dy
                edge = start if on_right else start + sum(widths) + CHIP_GAP * (len(items) - 1)
                f.poly([(x, rail), (x, y), (edge, y)], C(hue), 0.65)
                f.circle(x, rail, 2, "#FFFFFF", C(hue), 1)
                for item, width in zip(items, widths):
                    draw_chip(f, start, y, item, width, hue, name)
                    start += width + CHIP_GAP
            top = bottom + 3
        top = draw_year_only(f, events, top, left, right, hue, name, use_code=False)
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


def _pages(spec, lanes_per_page):
    pages = []
    grouped = "groups" in spec
    key = "groups" if grouped else "lanes"
    for group in timeline_groups(spec):
        lanes = group["lanes"]
        for start in range(0, len(lanes), lanes_per_page):
            batch = lanes[start:start + lanes_per_page]
            pages.append({**spec, key: [{**group, "lanes": batch}] if grouped else batch})
    return pages


def _check_figure(f, projection_width, min_font_px):
    for el in f.els:
        if not isinstance(el, tuple):
            continue
        t = el[1]
        width = 0
        for value, attrs in t["spans"]:
            size = t["size"] * attrs.get("scale", 1)
            width += tw(value, size, attrs.get("weight", t["weight"]), attrs.get("style", t["style"]))
            css_px = size * projection_width / f.W
            if min_font_px is not None and css_px + 1e-8 < min_font_px:
                raise ValueError(
                    f"Projected text {value!r} is {css_px:.2f} px at {projection_width:g} px, "
                    f"below the {min_font_px:g} px minimum."
                )
        start = t["x"] - width * {"start": 0, "middle": 0.5, "end": 1}[t["anchor"]]
        if start < 0 or start + width > f.W:
            raise ValueError(f"Text exceeds canvas: {t['spans']}")
    if f.check_contrast():
        raise ValueError(f"Insufficient contrast: {f.check_contrast()}")


def render_figure(spec, outdir, name="figure", *, projection_width=900, min_font_px=None, lanes_per_page=4):
    """Write matching SVG/PNG pages and return the SVG paths in reading order."""
    kind = spec["type"]
    width = spec.get("width", 500)
    if not isfinite(width) or not isfinite(projection_width) or min(width, projection_width) <= 0:
        raise ValueError("Design and projection widths must be positive finite values")
    pages = [spec]
    if min_font_px is not None:
        if min_font_px <= 0 or not isfinite(min_font_px):
            raise ValueError("Minimum projected font size must be a positive finite value")
        if kind == "survey-timeline":
            if type(lanes_per_page) is not int or lanes_per_page < 1:
                raise ValueError("Lanes per page must be a positive integer")
            width = min(width, projection_width * STAT_SIZE / min_font_px)
            pages = _pages(spec, lanes_per_page)
    total = len(pages)
    figures = []
    for i, page in enumerate(pages, 1):
        f = Fig(name if total == 1 else f"{name}-{i:02d}", w=width)
        subtitle = None if kind in ("timeline", "survey-timeline") else page.get("subtitle")
        top = f.title(page["title"], subtitle)
        if kind == "survey-timeline":
            f.H = survey_timeline(f, page, top, full_spec=spec if total > 1 else None)
        else:
            f.H = {"timeline": timeline, "taxonomy": taxonomy, "heatmap": heatmap}[kind](f, page, top)
        _check_figure(f, projection_width, min_font_px)
        figures.append(f)

    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    svgs = []
    for f in figures:
        svg, _, _ = f.svg(paths=True)
        with pymupdf.open(stream=svg.encode(), filetype="svg") as doc:
            png = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
        svg_path = outdir / (f.name + ".svg")
        svg_path.write_text(svg, encoding="utf-8")
        (outdir / (f.name + ".png")).write_bytes(png)
        svgs.append(svg_path)
    return svgs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--projection-width", type=float, default=900, help="Final display width in CSS pixels")
    parser.add_argument("--min-font-px", type=float, help="Minimum projected text size. Enables survey timeline pagination")
    parser.add_argument("--lanes-per-page", type=int, default=4, help="Maximum number of lanes on a survey timeline page")
    args = parser.parse_args()
    spec = json.loads(args.input.read_text(encoding="utf-8"))
    try:
        render_figure(spec, args.outdir, args.input.stem, projection_width=args.projection_width,
                      min_font_px=args.min_font_px, lanes_per_page=args.lanes_per_page)
    except ValueError as err:
        parser.exit(2, f"{err}\n")


if __name__ == "__main__":
    main()
