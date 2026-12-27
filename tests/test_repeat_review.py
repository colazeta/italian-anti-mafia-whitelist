import json
import unittest
from copy import deepcopy

from white_list_archive.semantic.field_repair import review
from white_list_archive.semantic.repeat_review import (
    _PROFILES,
    bergamo_pointer,
    metrics,
)


def row(key, n):
    day, parser, _, sha = _PROFILES[key]
    authority, role = key.split("-")
    return {
        "authority_key": authority,
        "source_key": key,
        "register_key": authority + "-ordinary",
        "population_scope": "listed" if role == "listed" else "applicant",
        "reference_date": day,
        "source_row_ordinal": n,
        "capture_sha256": sha,
        "parser_name": parser,
        "parser_version": "1",
        "record_locator": f"{key}:{day}:{n}",
        "source_fields": {},
    }


class RepeatTest(unittest.TestCase):
    def assert_reason(self, group, key):
        before = deepcopy(group)
        counts = metrics(group)
        self.assertEqual(counts["repeat_review." + key], len(group))
        self.assertEqual(sum(counts.values()), len(group))
        self.assertEqual(group, before)
        self.assertNotIn("sensitive", json.dumps(counts))

    def test_grid(self):
        for key, boundaries in (
            (
                "bergamo-listed",
                {
                    1: "p1:r1",
                    9: "p1:r9",
                    10: "p2:r1",
                    1428: "p130:r11",
                    1434: "p131:r6",
                },
            ),
            (
                "bergamo-applicants",
                {
                    10: "p1:r10",
                    11: "p2:r1",
                    604: "p55:r11",
                    605: "p56:r1",
                    612: "p56:r8",
                },
            ),
        ):
            for n, position in boundaries.items():
                self.assertEqual(bergamo_pointer(row(key, n)), position)
            self.assertIsNone(bergamo_pointer(row(key, max(boundaries) + 1)))
            group = [row(key, n) for n in (1, 2)]
            self.assert_reason(group, "separate_positions")
            for r in group:
                r["capture_sha256"] = "changed"
            self.assert_reason(group, "indistinguishable")

    def test_grid_is_derived_and_keeps_observed_positions(self):
        item = row("bergamo-applicants", 11)
        self.assertEqual(
            review(item)["locator"],
            {"state": "derived", "method": "pinned_pdf_grid_v1", "values": ["p2:r1"]},
        )
        item["source_fields"]["physical_locator"] = "p2:r1"
        self.assertEqual(review(item)["locator"]["state"], "observed")
        for key, pages in (
            ("bergamo-listed", [9] + [11] * 129 + [6]),
            ("bergamo-applicants", [10] + [11] * 54 + [8]),
        ):
            expected = [
                f"p{p}:r{r}"
                for p, count in enumerate(pages, 1)
                for r in range(1, count + 1)
            ]
            actual = [
                bergamo_pointer(row(key, n)) for n in range(1, _PROFILES[key][2] + 1)
            ]
            self.assertEqual(actual, expected)

    def test_reviewed_source_repeat_and_anchors(self):
        group = [row("padova-applicants", n) for n in (39, 38)]
        self.assert_reason(group, "reviewed_source_repeat")
        group[1]["parser_version"] = "changed"
        self.assert_reason(group, "indistinguishable")
        self.assert_reason(
            [row("avellino-listed", n) for n in (5, 6, 7)], "separate_anchors"
        )

    def test_distinguish_ancillary_values_and_partial_provenance(self):
        group = [row("padova-applicants", n) for n in (1, 2, 3)]
        self.assert_reason(group, "indistinguishable")
        group[0]["source_fields"]["physical_locators"] = ["p2:r1", "p2:r2"]
        self.assert_reason(group, "partial_positions")
        group[1]["source_fields"]["physical_locator"] = "p2:r2"
        group[2]["source_fields"]["physical_locator"] = "p2:r3"
        self.assert_reason(group, "partial_positions")
        group[1]["source_fields"]["physical_locator"] = "p2:r4"
        self.assert_reason(group, "separate_positions")
        group[2]["source_fields"]["notes"] = ["sensitive"]
        self.assert_reason(group, "different_source_values")

    def test_mixed_editions_and_duplicate_internal_positions_fail(self):
        a, b = row("bergamo-listed", 1), row("bergamo-listed", 2)
        for group in ([a], [a, a], [a, {**b, "capture_sha256": "different"}]):
            with self.assertRaises(ValueError):
                metrics(group)
