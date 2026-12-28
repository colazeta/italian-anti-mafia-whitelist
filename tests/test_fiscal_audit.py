import json
import unittest

from white_list_archive.semantic.fiscal_audit import RECEIPTS, measure, reconcile, valid_cf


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

    def test_receipt_not_reused_for_another_edition(self):
        row = dict(authority_key="isernia", source_key="isernia-observed-20261226",
                   reference_date="2026-12-26", register_key="isernia-white-list",
                   population_scope="listed", presences=42, sha256=RECEIPTS["isernia"][3])
        def result():
            return reconcile(["isernia"], [row], [])["selected"]
        self.assertEqual(result()["receipt_rows"], 42)
        self.assertEqual(result()["distinct_valid"], 0)
        row["sha256"] = "0" * 64
        self.assertEqual(result()["pending"], 42)

    def test_supplement_never_replaces_or_counts_history_twice(self):
        item = dict(authority_key="a", source_key="a-listed", register_key="a",
                    population_scope="listed", reference_date="new", presences=1)
        old = dict(item, reference_date="old")
        report = reconcile(["a"], [item], [old], [item])
        self.assertEqual(report["selected"]["rows"], 1)
        self.assertEqual(report["historical"]["rows"], 1)
        with self.assertRaises(ValueError):
            reconcile(["a"], [item], [item], [item])
        with self.assertRaises(ValueError):
            reconcile(["a"], [item], [], [old])

    def test_venezia_keeps_raw_values_and_source_holds(self):
        from white_list_archive.semantic.venezia_replay import project
        def row(n):
            return dict(name="", identifier_field_raw="", source_status="other_or_unknown",
                        source_fields={"physical_locator": str(n)})
        rows = [row(1), row(2), row(3)]
        cells = {"1": ("Prima", "01234 567897"), "3": ("Terza", "RSSMRA85T10A562S")}
        selected = project(rows, cells, 2)
        self.assertEqual(selected[0]["identifier_field_raw"], "01234 567897")
        self.assertEqual(selected[0]["identifiers"], ["01234567897"])
        self.assertEqual(selected[1]["identifiers"], ["RSSMRA85T10A562S"])
        self.assertEqual(selected[1]["source_status"], "other_or_unknown")
        self.assertEqual(rows[0]["name"], "")
        with self.assertRaises(ValueError):
            project(rows[:2], cells, 2)
        with self.assertRaises(ValueError):
            project([dict(rows[0], name="Altra"), *rows[1:]], cells, 2)

    def test_potenza_matches_original_cell_by_source_id(self):
        from white_list_archive.semantic.potenza_replay import attach_originals
        def row(n, value):
            return dict(source_fields={"physical_locator": f"source-id:{n}"},
                        record_locator=f"test:id-{n}", identifier_field_raw=value)
        rows = [row(1, "01234567897"), row(2, "RSSMRA85T10A562S")]
        originals = [dict(id="2", partita_iva_cf="RSSMRA85T10A562S"),
                     dict(id="1", partita_iva_cf=" 01234567897 ")]
        result = attach_originals(rows, originals)
        self.assertEqual(result[0]["partita_iva_cf_original"], " 01234567897 ")
        self.assertEqual(measure(result)["alpha"], 1)
        self.assertNotIn("partita_iva_cf_original", rows[0])
        for bad in ([originals[0]] * 2, originals[:1],
                    [originals[0], dict(originals[1], partita_iva_cf="12345678903")]):
            with self.assertRaises(ValueError):
                attach_originals(rows, bad)
