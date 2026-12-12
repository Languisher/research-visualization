import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bundle
import ledger as L
import reading


class ReviewWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "example.sqlite"
        self.ops = ROOT / "examples/review/events.jsonl"
        self.cli("init", self.path, self.ops.with_name("scope.json"))
        self.first = self.cli("apply", self.path, self.ops)
        self.db = L.connect(self.path)
        self.addCleanup(self.db.close)

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, ROOT / "scripts/review.py", *args], capture_output=True, text=True
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def test_roundtrip(self):
        self.assertEqual(self.first, self.cli("apply", self.path, self.ops))
        self.assertFalse(self.first["scope_closed"])
        self.assertEqual(self.first["unresolved"], 1)
        self.assertEqual(self.first["open_tasks"], 7)
        self.assertEqual(self.cli("next", self.path)["queue"][0]["selection"], "fifo")
        self.cli("export", self.path, self.folder / "strict", "--require-closed", ok=False)
        out = self.folder / "a"
        copy = self.folder / "b"
        self.cli("export", self.path, out)
        self.cli("export", self.path, copy)
        self.assertEqual((out / "manifest.json").read_bytes(), (copy / "manifest.json").read_bytes())
        self.assertEqual(self.cli("check", out)["links"], 1)
        for file in ("mechanisms.tsv", "relations.tsv", "timeline.svg"):
            target = out / file
            target.unlink()
            self.assertIn(file, self.cli("check", out, ok=False))
            shutil.copyfile(copy / file, target)
        self.cli("export", self.path, out, ok=False)

    def test_revision_invalidates_previous_decision_and_result(self):
        db = self.db
        L.annotate(
            db,
            {
                "results": [dict(work_id="demo", version="v1")],
                "gaps": [dict(ids=["demo"], status="observed")],
            },
        )
        w = L.work(db, "demo")
        update = dict(id="demo", source="https://example.org/new", version="v2", title="Renamed")
        L.discover(db, update, "", "publisher", update["source"], "metadata")
        self.assertEqual(L.coverage(db)["version_alerts"], 1)
        self.assertEqual(L.work(db, "demo")["status"], "stale")
        L.attach(db, update, "[S1] A revised experimental setup.")
        self.assertEqual(L.coverage(db)["version_alerts"], 0)
        self.assertNotEqual(w["revision"], L.work(db, "demo")["revision"])
        snap = bundle.snapshot(db)
        self.assertFalse(snap["results"])
        self.assertEqual(snap["gaps"][0]["status"], "pending")
        self.assertFalse(snap["works"][0]["mechanisms"])
        self.assertEqual(snap["coverage"]["stale_dependencies"], ["demo"])

    def test_refresh_and_withdrawal(self):
        with self.assertRaises(ValueError):
            L.refresh(self.db, "2026-02-01", "next")
        for t in L.current_tasks(self.db):
            if t["channel"].startswith(("forward:", "search:")):
                L.page(
                    self.db,
                    dict(
                        t,
                        origin="https://example.org/index",
                        items=[],
                        next=None,
                        terminal="Final page reviewed",
                        checked="2026-01-31",
                    ),
                )
        for _ in range(2):
            L.refresh(self.db, "2026-02-01", "next", ["other branch"])
        self.assertEqual(L.config(self.db)["cutoff"], "2026-02-01")
        self.assertEqual(len([t for t in L.current_tasks(self.db) if t["status"] == "open"]), 8)
        L.attach(
            self.db,
            dict(
                id="demo",
                version="v3",
                source="https://example.org/notice",
                title="Paper",
                notice="Author withdrawal",
                withdrawn=True,
            ),
        )
        self.assertEqual(L.coverage(self.db)["open_works"], 1)
        self.assertEqual(L.coverage(self.db)["statuses"]["withdrawn"], 1)

    def test_alias_and_mixed_references(self):
        self.assertEqual(
            reading.identifiers("2301.11111 and doi:10.1234/explicit"),
            ["2301.11111", "doi:10.1234/explicit"],
        )
        old = self.cli("next", self.path)["queue"][0]["id"]
        L.discover(self.db, dict(id="confirmed"), "demo", "cross", "metadata", "1")
        L.alias(self.db, "confirmed", old, "Stable identifier from proceedings")
        self.assertEqual(L.coverage(self.db)["unresolved"], 0)
        self.assertEqual(L.coverage(self.db)["paths"], 3)
        self.assertEqual(L.coverage(self.db)["open_works"], 1)

    def test_reclassification_and_cross_review(self):
        tree = L.config(self.db)["taxonomy"]
        tree[0]["criterion"] = "Round-trip all original bytes and side information."
        snap = bundle.snapshot(self.db)
        L.revise_taxonomy(self.db, tree, "Clarify reference input")
        self.assertEqual(L.work(self.db, "demo")["status"], "stale")
        self.assertEqual(bundle.snapshot(self.db)["works"][0]["mechanisms"], [])
        other = L.connect(":memory:", L.config(self.db))
        self.addCleanup(other.close)
        self.assertEqual(reading.bridge(other, snap, "old")["new_candidates"], 1)
        self.assertEqual(reading.bridge(other, snap, "old")["new_candidates"], 0)
        self.assertEqual(L.coverage(other)["statuses"], {"pending": 1})
