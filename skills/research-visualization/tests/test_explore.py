import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from explore import export, matched_results

SVG = "{http://www.w3.org/2000/svg}"
HREF = "{http://www.w3.org/1999/xlink}href"
A = "arXiv/2509.07379"
B = "2602.11192"
C = "other"
DPMA_TABLE = "https://example.org/paper/v1#table5"


def work(id_, label, title=None, **extra):
    return {
        "id": id_,
        "label": label,
        "title": title or label,
        "date": "2025-09-09",
        "source": "https://example.org/" + id_,
        "version": "v1",
        "status": "included",
        "locator": "Methods",
        "reason": "Evidence recorded",
        "mechanisms": [],
        **extra,
    }


def result(id_, method, value, budget, **extra):
    return {
        "id": id_,
        "method": method,
        "value": value,
        "sd": None,
        "metric": "Test accuracy",
        "unit": "%",
        "higher_is_better": True,
        "baseline": {"method": "Full model", "value": 65.3},
        "config": {
            "model": "Test model",
            "workload": "Eight-task mean",
            "hardware": "H100",
            "budget": budget,
        },
        "axis": "budget",
        "source": DPMA_TABLE,
        "version": "v1",
        "locator": "Table 5",
        **extra,
    }


def fixture():
    source = "https://arxiv.org/html/2509.07379v2"
    return {
        "question": "When does expert prefetch improve latency?",
        "cutoff": "2026-12-01",
        "works": [
            work(
                A,
                "DuoServe-MoE",
                "DuoServe-MoE: Phase-specific routing",
                source=source,
                version="2509.07379v2",
                mechanisms=[
                    {
                        "id": "dual-stream",
                        "path": ["Offloading", "Prefetch", "Dual streams"],
                        "object": "Experts",
                        "signal": "Decode prediction",
                        "timing": "Phase boundary",
                        "action": "Use dual streams",
                        "cost": "Predictor runs per layer",
                        "role": "Introduced",
                        "source": source + "#S4",
                        "locator": "§4",
                        "facets": {"Hardware": "GPU"},
                    }
                ],
            ),
            work(B, "MELINOE"),
            work(C, "Pending work", status="pending", source="javascript:alert(1)"),
        ],
        "edges": [
            {
                "source": A,
                "target": B,
                "type": "citation",
                "url": source + "#bib.bib50",
                "locator": "Bibliography",
                "version": "",
                "reason": "Matched bibliography entry",
            },
            {
                "source": A,
                "target": B,
                "type": "experimental baseline",
                "url": source + "#S5",
                "locator": "§5",
                "version": "v2",
                "reason": "Explicit figure comparison",
                "intent_verified": True,
            },
            {
                "source": A,
                "target": C,
                "type": "uses",
                "url": source + "#S4",
                "locator": "§4",
                "version": "v2",
                "reason": "Unreviewed annotation",
            },
            {
                "source": B,
                "target": A,
                "type": "uses",
                "url": "https://example.org/melinoe#bib.51",
                "locator": "Bibliography",
                "version": "v1",
                "reason": "Candidate label",
                "intent_verified": True,
            },
        ],
        "taxonomy": [
            {
                "path": ["Offloading"],
                "criterion": "Placement defines this branch",
                "axis": "Placement",
            },
            {
                "path": ["Offloading", "Prefetch", "Dual streams"],
                "boundary": "Phase-specific scheduling",
            },
        ],
        "gaps": [
            {
                "x": "GPU",
                "y": "Motion",
                "status": "not_found",
                "evidence": "Search record",
                "ids": [A],
                "counter_search": {"scope": "arXiv 2024–2026", "evidence": "https://example.org/log"},
            },
            {"x": "CPU", "y": "Motion", "status": "incompatible"},
            {"x": "SSD", "y": "Motion", "status": "unsearched"},
            {
                "x": "GPU",
                "y": "Prediction",
                "status": "observed",
                "ids": [A],
                "evidence": "Method section",
            },
            {"x": "CPU", "y": "Prediction", "status": "pending", "ids": [C]},
        ],
        "results": [
            result("a25", "Adaptive", 57.9, 25),
            result("b25", "Reference", 58.8, 25),
            result("a75", "Adaptive", 39.5, 75),
            result("b75", "Reference", 33.7, 75),
        ],
    }


