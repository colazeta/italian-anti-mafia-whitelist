import unittest

from white_list_archive.semantic.locator_replay import (
    combined_coverage,
    pointers,
    reconcile,
    series_coverage,
    scope_position_coverage,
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

    def test_lecce_physical_memberships(self):
        row = {k: "a" for k in (
            "source_key", "authority_key", "register_key", "reference_date",
            "capture_sha256", "population_scope", "source_row_ordinal", "name",
            "identifier_field_raw", "source_status", "observed_listing_date",
            "observed_expiry_date", "application_date", "record_locator",
            "parser_name", "parser_version",
        )}
        selected = dict(row, source_key="lecce-listed")
        raw = dict(selected, source_fields={"private_source_locations": [[1, 0], [3, 10]]})
        result = reconcile([raw], [selected])["a"]
        self.assertEqual(result["positions"], ["p1:t1:r1", "p3:t1:r11"])
        self.assertEqual(result["precision"], "row")
        for bad in (None, [], [[0, 1]], [[True, 1]], [[1, -1]], [[1, True]],
                    [[1, "1"]], [[1]], [[1, 0], [1, 0]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reconcile([dict(raw, source_fields={"private_source_locations": bad})], [selected])
        second = dict(selected, record_locator="b", source_row_ordinal=2)
        with self.assertRaises(ValueError):
            reconcile([raw, dict(second, source_fields={"private_source_locations": [[3, 10]]})],
                      [selected, second])
        with self.assertRaises(ValueError):
            reconcile([raw], [dict(selected, capture_sha256="changed")])
        applicant = dict(selected, source_key="lecce-applicants")
        self.assertEqual(reconcile([dict(applicant, source_fields={"private_source_locations": [[2, 1]]})],
                                   [applicant])["a"]["positions"], ["p2:t1:r2"])
        with self.assertRaises(ValueError):
            reconcile([dict(applicant, source_fields={"private_source_locations": [[2, 1], [2, 2]]})],
                      [applicant])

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


def test_local_content_addressed_workbook_uses_typed_private_path(tmp_path, monkeypatch):
    import hashlib
    import openpyxl
    from test_reviewed_publication_isolation import script

    worker = script("replay_field_evidence")
    workbook = openpyxl.Workbook()
    workbook.active.append(["synthetic"])
    typed = tmp_path / "synthetic.xlsx"
    workbook.save(typed)
    raw = typed.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    original = tmp_path / digest
    typed.rename(original)
    cfg = {
        "source_key": "brescia-listed", "authority_key": "brescia",
        "resource_url": "https://prefettura.interno.gov.it/test.xlsx",
        "sha256": digest, "expected_source_rows": 1,
    }
    selected = [{"record_locator": "a", "capture_sha256": digest}]
    monkeypatch.setattr(worker, "review", lambda row: {"locator": {"state": "unavailable"}})

    def verify(path, config, rows):
        assert path.suffix == ".xlsx" and path.read_bytes() == raw
        with path.open("rb") as stream:
            book = openpyxl.load_workbook(stream, read_only=True)
            assert book.active["A1"].value == "synthetic"
            book.close()
        return {"a": {"precision": "row"}}

    monkeypatch.setattr(worker, "replay", verify)
    assert worker.run(cfg, selected, tmp_path) == ("brescia-listed", {"row": 1})
    assert original.read_bytes() == raw
    original.write_bytes(b"changed")
    assert worker.run(cfg, selected, tmp_path) == ("brescia-listed", {"changed_or_unverified": 1})


def test_lecce_private_replay_is_opt_in(monkeypatch, tmp_path):
    import hashlib
    from collections import Counter
    from types import SimpleNamespace
    from white_list_archive.parsers import lecce_tables as parser
    from white_list_archive.semantic.locator_replay import replay

    path = tmp_path / "synthetic.pdf"
    path.write_bytes(b"synthetic pinned input")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    cfg = dict(source_key="lecce-listed", authority_key="lecce", authority_name="Lecce",
               register_key="lecce-ordinary", register_name="synthetic", population_scope="listed",
               reference_date="2026-09-09", source_page_url="", resource_url="", sha256=digest)
    row = dict(name="Synthetic", office="", secondary="", identifier_raw="",
               listing_raw="09/09/2026", expiry_raw="", update_raw="")
    source_rows = [dict(row, page=1, table_row=4, section="one"),
                   dict(row, page=2, table_row=8, section="two")]
    monkeypatch.setattr(parser, "_listed_rows", lambda _: (
        source_rows, [1, 1], Counter(one=1, two=1), set()))
    for key, value in {
        "_EXPECTED_LISTED_PAGE_ROWS": [1, 1], "_EXPECTED_SECTION_ROWS": {"one": 1, "two": 1},
        "_EXPECTED_LISTED_SECTOR_ROWS": 2, "_EXPECTED_LISTED_RECORDS": 1,
        "_EXPECTED_LISTED_STATUS": {"listed": 1}, "_EXPECTED_LISTED_IDENTIFIERS": 0,
        "_EXPECTED_LISTED_RAW_ONLY": 0, "_EXPECTED_LISTED_BLANK_IDENTIFIER": 1,
        "_REVIEWED_MALFORMED_DATES": set(),
    }.items():
        monkeypatch.setattr(parser, key, value)
    ordinary = parser.parse_lecce_listed(path, cfg)
    private = parser.parse_lecce_listed(path, cfg, private_positions=True)
    assert private.records[0]["source_fields"].pop("private_source_locations") == [[1, 4], [2, 8]]
    assert private == ordinary
    selected = [dict(ordinary.records[0], parser_name="lecce_listed", parser_version="1")]
    assert replay(path, cfg, selected)[selected[0]["record_locator"]]["positions"] == ["p1:t1:r5", "p2:t1:r9"]

    class Document:
        def __enter__(self):
            header = ["RAGIONE SOCIALE", "SEDE LEGALE", "CODICE FISCALE",
                      "DATA DI PRESENTAZIONE DELL'ISTANZA"]
            table = SimpleNamespace(extract=lambda: [header, ["", "", "", ""],
                                                     ["Synthetic", "", "00000000000", "09/09/2026"]])
            return SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: "09/09/2026",
                                                           find_tables=lambda: [table])])
        def __exit__(self, *args):
            pass

    monkeypatch.setattr(parser.pdfplumber, "open", lambda _: Document())
    for key, value in {"_EXPECTED_APPLICANT_PAGES": 1, "_EXPECTED_APPLICANT_PAGE_ROWS": [1],
                       "_EXPECTED_APPLICANT_RECORDS": 1, "_EXPECTED_APPLICANT_IDENTIFIERS": 1}.items():
        monkeypatch.setattr(parser, key, value)
    cfg = dict(cfg, source_key="lecce-applicants", population_scope="applicant")
    ordinary = parser.parse_lecce_applicants(path, cfg)
    private = parser.parse_lecce_applicants(path, cfg, private_positions=True)
    assert private.records[0]["source_fields"].pop("private_source_locations") == [[1, 2]]
    assert private == ordinary
    selected = [dict(ordinary.records[0], parser_name="lecce_applicants", parser_version="1")]
    assert replay(path, cfg, selected)[selected[0]["record_locator"]]["positions"] == ["p1:t1:r3"]
    path.write_bytes(b"changed")
    import pytest
    with pytest.raises(ValueError, match="Different capture"):
        replay(path, cfg, selected)


