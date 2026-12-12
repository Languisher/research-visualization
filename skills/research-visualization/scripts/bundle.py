"""Rebuild one evidence release from a canonical snapshot and verify the actual files."""

import csv
import json
import tempfile
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import ledger as L
from classification import taxonomy_tree
from priority import rank


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def table(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(fields)
        for row in rows:
            writer.writerow(
                [L.encode(row[k]) if isinstance(row[k], (list, dict)) else row[k] for k in fields]
            )


def audit_ids(papers, path):
    with Path(path).open(encoding="utf-8") as f:
        counts = Counter(r["id"] for r in csv.DictReader(f, delimiter="\t"))
    expected = Counter(w["id"] for w in papers)
    result = dict(
        rows=sum(counts.values()),
        unique=len(counts),
        missing=sorted(expected.keys() - counts.keys()),
        extra=sorted(counts.keys() - expected.keys()),
        repeated=sorted(k for k, n in counts.items() if n > 1),
    )
    result["ok"] = counts == expected and len(expected) == len(papers)
    return result


def snapshot(db, focus=()):
    scope = L.config(db)
    nominated = {k: json.loads(data) for k, data in db.execute("SELECT * FROM display")}
    selected = set(focus) | set(nominated)
    works = []
    for r in db.execute("SELECT * FROM works ORDER BY id"):
        if r["id"] not in selected and not r["revision"]:
            continue
        data = json.loads(r["data"])
        inherited = nominated.get(r["id"], {}) if not r["revision"] else {}
        data.update(inherited)
        w = {k: data.get(k) or "" for k in ("title", "source", "version", "date", "code_url")}
        w.update({k: r[k] for k in ("id", "status", "revision", "locator", "reason")})
        w["label"] = data.get("label") or w["title"]
        w["mechanisms"] = (
            data.get("mechanisms", []) if w["status"] in ("included", "boundary") else []
        )
        if inherited:
            w.update(
                mechanisms=inherited.get("mechanisms") or [],
                reason=inherited.get("reason") or r["reason"],
                locator=inherited.get("locator") or "",
            )
        if "decision" in data and w["status"] in ("included", "boundary"):
            w["card"] = {
                k: v for k, v in data["decision"].items() if k not in ("passage", "mechanisms")
            }
        works.append(w)
    by_id = {w["id"]: w for w in works}
    edges = []
    for a, b, detail in db.execute(
        "SELECT source,target,detail FROM edges ORDER BY source,target,detail"
    ):
        if a in by_id and b in by_id:
            e = dict(json.loads(detail), source=a, target=b)
            e.pop("passage", None)
            if e.get("revision") != by_id[a]["revision"] or by_id[a]["status"] not in (
                "included",
                "boundary",
            ):
                e.update(intent_verified=False, historical=True)
            edges.append(e)
    notes = db.execute("SELECT data,dependencies FROM analysis").fetchone()
    results, gaps = [], []
    coverage = L.coverage(db)
    if notes:
        annotations, dependencies = map(json.loads, notes)
        invalid = {
            k
            for k, h in dependencies.items()
            if k not in by_id or L.digest(L.work(db, k)["data"]) != h
        }
        results = [r for r in annotations.get("results", []) if r["work_id"] not in invalid]
        for gap in annotations.get("gaps", []):
            if invalid.intersection(gap["ids"]):
                gap.update(status="pending", evidence="Version changed. Recheck evidence.")
            gaps.append(gap)
        coverage["stale_dependencies"] = sorted(invalid)
        if invalid:
            coverage["scope_closed"] = False
    return dict(scope, works=works, edges=edges, coverage=coverage, results=results, gaps=gaps)


def projection(s):
    lanes = defaultdict(list)
    tree = {}
    for w in s["works"]:
        status = w["status"]
        if status == "excluded":
            continue
        mechanisms = w["mechanisms"]
        choices = [m for m in mechanisms if m["path"]]
        primary = next(
            (m for m in choices if m["role"] == "primary"), choices[0] if choices else None
        )
        chosen = primary["path"] if primary else ["Review queue", "Unclassified"]
        if status == "withdrawn":
            chosen = ["Review queue", "Withdrawn"]
        for path in [m["path"] for m in choices] or [chosen]:
            node = tree
            for part in path:
                node = node.setdefault(part, {})
            label = w["label"] + ("" if status == "included" else " · " + status.capitalize())
            if (w["id"], label) not in node.setdefault(None, []):
                node[None].append((w["id"], label))
        if w["date"]:
            L.source_url(w["source"])
            event = {k: w[k] for k in ("id", "title", "label", "date", "source", "status")}
            event.update(code_url=w.get("code_url"), mechanism=" / ".join(chosen))
            lanes[tuple(chosen)].append(event)

    def group(label, children):
        if None in children:
            return dict(name=label, items=[item[1] for item in children[None]])
        return dict(name=label, children=[group(k, v) for k, v in children.items()])

    from render import HUES

    groups = {}
    for path, events in sorted(lanes.items()):
        parent = " / ".join(path[:-1]) or "Mechanisms"
        groups.setdefault(parent, []).append(
            dict(name=path[-1], events=events, hue=HUES[(len(groups) - 1) % len(HUES)])
        )
    title = s.get("title", "Research evidence")
    timeline = dict(
        type="survey-timeline",
        title=title,
        width=1000,
        groups=[dict(name=k, lanes=v) for k, v in groups.items()],
    )
    taxonomy = dict(
        type="taxonomy",
        title=title + " by mechanism",
        width=720,
        subtitle="All assigned actions. Pending positions are provisional.",
        groups=[group(k, v) for k, v in tree.items()],
    )
    return timeline, taxonomy


def audit_links(works, files):
    expected = Counter(
        (w["id"], w["source"], w["date"], w["status"])
        for w in works
        if w["date"] and w["status"] != "excluded"
    )
    actual = Counter()
    for path in files:
        for el in ET.parse(path).iter():
            a = el.attrib
            if "data-work-id" in a:
                actual[a["data-work-id"], a.get("href"), a["data-date"], a["data-status"]] += 1
    if actual != expected:
        raise ValueError(
            f"Timeline differs: missing {list((expected - actual).items())[:3]}, extra {list((actual - expected).items())[:3]}"
        )
    return len(actual)


FIELDS = ("id", "label", "date", "status", "version", "source", "locator", "reason", "mechanisms")


def verify(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, value in manifest["files"].items():
        if Path(name).name != name or sha256((folder / name).read_bytes()).hexdigest() != value:
            raise ValueError(f"Missing or changed output: {name}")
    works = json.loads((folder / "snapshot.json").read_text())["works"]
    report = audit_ids(works, folder / "mechanisms.tsv")
    if not report["ok"]:
        raise ValueError(report)
    full = {w["id"]: w for w in works}
    with (folder / "mechanisms.tsv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            row["mechanisms"] = json.loads(row["mechanisms"])
            if any(full[row["id"]][k] != row[k] for k in FIELDS):
                raise ValueError("Mechanism row mismatch: " + row["id"])
    report["links"] = audit_links(works, [folder / f for f in manifest["timelines"]])
    return report


def publish(s, output, db=None, min_font=10):
    import explore
    from render import render_figure

    out = Path(output)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use an empty release directory, keeping prior results immutable")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "release"
        stage.mkdir()
        works = s["works"]
        if not works:
            raise ValueError("No body or selected evidence records to display")
        for w in works:
            L.source_url(w["source"])
            if w["status"] in ("included", "boundary", "excluded"):
                L.require(w, "version", "locator", "reason")
            if w["status"] == "included" and not w["mechanisms"]:
                raise ValueError("Included work has no mechanism")
        tree = taxonomy_tree(s.get("taxonomy", []), works)
        write_json(stage / "taxonomy-tree.json", tree)
        write_json(stage / "snapshot.json", s)
        table(stage / "mechanisms.tsv", FIELDS, works)
        table(
            stage / "relations.tsv",
            ("source", "target", "type", "url", "version", "locator", "reason"),
            ({"version": "", "locator": "", "reason": ""} | e for e in s["edges"]),
        )
        write_json(stage / "coverage.json", s["coverage"])
        with (stage / "cards.md").open("w", encoding="utf-8") as file:
            for w in works:
                print(f"## {w['label']} · {w['id']} · {w['status']}\n", file=file)
                print(f"[{w['title']}]({w['source']}) · {w['version']} · {w['locator']}\n", file=file)
                print(w["reason"], file=file)
                for key in (
                    "research_question",
                    "motivation",
                    "observation",
                    "related_work",
                    "limits",
                ):
                    if w.get("card", {}).get(key):
                        print(f"\n**{key.replace('_', ' ').title()}**　{w['card'][key]}", file=file)
                for m in w["mechanisms"]:
                    path = " / ".join(m["path"]) or "Unclassified"
                    print(
                        f"\n- [{path}]({m['source']}) · {m['role']} · {m['action']} · {m['cost']}",
                        file=file,
                    )
                print(file=file)
        if db is not None:
            table(
                stage / "queue.tsv",
                ("id", "title", "status", "paths", "parents", "channels", "score", "selection"),
                rank(db, feedback_order=False),
            )
            table(
                stage / "versions.tsv",
                ("work", "revision", "title", "version", "source", "hash"),
                (
                    dict(json.loads(r[2]), work=r[0], revision=r[1])
                    for r in db.execute(
                        "SELECT work,revision,data FROM history WHERE kind='version' ORDER BY rowid"
                    )
                ),
            )
            table(
                stage / "tasks.tsv",
                ("root", "revision", "channel", "cursor", "status", "error"),
                L.current_tasks(db),
            )
            table(
                stage / "discoveries.tsv",
                ("work", "parent", "channel", "origin", "position"),
                db.execute(
                    "SELECT work,parent,channel,origin,position FROM paths ORDER BY work,parent,channel,origin,position"
                ),
            )
            table(
                stage / "invalidations.tsv",
                ("work", "affected", "why", "revision"),
                db.execute("SELECT * FROM changes"),
            )
        explore.export(s, stage)
        timeline, taxonomy = projection(s)
        paths = []
        if taxonomy["groups"]:
            write_json(stage / "taxonomy.json", taxonomy)
            render_figure(taxonomy, stage, name="taxonomy")
        if timeline["groups"]:
            write_json(stage / "timeline.json", timeline)
            paths = render_figure(
                timeline, stage, name="timeline", projection_width=900, min_font_px=min_font
            )
        menu = "".join(f'<a href="{p.name}">Timeline {i}</a>' for i, p in enumerate(paths, 1))
        if taxonomy["groups"]:
            menu += '<a href="taxonomy.svg">Tree</a>'
        menu += '<a href="cards.md">Cards</a><a href="mechanisms.tsv">Evidence table</a><a href="coverage.json">Coverage</a>'
        cover = s["coverage"]
        message = (
            ("Scope closed" if cover["scope_closed"] else "Open review")
            + f" · {cover['open_works']:,} unresolved records · {cover['open_tasks']:,} unfinished searches or reading tasks"
        )
        index = stage / "index.html"
        html = index.read_text(encoding="utf-8").replace("</header>", f"<p>{message}</p></header>", 1)
        index.write_text(html.replace("</nav>", menu + "</nav>", 1), encoding="utf-8")
        hashes = {
            f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(stage.iterdir()) if f.is_file()
        }
        write_json(stage / "manifest.json", dict(files=hashes, timelines=[f.name for f in paths]))
        report = verify(stage)
        stage.replace(out)
    return report
