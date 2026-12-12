"""Year panels, expanded calendar months and compact lanes adapted from upstream fig_timeline."""
from calendar import monthrange
from collections import Counter

from figkit import C, INK2, YEAR_FILL, esc, tw, wrap
from layout import CH_DY, CH_H, CH_SZ, CHIP_GAP, Event, _chip_w, _hit, place_event_rows


CHILD_LABEL_X = 35
BRANCH_X = 13
STAT_SIZE = 5.6


def timeline_groups(spec):
    grouped = "groups" in spec
    if grouped == ("lanes" in spec):
        raise ValueError("Provide either groups or lanes")
    groups = spec["groups"] if grouped else [{"lanes": spec["lanes"]}]
    if not groups or any(not group["lanes"] for group in groups):
        raise ValueError("Each timeline group must contain lanes")
    return groups


def _flat_heading(name, placed, left, right):
    occupied = []
    for x, dy, start, widths, _, _, _ in placed:
        end = start + sum(widths) + CHIP_GAP * (len(widths) - 1)
        occupied += [(start, dy - CH_H / 2, end, dy + CH_H / 2),
                     (x - .5, min(0, dy), x + .5, max(0, dy))]
    width = tw(name, 7, 700, "italic") + 13
    if width > right - left - 4:
        return None
    for level in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6):
        dy = -level * CH_DY
        for start in (left + 2, right - width - 2):
            box = (start, dy - 4.5, start + width, dy + 4.5)
            if all(not _hit(box, other, 1) for other in occupied):
                return start, dy
    return None


def draw_chip(f, x, y, item, width, hue, category):
    name, filled, event = item
    f.chip(x, y, name, h=CH_H, size=CH_SZ, padx=2.6,
           fill=C(hue, "solid") if filled else "#FFFFFF", stroke=C(hue), sw=.6,
           color="#FFFFFF" if filled else C(hue, "ink"), weight=700 if filled else 400,
           dash="1.5 1" if event.status != "included" or event.precision == "year" else None)
    f.event_link(x, y - CH_H / 2, width, CH_H, event, category)


def draw_lane(f, lane, y, xpos, left, right, year_edges, parent):
    grouped = parent is not None
    category = f"{parent} / {lane['name']}" if grouped else lane["name"]
    events = [Event.parse(record) for record in lane["events"]]
    dated = [event for event in events if event.precision != "year"]
    rails = place_event_rows(dated, xpos, left, right, category)
    hue = lane["hue"]
    wash, ink = C(hue, "wash"), C(hue, "ink")
    f.add(f'<g class="timeline-lane" aria-label="{esc(category)}">')
    spine_rail = None
    for row, placed in enumerate(rails):
        size, style = (7.4, "normal") if grouped else (7, "italic")
        available = left - CHILD_LABEL_X - 4 if grouped else right - left - 15
        heading = [] if row else wrap(lane["name"], size, available, 700, style)
        if any(tw(line, size, 700, style) > available for line in heading):
            raise ValueError(f"Lane name {category!r} exceeds its heading area. Shorten it or increase the display width.")
        compact = _flat_heading(lane["name"], placed, left, right) if not grouped and heading else None
        offsets = [0] + [p[1] for p in placed]
        if compact:
            offsets.append(compact[1])
        above, below = 6 - min(offsets), 6 + max(offsets)
        if grouped and heading:
            above = max(above, 4.5 * len(heading) + 1)
            below = max(below, 4.5 * len(heading) + 1)
        header_space = 9 * len(heading) + 2 if heading and not (grouped or compact) else 0
        rail = y + header_space + above
        if spine_rail is None:
            spine_rail = rail
        bottom = rail + below
        f.rect(4, y, f.W - 8, bottom - y, wash, rx=4)
        for bx in year_edges:
            f.line(bx, y + header_space, bx, bottom, "#FFFFFF", 1)
        if grouped and heading:
            f.line(BRANCH_X, rail, CHILD_LABEL_X - 13, rail, INK2, .65)
            f.icon(lane.get("icon", "layers"), CHILD_LABEL_X - 12, rail - 4.6, 9.2, ink)
            for i, line in enumerate(heading):
                f.text(CHILD_LABEL_X, rail + 2.4 + (i - (len(heading) - 1) / 2) * 9, line,
                       7.4, ink, 700, bg=wash)
        elif compact:
            x, dy = compact
            f.icon(lane.get("icon", "layers"), x, rail + dy - 4.6, 9.2, ink)
            f.text(x + 12, rail + dy + 2.4, lane["name"], 7, ink, 700, "italic", bg=wash)
        elif heading:
            f.icon(lane.get("icon", "layers"), left, y + 1, 9.2, ink)
            for i, line in enumerate(heading):
                f.text(left + 12, y + 8 + 9 * i, line, 7, ink, 700, "italic", bg=wash)
        f.line(left, rail, right, rail, C(hue), 2.6)
        for x, dy, start, widths, items, _, on_right in placed:
            yy = rail + dy
            edge = start if on_right else start + sum(widths) + CHIP_GAP * (len(widths) - 1)
            f.poly([(x, rail), (x, yy), (edge, yy)], C(hue), .7)
            if lane.get("kind") == "benchmark":
                f.diamond(x, rail, 3.2, "#FFFFFF", C(hue), 1.1)
            else:
                f.circle(x, rail, 2.4, "#FFFFFF", C(hue), 1.2)
                f.circle(x, rail, 1.1, C(hue))
            for item, width in zip(items, widths):
                draw_chip(f, start, yy, item, width, hue, category)
                start += width + CHIP_GAP
        y = bottom + 1.8

    y = draw_year_only(f, events, y, left, right, hue, category)
    f.add("</g>")
    return y, spine_rail


