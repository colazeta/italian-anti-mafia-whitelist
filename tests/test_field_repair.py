"""Private source review returns bounded metrics while preserving contradictory evidence."""

import json
import unittest
from copy import deepcopy

from white_list_archive.semantic.field_repair import _LAYOUTS, metrics, review


def record(source, n):
    layout = _LAYOUTS[source]
    authority, population = source.split("-")
    return {
        "source_key": source,
        "authority_key": authority,
        "register_key": authority + "-ordinary",
        "population_scope": "listed" if population == "listed" else "applicant",
        "reference_date": layout.reference,
        "parser_name": layout.parser,
        "parser_version": layout.version,
        "capture_sha256": layout.digest,
        "source_row_ordinal": n,
        "record_locator": f"{source}:{layout.reference}:{n}",
    }


class LocatorTest(unittest.TestCase):
    def test_exact_pinned_ranges(self):
        for source, first, last in (
            ("catania-listed", 3, 1866),
            ("catania-applicants", 5, 177),
            ("matera-listed", 2, 249),
            ("matera-applicants", 2, 91),
            ("piacenza-listed", 4, 555),
            ("piacenza-applicants", 5, 22),
        ):
            with self.subTest(source=source):
                for n, coordinate in ((1, first), (last - first + 1, last)):
                    location = review(record(source, n))["locator"]
                    self.assertEqual(location["state"], "derived")
                    self.assertEqual(
                        location["values"], [f"{_LAYOUTS[source].sheet}!{coordinate}"]
                    )
                for n in (False, 0, last - first + 2):
                    self.assertEqual(
                        metrics(record(source, n))["locator.unavailable"], 1
                    )

    def test_each_piece_of_lineage_required(self):
        row = record("catania-listed", 1)
        for k in row:
            self.assertEqual(metrics({**row, k: "wrong"})["locator.unavailable"], 1)
        self.assertEqual(metrics({"source_row_ordinal": 1})["locator.unavailable"], 1)
        row["source_fields"] = {
            "physical_locator": "source-id:1",
            "physical_locators": ["A", "B"],
        }
        self.assertEqual(
            review(row)["locator"],
            {"state": "observed", "values": ["source-id:1", "A", "B"]},
        )


class DateTest(unittest.TestCase):
    def test_conflict_retains_alternatives_and_suppresses_candidate(self):
        fields = {
            "date_conflict_fields": ["listing_date", "update_status"],
            "malformed_date_pairs": ["listing_date=29/02/2024"],
            "listing_date_raw_variants": ["29/02/2024"],
        }
        row = {"source_fields": fields, "record_locator": "private"}
        before = deepcopy(row)
        counts = metrics(row)
        self.assertEqual(counts["date_review.both"], 1)
        self.assertEqual(counts["date_review.flagged"], 1)
        self.assertEqual(counts["date_review.update_status"], 1)
        self.assertEqual(counts["date_review.date_field_conflict"], 1)
        self.assertNotIn("private", json.dumps(counts))
        self.assertNotIn("2024", json.dumps(counts))
        self.assertTrue(all(type(x) is int for x in counts.values()))
        self.assertIsNone(review(row)["dates"]["evidence"]["listing"]["candidate"])
        self.assertEqual(row, before)
        fields["date_conflict_fields"] = ["update_status"]
        self.assertEqual(metrics(row)["date_review.date_field_conflict"], 0)

    def test_unique_candidate_and_contradictions(self):
        fields = {
            "malformed_date_pairs": ["expiry:29.02.2024"],
            "expiry_date_raw_variants": ["29.02.2024"],
        }
        row = {"source_fields": fields}
        dates = review(row)["dates"]
        self.assertEqual(dates["state"], "candidate")
        self.assertEqual(dates["evidence"]["expiry"]["candidate"], "2024-02-29")
        self.assertNotIn("observed_expiry_date", row)
        for val in ("07/03/2024", "29/02/024"):
            fields["expiry_date_raw_variants"] = ["29.02.2024", val]
            self.assertEqual(review(row)["dates"]["state"], "unresolved")
        fields["expiry_date_raw_variants"] = ["29.02.2024"]
        fields["normalised_expiry_date_variants"] = ["2024-02-28"]
        self.assertEqual(review(row)["dates"]["state"], "unresolved")
        fields["normalised_expiry_date_variants"] = []
        fields["malformed_date_pairs"] = ["expiry:30.02.2024"]
        self.assertEqual(review(row)["dates"]["state"], "unresolved")

    def test_no_typo_guesses(self):
        for raw in (
            "29/02/2025",
            "04/30/2025",
            "23/06/026",
            "46092",
            "1706.2027",
            "02/01/22 - 05/04/23",
        ):
            row = {
                "source_fields": {
                    "malformed_date_pairs": ["application=" + raw],
                    "application_date_raw_variants": [raw],
                }
            }
            self.assertEqual(review(row)["dates"]["state"], "unresolved")

    def test_pair_already_supported_without_rewriting(self):
        fields = {
            "malformed_date_pairs": ["01/01/024 | 01/01/2025"],
            "listing_date_raw_variants": ["01/01/024", "01/01/2024"],
            "expiry_date_raw_variants": ["01/01/2025"],
        }
        row = {
            "observed_listing_date": "2024-01-01",
            "observed_expiry_date": "2025-01-01",
            "source_fields": fields,
        }
        self.assertEqual(metrics(row)["date_review.state.corroborated"], 1)
        fields["malformed_date_pairs"] = [
            "listing=01/01/024 | expiry=01/01/2025 | reviewed_source_column_shift=missing_identifier"
        ]
        self.assertEqual(metrics(row)["date_review.state.corroborated"], 1)
        row["observed_listing_date"] = "2024-01-02"
        self.assertEqual(metrics(row)["date_review.state.unresolved"], 1)

    def test_balanced_unflagged(self):
        counts = metrics({})
        self.assertEqual(
            sum(v for k, v in counts.items() if k.startswith("locator.")), 1
        )
        self.assertEqual(
            sum(v for k, v in counts.items() if k.startswith("date_review.")), 0
        )
