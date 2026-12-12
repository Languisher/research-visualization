"""One review per database. A decision and its expansion tasks commit together."""

import hashlib
import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

SECTIONS = ("introduction", "methods", "related", "baselines", "appendix", "references")
FINAL = ("included", "boundary", "excluded", "withdrawn")
SCHEMA = """
CREATE TABLE IF NOT EXISTS display(work TEXT PRIMARY KEY REFERENCES works, data TEXT);
CREATE TABLE IF NOT EXISTS analysis(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT, dependencies TEXT);
CREATE TABLE IF NOT EXISTS alerts(work TEXT REFERENCES works, fingerprint TEXT, notice TEXT, PRIMARY KEY(work,fingerprint));
CREATE TABLE IF NOT EXISTS scope(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT);
CREATE TABLE IF NOT EXISTS works(id TEXT PRIMARY KEY, title TEXT, status TEXT, data TEXT,
 revision TEXT DEFAULT '', reason TEXT DEFAULT '', locator TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS paths(work TEXT REFERENCES works, parent TEXT, channel TEXT,
 origin TEXT, position TEXT, detail TEXT, PRIMARY KEY(work,parent,channel,origin,position,detail));
CREATE TABLE IF NOT EXISTS aliases(alias TEXT PRIMARY KEY, work TEXT REFERENCES works, proof TEXT);
CREATE TABLE IF NOT EXISTS history(work TEXT, revision TEXT, kind TEXT, data TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(work,revision,kind,data));
CREATE TABLE IF NOT EXISTS documents(hash TEXT PRIMARY KEY, body TEXT);
CREATE TABLE IF NOT EXISTS tasks(root TEXT, revision TEXT, channel TEXT, cursor TEXT, status TEXT, error TEXT,
 PRIMARY KEY(root,revision,channel));
CREATE TABLE IF NOT EXISTS pages(root TEXT, revision TEXT, channel TEXT, cursor TEXT, digest TEXT, data TEXT,
 PRIMARY KEY(root,revision,channel,cursor));
CREATE TABLE IF NOT EXISTS edges(source TEXT,target TEXT,detail TEXT, PRIMARY KEY(source,target,detail));
CREATE TABLE IF NOT EXISTS changes(work TEXT, affected TEXT, why TEXT, revision TEXT, PRIMARY KEY(work,affected,why,revision));
"""


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def require(d, *names):
    for k in names:
        if not isinstance(d.get(k), str) or not d[k].strip():
            raise ValueError(f"{k} is required")


def source_url(value):
    url = urlsplit(value)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ValueError("A primary http(s) URL is required")
    return value


def connect(path, scope=None):
    if scope is None and not Path(path).exists():
        raise ValueError("Initialize the review first")
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    if scope is not None:
        if scope.get("taxonomy"):
            from classification import validate_taxonomy

            validate_taxonomy(scope["taxonomy"])
        require(scope, "question", "cutoff", "boundary")
        date.fromisoformat(scope["cutoff"])
        for key in ("indexes", "searches"):
            if (
                not isinstance(scope.get(key), list)
                or not scope[key]
                or any(not isinstance(i, str) or not i.strip() for i in scope[key])
            ):
                raise ValueError(f"Declare at least one {key} entry")
        with db:
            db.execute("INSERT OR IGNORE INTO scope VALUES(1,?)", (encode(scope),))
            if config(db) != scope:
                raise ValueError("Scope changed. Start a separate review.")
            for query in scope["searches"]:
                schedule(db, "", "", "search:" + query)
    config(db)
    return db


def config(db):
    row = db.execute("SELECT data FROM scope").fetchone()
    if not row:
        raise ValueError("No review scope")
    return json.loads(row[0])


def canonical(db, key):
    row = db.execute("SELECT work FROM aliases WHERE alias=?", (key,)).fetchone()
    return row[0] if row else key


def work(db, key):
    row = db.execute("SELECT * FROM works WHERE id=?", (canonical(db, key),)).fetchone()
    if not row:
        raise ValueError(f"Unknown work {key}")
    return dict(row)


