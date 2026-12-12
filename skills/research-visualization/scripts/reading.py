"""Harvest evidence without treating parser success as completion of a reading task."""

import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import ledger as L

ARXIV = re.compile(r"(?<![\d.])((?:0[7-9]|[1-9]\d)(?:0[1-9]|1[012])\.\d{4,5})(?:v\d+)?(?!\d)")
DOI = re.compile(r"\b10\.\d{4,9}/[^\s<>\"']+", re.I)


def identifiers(text):
    ids = set(ARXIV.findall(text))
    for m in DOI.findall(text):
        doi = m.rstrip(").,;").casefold()
        if not (doi.startswith("10.48550/arxiv.") and ARXIV.search(doi)):
            ids.add("doi:" + doi)
    return sorted(ids)


def parse(path):
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        import pymupdf

        with pymupdf.open(path) as pdf:
            text = "\n".join(f"[page={n}] " + p.get_text() for n, p in enumerate(pdf, 1))
    elif path.suffix.lower() in (".html", ".htm"):
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")
        for el in soup.select("script,style,nav,.ltx_abstract,abstract,.abstract"):
            el.decompose()
        refs = {}
        for i, el in enumerate(soup.select(".ltx_bibitem, li[role=doc-biblioentry]"), 1):
            label = el.get("id") or str(i)
            text = " ".join(el.stripped_strings)
            links = [a["href"] for a in el.select("a[href]")]
            refs[label] = (text, identifiers(text + " " + " ".join(links)))
        leads = []
        for label, (text, ids) in refs.items():
            leads.append((label, label, text, ids))
        for i, a in enumerate(soup.select("a[href*='#']")):
            key = a["href"].rsplit("#", 1)[1]
            if key in refs:
                section = a.find_parent("section")
                loc = (section.get("id") if section else None) or "body"
                leads.append((key, f"{loc}/cite-{i + 1}", *refs[key]))
        for el in soup.select("section[id], tr[id], figure[id], table[id]"):
            el.insert(0, "[" + el["id"] + "] ")
        text = " ".join((soup.article or soup.body or soup).stripped_strings)
        if refs:
            return text, leads
    else:
        text = path.read_text(encoding="utf-8")
    leads = []
    for i, line in enumerate(text.splitlines(), 1):
        ids = identifiers(line)
        if ids or re.match(r"^\s*(\[\d+\]|\d+\. )", line):
            leads.append((str(i), f"line {i}", line.strip(), ids))
    return text, leads


def ingest(db, item, path):
    key = L.work(db, item["id"])["id"]
    file_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    old = json.loads(L.work(db, key)["data"])
    if (
        old.get("file_hash") == file_hash
        and not old.get("withdrawn")
        and all(item.get(k) == old.get(k) for k in ("source", "title", "version"))
    ):
        return L.work(db, key)["revision"]
    text, leads = parse(path)
    rev = L.attach(db, dict(item, file_hash=file_hash), text)
    for label, position, raw, ids in leads:
        for target in ids or ["unresolved:" + L.digest(L.encode([key, rev, label]))]:
            if L.canonical(db, target) == key:
                continue
            url = "https://arxiv.org/abs/" + target if ARXIV.fullmatch(target) else ""
            k = L.discover(
                db,
                dict(id=target, title=raw, source=url, ref=label, revision=rev),
                key,
                "body reference",
                item["source"],
                position,
            )
            L.relation(
                db,
                dict(
                    source=key,
                    target=k,
                    type="bibliography",
                    url=item["source"].split("#")[0] + "#" + label,
                    locator=position,
                    version=item["version"],
                    reason="Reference lead, check context",
                ),
            )
    return rev


def context(db, key, match="", limit=4000, start=0):
    w = L.work(db, key)
    if limit < 1 or start < 0:
        raise ValueError("Invalid text window")
    text = L.body(db, w)
    pos = text.lower().find(match.lower(), start) if match else start
    if pos < 0 or pos > len(text):
        raise ValueError("No matching body window")
    end = min(len(text), pos + limit)
    return dict(
        id=w["id"],
        revision=w["revision"],
        start=pos,
        end=end,
        total=len(text),
        text=text[pos:end],
        tasks=[t for t in L.current_tasks(db) if t["root"] == w["id"]],
        origin=[
            dict(r)
            for r in db.execute(
                "SELECT parent,channel,origin,position FROM paths WHERE work=? LIMIT 8", (w["id"],)
            )
        ],
    )


