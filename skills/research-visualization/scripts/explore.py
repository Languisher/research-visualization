"""Export a standalone evidence explorer from a canonical research snapshot."""

import argparse
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from html import escape
from itertools import combinations
from math import isfinite
from pathlib import Path
from unicodedata import east_asian_width
from urllib.parse import quote, urlsplit

GAP_LABELS = {
    "unsearched": "Unsearched",
    "not_found": "Searched, not found",
    "pending": "Full text pending",
    "incompatible": "Conditions incompatible",
    "observed": "Observed",
}
EDGE_GROUPS = {
    "bibliography": ("Bibliography", "#8e9ba8"),
    "intent": ("Documented intent", "#19726f"),
    "unverified": ("Intent unverified", "#b06a39"),
}
ARXIV_REVISION = re.compile(r"/(?:abs|html|pdf)/(\d{4}\.\d+|[a-z.\-]+/\d{7})v(\d+)(?:\.pdf)?/?$")
REVISION_SUFFIX = re.compile(r"(?:^|\d)v(\d+)$", re.I)
UNKNOWN_VERSION = {"", "unknown", "unverified", "unversioned", "unresolved", "latest", "n/a"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _url(value):
    if not _text(value):
        return ""
    parsed = urlsplit(value)
    return value if parsed.scheme in {"http", "https"} and parsed.hostname else ""


def _evidence_version(version, source):
    version = version or ""
    if source and urlsplit(source).hostname in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        match = ARXIV_REVISION.search(urlsplit(source).path)
        if match:
            provided = REVISION_SUFFIX.search(version)
            full = re.fullmatch(r"(\d{4}\.\d+|[a-z.\-]+/\d{7})v(\d+)", version, re.I)
            if (provided and provided[1] != match[2]) or (full and full[1] != match[1]):
                raise ValueError(f"Evidence version {version!r} conflicts with {source}")
            return f"{match[1]}v{match[2]}"
    return "" if version.casefold() in UNKNOWN_VERSION else version


def _edge_rows(edges, work_ids):
    for edge in edges:
        if edge["source"] not in work_ids or edge["target"] not in work_ids:
            raise ValueError(f"Unknown relation endpoint: {edge['source']} → {edge['target']}")
        url = _url(edge.get("url"))
        version = _evidence_version(edge.get("version"), url)
        locator = edge.get("locator") or urlsplit(url).fragment
        relation = edge["type"].strip().casefold()
        anchor = urlsplit(url).fragment.lower()
        bibliographic = (
            relation in {"citation", "bibliography", "indexed citation", "reference", "bibliographic"}
            or bool(re.match(r"^(bib|refs?|references)([.\-_0-9]|$)", anchor))
            or bool(re.match(r"^(bibliography|references)(\s|$)", locator.lower()))
        )
        group = "unverified"
        if bibliographic:
            group = "bibliography"
        elif (
            url
            and version
            and locator
            and _text(edge.get("reason"))
            and edge.get("intent_verified") is True
        ):
            group = "intent"
        yield {
            **edge,
            "url": url,
            "version": version,
            "locator": locator,
            "group": group,
            "group_label": EDGE_GROUPS[group][0],
        }


def _gap_rows(gaps, work_ids):
    seen = set()
    for gap in gaps:
        position = (gap["x"], gap["y"])
        if position in seen:
            raise ValueError(f"Duplicate evidence gap cell: {position}")
        seen.add(position)
        if gap["status"] not in GAP_LABELS:
            raise ValueError(f"Unknown evidence gap status: {gap['status']}")
        if gap["status"] == "not_found":
            search = gap.get("counter_search") or {}
            if not isinstance(search, dict) or not all(
                _text(search.get(key)) for key in ("scope", "evidence")
            ):
                raise ValueError(
                    f"Searched gap {position} requires counter_search scope and evidence"
                )
        if any(work_id not in work_ids for work_id in gap.get("ids", [])):
            raise ValueError(f"Unknown work in evidence gap cell: {position}")
        yield gap


def _signature(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def matched_results(rows):
    """Export pairwise differences within evidence-matched settings and reversals across one axis."""
    observations = []
    settings = defaultdict(lambda: defaultdict(list))
    seen = set()
    for row in rows:
        identity = row.get("id")
        if not _text(identity) or identity in seen:
            raise ValueError(f"Missing or duplicate result ID: {identity!r}")
        seen.add(identity)
        value, sd = row.get("value"), row.get("sd")
        if type(value) not in (int, float) or not isfinite(value):
            raise ValueError(f"Result {identity} requires a finite numeric value")
        if sd is not None and (type(sd) not in (int, float) or not isfinite(sd) or sd < 0):
            raise ValueError(f"Result {identity} requires a nonnegative finite standard deviation")
        source = _url(row.get("source"))
        version = _evidence_version(row.get("version"), source)
        locator = row.get("locator")
        config, baseline, axis = row.get("config"), row.get("baseline"), row.get("axis")
        if not isinstance(config, dict) or not isinstance(baseline, dict):
            raise ValueError(f"Result {identity} requires config and baseline objects")
        if axis and (not isinstance(axis, str) or axis not in config):
            raise ValueError(f"Result {identity} has an axis outside its config")
        observation = {**row, "source": source, "version": version}
        observations.append(observation)
        if (
            all(_text(row.get(key)) for key in ("method", "metric", "unit"))
            and type(row.get("higher_is_better")) is bool
            and source
            and version
            and _text(locator)
            and config
            and baseline
        ):
            metadata = tuple(row[key] for key in ("metric", "unit", "higher_is_better"))
            fixed_config = {key: val for key, val in config.items() if key != axis}
            fixed = _signature((metadata, source, version, locator, baseline, axis, fixed_config))
            settings[fixed][_signature(config.get(axis))].append(observation)

    comparisons, reversals = [], []
    for group in settings.values():
        orders = defaultdict(list)
        for observations_at_setting in group.values():
            if len({row["method"] for row in observations_at_setting}) != len(
                observations_at_setting
            ):
                raise ValueError(
                    "Multiple values for one method in a matched setting; specify the replicate or statistic"
                )
            sorted_rows = sorted(observations_at_setting, key=lambda row: row["method"])
            for left, right in combinations(sorted_rows, 2):
                delta = float(Decimal(str(left["value"])) - Decimal(str(right["value"])))
                axis = left.get("axis")
                pair = {
                    "method_a": left["method"],
                    "method_b": right["method"],
                    "result_a": left["id"],
                    "result_b": right["id"],
                    "value_a": left["value"],
                    "value_b": right["value"],
                    "delta": delta,
                    "delta_unit": "percentage points" if left["unit"] == "%" else left["unit"],
                    "axis": axis,
                    "axis_value": left["config"].get(axis),
                    "config": left["config"],
                    "baseline": left["baseline"],
                    "metric": left["metric"],
                    "unit": left["unit"],
                    "higher_is_better": left["higher_is_better"],
                    "source": left["source"],
                    "version": left["version"],
                    "locator": left["locator"],
                }
                comparisons.append(pair)
                orders[(left["method"], right["method"])].append(pair)
        for same_pair in orders.values():
            if (
                min(point["delta"] for point in same_pair)
                < 0
                < max(point["delta"] for point in same_pair)
            ):
                reversals.append(
                    {
                        "method_a": same_pair[0]["method_a"],
                        "method_b": same_pair[0]["method_b"],
                        "axis": same_pair[0]["axis"],
                        "points": same_pair,
                    }
                )
    return {"observations": observations, "comparisons": comparisons, "reversals": reversals}


def _work_hash(work_id):
    return "work/" + quote(work_id, safe="")


def _pair_hash(source, target):
    return "pair/" + "/".join(quote(work_id, safe="") for work_id in (source, target))


def _short(text, limit):
    width = 0
    for index, character in enumerate(text):
        width += 2 if east_asian_width(character) in {"W", "F"} else 1
        if width >= limit and index + 1 < len(text):
            return text[:index] + "…"
    return text


def _matrix_svg(works, edges):
    matrix = defaultdict(Counter)
    labels = {row["id"]: row["label"] or row["title"] for row in works}
    positions = {row["id"]: index for index, row in enumerate(works)}
    for row in edges:
        matrix[row["source"], row["target"]][row["group"]] += 1
    cell = max(12, min(32, 490 // max(1, len(works))))
    extent = cell * len(works)
    left, top = 184, 255
    width, height = max(710, left + extent + 126), top + extent + 42
    content = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" aria-labelledby="net-title net-desc">',
        '<title id="net-title">Research relation network</title>',
        '<desc id="net-desc">Directed adjacency matrix. Sources are rows and targets are columns. '
        "Each occupied cell links to all recorded relations for that directed pair.</desc>",
        "<style>text{font-family:system-ui,sans-serif;fill:#253743}a text{fill:#344e62}"
        "a:hover text,a:focus text{fill:#186e6a;text-decoration:underline}"
        "a:hover rect,a:focus rect{stroke:#101f29;stroke-width:2}</style>",
        f'<rect width="{width}" height="{height}" fill="#fdfcf8"/>',
        '<g class="static-heading"><text x="24" y="34" font-size="21" font-weight="650">Research relation network</text>',
        f'<text x="24" y="56" font-size="12">{len(works)} works · {len(edges)} records · '
        f"{len(matrix)} directed pairs</text>",
        '<a xlink:href="index.html#network"><text x="24" y="80" font-size="12">Open the interactive explorer ↗</text></a></g>',
        '<text x="24" y="108" font-size="11">Sources ↓ · Targets →</text>',
        '<text x="24" y="126" font-size="11">Select a cell for evidence and all relation types.</text>',
    ]
    for n, (label, color) in enumerate(EDGE_GROUPS.values()):
        x = 26 + n * 141
        content.append(
            f'<circle cx="{x}" cy="147" r="4" fill="{color}"/>'
            f'<text x="{x + 9}" y="151" font-size="10">{label}</text>'
        )
    content.append(f'<rect x="{left}" y="{top}" width="{extent}" height="{extent}" fill="#f1f3ee"/>')
    for index in range(len(works)):
        offset = cell * index
        content.append(
            f'<path d="M{left + offset},{top}v{extent}M{left},{top + offset}h{extent}" '
            'stroke="#fff" stroke-width="1"/>'
        )
    for work_id, label in labels.items():
        offset = cell * (positions[work_id] + 0.5)
        href = "index.html#" + _work_hash(work_id)
        display = escape(_short(label, 22))
        attrs = f'xlink:href="{escape(href)}" data-work="{escape(work_id)}"'
        content.extend(
            [
                f"<a {attrs}><title>Source · {escape(label)}</title>"
                f'<text x="{left - 8}" y="{top + offset + 3}" font-size="10" text-anchor="end">{display}</text></a>',
                f"<a {attrs}><title>Target · {escape(label)}</title>"
                f'<text transform="translate({left + offset + 3},{top - 8}) rotate(-58)" '
                f'font-size="10">{display}</text></a>',
            ]
        )
    for (source, target), counts in matrix.items():
        x = left + cell * positions[target]
        y = top + cell * positions[source]
        href = "index.html#" + _pair_hash(source, target)
        total = sum(counts.values())
        caption = f"{labels[source]} → {labels[target]} · {total} " + (
            "record" if total == 1 else "records"
        )
        content.append(
            f'<a xlink:href="{escape(href)}" data-source="{escape(source)}" '
            f'data-target="{escape(target)}" aria-label="{escape(caption)}">'
            f"<title>{escape(caption)}</title>"
        )
        stripe_height = (cell - 2) / len(counts)
        for index, group in enumerate(sorted(counts)):
            color = EDGE_GROUPS[group][1]
            content.append(
                f'<rect x="{x + 1}" y="{y + 1 + index * stripe_height:.3f}" '
                f'width="{cell - 2}" height="{stripe_height:.3f}" rx="1" fill="{color}"/>'
            )
        if cell >= 20 and total > 1:
            content.append(
                f'<text x="{x + cell / 2}" y="{y + cell / 2 + 3}" text-anchor="middle" '
                f'font-size="9" style="fill:#fff">{total}</text>'
            )
        content.append("</a>")
    content.append("</svg>")
    return "\n".join(content)


def export(snapshot, outdir):
    """Write index.html, network.svg and matched-results.json without contacting the network."""
    works = []
    for row in sorted(
        snapshot["works"],
        key=lambda record: ((record["label"] or record["title"]).casefold(), record["id"]),
    ):
        source = _url(row.get("source"))
        work_version = _evidence_version(row.get("version"), source)
        mechanisms = []
        for mechanism in row.get("mechanisms", []):
            evidence_source = _url(mechanism.get("source"))
            same_document = (
                source
                and evidence_source
                and source.split("#", 1)[0] == evidence_source.split("#", 1)[0]
            )
            version = _evidence_version(
                mechanism.get("version") or (work_version if same_document else ""), evidence_source
            )
            mechanisms.append({**mechanism, "source": evidence_source, "version": version})
        works.append({**row, "source": source, "version": work_version, "mechanisms": mechanisms})
    work_ids = {row["id"] for row in works}
    if len(work_ids) != len(works):
        raise ValueError("Duplicate work IDs in evidence snapshot")
    edges = list(_edge_rows(snapshot["edges"], work_ids))
    gaps = list(_gap_rows(snapshot.get("gaps", []), work_ids))
    results = matched_results(snapshot.get("results", []))
    payload = {
        "works": works,
        "edges": edges,
        "taxonomy": snapshot.get("taxonomy", []),
        "gaps": gaps,
        "gapLabels": GAP_LABELS,
        "results": results,
    }

    svg = _matrix_svg(works, edges)
    safe_json = (
        _signature(payload).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    )
    page = Path(__file__).with_name("explore.html").read_text(encoding="utf-8")
    fields = {
        "QUESTION": escape(snapshot["question"]),
        "CUTOFF": escape(snapshot["cutoff"]),
        "WORKS": str(len(works)),
        "EDGES": str(len(edges)),
        "MATRIX": svg,
        "DATA": safe_json,
    }
    page = re.sub(
        r"<!--(QUESTION|CUTOFF|WORKS|EDGES|MATRIX|DATA)-->", lambda match: fields[match[1]], page
    )
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "network.svg").write_text(svg, encoding="utf-8")
    (outdir / "matched-results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (outdir / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("outdir", type=Path)
    options = parser.parse_args()
    with options.snapshot.open(encoding="utf-8") as file:
        data = json.load(file)
    export(data, options.outdir)
