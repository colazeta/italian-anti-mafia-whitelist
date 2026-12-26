import unittest

from white_list_archive.semantic.locator_replay import (
    combined_coverage,
    pointers,
    reconcile,
)


class ReplayTest(unittest.TestCase):
    def test_positions(self):
        self.assertEqual(pointers({"source_page": 3}), ["p3"])
        self.assertEqual(
            pointers({"source_page": 1, "source_row_on_page": 4}), ["p1:r4"]
        )
        self.assertEqual(
            pointers(
                {
                    "source_memberships": [
                        {
                            "page": 1,
                            "table": 2,
                            "row": 3,
                            "continuation_fragments": [{"page": 2, "row": 1}],
                        },
                        {"page": 4, "row": 10},
                    ]
                }
            ),
            ["p1:t2:r3", "p2:r1", "p4:r10"],
        )
        self.assertEqual(
            pointers({"source_locators": ["p1:r2", "p1:r3"]}), ["p1:r2", "p1:r3"]
        )
        with self.assertRaises(ValueError):
            pointers({"source_locator": "unverified"})
        with self.assertRaises(ValueError):
            pointers({"source_page": 0})

    def test_replay_requires_literal_observations(self):
        row = {
            k: "a"
            for k in (
                "source_key",
                "authority_key",
                "register_key",
                "reference_date",
                "capture_sha256",
                "population_scope",
                "source_row_ordinal",
                "name",
                "identifier_field_raw",
                "source_status",
                "observed_listing_date",
                "observed_expiry_date",
                "application_date",
                "record_locator",
                "parser_name",
                "parser_version",
            )
        }
        parsed = dict(row, source_fields={"source_page": 1})
        self.assertEqual(reconcile([parsed], [row])["a"]["precision"], "page")
        for changed in (
            "capture_sha256",
            "name",
            "source_status",
            "identifier_field_raw",
        ):
            with self.assertRaises(ValueError):
                reconcile([parsed], [{**row, changed: "b"}])
        with self.assertRaises(ValueError):
            reconcile([parsed, parsed], [row, row])

        row["source_key"] = "genova-applicants"
        parsed = dict(row, source_fields={"source_locator": "p7:t0:r6"})
        self.assertEqual(reconcile([parsed], [row])["a"]["positions"], ["p7"])
        for bad in ("p7:t0:r7", "p6:t0:r2"):
            with self.assertRaises(ValueError):
                reconcile([dict(parsed, source_fields={"source_locator": bad})], [row])

    def test_quarantined_sources_remain_unavailable(self):
        before = {"observed": 3, "derived": 2, "unavailable": 7}
        outcome = combined_coverage(
            before, {"row": 3, "page": 2, "changed_or_unverified": 2}
        )
        self.assertEqual(outcome["unavailable"], 2)
        self.assertEqual(sum(outcome.values()), 12)
        with self.assertRaises(ValueError):
            combined_coverage(before, {"row": 7, "page": 1})

    def test_page_and_table_order(self):
        from white_list_archive.semantic.locator_replay import _attach_positions

        rows = [{"source_row_ordinal": 1}, {"source_row_ordinal": 2}]
        anchors = [
            {"page": 2, "index": 1},
            {"page": 3, "index": 2, "table": 1, "row": 5},
        ]
        parsed = _attach_positions(rows, anchors)
        self.assertEqual(
            [pointers(r["source_fields"]) for r in parsed], [["p2"], ["p3:t1:r5"]]
        )
        self.assertNotIn("source_fields", rows[0])
        for bad in (anchors[:1], list(reversed(anchors))):
            with self.assertRaises(ValueError):
                _attach_positions(rows, bad)
