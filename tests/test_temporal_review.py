import unittest

from white_list_archive.semantic.temporal_review import (
    census,
    evidence,
    literal_on_page,
    targets,
)


class TemporalTest(unittest.TestCase):
    def test_overlap_and_normal_future_expiry(self):
        row = {
            "source_status": "pending",
            "reference_date": "2026-01-01",
            "observed_expiry_date": "2027-01-01",
        }
        self.assertFalse(targets(row))
        rows = [
            dict(row, application_date=x)
            for x in ["2204-03-19", "1202-01-03", "2026-01-02", "2026-01-01"]
        ]
        self.assertEqual(
            census(rows),
            {"unparsed_rows": 0, "unique": 3, "extreme": 2, "later": 2, "both": 1},
        )

    def test_distinct_levels_of_proof(self):
        row = {
            "application_date": "2204-03-19",
            "source_fields": {"application_date_raw_variants": ["19/03/2204"]},
        }
        self.assertFalse(literal_on_page("119/03/2204", row["application_date"]))
        self.assertEqual(
            evidence(row, row, "19 / 03 / 2204", "application_date"), "raw_and_page"
        )
        self.assertEqual(
            evidence(row, row, "19/03/2024", "application_date"), "raw_only"
        )
        with self.assertRaises(ValueError):
            evidence(
                row, dict(row, application_date="2024-03-19"), "", "application_date"
            )

    def test_partial_date_is_a_separate_hold(self):
        row = {
            "source_status": "pending",
            "reference_date": "2026-01-01",
            "application_date": "202-01-01",
        }
        self.assertEqual(census([row])["unparsed_rows"], 1)
        self.assertEqual(census([row])["unique"], 0)