def draw_year_only(f, events, y, left, right, hue, category, use_code=True):
    """Show year-only records beside the lane, outside the monthly plot."""
    x = left
    for event in sorted((e for e in events if e.precision == "year"), key=Event.sort_key):
        item = event.chip(use_code and bool(event.record.get("code_url")))
        width = _chip_w(*item[:2])
        if width > right - left:
            raise ValueError(f"Lane {category!r}, {event.source_date}: year-only label {event.label!r} is too wide")
        if x + width > right:
            x, y = left, y + CH_DY
        draw_chip(f, x, y + CH_H / 2 + 1, item, width, hue, category)
        x += width + CHIP_GAP
    return y + CH_DY + 1 if x > left else y


def _legend(f, top, caption):
    entries = [("filled", "code released"), ("open", "no code link"),
               ("node", "work"), ("diamond", "benchmark")]
    width = sum(25 + tw(label, 6, 400, "italic") for _, label in entries) - 10
    x = max(8, f.W - 8 - width)
    y = top - 10 if x > tw(caption, 9.8, 700) + 18 else top + 4
    for kind, label in entries:
        width = 15 + tw(label, 6, 400, "italic")
        if x + width > f.W - 8:
            x, y = 8, y + 10
        if kind in ("filled", "open"):
            f.rect(x, y - 3.9, 12, 7.8, C("slate", "solid") if kind == "filled" else "#FFFFFF",
                   C("slate"), .6, rx=3.9)
        elif kind == "node":
            f.circle(x + 6, y, 2.4, "#FFFFFF", C("slate"), 1.2)
            f.circle(x + 6, y, 1.1, C("slate"))
        else:
            f.diamond(x + 6, y, 3.2, "#FFFFFF", C("slate"), 1.1)
        f.text(x + 15, y + 2.1, label, 6, INK2, 400, "italic")
        x += width + 10
    return max(top, y + 7)


def _sparse_labels(labels, left, right, size, weight=400):
    previous = left - 2
    for center, label in labels:
        width = tw(label, size, weight)
        start = center - width / 2
        if start >= previous + 2 and center + width / 2 <= right:
            yield center, label
            previous = center + width / 2


def _draw_frequency(f, y, selected, others, left, right, split, past, month, first, year, scope):
    counts = Counter((e.day.year, e.day.month) for e in selected.values() if e.precision != "year")
    totals = Counter(e.day.year for e in selected.values())
    year_only = sum(e.precision == "year" for e in selected.values())
    peak = max(counts.values(), default=0) or 1
    wash = C("slate", "wash")
    f.add(f'<g class="timeline-frequency" data-selected="{len(selected)}" data-year-only="{year_only}"'
          f' data-other="{others}" data-scope="{scope or "figure"}">')
    header = 13
    f.rect(4, y, f.W - 8, header + 36, wash, rx=4)
    f.icon("doc", 12, y + 4, 9, C("slate", "ink"))
    f.text(24, y + 11, "Papers per month", 7, C("slate", "ink"), 700, "italic", bg=wash)
    base, axis = y + header + 32, y + header + 39
    historical_counts, historical_ticks = [], []
    if first < year:
        f.rect(left + .5, axis, split - left - 1, 10, YEAR_FILL, rx=2)
    for yr in range(first, year + 1):
        recent = yr == year
        start = split if recent else left + past * (yr - first)
        step = month if recent else past / 12
        if yr > first:
            f.line(start, y + header, start, base, "#FFFFFF", 1)
        recent_counts = []
        for m in range(1, 13):
            count = counts[yr, m]
            center = start + (m - .5) * step
            h = 16 * count / peak
            if count:
                f.add(f'<g data-month="{yr:04d}-{m:02d}" data-count="{count}">'
                      f"<title>{yr:04d}-{m:02d}: {count}</title>")
                f.rect(center - step * .28, base - h, step * .56, h,
                       C("blue") if recent else YEAR_FILL, rx=.7)
                f.add("</g>")
            if recent:
                recent_counts.append((center, str(count)))
        band = C("blue", "solid") if recent else YEAR_FILL
        if recent:
            f.rect(start + .5, axis, step * 12 - 1, 10, band, rx=2)
            for center, label in _sparse_labels(recent_counts, split, right, STAT_SIZE):
                m = round((center - start) / step + .5)
                h = 16 * counts[yr, m] / peak
                f.text(center, base - h - 2, label, STAT_SIZE, INK2, anchor="middle", bg=wash)
            month_labels = [(start + (m + .5) * step, char) for m, char in enumerate("JFMAMJJASOND")]
            for center, label in _sparse_labels(month_labels, split, right, 6.2, 700):
                f.text(center, axis + 7.2, label, 6.2, "#FFFFFF", 700, anchor="middle", bg=band)
            for m in range(1, 12):
                f.line(start + m * step, axis, start + m * step, axis + 2, "#FFFFFF", .6)
        else:
            center = start + past / 2
            total = totals[yr]
            if total:
                historical_counts.append((center, f"{total} in {yr}"))
            historical_ticks.append((center, str(yr)))
            f.add(f'<g data-year="{yr}" data-count="{total}"><title>{total} in {yr}</title>')
            if yr != first:
                f.line(start, axis, start, axis + 2, "#FFFFFF", .6)
            f.add("</g>")
    for center, label in _sparse_labels(historical_counts, left, split, 6):
        f.text(center, y + header + 8, label, 6, INK2, anchor="middle", bg=wash)
    for center, label in _sparse_labels(historical_ticks, left, split, 7, 700):
        f.text(center, axis + 7.3, label, 7, "#FFFFFF", 700, anchor="middle", bg=YEAR_FILL)
    f.line(left, base, right, base, "#AEB6BF", .5)
    f.text((split + right) / 2, axis + 19, str(year), 7, C("blue", "ink"), 700, anchor="middle")
    f.add("</g>")
    return axis + 23


