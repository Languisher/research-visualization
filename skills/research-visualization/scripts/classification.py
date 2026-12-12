"""Validate and project a mechanism taxonomy without changing the source rows."""

from collections import defaultdict
from copy import deepcopy

ROLES = frozenset({"primary", "secondary", "configuration", "baseline", "evaluation", "unclassified"})


def _text(record, field, context):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}: {field} must be a non-empty string")
    return value.strip()


def _path(record, context):
    value = record.get("path")
    if not isinstance(value, list) or any(
        not isinstance(part, str) or not part or part != part.strip() for part in value
    ):
        raise ValueError(f"{context}: path must be a list of non-empty, trimmed names")
    return tuple(value)


def _index(taxonomy, works):
    nodes = {}
    siblings = defaultdict(list)
    for number, row in enumerate(taxonomy, 1):
        path = _path(row, f"taxonomy row {number}")
        if not path or path in nodes:
            raise ValueError(f"empty or duplicate taxonomy path: {path!r}")
        for field in ("axis", "criterion", "boundary"):
            _text(row, field, path)
        nodes[path] = row
        siblings[path[:-1]].append(path)

    for parent, paths in siblings.items():
        if parent and parent not in nodes:
            raise ValueError(f"missing taxonomy parent: {parent!r}")
        for field in ("axis", "criterion", "boundary"):
            values = {_text(nodes[path], field, path).casefold() for path in paths}
            if field == "axis" and len(values) != 1:
                raise ValueError(f"siblings under {parent!r} must share one axis")
            if field != "axis" and len(values) != len(paths):
                raise ValueError(f"siblings under {parent!r} must have distinct {field} statements")

    assignments = defaultdict(list)
    seen_works = set()
    for work in works:
        work_id = _text(work, "id", "work")
        if work_id in seen_works:
            raise ValueError(f"duplicate work ID: {work_id!r}")
        seen_works.add(work_id)
        mechanism_ids = set()
        primary_count = 0
        for mechanism in work.get("mechanisms", []):
            mechanism_id = _text(mechanism, "id", work_id)
            if mechanism_id in mechanism_ids:
                raise ValueError(f"duplicate mechanism ID {mechanism_id!r} for {work_id}")
            mechanism_ids.add(mechanism_id)
            context = f"{work_id}/{mechanism_id}"
            for field in ("object", "signal", "timing", "action", "cost", "source", "locator"):
                _text(mechanism, field, context)
            if not isinstance(mechanism.get("facets"), dict):
                raise ValueError(f"{context}: facets must be an object")
            role = _text(mechanism, "role", context)
            path = _path(mechanism, context)
            if role not in ROLES or bool(path) == (role == "unclassified"):
                raise ValueError(f"{context}: a known role and a compatible path are required")
            if path and (path not in nodes or path in siblings):
                raise ValueError(f"{context}: mechanism must point to a taxonomy leaf: {path!r}")
            primary_count += role == "primary"
            assignments[path].append((work, mechanism))
        if primary_count > 1:
            raise ValueError(f"{work_id}: at most one primary mechanism is allowed")

    return nodes, siblings, assignments


def validate_taxonomy(taxonomy, works=()):
    """Check shared sibling axes, boundary fields, and leaf-level mechanism roles."""
    _index(taxonomy, works)


def taxonomy_tree(taxonomy, works=()):
    """Return nested classified rows with full paths and work status on every assignment.

    An unclassified assignment has no taxonomy path and remains on its work.
    """
    nodes, siblings, assignments = _index(taxonomy, works)

    def project(path):
        return {
            **deepcopy(nodes[path]),
            "name": path[-1],
            "children": [project(child) for child in siblings.get(path, ())],
            "mechanisms": [
                {**deepcopy(mechanism), "work_id": work["id"], "status": work["status"]}
                for work, mechanism in assignments.get(path, ())
            ],
        }

    return [project(path) for path in siblings.get((), ())]
