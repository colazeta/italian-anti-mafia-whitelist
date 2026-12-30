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


class AuditQueueTest(unittest.TestCase):
    def balance(self, n=20, pending=1):
        a = dict(presences=n, rows=n-pending-1, receipt_rows=1, pending=pending,
                 receipt_numeric_pass=1, with_token=0, valid_rows=0,
                 confirmed_single=0, unresolved=0, no_field=n-pending-1)
        return dict(authorities={"a": a}, selected=a.copy())

    def test_strict_threshold_including_receipts(self):
        from white_list_archive.semantic.fiscal_audit import audit_queue
        q = audit_queue(self.balance())
        self.assertEqual((q["audited"], q["target_over_95"], q["needed_over_95"]), (19, 20, 1))
        self.assertEqual(audit_queue(self.balance(85088, 4742))["needed_over_95"], 488)
        self.assertEqual(audit_queue(self.balance(85088, 0))["queue"], [])
        q = audit_queue(self.balance(85088, 4254))
        self.assertEqual(q["needed_over_95"], 0)

    def test_ties_and_balanced_layers(self):
        from white_list_archive.semantic.fiscal_audit import audit_queue
        r = self.balance()
        r["authorities"].update(b=r["selected"].copy(), c=self.balance(30, 2)["selected"])
        r["selected"] = {k:sum(a[k] for a in r["authorities"].values()) for k in r["selected"]}
        q = audit_queue(r)
        self.assertEqual([(i["authority"], i["projected_audited"]) for i in q["queue"]],
                         [("c", 68), ("a", 69), ("b", 70)])
        r["authorities"]["b"]["receipt_rows"] = 2
        with self.assertRaises(ValueError):
            audit_queue(r)
        r["authorities"]["b"] = self.balance(40)["selected"]
        with self.assertRaises(ValueError):
            audit_queue(r)

    def test_incomplete_or_base_has_no_forecast(self):
        from contextlib import redirect_stdout
        import io
        from white_list_archive.semantic.fiscal_audit import write_queue, audit_queue
        for protected, incomplete in ((False, False), (True, True), (True, False)):
            report, log = io.StringIO(), io.StringIO()
            with redirect_stdout(log):
                write_queue(self.balance(), report, protected=protected, incomplete=incomplete)
            self.assertEqual("fiscal_queue" in log.getvalue(), protected and not incomplete)
            self.assertEqual("ipotetico" in report.getvalue(), protected and not incomplete)
        zero = self.balance()
        zero["selected"] = {k:0 for k in zero["selected"]}
        zero["authorities"] = {}
        self.assertIsNone(audit_queue(zero)["needed_over_95"])


