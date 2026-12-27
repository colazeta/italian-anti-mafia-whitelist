import unittest

from white_list_archive.semantic.locator_replay import (
    combined_coverage,
    pointers,
    reconcile,
    series_coverage,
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

    def test_torino_pinned_data_row_coordinates(self):
        row = {k: "a" for k in (
            "source_key", "authority_key", "register_key", "reference_date",
            "capture_sha256", "population_scope", "source_row_ordinal", "name",
            "identifier_field_raw", "source_status", "observed_listing_date",
            "observed_expiry_date", "application_date", "record_locator",
            "parser_name", "parser_version",
        )}
        for key in ("torino-listed", "torino-applicants"):
            selected = dict(row, source_key=key)
            raw = dict(selected, source_fields={"physical_locator": "p1:r2"})
            self.assertEqual(reconcile([raw], [selected])["a"]["positions"], ["p1:r2"])
            for bad in (None, 42, "p0:r2", "p1:r0", "p1:t0:r2", "p1", "p1:r2\n"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    reconcile([dict(raw, source_fields={"physical_locator": bad})], [selected])
            second = dict(selected, record_locator="b", source_row_ordinal=2)
            with self.assertRaises(ValueError):
                reconcile([raw, dict(second, source_fields=raw["source_fields"])], [selected, second])
            with self.assertRaises(ValueError):
                reconcile([raw], [dict(selected, capture_sha256="changed")])

    def test_workbook_group_membership_is_not_an_observation_ordinal(self):
        row = {k: "a" for k in (
            "source_key", "authority_key", "register_key", "reference_date",
            "capture_sha256", "population_scope", "source_row_ordinal", "name",
            "identifier_field_raw", "source_status", "observed_listing_date",
            "observed_expiry_date", "application_date", "record_locator",
            "parser_name", "parser_version",
        )}
        for key in ("brescia-listed", "brescia-applicants"):
            selected = dict(row, source_key=key)
            raw = dict(selected, source_fields={"private_workbook_rows": [5, 18]})
            result = reconcile([raw], [selected])["a"]
            self.assertEqual(result["positions"], ["s1:r5", "s1:r18"])
            self.assertEqual(result["precision"], "row")
            for bad in (None, [], [True], [0], ["5"], [5, 5]):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    reconcile([dict(raw, source_fields={"private_workbook_rows": bad})], [selected])
            second = dict(selected, record_locator="b", source_row_ordinal=2)
            with self.assertRaises(ValueError):
                reconcile([raw, dict(second, source_fields={"private_workbook_rows": [18]})], [selected, second])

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

    def test_selected_edition_partition_and_explicit_holds(self):
        before = {"observed": 3, "derived": 2, "unavailable": 7}
        routed = series_coverage(before, {"row": 4, "page": 3})
        self.assertEqual(routed, {"denominator": 12, "observed": 3, "derived": 2,
                                 "replayed_row": 4, "replayed_page": 3,
                                 "unavailable": 0, "reason": "replayed"})
        for result, reason in ((None, "not_routed"), ({"failure": "fixed"}, "replay_failed"),
                               ({"missing_original": 7}, "missing_original"),
                               ({"changed_or_unverified": 7}, "changed_or_unverified"),
                               ({"unsupported_resource": 7}, "unsupported_resource"),
                               ({"unavailable": 7}, "unavailable")):
            held = series_coverage(before, result)
            self.assertEqual((held["unavailable"], held["reason"]), (7, reason))
        self.assertEqual(series_coverage({"observed": 2}, {"already_covered": 2})["reason"], "already_covered")
        self.assertEqual(series_coverage({"derived": 2})["reason"], "already_covered")

    def test_selected_edition_denominators_fail_closed(self):
        before = {"observed": 3, "unavailable": 7}
        for outcome in ({"row": 6}, {"row": 8}, {"row": 8, "page": -1},
                        {"row": True, "page": 6}, {"already_covered": 10},
                        {"missing_original": 6}, {"row": 7, "missing_original": 7},
                        {}, {"arbitrary": 7}):
            with self.subTest(outcome=outcome), self.assertRaises(ValueError):
                series_coverage(before, outcome)
        for invalid in ({"observed": -1}, {"unavailable": True}, {"other": 1}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                series_coverage(invalid)