def fetch_openalex(db, task, identifier="", transport=None):
    """Fetch one public works page. Tokens and transport exception details stay out of the trail."""
    query = task["channel"]
    p = {k: task[k] for k in ("root", "revision", "channel", "cursor")}
    p["checked"] = date.today().isoformat()
    cutoff = L.config(db)["cutoff"]
    params = {"filter": "to_publication_date:" + cutoff, "cursor": task["cursor"], "per_page": 100}
    if query.startswith("search:"):
        params["search"] = query.split(":", 1)[1]
    elif query == "forward:openalex" and re.fullmatch(r"W[0-9]+", identifier):
        w = L.work(db, task["root"])
        external = "https://openalex.org/" + identifier
        if external != json.loads(w["data"]).get("openalex") and L.canonical(db, external) != w["id"]:
            raise ValueError("OpenAlex identifier not bound to this reviewed work")
        params["filter"] += ",cites:" + identifier
    else:
        raise ValueError("A forward task needs an explicit OpenAlex W identifier")
    p["origin"] = "https://api.openalex.org/works?" + urlencode(params)
    first = db.execute(
        "SELECT data FROM pages WHERE root=? AND revision=? AND channel=? AND cursor='*'",
        (task["root"], task["revision"], query),
    ).fetchone()
    if (
        first
        and json.loads(first[0])["origin"].split("&cursor=")[0] != p["origin"].split("&cursor=")[0]
    ):
        raise ValueError("Changed index query during paging")
    try:
        if transport:
            payload = transport(p["origin"])
        else:
            token = os.getenv("OPENALEX_API_KEY")
            url = p["origin"] + ("&" + urlencode({"api_key": token}) if token else "")
            with urlopen(url, timeout=30) as f:
                payload = json.load(f)
        rows = payload["results"]
        if not isinstance(rows, list):
            raise ValueError("Bad results")
        p["next"] = payload["meta"]["next_cursor"]
        p["items"] = []
        for row in rows:
            oid = row["id"]
            if not re.fullmatch(r"https://openalex.org/W\d+", oid):
                raise ValueError("Unexpected OpenAlex record")
            doi = row.get("doi") or ""
            ids = identifiers(doi) if doi else []
            p["items"].append(
                dict(
                    id=ids[0] if ids else oid,
                    title=row.get("title") or oid,
                    source=doi or oid,
                    openalex=oid,
                    date=row.get("publication_date") or "",
                )
            )
        if p["next"] is None:
            reported = payload["meta"].get("count")
            received = sum(
                len(json.loads(r[0])["items"])
                for r in db.execute(
                    "SELECT data FROM pages WHERE root=? AND revision=? AND channel=? AND cursor<>?",
                    (p["root"], p["revision"], p["channel"], p["cursor"]),
                )
            ) + len(rows)
            if reported is not None and received < int(reported):
                p["error"] = "Index count exceeds retrieved rows"
            else:
                p["terminal"] = "OpenAlex meta.next_cursor=null"
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        p["error"] = type(error).__name__ + " " + str(getattr(error, "code", ""))
    L.page(db, p)
    return p


def bridge(db, snapshot, origin):
    """Import all work IDs and incoming paths, never the other question's judgments."""
    L.require(snapshot, "question", "cutoff")
    source_scope = L.digest(snapshot["question"])[:16]
    namespace = "review:" + source_scope + ":"
    ids = {}
    before = db.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    for w in snapshot["works"]:
        L.require(w, "id", "title", "source")
        key = w["id"]
        stable = ARXIV.fullmatch(key) or key.startswith(("doi:", "https://", "http://"))
        ids[key] = key if stable else namespace + key
    if len(ids) != len(snapshot["works"]):
        raise ValueError("Duplicate work in source snapshot")
    records = {}
    for w in snapshot["works"]:
        key = w["id"]
        item = dict(
            id=ids[key],
            title=w["title"],
            source=w["source"],
            external_id=key,
            question=snapshot["question"],
            prior_version=w.get("version"),
            cutoff=snapshot["cutoff"],
            prior_status=w.get("status"),
        )
        records[key] = item
        L.discover(db, item, "", "cross-review", origin, key)
    for i, e in enumerate(snapshot["edges"], 1):
        a, b = e["source"], e["target"]
        L.discover(db, dict(records[b], edge=e), ids[a], "cross-reference", origin, str(i))
    after = db.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    return dict(
        records=len(ids),
        edges=len(snapshot["edges"]),
        new_candidates=after - before,
        coverage=L.coverage(db),
    )
