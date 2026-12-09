"""Year panels, expanded calendar months and compact lanes adapted from upstream fig_timeline."""
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date
from html import escape

from figkit import C, INK2, YEAR_FILL, tw
from layout import CH_DY, CH_H, CH_SZ, _hit, place_tags


CHILD_LABEL_X = 35
BRANCH_X = 13


def lane_layout(lane, xpos, left, right, grouped=False):
    groups = defaultdict(list)
    for paper in lane["events"]:
        day = date.fromisoformat(paper["date"])
        groups[xpos(day)].append((paper["label"], bool(paper.get("code_url"))))
    placed = place_tags(sorted(groups.items()), right, left)
    if grouped:
        offsets = [0] + [p[1] for p in placed]
        return placed, CHILD_LABEL_X, 0, 6 - min(offsets), 6 + max(offsets)
    occupied = []
    for x, dy, start, widths, _, _, _ in placed:
        end = start + sum(widths) + 2.2 * (len(widths) - 1)
        occupied.extend([(start, dy - CH_H / 2, end, dy + CH_H / 2),
                         (x - .5, min(0, dy), x + .5, max(0, dy))])
    label_width = tw(lane["name"], 7, 700, "italic") + 13
    if label_width > right - left - 4:
        raise ValueError("Lane name exceeds available width")
    # Keep the heading inside the rail panel. Add height only after all compact slots fail.
    for level in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6):
        dy = -level * CH_DY
        for start in (left + 2, right - label_width - 2):
            box = (start, dy - 4.5, start + label_width, dy + 4.5)
            if all(not _hit(box, other, 1) for other in occupied):
                offsets = [0, dy] + [p[1] for p in placed]
                return placed, start, dy, 6 - min(offsets), 6 + max(offsets)
    raise ValueError("No free space for lane name")


def draw_lane(f, lane, y, xpos, left, right, year_edges, parent):
    grouped = parent is not None
    placed, label_x, label_dy, above, below = lane_layout(lane, xpos, left, right, grouped)
    rail = y + above
    hue = lane["hue"]
    wash = C(hue, "wash")
    ink = C(hue, "ink")
    if grouped:
        f.add(f'<g class="timeline-lane" aria-label="{escape(lane["name"], quote=True)}">')
    f.rect(4, y, f.W - 8, above + below, wash, rx=4)
    for bx in year_edges:
        f.line(bx, y, bx, y + above + below, "#FFFFFF", 1)
    if grouped:
        f.line(BRANCH_X, rail, label_x - 13, rail, INK2, .65)
        f.icon(lane.get("icon", "layers"), label_x - 12, rail - 4.6, 9.2, ink)
        f.text(label_x, rail + 2.4, lane["name"], 7.4, ink, 700, bg=wash)
    else:
        f.icon(lane.get("icon", "layers"), label_x, rail + label_dy - 4.6, 9.2, ink)
        f.text(label_x + 12, rail + label_dy + 2.4, lane["name"], 7, ink, 700, "italic", bg=wash)
    f.line(left, rail, right, rail, C(hue), 2.6)
    records = {(xpos(date.fromisoformat(e["date"])), e["label"]): e for e in lane["events"]}
    category = [f"{parent} / {lane['name']}"] if grouped else []
    for x, dy, start, widths, items, _, on_right in placed:
        yy = rail + dy
        edge = start if on_right else start + sum(widths) + 2.2 * (len(widths) - 1)
        f.poly([(x, rail), (x, yy), (edge, yy)], C(hue), .7)
        if lane.get("kind") == "benchmark":
            f.diamond(x, rail, 3.2, "#FFFFFF", C(hue), 1.1)
        else:
            f.circle(x, rail, 2.4, "#FFFFFF", C(hue), 1.2)
            f.circle(x, rail, 1.1, C(hue))
        for (name, filled), width in zip(items, widths):
            f.chip(start, yy, name, h=CH_H, size=CH_SZ, padx=2.6,
                   fill=C(hue, "solid") if filled else "#FFFFFF", stroke=C(hue), sw=.6,
                   color="#FFFFFF" if filled else ink, weight=700 if filled else 400)
            paper = records[x, name]
            if paper.get("source"):
                url = escape(paper["source"], quote=True)
                detail = escape(" · ".join(filter(None, [paper["date"], paper.get("title", name),
                                                      paper.get("mechanism"), *category])))
                f.add(f'<a href="{url}" xlink:href="{url}" aria-label="{detail}"><title>{detail}</title>'
                      f'<rect x="{start}" y="{yy-CH_H/2}" width="{width}" height="{CH_H}" '
                      'fill="transparent" pointer-events="all"/></a>')
            start += width + 2.2
    if grouped:
        f.add("</g>")
    return y + (above + below + 1.8), rail


