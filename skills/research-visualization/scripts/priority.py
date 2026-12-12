"""Label feedback changes reading order only. All unreviewed works stay in the queue."""

import re
from collections import Counter, defaultdict
from math import log, sqrt


def terms(text):
    return set(re.findall(r"[\w-]{3,}", text.casefold()))


def rank(db, holdout=(), *, feedback_order=True):
    held = set(holdout)
    feedback = {k: Counter() for k in ("included", "excluded")}
    n = Counter()
    for key, title, status in db.execute(
        "SELECT id,title,status FROM works WHERE status IN ('included','excluded')"
    ):
        if key not in held:
            n[status] += 1
            feedback[status].update(terms(title))
    weights = (
        {
            word: log((feedback["included"][word] + 1) / (n["included"] + 2))
            - log((feedback["excluded"][word] + 1) / (n["excluded"] + 2))
            for word in set().union(*feedback.values())
        }
        if sum(n.values())
        else {}
    )
    bridges = defaultdict(set)
    for k, parent in db.execute("SELECT DISTINCT work,parent FROM paths WHERE parent!=''"):
        bridges[k].add(parent)
    rows = []
    for key, title, status, paths, channels in db.execute("""
        SELECT w.id,w.title,w.status,count(*),count(DISTINCT p.channel)
        FROM works w JOIN paths p ON w.id=p.work GROUP BY w.id ORDER BY w.rowid"""):
        if status in ("excluded", "boundary", "included", "withdrawn") and key not in held:
            continue
        tokens = terms(title)
        affinity = sum(weights.get(t, 0) for t in sorted(tokens)) / sqrt(max(1, len(tokens)))
        cross = len(bridges[key])
        score = affinity + log(1 + cross) + log(channels)
        rows.append(
            dict(
                id=key,
                title=title,
                status=status,
                paths=paths,
                channels=channels,
                parents=cross,
                affinity=round(affinity, 5),
                score=round(score, 5),
            )
        )
    if not feedback_order:
        return [dict(row, selection="fifo") for row in rows]
    ordered = sorted(rows, key=lambda x: (-x["score"], x["id"]))
    queue = []
    selected = set()
    by_age = iter(rows)
    by_score = iter(ordered)
    while len(queue) < len(rows):
        strategy = "age" if len(queue) % 5 == 4 else "score"
        it = by_age if strategy == "age" else by_score
        row = next(x for x in it if x["id"] not in selected)
        selected.add(row["id"])
        queue.append(dict(row, selection=strategy))
    return queue


def evaluate(db, targets, budget):
    if not targets or budget <= 0:
        raise ValueError("Provide holdout IDs and a positive reading budget")
    labels = set(targets)
    ranked = [x["id"] for x in rank(db, labels)]
    pool = set(ranked)
    if labels - pool:
        raise ValueError("Missing holdout: " + str(sorted(labels - pool)))
    fifo = [row[0] for row in db.execute("SELECT id FROM works ORDER BY rowid") if row[0] in pool]

    def metrics(order):
        positions = {k: i for i, k in enumerate(order, 1) if k in labels}
        return dict(
            first=min(positions.values()),
            found=sum(i <= budget for i in positions.values()),
            positions=positions,
        )

    return dict(
        pool=len(pool), budget=budget, targets=len(labels), fifo=metrics(fifo), ranked=metrics(ranked)
    )