def test_download_holds_are_redacted_and_preserve_the_denominator(monkeypatch):
    import urllib.error
    from test_reviewed_publication_isolation import script

    worker = script("replay_field_evidence")
    cfg = {
        "source_key": "lecce-listed", "authority_key": "lecce",
        "resource_url": "https://prefettura.interno.gov.it/test.pdf",
        "sha256": "a" * 64, "expected_source_rows": 2,
    }
    selected = [{"record_locator": key, "capture_sha256": cfg["sha256"]}
                for key in ("a", "b")]
    monkeypatch.setattr(worker, "review", lambda _: {"locator": {"state": "unavailable"}})

    def unexpected_replay(*args):
        raise AssertionError("A failed download must never be parsed")

    monkeypatch.setattr(worker, "replay", unexpected_replay)
    for code, reason in (
        (401, "unavailable_access_denied"), (403, "unavailable_access_denied"),
        (407, "unavailable_access_denied"), (404, "unavailable_http_missing"),
        (410, "unavailable_http_missing"), (429, "unavailable_rate_limited"),
        (408, "unavailable_timeout"), (504, "unavailable_timeout"),
        (503, "unavailable_service_error"), (400, "unavailable_other_http"),
    ):
        error = urllib.error.HTTPError(
            "https://example.invalid/synthetic-private", code,
            "synthetic-private-message", None, None,
        )
        calls = []

        def refused(*args):
            calls.append(1)
            raise error

        monkeypatch.setattr(worker.public_snapshot, "download", refused)
        key, result = worker.run(cfg, selected, None)
        assert key == cfg["source_key"] and result == {reason: 2}
        assert len(calls) == 1
        held = series_coverage({"unavailable": 2}, result)
        assert held["unavailable"] == held["denominator"] == 2
        assert held["reason"] == reason
        assert held["replayed_page"] == held["replayed_row"] == 0
        assert "synthetic-private" not in repr(result)

    for error, reason in (
        (TimeoutError("synthetic-private"), "unavailable_timeout"),
        (urllib.error.URLError(TimeoutError("synthetic-private")), "unavailable_timeout"),
        (urllib.error.URLError("synthetic-private"), "unavailable_transport"),
        (ConnectionError("synthetic-private"), "unavailable_transport"),
    ):
        def refused(*args):
            raise error

        monkeypatch.setattr(worker.public_snapshot, "download", refused)
        _, result = worker.run(cfg, selected, None)
        assert result == {reason: 2}
        assert series_coverage({"unavailable": 2}, result)["reason"] == reason
        assert "synthetic-private" not in repr(result)

    import pytest
    with pytest.raises(ValueError):
        series_coverage({"unavailable": 2}, {"unavailable_access_denied": 1})
    with pytest.raises(ValueError):
        series_coverage({"unavailable": 2}, {"unavailable_access_denied": 2, "row": 2})