def discover(db, item, parent, channel, origin, position):
    require(item, "id")
    if not (origin and channel and str(position)):
        raise ValueError("Record discovery channel, origin and position")
    key = canonical(db, item["id"])
    title = item.get("title") or item.get("label") or key
    db.execute(
        "INSERT OR IGNORE INTO works(id,title,status,data) VALUES(?,?,'pending',?)",
        (key, title, encode({**item, "id": key, "title": title})),
    )
    if channel in ("publisher", "version") or item.get("withdrawn") or item.get("version"):
        current = work(db, key)
        record = json.loads(current["data"])
        conflict = any(item.get(k) and item[k] != record.get(k) for k in ("withdrawn", "version"))
        conflict |= (
            channel in ("publisher", "version")
            and item.get("title", current["title"]) != current["title"]
        )
        if conflict and current["revision"]:
            notice = encode([item, origin, position])
            fp = digest(notice)
            db.execute("INSERT OR IGNORE INTO alerts VALUES(?,?,?)", (key, fp, notice))
            invalidate(db, key, current["revision"], "version alert")
            db.execute("UPDATE works SET status='stale' WHERE id=?", (key,))
    db.execute(
        "INSERT OR IGNORE INTO paths VALUES(?,?,?,?,?,?)",
        (key, canonical(db, parent), channel, origin, str(position), encode(item)),
    )
    return key


def alias(db, key, alias_id, proof):
    key = work(db, key)["id"]
    if not alias_id or alias_id == key or not proof.strip():
        raise ValueError("Provide two distinct identities and identity evidence")
    existing = canonical(db, alias_id)
    if existing == key:
        return
    if existing != alias_id:
        raise ValueError("Alias already belongs to a different work")
    old = db.execute("SELECT * FROM works WHERE id=?", (alias_id,)).fetchone()
    if old:
        if (
            old["revision"]
            or old["status"] != "pending"
            or db.execute("SELECT 1 FROM display WHERE work=?", (alias_id,)).fetchone()
        ):
            raise ValueError("Reconcile two reviewed versions manually before linking them")
        for table, field in (
            ("paths", "work"),
            ("paths", "parent"),
            ("edges", "source"),
            ("edges", "target"),
            ("aliases", "work"),
        ):
            db.execute(f"UPDATE OR IGNORE {table} SET {field}=? WHERE {field}=?", (key, alias_id))
            db.execute(f"DELETE FROM {table} WHERE {field}=?", (alias_id,))
        db.execute("DELETE FROM works WHERE id=?", (alias_id,))
        db.execute("DELETE FROM edges WHERE source=target")
    db.execute("INSERT INTO aliases VALUES(?,?,?)", (alias_id, key, proof))


def schedule(db, key, rev, channel):
    db.execute("INSERT OR IGNORE INTO tasks VALUES(?,?,?,'*','open','')", (key, rev, channel))


def current_tasks(db):
    return [
        dict(x)
        for x in db.execute("""SELECT t.* FROM tasks t LEFT JOIN works w ON w.id=t.root
        WHERE (root='' OR (w.revision=t.revision AND w.status IN ('included','boundary')))
        ORDER BY root,channel""")
    ]


def invalidate(db, key, rev, reason):
    affected = {key}
    for r in db.execute("SELECT source,target FROM edges WHERE source=? OR target=?", (key, key)):
        affected.update(r)
    for k in affected:
        db.execute("INSERT OR IGNORE INTO changes VALUES(?,?,?,?)", (key, k, reason, rev))


def remember(db, key, rev, kind, data):
    db.execute(
        "INSERT OR IGNORE INTO history(work,revision,kind,data) VALUES(?,?,?,?)",
        (key, rev, kind, encode(data)),
    )


