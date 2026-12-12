import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ledger as L
from priority import rank
from reading import fetch_openalex


class Review(unittest.TestCase):
    def setUp(self):
        scope = dict(
            question="Q", boundary="B", cutoff="2026-12-01", indexes=["openalex"], searches=["other"]
        )
        self.db = L.connect(":memory:", scope)
        self.addCleanup(self.db.close)
        self.item = dict(
            id="a",
            title="Seed paper",
            version="v1",
            openalex="https://openalex.org/W1",
            source="https://example.org/a",
        )
        self.passage = "Repeated bytes are saved in an exact dictionary."
        L.discover(self.db, self.item, "", "seed", "note", "1")
        self.rev = L.attach(
            self.db, self.item, "[S2] " + self.passage + " [bib] This is a long bibliography title."
        )
        self.d = dict(
            id="a",
            reviewer="reader",
            status="boundary",
            revision=self.rev,
            version="v1",
            section="methods",
            anchor="S2",
            locator="§2",
            reason="dictionary",
            passage=self.passage,
            research_question="Q",
            motivation="M",
            observation="O",
            related_work="R",
            limits="L",
        )
        self.db.commit()

    def test_decision(self):
        for bad in [
            dict(section="title"),
            dict(anchor="S3"),
            dict(passage="This is a long bibliography title."),
            dict(locator=""),
            dict(passage="Other text"),
            dict(status="excluded"),
        ]:
            with self.assertRaises(ValueError):
                L.decide(self.db, dict(self.d, **bad))
        L.decide(self.db, dict(self.d, status="proposed"))
        self.assertEqual(L.coverage(self.db)["open_works"], 1)
        with self.assertRaises(ValueError):
            L.approve(self.db, "a", "old", "approved")
        L.approve(self.db, "a", L.digest(L.work(self.db, "a")["data"]), "written decision")
        self.assertEqual(L.work(self.db, "a")["status"], "excluded")

    def test_truncated_result_retained_without_claiming_completion(self):
        L.decide(self.db, self.d)
        t = next(t for t in L.current_tasks(self.db) if t["channel"] == "forward:openalex")
        session = lambda url: dict(
            meta={"count": 4, "next_cursor": None},
            results=[{"id": "https://openalex.org/W2", "title": "A new lead"}],
        )
        fetch_openalex(self.db, t, "W1", session)
        report = L.coverage(self.db)
        self.assertEqual(report["open_works"], 1)
        self.assertEqual(report["retry"], 1)
        self.assertFalse(report["scope_closed"])

    def test_resume(self):
        L.decide(self.db, self.d)
        t = next(t for t in L.current_tasks(self.db) if t["channel"] == "forward:openalex")

        def page(cursor):
            return {
                "meta": {"next_cursor": cursor},
                "results": [dict(id="https://openalex.org/W2", title="Unrelated title")],
            }

        with self.assertRaises(ValueError):
            fetch_openalex(self.db, t, "W999", lambda _: page(None))
        p = fetch_openalex(self.db, t, "W1", lambda _: page("next"))
        L.page(self.db, p)
        t.update(cursor="next")

        def rate_limit(_):
            raise OSError("429")

        fetch_openalex(self.db, t, "W1", rate_limit)
        self.assertEqual(L.coverage(self.db)["retry"], 1)
        self.assertFalse(L.coverage(self.db)["scope_closed"])
        fetch_openalex(self.db, t, "W1", lambda _: page(None))
        self.assertEqual(L.coverage(self.db)["retry"], 0)
        self.assertEqual(len(rank(self.db)), 1)
        self.assertEqual(rank(self.db)[0]["paths"], 2)
        self.assertEqual(rank(self.db)[0]["status"], "pending")

    def test_atomic_page(self):
        L.decide(self.db, self.d)
        self.db.commit()
        p = dict(
            root="a",
            revision=self.rev,
            channel="methods",
            cursor="*",
            origin=self.item["source"],
            next=None,
            checked="2026-12-01",
            items=[dict(id="b"), {}],
            terminal="full method inspected",
        )
        with self.assertRaises(ValueError), self.db:
            L.page(self.db, p)
        self.assertEqual(L.coverage(self.db)["paths"], 1)
        for t in L.current_tasks(self.db):
            L.page(self.db, dict(p, **t, items=[]))
        self.assertTrue(L.coverage(self.db)["scope_closed"])
        L.attach(self.db, dict(self.item, title="New", version="v2"), "New methods")
        self.assertEqual(L.work(self.db, "a")["status"], "stale")
        self.assertFalse(L.coverage(self.db)["scope_closed"])
        with self.assertRaises(ValueError):
            L.decide(self.db, self.d)
        L.attach(self.db, dict(self.item, withdrawn=True, notice="v3 withdrawn", version="v3"))
        self.assertEqual(L.work(self.db, "a")["status"], "withdrawn")
        self.assertEqual(self.db.execute("SELECT count(*) FROM changes").fetchone()[0], 2)

    def test_merge_and_rank(self):
        for i in range(13):
            L.discover(
                self.db,
                dict(id=str(i), title="Seed paper" if i else "Ignored title"),
                "a",
                "baseline",
                "paper",
                i,
            )
        L.alias(self.db, "1", "2", "publisher record")
        before = L.coverage(self.db)
        self.assertEqual(len(rank(self.db)), 13)
        self.assertEqual(before, L.coverage(self.db))
        self.assertEqual(L.canonical(self.db, "2"), "1")
        self.assertEqual(sum(r["paths"] for r in rank(self.db)), 14)


if __name__ == "__main__":
    unittest.main()