class ScopePositionCoverageTest(unittest.TestCase):
    def setUp(self):
        def source(key, register, role):
            return dict(source_key=key, authority_key="synthetic",
                        register_key=register, population_scope=role)

        self.sources = {
            "a": source("a", "ordinary", "listed"),
            "b": source("b", "ordinary", "listed"),
            "c": source("c", "ordinary", "applicant"),
            "d": source("d", "special", "listed_and_applicant"),
            "e": source("e", "ordinary", "listed_and_applicant"),
        }
        self.ledger = {
            "a": series_coverage({"observed": 2, "unavailable": 3},
                                 {"unavailable_timeout": 3}),
            "b": series_coverage({"derived": 1, "unavailable": 2},
                                 {"row": 1, "page": 1}),
            "c": series_coverage({"unavailable": 1}),
            "d": series_coverage({"unavailable": 2}, {"missing_original": 2}),
            "e": series_coverage({"observed": 1}),
        }

    def test_population_register_and_denominators(self):
        result = scope_position_coverage(self.sources, self.ledger)
        self.assertEqual(len(result), 4)
        self.assertEqual([g["unavailable"] for g in result], [1, 2, 3, 0])
        self.assertEqual(sum(g["denominator"] for g in result), 12)
        group = result[2]
        self.assertEqual(group["population_scope"], "listed")
        self.assertEqual(group["register_key"], "ordinary")
        self.assertEqual(group["series"], 2)
        self.assertEqual(group["denominator"], 8)
        self.assertEqual(group["observed"], 2)
        self.assertEqual(group["derived"], 1)
        self.assertEqual(group["replayed_row"], 1)
        self.assertEqual(group["replayed_page"], 1)
        self.assertEqual(group["unavailable_by_reason"], {"unavailable_timeout": 3})
        self.assertEqual(result[1]["population_scope"], "listed_and_applicant")
        self.assertEqual(result[1]["register_key"], "special")
        self.assertEqual(result[0]["unavailable_by_reason"], {"not_routed": 1})

    def test_mismatch_and_unclassified_holds_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "series mismatch"):
            scope_position_coverage(self.sources, {"a": self.ledger["a"]})
        for altered in (
            dict(self.ledger["a"], denominator=6),
            dict(self.ledger["a"], unavailable=True),
            dict(self.ledger["a"], reason="arbitrary raw message"),
        ):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                scope_position_coverage(self.sources, dict(self.ledger, a=altered))
        with self.assertRaisesRegex(ValueError, "metadata"):
            scope_position_coverage(
                dict(self.sources, a=dict(self.sources["a"], source_key="b")),
                self.ledger,
            )