class ReadEvidence(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.in_data = False
        self.payload = ""
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.in_data = tag == "script" and dict(attrs).get("id") == "evidence-data"

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_data = False

    def handle_data(self, data):
        if self.in_data:
            self.payload += data


class ExploreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def test_artifacts_keep_both_directions_all_records_and_evidence_versions(self):
        snapshot = fixture()
        snapshot["works"][2]["title"] = "Unsafe </script><script>window.injected=true</script>"
        export(snapshot, self.directory)
        payload = json.loads(ReadEvidence(self.directory / "index.html").payload)
        self.assertIn("</script>", next(row["title"] for row in payload["works"] if row["id"] == C))
        self.assertEqual(len(payload["edges"]), 4)
        self.assertEqual(
            [edge["group"] for edge in payload["edges"]],
            ["bibliography", "intent", "unverified", "bibliography"],
        )
        duo, intent = payload["edges"][:2]
        self.assertEqual(duo["version"], "2509.07379v2")
        self.assertEqual(intent["version"], "2509.07379v2")
        self.assertTrue(duo["url"].endswith("v2#bib.bib50"))
        root = ElementTree.parse(self.directory / "network.svg").getroot()
        links = [node for node in root.iter(SVG + "a") if node.get("data-source")]
        self.assertEqual(len(links), 3)
        pair = next(
            node for node in links if node.get("data-source") == A and node.get("data-target") == B
        )
        self.assertEqual(pair.get(HREF), "index.html#pair/arXiv%2F2509.07379/2602.11192")
        self.assertIn("2 records", pair.get("aria-label"))
        result_file = json.loads((self.directory / "matched-results.json").read_text())
        self.assertEqual(result_file["reversals"][0]["points"][1]["delta"], 5.8)

    def test_wrong_version_and_unknown_endpoint_are_rejected(self):
        snapshot = fixture()
        snapshot["edges"][0]["version"] = "v1"
        with self.assertRaisesRegex(ValueError, "conflicts"):
            export(snapshot, self.directory)
        snapshot["edges"][0]["version"] = "v2"
        snapshot["edges"][0]["target"] = "unknown"
        with self.assertRaisesRegex(ValueError, "Unknown relation endpoint"):
            export(snapshot, self.directory)
        self.assertFalse((self.directory / "index.html").exists())

    def test_gap_requires_both_counter_search_fields(self):
        for omitted in ("scope", "evidence"):
            with self.subTest(omitted=omitted):
                snapshot = fixture()
                del snapshot["gaps"][0]["counter_search"][omitted]
                with self.assertRaisesRegex(ValueError, "requires counter_search"):
                    export(snapshot, self.directory)

    def test_reversal_requires_same_evidence_baseline_and_remaining_configuration(self):
        rows = fixture()["results"]
        matches = matched_results(rows)
        self.assertEqual([point["delta"] for point in matches["comparisons"]], [-0.9, 5.8])
        self.assertEqual(matches["reversals"][0]["axis"], "budget")
        for field in ("hardware", "baseline", "version"):
            with self.subTest(field=field):
                changed = copy.deepcopy(rows)
                for row in changed[2:]:
                    if field == "hardware":
                        row["config"]["hardware"] = "A100"
                    elif field == "baseline":
                        row["baseline"]["value"] = 62
                    else:
                        row["version"] = "v2"
                self.assertEqual(len(matched_results(changed)["comparisons"]), 2)
                self.assertEqual(matched_results(changed)["reversals"], [])
        rows[3]["baseline"]["value"] = 62
        self.assertEqual(len(matched_results(rows)["comparisons"]), 1)
        self.assertEqual(matched_results(rows)["reversals"], [])

    def test_200_work_1400_relation_full_matrix(self):
        snapshot = {
            "question": "Large network",
            "cutoff": "2026-12-01",
            "works": [work(str(i), f"Paper {i:03}") for i in range(200)],
            "edges": [
                {
                    "source": str(i),
                    "target": str((i + offset) % 200),
                    "type": "citation",
                    "url": "https://example.org/papers#bib.1",
                    "locator": "Bibliography",
                    "version": "v1",
                }
                for i in range(200)
                for offset in range(1, 8)
            ],
        }
        export(snapshot, self.directory)
        root = ElementTree.parse(self.directory / "network.svg").getroot()
        anchors = iter(root.iter(SVG + "a"))
        pairs = {
            (node.get("data-source"), node.get("data-target"))
            for node in anchors
            if node.get("data-source")
        }
        self.assertEqual(len(pairs), 1400)
        self.assertIn(("199", "0"), pairs)
        self.assertEqual(
            len(json.loads(ReadEvidence(self.directory / "index.html").payload)["edges"]), 1400
        )

    @unittest.skipUnless(
        os.environ.get("EXPLORE_CHROME"), "set EXPLORE_CHROME for an offline browser check"
    )
    def test_offline_browser_navigation(self):
        export(fixture(), self.directory)
        page = self.directory / "index.html"
        scenario = r"""
<script>
try {
  function check(condition, message) { if (!condition) throw new Error(message); }
  const mainText = selector => document.querySelector(selector).textContent;
  const change = (node, value, event) => {
    node.value = value;
    node.dispatchEvent(new Event(event, {bubbles:true}));
  };
  check(location.protocol === "file:", "should run offline");
  const pair = document.querySelector('.matrix-scroll a[data-target="2602.11192"]');
  pair.dispatchEvent(new MouseEvent("click", {bubbles:true, cancelable:true}));
  check(mainText("#inspector").includes("Records for this direction (2)"), "both pair records");
  check(mainText("#inspector").includes("2509.07379v2"), "source version");
  check(document.querySelector('#inspector a[href$="v2#bib.bib50"]'), "exact bibliography anchor");
  document.querySelector("#inspector a[data-work-link]").click();
  check(mainText("#inspector").includes("Outgoing relations (3)"), "all outgoing");
  check(mainText("#inspector").includes("Incoming relations (1)"), "all incoming");
  change(document.querySelector("#relation-type"), "intent", "change");
  check(mainText("#inspector").includes("Outgoing relations (1 of 3)"), "intent filter");
  change(document.querySelector("#work-search"), "dual streams", "input");
  check(mainText("#work-count").startsWith("1 of 3"), "search by mechanism");
  check(document.querySelector(".matrix-scroll a[data-work].dim"), "search highlights matrix");
  [...document.querySelectorAll("#tree button")].find(node => node.textContent === "Dual streams").click();
  check(mainText("#mechanisms").includes("Phase-specific scheduling"), "taxonomy boundary");
  check(mainText("#mechanisms").includes("Predictor runs per layer"), "mechanism cost");
  document.querySelector('#gap-matrix button[data-status="not_found"]').click();
  check(mainText("#gap-detail").includes("arXiv 2024–2026"), "counter-search scope");
  check(document.querySelector('#gap-detail a[href="https://example.org/log"]'), "counter-search link");
  check(document.querySelectorAll('#gap-matrix button[data-status="unsearched"]').length === 2, "implicit gaps");
  change(document.querySelector("#method-filter"), "Adaptive", "change");
  change(document.querySelector("#comparison-filter"), "Reference", "change");
  check(mainText("#reversals").includes("−0.9 percentage points"), "negative reversal");
  check(mainText("#reversals").includes("+5.8 percentage points"), "positive reversal");
  check(mainText("#comparisons").includes("Matched differences (2)"), "filter to direct pair");
  document.body.dataset.scenario = "pass";
} catch (error) {
  document.body.dataset.scenario = error.message;
}
</script>
"""
        page.write_text(
            page.read_text(encoding="utf-8").replace("</body>", scenario + "</body>"),
            encoding="utf-8",
        )
        completed = subprocess.run(
            [
                os.environ["EXPLORE_CHROME"],
                "--headless",
                "--disable-gpu",
                "--disable-background-networking",
                "--no-first-run",
                "--no-default-browser-check",
                f"--user-data-dir={self.directory / 'chrome-profile'}",
                "--dump-dom",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        result = next((line for line in completed.stdout.splitlines() if "<body" in line), "")
        self.assertIn('data-scenario="pass"', result)


if __name__ == "__main__":
    unittest.main()
