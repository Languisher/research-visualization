"""Adapted upstream tag placement and count ramp. See references/upstream.md."""
import random
from figkit import INK, contrast, deepen, mix, tw

def _hit(a, b, m=0.6):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


CH_H, CH_DY, CH_SZ, HOOK = 7.8, 9.0, 6.1, 2.4


def _chip_w(nm, filled):
    return tw(nm, CH_SZ, 700 if filled else 400) + 5.2


def _place(order, x_max, x_min, max_lev, gap=2.2):
    rects, segs, out = [], [], []
    for x, items in order:
        ws = [_chip_w(n, fl) for n, fl in items]
        cw = sum(ws) + gap * (len(ws) - 1)
        right = x + HOOK + cw <= x_max
        x0 = x + HOOK if right else x - HOOK - cw
        x0 = max(x0, x_min)
        if x0 + cw > x_max:
            return None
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
    rnd = random.Random(7)
    orders = [sorted(groups, key=lambda g: -g[0]), sorted(groups, key=lambda g: g[0])]
    for _ in range(300):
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
