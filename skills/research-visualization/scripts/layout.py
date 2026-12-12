"""Adapted upstream tag placement and count ramp. See references/upstream.md."""
from dataclasses import dataclass
from datetime import date
import random
import re
from urllib.parse import urlsplit

from figkit import INK, contrast, deepen, mix, tw

def _hit(a, b, m=0.6):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


CH_H, CH_DY, CH_SZ, HOOK, CHIP_GAP = 7.8, 9.0, 6.1, 2.4, 2.2
STATUSES = ("included", "pending", "blocked", "withdrawn", "excluded", "proposed", "stale", "boundary")


@dataclass(frozen=True)
class Event:
    record: dict
    id: str
    source_date: str
    day: date
    precision: str
    status: str

    @classmethod
    def parse(cls, record):
        label = record["label"]
        value = record.get("source_date") or record["date"]
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
            raise ValueError(f"{label}: expected a source date of YYYY, YYYY-MM or YYYY-MM-DD, got {value!r}")
        day = date.fromisoformat(value + {4: "-01-01", 7: "-01", 10: ""}[len(value)])
        precision = {4: "year", 7: "month", 10: "day"}[len(value)]
        status = record.get("status", "included")
        if status not in STATUSES:
            raise ValueError(f"{label}: unknown evidence status {status!r}")
        source = record.get("source")
        if source:
            url = urlsplit(source)
            if (url.scheme and url.scheme.lower() not in ("http", "https") or
                    source != source.strip() or any(ord(char) < 32 for char in source)):
                raise ValueError(f"{label}: unusable source link {source!r}")
        work_id = record.get("id") or source or f"{value}:{record.get('title', label)}"
        return cls(record, str(work_id), value, day, precision, status)

    @property
    def label(self):
        parts = [self.record["label"]]
        if self.precision == "year":
            parts.append(self.source_date + " only")
        elif self.precision == "month":
            parts.append(self.source_date)
        if self.status != "included":
            parts.append(self.status.capitalize())
        return " · ".join(parts)

    def chip(self, filled):
        return self.label, filled, self

    def sort_key(self):
        return self.day, self.id, self.record.get("source") or "", self.label


def _chip_w(nm, filled):
    return tw(nm, CH_SZ, 700 if filled else 400) + 5.2


def _place(order, x_max, x_min, max_lev, gap=CHIP_GAP):
    rects, segs, out = [], [], []
    for x, items in order:
        ws = [_chip_w(*item[:2]) for item in items]
        cw = sum(ws) + gap * (len(ws) - 1)
        if cw > x_max - x_min:
            return None
        right = x + HOOK + cw <= x_max
        x0 = x + HOOK if right else max(x_min, x - HOOK - cw)
        for lev in [k * s for k in range(1, max_lev + 1) for s in (1, -1)]:
            ly = -lev * CH_DY
            seg = (x - 0.3, min(0, ly), x + 0.3, max(0, ly))
            rect = (x0, ly - CH_H / 2, x0 + cw, ly + CH_H / 2)
            if any(_hit(seg, r, 0.4) or _hit(rect, r) for r in rects) or any(_hit(rect, s_, 0.4) for s_ in segs):
                continue
            rects.append(rect)
            segs.append(seg)
            out.append((x, ly, x0, ws, items, lev, right))
            break
        else:
            return None
    return out


def place_tags(groups, x_max, x_min, max_lev=5):
    if not groups:
        return []
    rnd = random.Random(7)
    orders = [sorted(groups, key=lambda g: -g[0]), sorted(groups, key=lambda g: g[0])]
    for _ in range(min(300, len(groups) * 12)):
        o = list(groups)
        rnd.shuffle(o)
        orders.append(o)
    best = None
    for o in orders:
        res = _place(o, x_max, x_min, max_lev)
        if res is None:
            continue
        up = max([p[5] for p in res if p[5] > 0] or [0])
        dn = max([-p[5] for p in res if p[5] < 0] or [0])
        score = (up + dn, sum(abs(p[5]) for p in res))
        if best is None or score < best[0]:
            best = (score, res)
    if best is None:
        raise RuntimeError("no room for the tags of one lane")
    return best[1]


def place_event_rows(events, position, left, right, lane, use_code=True):
    events = sorted(events, key=Event.sort_key)

    def place(events):
        groups = {}
        for event in events:
            item = event.chip(use_code and bool(event.record.get("code_url")))
            if _chip_w(*item[:2]) > right - left:
                raise ValueError(
                    f"Lane {lane!r}, {event.source_date}: label {event.label!r} exceeds its date track. "
                    "Use a shorter label or increase the display width."
                )
            groups.setdefault(position(event), []).append(item)
        try:
            return [place_tags(sorted(groups.items()), right, left)]
        except RuntimeError as err:
            if len(events) < 2:
                raise ValueError(f"Lane {lane!r}, {events[0].source_date}: cannot place {events[0].label!r}") from err
            middle = len(events) // 2
            return place(events[:middle]) + place(events[middle:])

    return place(events)


RAMP = ["#E8F8F5", "#A3E4D7", "#48C9B0", "#17A589", "#117A65", "#0B5345"]


def ramp(t):
    t = max(0.0, min(1.0, t)) * (len(RAMP) - 1)
    i = min(int(t), len(RAMP) - 2)
    return mix(RAMP[i], RAMP[i + 1], t - i)


def cell_fill(v, vmax):
    """Ramp colour; mid-tones that would hold neither white nor ink text at 4.5:1 are darkened slightly."""
    fc = ramp(0.12 + 0.88 * (v / vmax) ** 0.5)
    if max(contrast("#FFFFFF", fc), contrast(INK, fc)) < 4.5:
        fc = deepen(fc, 4.5, ["#FFFFFF"])
    return fc