class AccessBalanceTest(unittest.TestCase):
    def test_partial_access_mixed_evidence_and_drift(self):
        from white_list_archive.semantic.fiscal_audit import access_balance, key
        series = [dict(authority_key="a", register_key="r", source_key=k,
                       population_scope="listed", reference_date="2026-12-28", presences=5)
                  for k in "abc"]
        coverage = {key(s): t for s, t in zip(series, ("detail", "receipt", "pending"))}
        minimal = dict(minimal=6, corporate=9, series={
            k: dict(date="2026-12-28", cells={"x": i}) for i, k in enumerate("abc", 1)})
        result = access_balance(series, minimal, coverage)
        self.assertEqual(result["areas"]["a"], dict(detail=1, receipt=2, pending=3))
        self.assertEqual(result["total"]["cards_pending"], 2)
        for field, value in (("date", "2026-12-27"), ("cells", {"x": 6}), ("cells", {"x": True})):
            current = minimal["series"]["a"]
            original = current[field]
            current[field] = value
            with self.assertRaises(ValueError):
                access_balance(series, minimal, coverage)
            current[field] = original
        minimal["minimal"] += 1
        with self.assertRaises(ValueError):
            access_balance(series, minimal, coverage)

    def test_no_inferred_number_or_role_transfer(self):
        import sys
        from pathlib import Path
        from unittest.mock import patch
        with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
            from fiscal_workbooks import project
        item = dict(authority_key="a", population_scope="listed", coverage="documentary_only",
                    digest_basis="raw", sha256="d", source_url="u", reference_date="day", presences=2)
        proof = {"listed": dict(sha256="d", url="u", day="day")}
        groups = {"listed": [("A", 123), ("B", "00123")]}
        rows = project("a", [item], groups, proof)
        self.assertEqual([r["identifier_field_raw"] for r in rows], ["", "00123"])
        for change in (dict(sha256="other"), dict(population_scope="applicant"), dict(presences=3)):
            with self.assertRaises(ValueError):
                project("a", [dict(item, **change)], groups, proof)

    def test_paired_html_drift_and_missing_cells(self):
        import sys
        from pathlib import Path
        from unittest.mock import patch
        with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
            import fiscal_remaining as f
        self.assertEqual(f.cells(("0000123", None)), "0000123")
        self.assertEqual(f.cells((12.0, "0045")), "0045")
        with self.assertRaises(ValueError):
            f.cells(True)
        item = dict(authority_key="varese", population_scope="listed", presences=1,
                    reference_date="2026-12-26", digest_basis="semantic",
                    sha256="d", coverage="documentary_only")
        with patch.object(f, "paired", return_value=({"listed": [("A", "001")]}, {"listed": "d"})):
            self.assertEqual(f.replay(None, "varese", [item])[0]["identifier_field_raw"], "001")
            for change in (dict(sha256="x"), dict(digest_basis="raw"), dict(presences=2)):
                with self.assertRaises(ValueError):
                    f.replay(None, "varese", [dict(item, **change)])

    def test_selected_digest_and_terni_fiscal_formula_veto(self):
        import sys
        from datetime import datetime
        from hashlib import sha256
        from pathlib import Path
        from unittest.mock import Mock, patch
        with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
            import fiscal_final as final
            import fiscal_workbooks as wb
            import depth_terni as t
            store = Mock()
            store.read_digest_verified.return_value = b"original"
            self.assertEqual(final.body(store, sha256(b"original").hexdigest()), b"original")
            with self.assertRaises(ValueError):
                final.body(store, "0" * 64)
            rows = {12: ("A", "B", None, "001", datetime(2026, 1, 1), None, None)}
            formulas = {(12, 2), (12, 5)}
            cells = {(12, 1): "A", (12, 2): "B"}
            with patch.object(t, "_PREVIOUS", 1), patch.object(t, "_grid", return_value=(rows, formulas, cells)):
                self.assertEqual(wb.terni(b"fixture"), {"listed": [("A", "001")]})
                formulas.add((12, 4))
                self.assertIs(wb.terni(b"fixture")["listed"][0][1], wb.FORMULA_HOLD)
                formulas.remove((12, 4))
                formulas.add((12, 1))
                groups = wb.terni(b"fixture")
                self.assertEqual(groups["listed"], [(None, wb.FORMULA_HOLD)])
                item = dict(authority_key="terni", population_scope="listed", coverage="documentary_only",
                            digest_basis="raw", sha256="d", source_url="u", reference_date="day", presences=1)
                pins = {"listed": dict(sha256="d", url="u", day="day")}
                held = wb.project("terni", [item], groups, pins)
                self.assertEqual(held, [dict(item, fiscal_hold="formula")])
                self.assertEqual(measure(held)["names"], 0)
                self.assertEqual(measure(held)["with_token"], 0)
                rows[13] = rows[12]
                cells.update({(13, 1): "A", (13, 2): "B"})
                self.assertEqual(wb.terni(b"fixture"), groups)

    def test_novara_exact_recapture(self):
        import sys
        from pathlib import Path
        from unittest.mock import patch
        with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
            from fiscal_remaining import capture_date_matches
        item = dict(authority_key="novara", population_scope="applicant",
                    reference_date="2026-12-21", source_key="novara-observed-20261221", presences=244,
                    sha256="7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc")
        manifest = dict(sha256=item["sha256"], captured_at="2026-12-26T00:33:48.340938+00:00")
        proof = dict(catalogue_record_sha256="3ec33248ec2f986351daf8beffde737c4b8bf6b228b365c8323333aa21066115")
        self.assertTrue(capture_date_matches(item, manifest, proof))
        for delta in (dict(presences=245), dict(population_scope="listed"), dict(sha256="other")):
            self.assertFalse(capture_date_matches(dict(item, **delta), manifest, proof))
        self.assertFalse(capture_date_matches(item, manifest, {"catalogue_record_sha256": "other"}))

    def test_ordered_gap_only_emits_the_unambiguous_side(self):
        from collections import Counter
        from white_list_archive.acquisition.rovigo_intake import _single_gap_review
        right = [((0, 1, 2), ("Company Srl", str(10000000000+i), "01/02/2025")) for i in range(10)]
        pools = [Counter(cells[1] for _, cells in right)] * 2
        readings = {"native": right + [None], "docbook": right}
        fiscal = []
        _single_gap_review(right + [right[-1]], right, pools, readings, True, fiscal=fiscal)
        self.assertEqual(fiscal, [])
        left = right + [((0, 1, 2), ("Extra", "09999999999", "02/02/2025"))]
        result = _single_gap_review(left, right, pools, readings, True, fiscal=fiscal)
        self.assertEqual(len(fiscal), result["candidate_keys"])
        self.assertEqual(len(fiscal), 10)
        self.assertEqual(fiscal[0], ("Company Srl", "10000000000"))

    def test_holds_are_neither_codes_nor_missing_cells(self):
        items = [dict(name="A", fiscal_hold=k) for k in ("formula", "conflict", "documentary")]
        result = measure(items)
        self.assertEqual(result["rows"], 3)
        for k in ("held_formula", "held_conflict", "held_documentary"):
            self.assertEqual(result[k], 1)
        for k in ("with_token", "valid_rows", "no_field", "raw", "distinct", "confirmed_single", "failed_rows"):
            self.assertEqual(result[k], 0)
        for k in ("identifiers", "identifier_field_raw", "verified_fiscal_columns"):
            with self.assertRaises(ValueError):
                measure([dict(items[0], **{k: "123"})])

    def test_audit_partition_includes_holds(self):
        from white_list_archive.semantic.fiscal_audit import audit_queue
        m = dict(measure([dict(fiscal_hold="formula"), {}, dict(identifier_field_raw="01234567897")]),
                 presences=3, receipt_rows=0, receipt_numeric_pass=0, pending=0)
        self.assertEqual(m["with_token"], 1)
        result = dict(authorities={"test": m}, selected=dict(m))
        audit_queue(result)
        result["selected"].update(held_formula=0, held_conflict=1)
        with self.assertRaises(ValueError):
            audit_queue(result)

    def test_exact_terni_recapture(self):
        import sys
        from pathlib import Path
        from unittest.mock import patch
        from white_list_archive.publishing.observations import OBSERVATIONS
        with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
            from fiscal_workbooks import terni_capture
        pin = OBSERVATIONS["terni"]
        manifest = dict(captured_at="2026-12-26T00:27:54.983917+00:00", sha256=pin["sha256"])
        receipt = dict(catalogue_record_sha256="37f46052165911c171f330a6e0a8132921a870e812448c86c7be3f3ed1ceef2e")
        proof = terni_capture(manifest, receipt, pin)
        self.assertEqual(proof["day"], "2026-12-21")
        self.assertEqual(proof["recaptured_at"], manifest["captured_at"])
        for delta in (dict(sha256="other"), dict(captured_at="2026-12-26")):
            with self.assertRaises(ValueError):
                terni_capture(dict(manifest, **delta), receipt, pin)
        with self.assertRaises(ValueError):
            terni_capture(manifest, dict(catalogue_record_sha256="other"), pin)