def attach(db, item, text=""):
    """Register immutable document content, including a withdrawal without a body."""
    require(item, "id", "title", "version", "source")
    source_url(item["source"])
    old = work(db, item["id"])
    key = old["id"]
    withdrawn = item.get("withdrawn") is True
    if withdrawn:
        require(item, "notice")
    elif not text.strip():
        raise ValueError("Attach body text, not an abstract URL")
    h = digest(text)
    rev = digest(
        encode([item["version"], item["title"], h, withdrawn, item["source"], item.get("notice")])
    )
    for fp, notice in db.execute(
        "SELECT fingerprint,notice FROM alerts WHERE work=?", (key,)
    ).fetchall():
        metadata = json.loads(notice)[0]
        if all(
            metadata[k] == item.get(k) for k in ("withdrawn", "version", "title") if k in metadata
        ):
            db.execute("DELETE FROM alerts WHERE work=? AND fingerprint=?", (key, fp))
    if old["revision"] == rev:
        return rev
    if db.execute(
        "SELECT 1 FROM history WHERE work=? AND revision=? AND kind='version'", (key, rev)
    ).fetchone():
        raise ValueError("Obsolete document replay; use its current revision")
    if old["revision"]:
        invalidate(db, key, rev, "withdrawal" if withdrawn else "revision")
    record = {**json.loads(old["data"]), **item, "id": key, "hash": h}
    for name in ("decision", "mechanisms", "notice", "withdrawn", "locator", "reason", "status"):
        if name not in item:
            record.pop(name, None)
    if not withdrawn:
        db.execute("INSERT OR IGNORE INTO documents VALUES(?,?)", (h, text))
    remember(db, key, rev, "version", record)
    status = "withdrawn" if withdrawn else ("stale" if old["revision"] else "pending")
    db.execute(
        "UPDATE works SET title=?,revision=?,data=?,status=?,locator='',reason=? WHERE id=?",
        (item["title"], rev, encode(record), status, item.get("notice", ""), key),
    )
    return rev


def block(db, key, attempts):
    w = work(db, key)
    if (
        w["status"] not in ("pending", "blocked", "stale")
        or not isinstance(attempts, list)
        or not attempts
    ):
        raise ValueError("Record each failed route on an unreviewed work")
    for a in attempts:
        require(a, "url", "error")
    remember(db, w["id"], w["revision"], "blocked", attempts)
    db.execute("UPDATE works SET status='blocked',reason=? WHERE id=?", (encode(attempts), w["id"]))


def body(db, w):
    row = db.execute(
        "SELECT body FROM documents WHERE hash=?", (json.loads(w["data"]).get("hash"),)
    ).fetchone()
    if not row or w["status"] == "withdrawn":
        raise ValueError("A readable active document version is required")
    return row[0]


def evidence_window(db, w, anchor):
    text = body(db, w)
    if not re.fullmatch(r"(?:[SsAa]\w*(?:\.[\w-]+)*|page=\d+|section:[^\]\n]+)", anchor):
        raise ValueError("Supply a body section or page anchor, not a title or a bibliography")
    mark = f"[{anchor}]"
    if text.count(mark) != 1:
        raise ValueError(f"Missing or ambiguous body anchor {mark}")
    window = text.split(mark, 1)[1]
    marks = r"\[([SA]\w*(?:\.[\w-]+)*|page=\d+|section:[^\]\n]+|bib)\]|(?:^|\n)\s*(?:References|Bibliography)\s*\n"
    for m in re.finditer(marks, window, flags=re.I):
        if re.search(r"\.(?:F|T|tab|fig)\d", m[1] or "", flags=re.I):
            continue
        if not (m[1] or "").startswith(anchor + "."):
            window = window[: m.start()]
            break
    return " ".join(window.split())


def check_passage(db, w, anchor, passage):
    window = evidence_window(db, w, anchor)
    quote = " ".join(passage.split())
    if len(quote) < 16 or quote not in window:
        raise ValueError("Passage not found within the stated body anchor")


