import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from classification import taxonomy_tree, validate_taxonomy

EXACT = ["Message size", "Compressed", "Exact"]
APPROXIMATE = ["Message size", "Compressed", "Approximate"]
TAXONOMY = [
    {
        "path": ["Message size"],
        "axis": "Which runtime cost changes?",
        "criterion": "Bytes per message change.",
        "boundary": "Separate reducing the size of a message from eliminating an entire message.",
    },
    {
        "path": ["Message size", "Compressed"],
        "axis": "How do message bytes change?",
        "criterion": "A smaller encoding crosses the link.",
        "boundary": "Changing the link alone leaves this encoding intact.",
    },
    {
        "path": EXACT,
        "axis": "Can the decoder recover the input?",
        "criterion": "The input bytes round-trip exactly.",
        "boundary": "Exactness is relative to the input of this codec, including metadata.",
    },
    {
        "path": APPROXIMATE,
        "axis": "Can the decoder recover the input?",
        "criterion": "Only a rounded value can be recovered.",
        "boundary": "Adequate numerical quality is weaker than a byte-identical round trip.",
    },
]


def mechanism(id_, path, role):
    return {
        "id": id_,
        "path": path,
        "role": role,
        "source": "https://example.test/paper-v2#codec",
        "locator": "§4.1",
        "object": "Message payload",
        "timing": "Before transfer",
        "action": "Encode",
        "signal": "Compression format",
        "cost": "Codec metadata",
        "facets": {"read_version": "v2"},
    }


def work(*mechanisms):
    return {"id": "example", "status": "proposed", "mechanisms": list(mechanisms)}


class ClassificationTests(unittest.TestCase):
    def test_projection_preserves_paths_and_distinguishes_roles(self):
        works = [
            work(
                mechanism("entropy", EXACT, "primary"),
                mechanism("low-bit-a", APPROXIMATE, "configuration"),
                mechanism("low-bit-b", APPROXIMATE, "secondary"),
                mechanism("unclear-cost", [], "unclassified"),
            )
        ]
        original = deepcopy(works)
        tree = taxonomy_tree(TAXONOMY, works)
        exact, approximate = tree[0]["children"][0]["children"]
        self.assertEqual(exact["path"], EXACT)
        self.assertEqual(exact["mechanisms"][0]["work_id"], "example")
        self.assertEqual(exact["mechanisms"][0]["status"], "proposed")
        self.assertEqual(exact["mechanisms"][0]["source"], "https://example.test/paper-v2#codec")
        self.assertEqual(exact["mechanisms"][0]["locator"], "§4.1")
        self.assertEqual([row["id"] for row in approximate["mechanisms"]], ["low-bit-a", "low-bit-b"])
        self.assertEqual(
            [row["role"] for row in approximate["mechanisms"]], ["configuration", "secondary"]
        )
        approximate["mechanisms"][0]["facets"]["read_version"] = "v3"
        self.assertEqual(works, original)

    def test_mixed_sibling_axes_leave_undefined_comparison(self):
        invalid = deepcopy(TAXONOMY)
        invalid[-1]["axis"] = "Which code family was used?"
        with self.assertRaises(ValueError):
            validate_taxonomy(invalid)

    def test_missing_criterion_or_boundary_rejects_an_undefined_leaf(self):
        for field in ("criterion", "boundary"):
            with self.subTest(field=field):
                invalid = deepcopy(TAXONOMY)
                invalid[-1][field] = " "
                with self.assertRaises(ValueError):
                    validate_taxonomy(invalid)

    def test_missing_parent_and_duplicate_path_rejected(self):
        for invalid in (TAXONOMY[1:], TAXONOMY + [TAXONOMY[-1]]):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    taxonomy_tree(invalid)

    def test_requires_existing_leaf_and_explicit_unclassified_role(self):
        bad_paths = [
            ([], "primary"),
            (EXACT, "unclassified"),
            (["Message size", "Compressed"], "primary"),
            (["No such leaf"], "primary"),
        ]
        for path, role in bad_paths:
            with self.subTest(path=path, role=role):
                with self.assertRaises(ValueError):
                    validate_taxonomy(TAXONOMY, [work(mechanism("invalid", path, role))])

    def test_duplicate_mechanism_and_multiple_primary_assignments_rejected(self):
        invalid_works = [
            work(
                mechanism("same-id", EXACT, "primary"), mechanism("same-id", APPROXIMATE, "secondary")
            ),
            work(mechanism("one", EXACT, "primary"), mechanism("two", APPROXIMATE, "primary")),
        ]
        for invalid in invalid_works:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validate_taxonomy(TAXONOMY, [invalid])

    def test_wrong_role_and_missing_source_are_rejected(self):
        invalid_role = mechanism("invalid", EXACT, "unreviewed role")
        invalid_source = mechanism("invalid", EXACT, "primary")
        del invalid_source["locator"]
        for invalid in (invalid_role, invalid_source):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validate_taxonomy(TAXONOMY, [work(invalid)])


if __name__ == "__main__":
    unittest.main()