def test_private_selected_literals_do_not_touch_history():
    from white_list_archive.semantic.fiscal_audit import key
    base = dict(authority_key="a", source_key="a-listed", register_key="a", population_scope="listed",
                reference_date="today", presences=1)
    other = dict(base, source_key="b-listed", authority_key="b", register_key="b")
    first = dict(base, identifier_field_raw="RSSMRA85 T10A562S", identifiers=[])
    second = dict(other, identifier_field_raw="P.IVA 12345 678903", identifiers=[])
    old = dict(first, reference_date="old")
    original = json.dumps([first, second, old])

    def cf(group):
        assert list(group) == [key(first)]
        group[key(first)][0]["identifiers"].append("RSSMRA85T10A562S")
        return group

    def vat(group):
        assert list(group) == [key(second)]
        group[key(second)][0].update(identifiers=["12345678903"], verified_fiscal_columns=[["vat", "12345678903"]])
        return group

    before = reconcile("ab", [base, other], [first, second, old])
    result = reconcile("ab", [base, other], [first, second, old],
                       reviews=[({"a-listed"}, cf, 1), ({"b-listed"}, vat, 1)])
    assert original == json.dumps([first, second, old])
    assert result["historical"] == before["historical"]
    assert before["selected"]["unresolved"] == result["selected"]["valid_rows"] == 2
    assert result["selected"]["unresolved"] == result["selected"]["confirmed_single"] == 0
    assert result["authorities"]["a"]["cf_valid"] == result["authorities"]["b"]["vat_valid"] == 1
    assert "RSSMRA" not in json.dumps(result) and "123456" not in json.dumps(result)