def decide(db, d):
    require(
        d,
        "id",
        "revision",
        "version",
        "locator",
        "reason",
        "reviewer",
        "passage",
        "status",
        "section",
    )
    w = work(db, d["id"])
    key, rev = w["id"], w["revision"]
    data = json.loads(w["data"])
    if rev != d["revision"] or d["version"] != data.get("version"):
        raise ValueError("Evidence version no longer current")
    if key.startswith("unresolved:"):
        raise ValueError("Confirm identity before deciding")
    if d["section"] not in (
        "methods",
        "implementation",
        "experiment",
        "appendix",
        "proof",
        "analysis",
    ):
        raise ValueError("Read the relevant body section before deciding")
    require(d, "anchor")
    if d["anchor"].startswith("section:") and d["anchor"].partition(":")[2].strip().lower() in (
        "references",
        "abstract",
        "bibliography",
        "title",
    ):
        raise ValueError("Read methods rather than front matter or references")
    check_passage(db, w, d["anchor"], d["passage"])
    if db.execute("SELECT 1 FROM alerts WHERE work=?", (key,)).fetchone():
        raise ValueError("Resolve version alerts first")
    status = d["status"]
    if status not in ("included", "boundary", "proposed"):
        raise ValueError("Use proposed, then approve a specific exclusion")
    if status in ("included", "boundary"):
        for m in d.get("mechanisms", []):
            source_url(m["source"])
            fragment = urlsplit(m["source"]).fragment
            if fragment and fragment.startswith(("S", "A", "page=", "section:")):
                if "[" + fragment + "]" not in body(db, w):
                    raise ValueError(f"Unknown mechanism locator: {fragment}")
            if m["source"].split("#")[0] != data["source"].split("#")[0]:
                raise ValueError("Mechanism must cite the reviewed body version")
        require(d, "research_question", "motivation", "observation", "related_work", "limits")
        if status == "included" and not d.get("mechanisms"):
            raise ValueError("Specify supported mechanism(s)")
        from classification import validate_taxonomy

        validate_taxonomy(
            config(db).get("taxonomy", []),
            [dict(data, status=status, mechanisms=d.get("mechanisms", []))],
        )
        for channel in list(SECTIONS) + ["forward:" + i for i in config(db)["indexes"]]:
            schedule(db, key, rev, channel)
    if data.get("decision") == d and (
        w["status"] == status or (w["status"] == "excluded" and status == "proposed")
    ):
        return
    if data.get("decision"):
        invalidate(db, key, rev, "decision")
    data.update(decision=d, mechanisms=d.get("mechanisms", []) if status != "proposed" else [])
    remember(db, key, rev, "review", d)
    db.execute(
        "UPDATE works SET data=?,status=?,reason=?,locator=? WHERE id=?",
        (encode(data), status, d["reason"], d["locator"], key),
    )


def approve(db, key, decision_hash, approval):
    w = work(db, key)
    if not approval.strip() or w["status"] != "proposed" or digest(w["data"]) != decision_hash:
        raise ValueError("Approval must refer to the current proposal")
    remember(
        db, w["id"], w["revision"], "exclusion", dict(approval=approval, decision_hash=decision_hash)
    )
    db.execute("UPDATE works SET status='excluded' WHERE id=?", (w["id"],))


def relation(db, edge):
    require(edge, "source", "target", "type", "url")
    source_url(edge["url"])
    a, b = (work(db, edge[k]) for k in ("source", "target"))
    if a["id"] == b["id"]:
        raise ValueError("Self relation")
    if edge["type"] not in ("bibliography", "indexed citation", "review contrast"):
        require(edge, "version", "locator", "reason")
        if edge["url"].split("#")[0] != json.loads(a["data"]).get("source", "").split("#")[0]:
            raise ValueError("Relation must cite the checked version")
        if not a["revision"] or edge["version"] != json.loads(a["data"]).get("version"):
            raise ValueError("Bind intent to a checked citing version")
        if a["status"] not in ("included", "boundary"):
            raise ValueError("Citing body not reviewed")
    if edge.get("intent_verified"):
        require(edge, "anchor", "passage")
        check_passage(db, a, edge["anchor"], edge["passage"])
    e = dict(edge, source=a["id"], target=b["id"], revision=a["revision"])
    db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)", (a["id"], b["id"], encode(e)))


def _register_page_items(db, p, job):
    root, rev, channel = job
    w = work(db, root) if root else None
    for i, x in enumerate(p.get("items", [])):
        pos = x.get("position") or f"{p['cursor']}:{i + 1}"
        candidate = dict(x)
        if not candidate.get("id"):
            require(x, "title")
            candidate["id"] = "unresolved:" + digest(encode([job, p["origin"], pos, x["title"]]))
        k = discover(db, candidate, root, channel, p["origin"], pos)
        if root and root != k:
            a, b = (k, root) if channel.startswith("forward:") else (root, k)
            relation(
                db,
                dict(
                    source=a,
                    target=b,
                    type="indexed citation" if a == k else "bibliography",
                    url=p["origin"],
                    locator=str(pos),
                    version="" if a == k else json.loads(w["data"])["version"],
                    reason=channel,
                ),
            )