def test_gorizia_applicant_anchor_pages_only(tmp_path, monkeypatch):
    import hashlib
    import json
    from contextlib import nullcontext
    from pathlib import Path
    from types import SimpleNamespace
    import pytest
    from test_reviewed_publication_isolation import script
    from white_list_archive.parsers import gorizia_tables as parser
    from white_list_archive.semantic.locator_replay import ReplayMismatch, replay, replay_module

    sources = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    local = [cfg for cfg in sources if cfg["authority_key"] == "gorizia"]
    assert {cfg["source_key"]: replay_module(cfg) for cfg in local} == {
        "gorizia-applicants": "gorizia_tables", "gorizia-listed": "edition_positions",
    }
    word = next(c for c in local if c["source_key"] == "gorizia-listed")
    assert replay_module(dict(word, sha256="0" * 64)) is None
    cfg = next(cfg for cfg in local if cfg["source_key"] == "gorizia-applicants")
    assert cfg["sha256"] == parser._APPLICANT_SHA256 and cfg["expected_source_rows"] == 10
    for change in (dict(population_scope="listed"), dict(register_key="other"), dict(parser="other")):
        assert replay_module(dict(cfg, **change)) is None

    raw = b"synthetic two-page PDF"
    digest = hashlib.sha256(raw).hexdigest()
    path = tmp_path / digest
    path.write_bytes(raw)
    cfg = dict(cfg, sha256=digest, expected_source_rows=2)
    monkeypatch.setattr(parser, "_APPLICANT_SHA256", digest)
    monkeypatch.setattr(parser, "_EXPECTED_APPLICANT_IDENTIFIERS", ["ID-A", "ID-B"])
    monkeypatch.setattr(parser, "_EXPECTED_APPLICANT_NAMES", ["Alpha", "Beta"])
    monkeypatch.setattr(parser, "_EXPECTED_APPLICANT_DATES", ["", ""])

    def page(identifier, name):
        words = [dict(text=identifier, x0=240, top=10), dict(text=name, x0=10, top=10)]
        return SimpleNamespace(height=100, extract_words=lambda **kwargs: words)

    pages = [page("ID-A", "Alpha"), page("ID-B", "Beta")]
    monkeypatch.setattr(parser.pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=pages)))
    parsed = parser.parse_gorizia_applicants(path, cfg).records
    selected = [dict(row, parser_name=cfg["parser"], parser_version="1") for row in reversed(parsed)]
    for row in selected:
        row.pop("source_fields")
    result = replay(path, cfg, selected)
    assert [result[row["record_locator"]]["positions"] for row in selected] == [["p2"], ["p1"]]
    worker = script("replay_field_evidence")
    monkeypatch.setattr(worker, "review", lambda _: {"locator": {"state": "unavailable"}})
    assert worker.run(cfg, selected, tmp_path) == ("gorizia-applicants", {"page": 2})
    for invalid in (0, True, 3, None):
        with pytest.raises(ReplayMismatch):
            reconcile([dict(parsed[0], source_fields={"page": invalid})], [selected[1]])
    with pytest.raises(ReplayMismatch, match="Changed observation"):
        replay(path, cfg, [dict(selected[0], name="Changed"), selected[1]])
    pages[1] = page("ID-A", "Beta")
    assert worker.run(cfg, selected, tmp_path) == ("gorizia-applicants", {"failure": "RuntimeError"})
    path.write_bytes(b"other edition")
    assert worker.run(cfg, selected, tmp_path) == ("gorizia-applicants", {"changed_or_unverified": 2})


