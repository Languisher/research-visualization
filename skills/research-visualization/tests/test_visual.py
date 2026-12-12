import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from figkit import Fig, tw
from render import render_figure
from survey_timeline import survey_timeline


def event(identifier, date="2025-03-19", **fields):
    return {
        "id": identifier,
        "label": "Delta",
        "title": f"Method {identifier}",
        "date": date,
        "source": f"https://example.org/{identifier}?a=1&b=2",
        **fields,
    }


def lane(name, *events):
    return {"name": name, "hue": "blue", "events": list(events)}


def survey(*lanes, **fields):
    return {"type": "survey-timeline", "title": "Selected works", "lanes": list(lanes), **fields}


def records(root):
    return root.findall(".//*[@data-work-id]")


def months(root):
    return {
        item.attrib["data-month"]: int(item.attrib["data-count"])
        for item in root.findall(".//*[@data-month]")
    }


class TimelineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.outdir = Path(temporary.name)

    def render(self, spec, **options):
        return [ET.parse(p).getroot() for p in render_figure(spec, self.outdir, **options)]

    def test_equal_day_and_label_do_not_change_link_when_reordered(self):
        a, b = event("A"), event("B")
        expected = {"A": a["source"], "B": b["source"]}
        for order in [(a, b), (b, a)]:
            (root,) = self.render(survey(lane("First lane", *order)))
            items = records(root)
            self.assertEqual(len(items), 2)
            self.assertEqual(
                {tag.attrib["data-work-id"]: tag.attrib["href"] for tag in items}, expected
            )
            self.assertEqual([tag.attrib["data-work-id"] for tag in items], ["A", "B"])

    def test_counts_are_unique_and_exclude_nonincluded_and_year_only_from_months(self):
        a = event("A")
        b = event("B", "2024")
        c = event("C", "2025-03-01", source_date="2025-03", label="Month label")
        d = event("D", status="pending", label="Pending label")
        (root,) = self.render(survey(lane("One", a, b, d), lane("Two", a, c)))
        stats = root.find(".//*[@class='timeline-frequency']")
        self.assertEqual(stats.attrib["data-selected"], "3")
        self.assertEqual(stats.attrib["data-year-only"], "1")
        self.assertEqual(stats.attrib["data-other"], "1")
        self.assertEqual(months(root), {"2025-03": 2})
        tags = {tag.attrib["data-work-id"]: tag for tag in records(root)}
        self.assertEqual(tags["B"].attrib["href"], b["source"])
        self.assertIn("2024 (year only)", tags["B"].attrib["aria-label"])
        self.assertIn("2025-03 (month only)", tags["C"].attrib["aria-label"])
        self.assertNotIn("2025-03-01", tags["C"].attrib["aria-label"])
        self.assertIn("Pending", tags["D"].attrib["aria-label"])

    def test_plain_timeline_preserves_event_url(self):
        a = event("A")
        (root,) = self.render(
            {
                "type": "timeline",
                "title": "Project milestones",
                "lanes": [lane("One", a)],
                "ticks": [
                    {"date": "2025-01-01", "label": "Jan"},
                    {"date": "2025-12-01", "label": "Dec"},
                ],
            }
        )
        (tag,) = records(root)
        self.assertEqual(tag.attrib["href"], a["source"])

    def test_timeline_labels_have_no_explanatory_lines(self):
        svg = Fig.svg
        spec = survey(lane("First", event("A")), lane("Second", event("B")),
                      title="History", subtitle="Legacy subtitle")
        with patch.object(Fig, "svg", lambda f, paths: svg(f, paths=False)):
            pages = self.render(spec, min_font_px=10, lanes_per_page=1)
            (plain,) = self.render(dict(spec, type="timeline", ticks=[
                {"date": "2025-01-01", "label": "Jan"}, {"date": "2025-12-01", "label": "Dec"}
            ]))
            (tree,) = self.render(dict(type="taxonomy", title="Tree", subtitle=spec["subtitle"],
                                       groups=[{"name": "First", "items": ["Delta"]}]))
        self.assertIn(spec["subtitle"], list(tree.itertext()))
        with self.subTest(figure="timeline"):
            self.assertNotIn(spec["subtitle"], list(plain.itertext()))
        self.assertEqual(len(pages), 2)
        for i, page in enumerate(pages, 1):
            labels = [node.text for node in page.findall(".//{*}text")]
            with self.subTest(page=i, region="title"):
                self.assertEqual(labels[:5], ["History", "code released", "no code link", "work", "benchmark"])
            with self.subTest(page=i, region="frequency"):
                self.assertEqual(labels[labels.index("Papers per month"):], [
                    "Papers per month", "0", "0", "2", *(["0"] * 9), *"JFMAMJJASOND", "2025"
                ])

    def test_dense_single_year_retains_every_link(self):
        events = [event(str(i), label=f"Publication {i} with a longer label") for i in range(14)]
        (root,) = self.render(survey(lane("One", *events)))
        self.assertEqual(len(records(root)), len(events))
        self.assertEqual(months(root), {"2025-03": 14})

    def test_year_only_input_has_no_month_count(self):
        (root,) = self.render(survey(lane("Only year known", event("A", "2024"))))
        self.assertEqual(months(root), {})
        self.assertEqual(records(root)[0].attrib["data-date"], "2024")

    def test_projection_pages_share_axis_counts_and_link_coverage(self):
        a, b, c = event("A", "2005-09-10"), event("B"), event("C", "2025")
        spec = {
            "type": "survey-timeline",
            "title": "Works",
            "width": 1080,
            "groups": [
                {
                    "name": "First",
                    "lanes": [lane("The longest category in the survey", a), lane("Two", b)],
                },
                {"name": "Second", "lanes": [lane("Short", c)]},
            ],
        }
        roots = self.render(spec, projection_width=900, min_font_px=10, lanes_per_page=1)
        self.assertEqual(len(roots), 3)
        axes = [r.find(".//*[@class='timeline-axis']").attrib for r in roots]
        self.assertTrue(all(axis == axes[0] for axis in axes))
        for r in roots:
            self.assertEqual(
                r.find(".//*[@class='timeline-frequency']").attrib["data-scope"], "all pages"
            )
            width = float(r.attrib["viewBox"].split()[2])
            self.assertGreaterEqual(5.6 * 900 / width, 10)
            self.assertEqual(months(r), {"2005-09": 1, "2025-03": 1})
        self.assertEqual(
            [t.attrib["href"] for r in roots for t in records(r)], [e["source"] for e in (a, b, c)]
        )
        self.assertEqual(len(list(self.outdir.glob("*.png"))), 3)

    def test_collision_free_header_and_historical_labels(self):
        spec = survey(
            lane("One", event("A", "2001-11-01"), event("B", "2020-04-04")),
            title="A study of consensus rules for asynchronous decentralized protocols",
            expanded_year=2020,
        )
        f = Fig("overlap", w=436)
        top = f.title(spec["title"])
        f.H = survey_timeline(f, spec, top)
        text = [el[1] for el in f.els if isinstance(el, tuple)]
        runs = {}
        for t in text:
            label = "".join(s for s, _ in t["spans"])
            width = tw(label, t["size"], t["weight"], t["style"])
            left = t["x"] - width / 2 if t["anchor"] == "middle" else t["x"]
            runs.setdefault(round(t["y"], 4), []).append((left, left + width, label))
        legend = [t for t in text if t["spans"][0][0] == "code released"][0]
        self.assertGreater(legend["y"] - 6, top - 7)
        for group in runs.values():
            for a, b in zip(sorted(group), sorted(group)[1:]):
                self.assertLessEqual(a[1], b[0], msg=(a, b))

    def test_diagnostics_name_bad_lane_or_conflicting_id(self):
        with self.assertRaisesRegex(ValueError, "Lane 'One', 2025-03-19"):
            self.render(survey(lane("One", event("A", label="M" * 200))))
        with self.assertRaisesRegex(ValueError, "Conflicting source dates"):
            self.render(survey(lane("One", event("A")), lane("Other", event("A", "2025-07-12"))))


if __name__ == "__main__":
    unittest.main()
