from pathlib import Path
import runpy
import unittest

groups = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            "scripts/verify_zero_cards.py"))["safe_groups"]


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=f"synthetic {i}") for i in range(20)]

    def test_complement_and_prior(self):
        targets = {"a": dict(presences=20)}
        for n in (0, 1, 9, 11, 19):
            self.assertFalse(groups(targets, {"a": self.rows[:n]}, [], str.lower))
        for n in (10, 20):
            self.assertEqual(groups(targets, {"a": self.rows[:n]}, [], str.lower)["a"], self.rows[:n])
        self.assertFalse(groups(targets, {"a": self.rows}, [{"name": "SYNTHETIC 0"}], str.lower))

    def test_ambiguous_names(self):
        targets = {"a": dict(presences=10), "b": dict(presences=10)}
        self.assertFalse(groups(targets, dict(a=self.rows[:10], b=self.rows[9:19]), [], str.lower))
        with self.assertRaises(ValueError):
            groups(targets, {"a": self.rows}, [], str.lower)


class FieldCandidatesTest(unittest.TestCase):
    def setUp(self):
        self.collect = groups.__globals__["field_candidates"]

    def cohort(self, digest, role="listed", key="synthetic"):
        source = dict(source_key=key, sha256=digest, digest_basis="raw",
                      population_scope=role, presences=5)
        rows = [dict(ordinal=i+1, state="residual", documentary_check="field_review",
                     evidence=dict(case=kind)) for i, kind in enumerate(
                         ("format_review", "conflicts", "no_field", "signal_review", "multiple"))]
        return dict(source=source, expected=5, isolated=5, pending=0, rows=rows)

    def test_exact_edition_and_role(self):
        from copy import deepcopy
        for digest, role, key in (("edition-1", "listed", "a"),
                                  ("edition-2", "listed", "a"),
                                  ("other-source", "applicant", "b")):
            batch = self.cohort(digest, role, key)
            payload = dict(cohorts=[batch])
            original = deepcopy(payload)
            candidates, counts = self.collect(
                payload, [batch["source"]], classify=lambda row: row["case"],
                literal=lambda row: ("synthetic-value", [(0, 11), (14, 25)], "repeated"),
                expected=5)
            self.assertEqual(candidates, [(key, digest, role, i, ((0, 11), (14, 25)), "repeated")
                                          for i in (1, 4)])
            self.assertEqual(counts, dict(literal_candidate=2, conflicts=1, no_field=1, multiple=1))
            self.assertEqual(payload, original)
            with self.assertRaises(ValueError):
                self.collect(payload, [dict(batch["source"], sha256="stale")],
                             classify=None, literal=None, expected=5)

    def test_reject_incomplete_or_duplicate_receipt(self):
        from copy import deepcopy
        batch = self.cohort("edition-1")
        for broken in (dict(batch, pending=1), dict(batch, rows=batch["rows"][:-1]),
                       dict(batch, rows=[batch["rows"][0]] * 5)):
            with self.assertRaises(ValueError):
                self.collect(dict(cohorts=[broken]), [batch["source"]],
                             classify=lambda row: row["case"], literal=lambda _: None, expected=5)
        bad = deepcopy(batch)
        bad["rows"][0]["state"] = "ambiguous"
        with self.assertRaises(ValueError):
            self.collect(dict(cohorts=[bad]), [batch["source"]],
                         classify=lambda row: row["case"], literal=lambda _: None, expected=5)

    def test_holds_and_no_literal_never_become_candidates(self):
        batch = self.cohort("edition-1")
        batch["rows"][0]["evidence"]["fiscal_hold"] = "formula"
        batch["rows"][3]["evidence"]["reader_review"] = True
        candidates, counts = self.collect(dict(cohorts=[batch]), [batch["source"]],
                                          classify=lambda row: row["case"],
                                          literal=lambda _: None, expected=5)
        self.assertFalse(candidates)
        self.assertEqual(counts, dict(source_hold=2, conflicts=1, no_field=1, multiple=1))
        with self.assertRaises(ValueError):
            self.collect(dict(cohorts=[batch]), [batch["source"]],
                         classify=lambda row: row["case"], literal=lambda _: None, expected=4)


def test_real_literal_parser_keeps_zero_and_repeated_spans(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import fiscal_documentary_literals as literals
    test = FieldCandidatesTest()
    test.setUp()
    batch = test.cohort("edition-1")
    number = "01234567897"
    raw = f"C.F. {number} / P. IVA: {number}"
    batch["rows"][0]["evidence"].update(identifier_field_raw=raw,
                                        identifiers=[number, number])
    candidates, counts = test.collect(dict(cohorts=[batch]), [batch["source"]],
                                       classify=lambda row: row["case"],
                                       literal=literals._literal, expected=5)
    assert counts["literal_candidate"] == 1
    assert [raw[a:b] for a, b in candidates[0][4]] == [number, number]
    assert number not in repr(candidates)