def page(db, p):
    """Apply one complete page. The caller wraps this in a single transaction."""
    require(p, "channel", "cursor", "origin", "checked")
    date.fromisoformat(p["checked"])
    root, rev, channel = p.get("root", ""), p.get("revision", ""), p["channel"]
    if root:
        w = work(db, root)
        if w["revision"] != rev or w["status"] not in ("included", "boundary"):
            raise ValueError("Inactive expansion root")
    job = (root, rev, channel)
    t = db.execute("SELECT * FROM tasks WHERE root=? AND revision=? AND channel=?", job).fetchone()
    if not t:
        raise ValueError("Unknown task")
    page_id = job + (p["cursor"],)
    prev = db.execute(
        "SELECT digest FROM pages WHERE root=? AND revision=? AND channel=? AND cursor=?", page_id
    ).fetchone()
    fingerprint = digest(encode(p))
    if prev:
        if prev[0] != fingerprint:
            raise ValueError("Page changed; start a new search round")
        return
    if t["cursor"] != p["cursor"] or t["status"] == "done":
        raise ValueError("Unexpected cursor")
    if p.get("error"):
        _register_page_items(db, p, job)
        remember(db, root, rev, "fetch_error", p)
        db.execute(
            "UPDATE tasks SET status='retry',error=? WHERE root=? AND revision=? AND channel=?",
            (p["error"],) + job,
        )
        return
    if not isinstance(p.get("items"), list) or "next" not in p:
        raise ValueError("Incomplete page")
    nxt = p["next"]
    if (
        channel in SECTIONS
        and p["origin"].split("#")[0] != json.loads(w["data"])["source"].split("#")[0]
    ):
        raise ValueError("Section page must cite the reviewed version")
    if nxt is None:
        require(p, "terminal")
    elif (
        not isinstance(nxt, str)
        or not nxt
        or nxt == p["cursor"]
        or db.execute(
            "SELECT 1 FROM pages WHERE root=? AND revision=? AND channel=? AND cursor=?", job + (nxt,)
        ).fetchone()
    ):
        raise ValueError("Cursor cycle")
    _register_page_items(db, p, job)
    db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?)", page_id + (fingerprint, encode(p)))
    db.execute(
        "UPDATE tasks SET cursor=?,status=?,error='' WHERE root=? AND revision=? AND channel=?",
        (nxt or "", "done" if nxt is None else "open") + job,
    )


def coverage(db):
    counts = dict(db.execute("SELECT status,count(*) FROM works GROUP BY status"))
    todo = [t for t in current_tasks(db) if t["status"] != "done"]
    unresolved = db.execute("SELECT count(*) FROM works WHERE id LIKE 'unresolved:%'").fetchone()[0]
    active = sum(counts.get(k, 0) for k in ("included", "boundary"))
    pending = sum(v for k, v in counts.items() if k not in FINAL)
    analysis = db.execute("SELECT dependencies FROM analysis").fetchone()
    invalid = (
        []
        if not analysis
        else [k for k, h in json.loads(analysis[0]).items() if digest(work(db, k)["data"]) != h]
    )
    alerts = db.execute("SELECT count(*) FROM alerts").fetchone()[0]
    return dict(
        statuses=counts,
        stale_dependencies=invalid,
        version_alerts=alerts,
        unresolved=unresolved,
        open_works=pending,
        open_tasks=len(todo),
        retry=sum(t["status"] == "retry" for t in todo),
        paths=db.execute("SELECT count(*) FROM paths").fetchone()[0],
        scope_closed=bool(active and not (unresolved or pending or todo or alerts or invalid)),
    )


def nominate(db, item):
    """Preserve an inherited display position without accepting its topic judgment."""
    require(item, "id", "title", "label", "source")
    source_url(item["source"])
    w = work(db, item["id"])
    if w["id"] != item["id"]:
        raise ValueError("Use the canonical ID")
    clean = {
        k: item.get(k)
        for k in (
            "title",
            "label",
            "source",
            "date",
            "code_url",
            "version",
            "locator",
            "reason",
            "mechanisms",
        )
    }
    for m in clean["mechanisms"] or []:
        if m["facets"].get("evidence_status") not in ("provisional", "unclassified"):
            raise ValueError("Only provisional positions can be inherited")
    db.execute("INSERT OR REPLACE INTO display VALUES(?,?)", (w["id"], encode(clean)))


