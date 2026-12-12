"""Review a scoped literature queue and export a self-auditing evidence release."""

import argparse
import json
import sys
from pathlib import Path

import ledger as L
import reading
from priority import evaluate, rank


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def event(db, e, base):
    kind = e["op"]
    if kind == "taxonomy":
        return L.revise_taxonomy(db, e["nodes"], e["reason"])
    if kind == "refresh":
        return L.refresh(db, e["cutoff"], e["round"], e.get("searches", []))
    if kind == "discover":
        L.require(e, "origin", "channel", "position")
        return L.discover(
            db, e["work"], e.get("parent", ""), e["channel"], e["origin"], e["position"]
        )
    if kind == "nominate":
        return L.nominate(db, e["work"])
    if kind == "analysis":
        return L.annotate(db, e["notes"])
    if kind == "alias":
        return L.alias(db, e["id"], e["alias"], e["proof"])
    if kind == "document":
        return reading.ingest(db, e["work"], base / e["file"])
    if kind == "withdraw":
        return L.attach(db, dict(e["work"], withdrawn=True))
    if kind == "block":
        return L.block(db, e["id"], e["attempts"])
    if kind == "review":
        return L.decide(db, e["decision"])
    if kind == "approve":
        return L.approve(db, e["id"], e["decision_hash"], e["approval"])
    if kind == "page":
        return L.page(db, e["page"])
    if kind == "edge":
        return L.relation(db, e["edge"])
    raise ValueError(f"Unknown operation {kind}")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="cmd", required=True)
    for name in (
        "init",
        "apply",
        "bridge",
        "status",
        "next",
        "read",
        "fetch",
        "export",
        "evaluate",
        "audit",
        "check",
    ):
        sub = cli.add_parser(name)
        if name not in ("audit", "check"):
            sub.add_argument("database", type=Path)
        if name == "init":
            sub.add_argument("scope", type=Path)
        elif name == "bridge":
            sub.add_argument("snapshot", type=Path)
        elif name == "apply":
            sub.add_argument("operations", type=Path)
        elif name == "read":
            sub.add_argument("id")
            sub.add_argument("--match", default="")
            sub.add_argument("--limit", type=int, default=4000)
            sub.add_argument("--start", type=int, default=0)
        elif name == "next":
            sub.add_argument("--limit", type=int, default=10)
            sub.add_argument("--rank", action="store_true")
        elif name == "fetch":
            sub.add_argument("channel")
            sub.add_argument("--root", default="")
            sub.add_argument("--openalex-id", default="")
            sub.add_argument("--pages", type=int, default=1)
        elif name == "evaluate":
            sub.add_argument("holdout", type=Path)
            sub.add_argument("--budget", type=int, required=True)
        elif name == "export":
            sub.add_argument("out", type=Path)
            sub.add_argument("--min-font", type=float, default=10)
            sub.add_argument("--require-closed", action="store_true")
        elif name == "audit":
            sub.add_argument("papers")
            sub.add_argument("table")
        elif name == "check":
            sub.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.cmd in ("audit", "check"):
        import bundle

        return (
            bundle.verify(args.out)
            if args.cmd == "check"
            else bundle.audit_ids(read(args.papers), args.table)
        )
    db = L.connect(args.database, read(args.scope) if args.cmd == "init" else None)
    if args.cmd == "bridge":
        with db:
            return reading.bridge(db, read(args.snapshot), str(args.snapshot))
    if args.cmd == "apply":
        for number, line in enumerate(args.operations.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    with db:
                        event(db, json.loads(line), args.operations.parent)
                except (KeyError, ValueError, OSError) as exc:
                    raise ValueError(f"Line {number}: {exc}") from exc
    if args.cmd == "read":
        return reading.context(db, args.id, args.match, args.limit, args.start)
    if args.cmd == "next":
        if args.limit < 1:
            raise ValueError("Positive --limit required")
        return dict(
            coverage=L.coverage(db),
            queue=rank(db, feedback_order=args.rank)[: args.limit],
            tasks=[t for t in L.current_tasks(db) if t["status"] != "done"][: args.limit],
            alerts=[dict(r) for r in db.execute("SELECT * FROM alerts LIMIT ?", (args.limit,))],
            proposals=[
                dict(id=r[0], decision_hash=L.digest(r[1]), reason=r[2])
                for r in db.execute(
                    "SELECT id,data,reason FROM works WHERE status='proposed' ORDER BY id LIMIT ?",
                    (args.limit,),
                )
            ],
        )
    if args.cmd == "evaluate":
        return evaluate(db, read(args.holdout), args.budget)
    if args.cmd == "fetch":
        if args.pages < 1:
            raise ValueError("Positive --pages required")
        for _ in range(args.pages):
            t = next(
                (
                    x
                    for x in L.current_tasks(db)
                    if x["root"] == args.root and x["channel"] == args.channel
                ),
                None,
            )
            if not t:
                raise ValueError("No matching active task")
            if t["status"] == "done":
                break
            with db:
                p = reading.fetch_openalex(db, t, args.openalex_id)
            if p.get("error"):
                raise ValueError("Fetch recorded for retry: " + p["error"])
    if args.cmd == "export":
        import bundle

        s = bundle.snapshot(db)
        if args.require_closed and not s["coverage"]["scope_closed"]:
            raise ValueError("Unresolved evidence or unfinished expansion tasks remain")
        return bundle.publish(s, args.out, db, args.min_font)
    return L.coverage(db)


if __name__ == "__main__":
    try:
        result = run()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("ok") is False:
            sys.exit(1)
    except (ValueError, TypeError, KeyError, OSError, L.sqlite3.Error) as exc:
        sys.exit(f"Review error: {exc}")