def survey_timeline(f, spec, top):
    grouped = "groups" in spec
    if grouped == ("lanes" in spec):
        raise ValueError("Provide either groups or lanes")
    groups = spec["groups"] if grouped else [{"lanes": spec["lanes"]}]
    if grouped and (not groups or any(not group["lanes"] for group in groups)):
        raise ValueError("Each timeline group must contain lanes")
    lanes = [lane for group in groups for lane in group["lanes"]]
    days = [date.fromisoformat(e["date"]) for lane in lanes for e in lane["events"]]
    first = min(d.year for d in days)
    year = spec["expanded_year"]
    if max(days).year > year or first >= year:
        raise ValueError("Choose an expanded year after the first year and covering all events")
    left, right = 10, f.W - 10
    if grouped:
        label_end = max(CHILD_LABEL_X + max(tw(lane["name"], 7.4, 700) for lane in lanes),
                        24 + tw("Papers per month", 7, 700, "italic"),
                        24 + tw(f"{len(days)} selected works", 5.8))
        left = label_end + 10
        if left >= right:
            raise ValueError("Lane names leave no room for date tracks")
    split = (left + right) / 2
    past = (split - left) / (year - first)
    month = (right - split) / 12
    year_edges = [left + past * (yr - first) for yr in range(first + 1, year + 1)]

    def xpos(d):
        fraction = (d.day - 1) / monthrange(d.year, d.month)[1]
        m = d.month - 1 + fraction
        if d.year == year:
            return split + month * m
        return left + past * (d.year - first + m / 12)

    lx = f.W - 6
    items = [("diamond", "benchmark"), ("node", "work"), ("open", "no code link"), ("filled", "code released")]
    ly = 18.0
    for kind, lab in items:
        lw_ = tw(lab, 6.0, 400, "italic")
        lx -= lw_
        f.text(lx, ly + 2.1, lab, 6.0, INK2, 400, "italic")
        lx -= 3
        if kind == "filled":
            lx -= 12
            f.rect(lx, ly - 3.9, 12, 7.8, C("slate", "solid"), rx=3.9)
        elif kind == "open":
            lx -= 12
            f.rect(lx, ly - 3.9, 12, 7.8, "#FFFFFF", C("slate"), 0.6, rx=3.9)
        elif kind == "node":
            lx -= 3
            f.circle(lx, ly, 2.4, "#FFFFFF", C("slate"), 1.2)
            f.circle(lx, ly, 1.1, C("slate"))
            lx -= 3
        else:
            lx -= 3.4
            f.diamond(lx, ly, 3.2, "#FFFFFF", C("slate"), 1.1)
            lx -= 3.4
        lx -= 9
    y = top + 4
    for group in groups:
        parent = group["name"] if grouped else None
        if grouped:
            f.add(f'<g class="timeline-group" aria-label="{escape(parent, quote=True)}">')
            band = C("slate", "solid")
            f.rect(4, y, f.W - 8, 15, band, rx=3)
            f.text(10, y + 10.1, parent, 8.4, "#FFFFFF", 700, bg=band)
            spine_top = y + 15
            y = spine_top + 1.8
        for lane in group["lanes"]:
            y, rail = draw_lane(f, lane, y, xpos, left, right, year_edges, parent)
        if grouped:
            f.line(BRANCH_X, spine_top, BRANCH_X, rail, INK2, .65)
            f.add("</g>")
            y += 3

    counts = Counter((d.year, d.month) for d in days)
    wash = C("slate", "wash")
    f.rect(4, y, f.W - 8, 44, wash, rx=4)
    for bx in year_edges:
        f.line(bx, y, bx, y + 44, "#FFFFFF", 1)
    f.icon("doc", 12, y + 4, 9, C("slate", "ink"))
    f.text(24, y + 11, "Papers per month", 7, C("slate", "ink"), 700, "italic", bg=wash)
    f.text(24, y + 19, f"{len(days)} selected works", 5.8, INK2, bg=wash)
    base, axis = y + 40, y + 47
    peak = max(counts.values())
    for yr in range(first, year + 1):
        recent = yr == year
        start = split if recent else left + past * (yr - first)
        step = month if recent else past / 12
        for m in range(1, 13):
            count = counts[yr, m]
            center = start + (m - .5) * step
            h = 16 * count / peak
            if count:
                f.rect(center - step * .28, base - h, step * .56, h, C("blue") if recent else YEAR_FILL, rx=.7)
            if recent:
                f.text(center, base - h - 2, str(count), 5.6, INK2, anchor="middle", bg=wash)
        band = C("blue", "solid") if recent else YEAR_FILL
        f.rect(start + .5, axis, step * 12 - 1, 10, band, rx=2)
        if recent:
            for m in range(12):
                f.text(start + (m + .5) * step, axis + 7.2, "JFMAMJJASOND"[m], 6.2, "#FFFFFF", 700, anchor="middle", bg=band)
                if m:
                    f.line(start + m * step, axis, start + m * step, axis + 2, "#FFFFFF", .6)
        else:
            total = sum(counts[yr, m] for m in range(1, 13))
            f.text(start + past * .72, y + 16, f"{total} in {yr}", 6, INK2, anchor="middle", bg=wash)
            f.text(start + past / 2, axis + 7.3, str(yr), 7, "#FFFFFF", 700, anchor="middle", bg=band)
    f.line(left, base, right, base, "#AEB6BF", .5)
    f.text((split + right) / 2, axis + 19, f"{year}, one tick per month", 6.4, C("blue", "ink"), 700, "italic", "middle")
    return axis + 23