def test_census_installs_shared_gorizia_reader_dependencies():
    from pathlib import Path
    workflow = Path(".github/workflows/national-semantic-census.yml").read_text()
    assert workflow.index("'python-docx>=1.1,<2'") < workflow.index("python scripts/replay_field_evidence.py")


def test_page_profile_routing_and_reconciliation(tmp_path, monkeypatch):
    import hashlib
    import importlib
    import json
    from pathlib import Path
    from types import SimpleNamespace
    import pytest
    from white_list_archive.parsers.multi_prefecture_tables import _record
    from white_list_archive.semantic.locator_replay import (
        PAGE_PROFILES, ReplayMismatch, _page_evidence, replay, replay_module,
    )

    sources = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    eligible = [c for c in sources if c["source_key"] in PAGE_PROFILES]
    assert len(eligible) == 7 and sum(c["expected_source_rows"] for c in eligible) == 2277
    listed = next(c for c in sources if c["source_key"] == "asti-listed")
    assert "asti-listed" not in PAGE_PROFILES
    assert replay_module(listed) == "edition_positions"
    assert replay_module(dict(listed, parser="asti_applicants")) is None
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(b"fixture")
    for c in eligible:
        module, field, pages = PAGE_PROFILES[c["source_key"]]
        assert replay_module(c) == module
        for key in ("register_key", "population_scope", "authority_key", "parser"):
            assert replay_module({**c, key: "other"}) is None
        cfg = dict(c, expected_source_rows=2, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        rows = [_record(cfg, i, name="Test", status="pending") for i in (1, 2)]
        selected = [dict(r, parser_name=c["parser"], parser_version="1") for r in reversed(rows)]
        counts = [1] + [0] * (pages - 2) + [1]
        batch = SimpleNamespace(records=rows, diagnostics={"parser": c["parser"], field: counts})
        readers = importlib.import_module("white_list_archive.parsers." + module).PARSERS
        monkeypatch.setitem(readers, c["parser"], lambda path, cfg: batch)
        result = replay(path, cfg, selected)
        assert [result[r["record_locator"]]["positions"] for r in selected] == [[f"p{pages}"], ["p1"]]
        assert all(r["precision"] == "page" for r in result.values())
        assert all(not r["source_fields"] for r in rows)
        with pytest.raises(ReplayMismatch, match="Different capture"):
            replay(path, c, selected)
        with pytest.raises(ReplayMismatch, match="Changed observation"):
            replay(path, cfg, [dict(selected[0], name="Drift"), selected[1]])
        with pytest.raises(ReplayMismatch, match="ordinal"):
            _page_evidence(cfg, SimpleNamespace(records=rows[::-1], diagnostics=batch.diagnostics))
        for bad in (None, counts[:-1], [True] + counts[1:], [-1, 3] + [0]*(pages-2), [0]*pages):
            batch.diagnostics[field] = bad
            with pytest.raises(ReplayMismatch, match="page census"):
                _page_evidence(cfg, batch)


def test_access_holds_prevent_reprobe_across_authority_and_shared_url(monkeypatch):
    from copy import deepcopy

    import pytest
    from test_reviewed_publication_isolation import script

    worker = script("replay_field_evidence")
    blocked = "https://prefettura.interno.gov.it/shared.pdf"
    other = "https://prefettura.interno.gov.it/other.pdf"
    configs = [
        dict(authority_key=key, source_key=key+"-listed", resource_url=url,
             sha256="d"*64, expected_source_rows=1)
        for key, url in (("lecce", other), ("pisa", blocked), ("roma", other))
    ]
    state = dict(schema_version=1, robots={
        k: dict(authority_key=k, status="unchanged", checked_at="now",
                errors=[], last_successful_check_at="now",
                resources={cfg["resource_url"]: dict(last_checked_at="now",
                           sha256=cfg["sha256"], resolved_url=cfg["resource_url"])})
        for cfg in configs for k in [cfg["authority_key"]]
    })
    assert worker.access_holds(configs, state) == {}
    monkeypatch.setattr(worker, "review", lambda _: {"locator": {"state": "unavailable"}})
    monkeypatch.setattr(worker.public_snapshot, "download", lambda *_: pytest.fail("No network"))
    for code in (401, 403, 407, 451, 429):
        denied = deepcopy(state)
        denied["robots"]["lecce"]["errors"].append(dict(url=blocked, http_status=code))
        reason = "unavailable_rate_limited" if code == 429 else "unavailable_access_denied"
        expected = configs if code == 429 else configs[:2]
        holds = worker.access_holds(configs, denied)
        assert holds == {c["source_key"]: reason for c in expected}
        for c in expected:
            rows = [dict(record_locator="one", capture_sha256=c["sha256"])]
            assert worker.run(c, rows, None, holds[c["source_key"]]) == (c["source_key"], {reason: 1})
            with pytest.raises(ValueError, match="edition mismatch"):
                worker.run(c, rows + rows, None, reason)
    for attr, value in (("resolved_url", blocked), ("last_checked_at", "old"), ("sha256", "e"*64)):
        changed = deepcopy(state)
        changed["robots"]["roma"]["resources"][other][attr] = value
        assert worker.access_holds(configs, changed) == {"roma-listed": "changed_or_unverified"}
    state["robots"]["roma"]["status"] = "partial"
    assert worker.access_holds(configs, state) == {"roma-listed": "changed_or_unverified"}
    state["robots"]["roma"]["authority_key"] = "pisa"
    with pytest.raises(ValueError):
        worker.access_holds(configs, state)
    with pytest.raises(ValueError):
        worker.access_holds(configs, {"schema_version": True, "robots": {}})


def test_census_requires_an_index_or_local_originals(monkeypatch):
    import sys
    from pathlib import Path

    import pytest
    from test_reviewed_publication_isolation import script

    worker = script("replay_field_evidence")
    for args in ([], ["--robot-state", "file", "--originals", "path"]):
        monkeypatch.setattr(sys, "argv", ["worker", "registry.json", *args])
        with pytest.raises(SystemExit) as result:
            worker.main()
        assert result.value.code == 2
    workflow = Path(".github/workflows/national-semantic-census.yml").read_text()
    assert workflow.index("refs/heads/robot-state") < workflow.index("git show FETCH_HEAD:state.json")
    assert ' --robot-state "$RUNNER_TEMP/acquisition.json"' in workflow


def test_frosinone_recovery_requires_fresh_evidence_for_each_role():
    from test_reviewed_publication_isolation import script

    worker = script("replay_field_evidence")
    configs = [
        dict(authority_key="frosinone", source_key="frosinone-" + role,
             resource_url=f"https://example.org/{role}.pdf", sha256=digit * 64,
             expected_source_rows=total)
        for role, digit, total in (("listed", "a", 761), ("applicants", "b", 475))
    ]
    resources = {c["resource_url"]: dict(last_checked_at="before", sha256=c["sha256"],
                                          resolved_url=c["resource_url"]) for c in configs}
    report = dict(authority_key="frosinone", status="partial", checked_at="before",
                  last_successful_check_at="older", errors=[], resources=resources)
    snapshot = dict(schema_version=1, robots={"frosinone": report})
    both = {c["source_key"]: "changed_or_unverified" for c in configs}
    assert worker.access_holds(configs, snapshot) == both

    report.update(status="changed", checked_at="now", last_successful_check_at="now")
    assert worker.access_holds(configs, snapshot) == both
    listed, applicants = configs
    resources[listed["resource_url"]]["last_checked_at"] = "now"
    held = {"frosinone-applicants": "changed_or_unverified"}
    assert worker.access_holds(configs, snapshot) == held
    pending = resources[applicants["resource_url"]]
    pending.update(last_checked_at="now", sha256=listed["sha256"])
    assert worker.access_holds(configs, snapshot) == held
    pending["sha256"] = applicants["sha256"]
    assert worker.access_holds(configs, snapshot) == {}
