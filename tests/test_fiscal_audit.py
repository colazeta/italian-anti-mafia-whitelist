import json
import unittest

from white_list_archive.semantic.fiscal_audit import measure, reconcile, valid_cf


class FiscalAuditTest(unittest.TestCase):
    def test_labels_and_missing(self):
        n = "01234567897"
        rows = [
            dict(identifier_field_raw="CF/P.IVA " + n, identifiers=[dict(raw_value=n)]),
            dict(identifier_field_raw="C.F. " + n + " / P.IVA 12345678903"),
            dict(identifier_field_raw="---"), {}, dict(identifier_field_raw="01234567890"),
        ]
        counts = measure(rows)
        self.assertEqual([counts[k] for k in ("numeric", "cf", "vat", "both", "valid_rows",
                         "recoverable", "unresolved", "no_field", "failed_rows", "distinct_valid")],
                         [3, 1, 1, 1, 2, 1, 1, 1, 1, 2])
        self.assertNotIn(n, json.dumps(counts))

    def test_conflict_and_cf(self):
        self.assertTrue(valid_cf("RSSMRA85T10A562S"))
        self.assertFalse(valid_cf("RSSMRA85T10A562Z"))
        counts = measure([dict(identifier_field_raw="01234567897", identifiers=["12345678903"])])
        self.assertEqual(counts["conflicts"], 1)
        self.assertFalse(counts["confirmed_single"] or counts["recoverable"])

    def test_series_and_global_uniqueness(self):
        series = [dict(authority_key=a, source_key=a, reference_date="today",
                       population_scope="listed", register_key=a, presences=1) for a in "abc"]
        rows = [dict(s, identifier_field_raw="01234567897", identifiers=["01234567897"])
                for s in series]
        rows[-1]["reference_date"] = "previous"
        audit = reconcile("abc", series, rows)
        self.assertEqual(audit["selected"]["distinct_confirmed"], 1)
        self.assertEqual(audit["selected"]["rows"], 2)
        self.assertEqual(audit["historical"]["rows"], 3)
        self.assertEqual(audit["authorities"]["c"]["unmeasured"], 1)
        self.assertEqual(audit["authorities"]["c"]["no_field"], 0)
        with self.assertRaises(ValueError):
            reconcile("abc", series, rows + rows[:1])