def survey_timeline(f, spec, top, *, full_spec=None):
    grouped = "groups" in spec
    full = full_spec if full_spec is not None else spec
    groups = timeline_groups(spec)
    lanes = [lane for group in timeline_groups(full) for lane in group["lanes"]]
    unique = {}
    for lane in lanes:
        for record in lane["events"]:
            event = Event.parse(record)
            previous = unique.get(event.id)
            if previous and (previous.source_date, previous.status) != (event.source_date, event.status):
                raise ValueError(f"Conflicting source dates or evidence states for work {event.id!r}")
            unique[event.id] = event
    if not unique:
        raise ValueError("Timeline needs at least one dated or year-only event")
    first = min(e.day.year for e in unique.values())
    year = spec.get("expanded_year", max(e.day.year for e in unique.values()))
    if type(year) is not int or not max(e.day.year for e in unique.values()) <= year <= 9999:
        raise ValueError("Expanded year must cover all events")
    left, right = 10, f.W - 10
    if grouped:
        label_width = max(tw(lane["name"], 7.4, 700) for lane in lanes)
        left = min(CHILD_LABEL_X + label_width + 10, f.W * .45)
    if right - left < 80:
        raise ValueError("Timeline date track is too narrow. Increase the display width.")
    history = (right - left) / 2
    if spec.get("axis") != "equal" and year - first > 6:
        history = min(max(history, 22 * (year - first)), max(history, right - left - 88))
    split = left + history if first < year else left
    past = (split - left) / (year - first) if first < year else 0
    month = (right - split) / 12
    year_edges = [left + past * (yr - first) for yr in range(first + 1, year + 1)]

    def xpos(event):
        d = event.day
        fraction = .5 if event.precision == "month" else (d.day - 1) / monthrange(d.year, d.month)[1]
        m = d.month - 1 + fraction
        if d.year == year:
            return split + month * m
        return left + past * (d.year - first + m / 12)

    y = _legend(f, top, spec["title"])
    f.add(f'<g class="timeline-axis" data-start-year="{first}" data-expanded-year="{year}"'
          f' data-left="{left:.3f}" data-split="{split:.3f}" data-right="{right:.3f}">')
    for group in groups:
        parent = group["name"] if grouped else None
        if grouped:
            f.add(f'<g class="timeline-group" aria-label="{esc(parent)}">')
            band = C("slate", "solid")
            headings = wrap(parent, 8.4, f.W - 20, 700)
            height = 15 + 10 * (max(1, len(headings)) - 1)
            f.rect(4, y, f.W - 8, height, band, rx=3)
            for i, line in enumerate(headings):
                f.text(10, y + 10.1 + 10 * i, line, 8.4, "#FFFFFF", 700, bg=band)
            spine_top = y + height
            y = spine_top + 1.8
        for lane in group["lanes"]:
            y, rail = draw_lane(f, lane, y, xpos, left, right, year_edges, parent)
        if grouped:
            f.line(BRANCH_X, spine_top, BRANCH_X, rail, INK2, .65)
            f.add("</g>")
            y += 3

    selected = {i: event for i, event in unique.items() if event.status == "included"}
    bottom = _draw_frequency(f, y, selected, len(unique) - len(selected), left, right, split, past,
                             month, first, year, "all pages" if full_spec is not None else None)
    f.add("</g>")
    return bottom