def test_review_rejects_repeated_or_mismatched_literals():
    import pytest
    from white_list_archive.semantic.fiscal_audit import key

    item = dict(authority_key="a", source_key="a-listed", register_key="a", population_scope="listed",
                reference_date="today", presences=1)
    row = dict(item, identifier_field_raw="RSSMRA85 T10A562S", identifiers=[], name="Synthetic")
    sources = {"a-listed"}

    def altered(**values):
        return lambda group: {key(row): [dict(row, **values)]}

    cf = altered(identifiers=["RSSMRA85T10A562S"])
    for checks in (
        [(sources, cf, 1)]*2, [(sources, cf, 2)], [(sources, cf, True)], [(sources, lambda g: g, 1)],
        [(sources, lambda g: {}, 1)], [(sources, lambda g: {key(row): []}, 1)],
        [({"other"}, cf, 1)], [(sources, altered(identifiers=["12345678903"]), 1)],
        [(sources, altered(identifiers=["RSSMRA85T10A562S"], name="Changed"), 1)],
        [(sources, altered(identifiers=["RSSMRA85T10A562S"], identifier_field_raw="different"), 1)]):
        with pytest.raises(ValueError):
            reconcile("a", [item], [row], reviews=checks)
    with pytest.raises(ValueError):
        reconcile("a", [item], [dict(row, identifier_field_raw="12345 678903")],
                  reviews=[(sources, altered(identifiers=["12345678903"]), 1)])


def test_vicenza_literals_only_in_national_measurement():
    from pathlib import Path
    from unittest.mock import patch
    import sys
    import pytest
    from white_list_archive.publishing import companies, documentary_depth

    with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
        from fiscal_workbooks import national_literals

    listed, applicants = sorted(documentary_depth.groups("vicenza"), key=lambda s: -s["presences"])
    rows = []
    for i in range(265):
        stem = f"0123{i:06d}"
        value = next(stem + d for d in "0123456789" if companies.valid_number(stem + d))
        rows.append(dict(listed, name="Test", identifier_field_raw=value))
    rows.extend(dict(applicants, name="Test", identifier_field_raw="") for _ in range(95))
    after = national_literals(rows)
    assert all("identifiers" not in row for row in rows)
    assert all(r["identifiers"] == [r["identifier_field_raw"]] for r in after[:265])
    assert after[265:] == rows[265:]
    before, result = measure(rows), measure(after)
    assert before["recoverable"] == result["structured"] == result["confirmed_single"] == 265
    assert result["recoverable"] == result["cf"] == result["vat"] == 0
    assert result["no_field"] == 95
    assert all(result[k] == v for k, v in before.items() if k not in {
        "structured", "confirmed_single", "distinct_confirmed", "raw_only", "recoverable"})
    for bad in (rows[:-1], [rows[1], *rows[1:]], [dict(rows[0], sha256="0"*64), *rows[1:]],
                [*rows[:-1], dict(rows[-1], identifier_field_raw=value)],
                [dict(rows[0], identifier_field_raw=123), *rows[1:]]):
        with pytest.raises(ValueError):
            national_literals(bad)


def test_vicenza_history_does_not_count_recaptures_or_transfer_dates(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_vicenza_history as history

    points = {(str(i), i, 1, 2) for i in range(12)}
    known = {("0", 0, 1, 2), ("1", 1, 1, 2)}
    monkeypatch.setattr(history.sheets, "_accepted", lambda parts, current: points if current else known)
    matches = points - {("2", 2, 1, 2)} | {("2", 2, 1, 3)}
    monkeypatch.setattr(history, "_pair", lambda *args: (dict(listed=50, applicant=20), matches))
    store = SimpleNamespace(read_digest_verified=lambda _: b"test")
    assert history.replay(store, [])["potential_group"] is False
    matches.add(("2", 2, 1, 2))
    report = history.replay(store, [])
    assert report["potential_group"] is True and len(report["history"]) == 4
    assert report["publications"] == 0