def annotate(db, notes):
    """Freeze result and gap dependencies at the reviewed versions used for analysis."""
    for r in notes.get("results", []):
        require(r, "work_id")
        w = work(db, r["work_id"])
        if (
            w["status"] not in ("included", "boundary")
            or r["version"] != json.loads(w["data"])["version"]
        ):
            raise ValueError("A result must use the active reviewed version")
    ids = {r["work_id"] for r in notes.get("results", [])}
    for g in notes.get("gaps", []):
        ids.update(g["ids"])
        if g["status"] == "observed" and (
            not g["ids"]
            or any(work(db, k)["status"] not in ("included", "boundary") for k in g["ids"])
        ):
            raise ValueError("Observed gaps need reviewed source(s)")
    deps = {k: digest(work(db, k)["data"]) for k in ids}
    db.execute("INSERT OR REPLACE INTO analysis VALUES(1,?,?)", (encode(notes), encode(deps)))


def refresh(db, cutoff, event_id, searches=()):
    """Recheck all indexes through the new cutoff while keeping old responses auditable."""
    cfg = config(db)
    if db.execute(
        "SELECT 1 FROM history WHERE kind='refresh' AND revision=?", (event_id,)
    ).fetchone():
        return
    if not event_id or date.fromisoformat(cutoff) < date.fromisoformat(cfg["cutoff"]):
        raise ValueError("Supply a new round ID and a nondecreasing cutoff")
    if any(not isinstance(q, str) or not q.strip() for q in searches):
        raise ValueError("Supply non-empty queries")
    for t in current_tasks(db):
        if not t["channel"].startswith(("search:", "forward:")):
            continue
        if t["status"] != "done":
            raise ValueError("Finish or retry incomplete index tasks before replacing their cursors")
    for task in current_tasks(db):
        if task["channel"].startswith(("search:", "forward:")):
            key = tuple(task[k] for k in ("root", "revision", "channel"))
            for r in db.execute(
                "SELECT data FROM pages WHERE root=? AND revision=? AND channel=?", key
            ):
                remember(db, key[0], event_id, "archived_page", json.loads(r[0]))
            db.execute("DELETE FROM pages WHERE root=? AND revision=? AND channel=?", key)
            db.execute(
                "UPDATE tasks SET cursor='*',status='open' WHERE root=? AND revision=? AND channel=?",
                key,
            )
    remember(
        db,
        "",
        event_id,
        "refresh",
        dict(before=cfg["cutoff"], after=cutoff, additional_queries=list(searches)),
    )
    cfg.update(cutoff=cutoff, searches=list(dict.fromkeys([*cfg["searches"], *searches])))
    db.execute("UPDATE scope SET data=?", (encode(cfg),))
    for q in cfg["searches"]:
        schedule(db, "", "", "search:" + q)


def revise_taxonomy(db, taxonomy, reason):
    from classification import validate_taxonomy

    if not reason.strip() or not taxonomy:
        raise ValueError("Record the change of criterion and the replacement tree")
    validate_taxonomy(taxonomy)
    cfg = config(db)
    old = cfg.get("taxonomy", [])
    if taxonomy == old:
        return

    def branches(rows):
        return {tuple(r["path"]): r for r in rows}

    previous, current = branches(old), branches(taxonomy)
    changed = {p[:-1] for p in set(previous) | set(current) if previous.get(p) != current.get(p)}

    def touched(record):
        return any(
            tuple(m["path"][: len(p)]) == p
            for m in record.get("mechanisms", [])
            if m["path"]
            for p in changed
        )

    revision = digest(encode(taxonomy))
    remember(db, "", revision, "taxonomy", dict(old=old, new=taxonomy, reason=reason))
    for w in db.execute(
        "SELECT id,data FROM works WHERE status IN ('included','boundary')"
    ).fetchall():
        data = json.loads(w["data"])
        if touched(data):
            invalidate(db, w["id"], revision, "taxonomy")
            data["taxonomy_revision"] = revision
            db.execute(
                "UPDATE works SET status='stale',data=?,reason=? WHERE id=?",
                (encode(data), "Reassess classification: " + reason, w["id"]),
            )
    for key, raw in db.execute("SELECT * FROM display").fetchall():
        data = json.loads(raw)
        if touched(data):
            remember(db, key, revision, "prior_display", data)
            data.update(mechanisms=[], reason="Old classification requires review.")
            db.execute("UPDATE display SET data=? WHERE work=?", (encode(data), key))
    cfg["taxonomy"] = taxonomy
    db.execute("UPDATE scope SET data=?", (encode(cfg),))
