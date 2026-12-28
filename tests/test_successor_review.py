from hashlib import sha256
from pathlib import Path

import pytest

from test_reviewed_publication_isolation import script

review = script("successor_review")


@pytest.fixture(autouse=True)
def script_import_path(monkeypatch):
    # Match the import path of `python scripts/coverage_census.py`.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))


def test_filename_and_heading_are_separate_signals():
    raw = b'<h1>Elenco imprese richiedenti</h1><a href="/list.pdf">richiedenti.pdf</a>'
    clues = review.link_clues(raw, "https://example.test/page", "https://example.test/list.pdf",
                              "applicant", "2026-12-04")
    assert clues == dict(exact_links=1, matching_role_labels=0, conflicting_role_labels=0,
                         explicit_date_labels=0, role_specific_heading=True)


def test_pinned_original_is_not_approval(monkeypatch):
    when = "2026-12-13T02:35:25.888629+00:00"
    page = b'<a href="/a.pdf">Elenco imprese iscritte</a><a href="/b.pdf">Elenco richiedenti</a>'
    a, b = b"%PDF-a", b"%PDF-b"
    def pin(role, path, raw):
        return role, "/page", sha256(page).hexdigest(), len(page), path, sha256(raw).hexdigest(), len(raw)
    monkeypatch.setattr(review, "PINS", {"test": (when, "2026-12-04", "expansion",
                                                 (pin("listed", "/a.pdf", a), pin("applicant", "/b.pdf", b)))})
    def read(report, store, start, url, role, digest, size):
        raw = {"/page": page, "/a.pdf": a, "/b.pdf": b}[url.removeprefix(review.HOST)]
        return raw, {"sha256": sha256(raw).hexdigest(), "capture_id": "private"}
    monkeypatch.setattr(review, "_read", read)
    monkeypatch.setattr(review, "document_clues", lambda *args: {"pdf_pages": 1})
    ledger = {"prefectures": [{"authority_key": "test", "selected_public_sources": []}]}
    state = {"robots": {"test": {"authority_key": "test", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    private, result = review.inspect(ledger, state, None)
    assert result["results"][0]["state"] == "linked_originals_for_review"
    assert result["approvals"] == result["publications"] == 0
    assert "private" not in str(result) and "capture_id" not in str(result)
    assert len(private["test"]) == 4
    state["robots"]["test"]["status"] = "partial"
    assert review.inspect(ledger, state, None)[1]["results"][0]["state"] == "not_current"


def test_read_fails_closed_on_wrong_digest(monkeypatch):
    raw = b"old"
    digest = sha256(raw).hexdigest()
    entry = {"state": {"sha256": digest, "byte_size": len(raw)}}
    monkeypatch.setattr(review.rotation, "_entry", lambda *args: entry)
    monkeypatch.setattr(review.rotation, "_verify", lambda *args: (b"new", {"sha256": digest}))
    import pytest
    with pytest.raises(ValueError):
        review._read({"resources": {"url": {"resolved_url": "url"}}}, None, None,
                     "url", "candidate", digest, len(raw))


def test_later_sweep_rechecks_pinned_originals_and_current_landing(monkeypatch):
    from datetime import datetime
    old = "2026-12-13T02:35:25+00:00"
    now = "2026-12-13T19:12:38+00:00"
    page = b'<a href="/a.pdf">Elenco imprese iscritte</a><a href="/b.pdf">Elenco richiedenti</a>'
    new_page = page + b"<!-- changed wrapper -->"
    a, b = b"%PDF-a", b"%PDF-b"
    def pin(role, path, raw):
        return role, "/page", sha256(page).hexdigest(), len(page), path, sha256(raw).hexdigest(), len(raw)
    monkeypatch.setattr(review, "PINS", {"test": (old, "2026-12-04", "expansion",
                                              (pin("listed", "/a.pdf", a), pin("applicant", "/b.pdf", b)))})
    payloads = {"/page": new_page, "/a.pdf": a, "/b.pdf": b}
    reads = []
    def read(report, store, start, url, role, digest, size):
        assert start == datetime.fromisoformat(now)
        path = url.removeprefix(review.HOST)
        body = payloads[path]
        if sha256(body).hexdigest() != digest or len(body) != size:
            raise ValueError("Original differs")
        reads.append(path)
        return body, {"sha256": digest}
    monkeypatch.setattr(review, "_read", read)
    monkeypatch.setattr(review, "document_clues", lambda *args: {"pdf_pages": 1})
    ledger = {"prefectures": [{"authority_key": "test", "selected_public_sources": []}]}
    report = {"authority_key": "test", "checked_at": now, "last_successful_check_at": now,
              "status": "changed", "resources": {review.HOST+"/page":
                  {"sha256": sha256(new_page).hexdigest(), "byte_size": len(new_page)}}}
    state = {"robots": {"test": report}}
    _, result = review.inspect(ledger, state, None)
    row, = result["results"]
    assert row["state"] == "linked_originals_for_review"
    assert row["pin_checked_at"] == old and row["checked_at"] == now
    assert all(not p["pinned_landing_matches"] and p["original_verified"] for p in row["populations"])
    assert reads.count("/page") == 1
    assert result["approvals"] == result["publications"] == 0
    payloads["/a.pdf"] = a + b"new"
    assert review.inspect(ledger, state, None)[1]["results"][0]["state"] == "incomplete_review"
    payloads["/a.pdf"] = a
    payloads["/page"] = b'<a href="/different.pdf">Elenco iscritte</a><a href="/b.pdf">Elenco richiedenti</a>'
    report["resources"][review.HOST+"/page"].update(
        sha256=sha256(payloads["/page"]).hexdigest(), byte_size=len(payloads["/page"]))
    assert review.inspect(ledger, state, None)[1]["results"][0]["state"] == "incomplete_review"
    report["last_successful_check_at"] = old
    assert review.inspect(ledger, state, None)[1]["results"][0]["state"] == "not_current"


def test_undated_doc_successor_has_no_date_or_private_values(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake as doc
    private_value = "SYNTHETIC PRIVATE"
    rows = [("Denominazione", "Codice fiscale", "Data istanza"),
            (private_value, "12345678901", "01/12/2026")]
    paras = ["Elenco imprese richiedenti"]
    monkeypatch.setattr(doc, "_native", lambda raw: (rows, paras))
    monkeypatch.setattr(doc, "_docbook", lambda raw: (rows, paras))
    result = review.document_clues(b"synthetic", "/source.doc", "applicant", None)
    assert result["doc_physical_rows"] == 2 and result["doc_candidate_rows"] == 1
    assert result["doc_exact_geometry_and_values"]
    assert result["matching_heading_role"] and not result["explicit_heading_date"]
    assert private_value not in repr(result)
    raw = b'<h1>Elenco imprese richiedenti</h1><a href="/source.doc">Elenco richiedenti 01/12/2026</a>'
    clues = review.link_clues(raw, "https://example.test/page", "https://example.test/source.doc",
                              "applicant", None)
    assert clues["explicit_date_labels"] == 0 and clues["exact_links"] == 1


@pytest.mark.parametrize("authority, label, role", [
    ("latina", "Elenco generale dei fornitori", "listed"),
    ("treviso", "Elenco delle imprese in attesa di iscrizione nella White List", "applicant"),
])
def test_successor_aliases_are_exact_and_authority_bound(authority, label, role):
    page = "https://example.test/page"
    target = "https://example.test/source.doc"
    raw = f'<a href="/source.doc">{label}</a>'.encode()
    result = review.link_clues(raw, page, target, role, None, authority)
    assert result["matching_role_labels"] == 1 and result["explicit_date_labels"] == 0
    other = "treviso" if authority == "latina" else "latina"
    assert review.link_clues(raw, page, target, role, None, other)["matching_role_labels"] == 0
    raw = f'<a href="/source.doc">{label}.doc</a>'.encode()
    assert review.link_clues(raw, page, target, role, None, authority)["matching_role_labels"] == 0


@pytest.mark.parametrize("authority", ["latina", "treviso"])
def test_successor_pins_have_distinct_population_originals_and_no_edition_day(authority):
    when, day, purpose, pins = review.PINS[authority]
    from white_list_archive.acquisition.paired_intake import PAIRS
    assert {pin[0]: pin[5:] for pin in pins} == PAIRS[authority]
    assert when.startswith("2026-12-18" if authority == "latina" else "2026-12-28")
    assert day is None and purpose == "expansion"
    assert {p[0] for p in pins} == {"listed", "applicant"}
    assert len({p[5] for p in pins}) == 2
    assert all(len(p[5]) == 64 and p[6] > 0 for p in pins)


def test_treviso_current_replay_and_capture_binding_are_the_same_pair():
    from pathlib import Path
    from white_list_archive.acquisition.paired_intake import _TREVISO_DATE_HYPOTHESES
    import json
    when, day, purpose, pins = review.PINS["treviso"]
    assert when == "2026-12-28T13:35:44.017242+00:00"
    assert day is None and purpose == "expansion"
    by_role = {p[0]: p for p in pins}
    assert by_role["listed"][1:4] == by_role["applicant"][1:4] == (
        "/it/prefetture/treviso/evidenza/white-list",
        "0e7685a1cb1247ab20e14d0136408c889abbaf4d88d5a7e09dd3371833af0cca", 126754)
    assert by_role["listed"][5:] == (
        "1668264de7b1b63284171388e95ecb49c6b7a616a900bf4ece9869afc4a4c78b", 808927)
    rows = json.loads(Path("data/source_registry/reviewed_capture_bindings.json").read_text())["bindings"]
    actual = {r["population_scope"]: r for r in rows if r["authority_key"] == "treviso"}
    assert set(actual) == set(by_role) == {"listed", "applicant"}
    for role, pin in by_role.items():
        assert actual[role]["url"] == review.HOST + pin[4]
        assert (actual[role]["sha256"], actual[role]["byte_size"]) == pin[5:]
        assert actual[role]["landing_url"] == review.HOST + pin[1]
    # The filename dates remain independent hypotheses only, never editions.
    assert _TREVISO_DATE_HYPOTHESES == {"listed": "2026-12-23", "applicant": "2026-11-19"}


def test_teramo_pins_match_exact_bounded_original_and_remain_undated():
    when, day, purpose, pins = review.PINS["teramo"]
    assert when == "2026-12-17T11:11:10.600773+00:00"
    assert day is None and purpose == "expansion"
    by_role = {p[0]: p for p in pins}
    assert set(by_role) == {"listed", "applicant"}
    listed, applicant = by_role["listed"], by_role["applicant"]
    assert listed[1:4] == applicant[1:4]
    assert review.HOST + listed[4] == review.rotation.TERAMO_LISTED_URL
    assert listed[5:] == (review.rotation.TERAMO_LISTED_SHA256, review.rotation.TERAMO_LISTED_BYTES)
    assert applicant[5] != listed[5] and applicant[6] < review.rotation.MAX_ATTACHMENT
    page = review.HOST + listed[1]
    for role, pin, label in (("listed", listed, "Elenco dei fornitori"),
                             ("applicant", applicant, "Elenco delle imprese richiedenti l’iscrizione nelle White List")):
        raw = f'<a href="{pin[4]}">{label}</a>'.encode()
        clues = review.link_clues(raw, page, review.HOST+pin[4], role, day, "teramo")
        assert clues["exact_links"] == clues["matching_role_labels"] == 1
        assert clues["explicit_date_labels"] == clues["conflicting_role_labels"] == 0


def test_teramo_listed_alias_does_not_generalise_or_accept_filenames():
    page = "https://example.test/page"
    target = "https://example.test/file.pdf"
    for authority, label, expected in (("teramo", "Elenco dei fornitori", 1),
                                       ("latina", "Elenco dei fornitori", 0),
                                       ("teramo", "Elenco dei fornitori.pdf", 0)):
        raw = f'<a href="/file.pdf">{label}</a>'.encode()
        assert review.link_clues(raw, page, target, "listed", None, authority)["matching_role_labels"] == expected


def test_teramo_footer_dates_are_bounded_and_not_automatically_editions():
    class Page:
        width, height = 600, 800

        def __init__(self, value):
            self.value = value

        def crop(self, bbox):
            assert bbox == (0, 640, 600, 800)
            return self

        def extract_text(self):
            return self.value

    assert review.teramo_footer_clues([
        Page("Aggiornato al 2 dicembre 2026"),
        Page("giovedì 15 ottobre 2026\n5 dicembre 2026 rinnovo"),
        Page("Data di aggiornamento: 16 dicembre 2026\n32 dicembre 2026\n15/12/2026"),
    ]) == [
        {"date": "2026-10-15", "kind": "unlabelled"},
        {"date": "2026-12-16", "kind": "labelled_update"},
    ]
    assert review.teramo_footer_clues([Page("Azienda 12 dicembre 2026\n15/12/2026")]) == []


def test_successor_review_is_a_dependency_of_the_existing_protected_census():
    from pathlib import Path

    workflow = (Path(__file__).resolve().parents[1] / ".github"
                / "workflows" / "public-registry-review.yml").read_text(encoding="utf-8")
    triggers, stage = workflow.split("jobs:", 1)
    push, pull = triggers.split("  pull_request:", 1)
    entry = "- 'scripts/successor_review.py'"
    assert entry in push and entry in pull
    assert "scripts/{coverage_census,refresh_queue,successor_review}.py" in stage
    assert "environment: evidence-archive" in stage
    assert "run: python scripts/coverage_census.py" in stage


@pytest.mark.parametrize("fail", [False, True])
def test_genova_successor_runs_only_redacted_physical_census(monkeypatch, fail):
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    when, _, _, pins = review.PINS["genova"]
    assert {p[0] for p in pins} == {"listed", "applicant"}
    assert all("10-12-26.pdf" in p[4] for p in pins)
    monkeypatch.setattr(review, "PINS", {"genova": review.PINS["genova"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": int(args[3] == "listed"),
        "conflicting_role_labels": 0,
    })
    monkeypatch.setattr(review, "document_clues", lambda *args: {"conflicting_heading_role": False})
    calls = []

    def scanner(raw, authority, role):
        calls.append((authority, role))
        if fail:
            raise ValueError("private source value")
        return {"counts": {"physical_rows": 2, "candidate_date_margin_clue_pages": 1,
                           "labelled_candidate_date_clue_pages": 1},
                "logical_record_census_approved": False}

    monkeypatch.setattr(preflight, "scan_pdf", scanner)
    ledger = {"prefectures": [{"authority_key": "genova", "selected_public_sources": [
        {"sha256": "retained", "reference_date": "2026-09-10"},
    ]}]}
    state = {"robots": {"genova": {"authority_key": "genova", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    listed, applicant = report["results"][0]["populations"]
    assert calls == [("genova", "listed")]
    assert "physical_profile" not in applicant
    assert listed["physical_profile"] == ({"state": "unverified"} if fail else {
        "counts": {"physical_rows": 2}, "logical_record_census_approved": False,
    })
    assert "private" not in str(report)
    assert report["approvals"] == report["publications"] == 0



@pytest.mark.parametrize("fail", [False, True])
def test_foggia_successor_runs_only_redacted_physical_census(monkeypatch, fail):
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    when, day, purpose, pins = review.PINS["foggia"]
    assert day is None and purpose == "refresh"
    assert {p[0] for p in pins} == {"listed", "applicant"}
    assert {p[4][-14:] for p in pins} == {"17-12-2026.pdf", "16-12-2026.pdf"}
    monkeypatch.setattr(review, "PINS", {"foggia": review.PINS["foggia"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": int(args[3] == "listed"),
        "conflicting_role_labels": 0,
    })
    role_days = {}

    def document_clues(_raw, _path, role, day):
        role_days[role] = day
        return {"conflicting_heading_role": False}

    monkeypatch.setattr(review, "document_clues", document_clues)
    calls = []

    def scanner(raw, authority, role):
        calls.append((authority, role))
        if fail:
            raise ValueError("private source value")
        return {"counts": {"physical_rows": 2, "candidate_date_margin_clue_pages": 1,
                           "labelled_candidate_date_clue_pages": 1},
                "logical_record_census_approved": False}

    monkeypatch.setattr(preflight, "scan_pdf", scanner)
    ledger = {"prefectures": [{"authority_key": "foggia", "selected_public_sources": [
        {"sha256": "retained", "reference_date": "2026-09-10"},
    ]}]}
    state = {"robots": {"foggia": {"authority_key": "foggia", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    listed, applicant = report["results"][0]["populations"]
    assert calls == [("foggia", "listed")]
    assert role_days == {"listed": "2026-12-17", "applicant": "2026-12-16"}
    assert "physical_profile" not in applicant
    assert report["results"][0]["state"] == "incomplete_review"
    assert listed["physical_profile"] == ({"state": "unverified"} if fail else {
        "counts": {"physical_rows": 2}, "logical_record_census_approved": False,
    })
    assert "private" not in str(report)
    assert report["approvals"] == report["publications"] == 0



@pytest.mark.parametrize("failure", [False, True])
def test_teramo_exact_successor_physical_profile_is_not_approval(monkeypatch, failure):
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    when, day, purpose, pins = review.PINS["teramo"]
    assert day is None and purpose == "expansion"
    monkeypatch.setattr(review, "PINS", {"teramo": review.PINS["teramo"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 0,
    })
    monkeypatch.setattr(review, "document_clues", lambda *args: {"conflicting_heading_role": False})
    calls = []

    def scanner(raw, authority, role):
        calls.append((authority, role))
        if failure:
            raise ValueError("private source value")
        return {"counts": {"physical_rows": 2},
                "logical_record_census_approved": False,
                "official_edition_date_approved": False}

    monkeypatch.setattr(preflight, "scan_pdf", scanner)
    ledger = {"prefectures": [{"authority_key": "teramo", "selected_public_sources": []}]}
    state = {"robots": {"teramo": {"authority_key": "teramo", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    result, = report["results"]
    assert calls == [("teramo", "listed"), ("teramo", "applicant")]
    assert result["candidate_date_clue"] is None
    for population in result["populations"]:
        assert population["physical_profile"] == ({"state": "unverified"} if failure else {
            "counts": {"physical_rows": 2},
            "logical_record_census_approved": False,
            "official_edition_date_approved": False,
        })
    assert "private" not in str(report)
    assert report["approvals"] == report["publications"] == 0
    calls.clear()
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 1,
    })
    _, rejected = review.inspect(ledger, state, None)
    assert not calls and rejected["results"][0]["state"] == "incomplete_review"


def test_teramo_physical_scanner_counts_without_assigning_logical_rows():
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    class Table:
        def extract(self):
            return [["Ragione sociale", "Codice fiscale"],
                    ["SYNTHETIC PRIVATE", "12345678901"],
                    ["SYNTHETIC RESIDUAL", "unknown"]]

    class Page:
        width, height = 600, 800

        def crop(self, bbox):
            return self

        def extract_text(self):
            return "Prefettura di Teramo"

        def find_tables(self):
            return [Table()]

        def close(self):
            pass

    result = preflight.profile_pages([Page()], "teramo", "listed")
    assert result["counts"]["physical_rows"] == 3
    assert result["counts"]["header_shape_rows"] == 1
    assert result["counts"]["multicell_identifier_shape_rows"] == 1
    assert result["counts"]["unresolved_multicell_rows"] == 1
    assert not result["logical_record_census_approved"]
    assert not result["official_edition_date_approved"]
    assert "SYNTHETIC" not in repr(result)
    with pytest.raises(ValueError):
        preflight.profile_pages([Page()], "unknown-authority", "listed")


def test_teramo_independent_position_and_occurrence_comparison():
    from collections import Counter
    from types import SimpleNamespace

    token = "12345678901"
    other = "98765432109"

    class Table:
        rows = [SimpleNamespace(cells=[(10, 10, 80, 20), (90, 10, 180, 20)]),
                SimpleNamespace(cells=[(10, 20, 80, 30)]),
                SimpleNamespace(cells=[None])]
        def extract(self):
            return [[token, "SYNTHETIC PRIVATE 11111111111"], [token], [other]]

    class Page:
        width, height, rotation, bbox = 200, 300, 0, (0, 0, 200, 300)
        def find_tables(self):
            return [Table()]

    class Rendered:
        def get_size(self):
            return 200, 300
        def get_rotation(self):
            return 0

    class TextPage:
        def count_chars(self):
            return 100
        def get_text_bounded(self, *args, **kwargs):
            if not args:
                return token + " " + other + " 11111111111 11111111111 ABCDEFGHIJKLMNOP 1BCDEFGHIJKLMNOP"
            if args == (10, 280, 80, 290):
                return token
            return "SYNTHETIC DISAGREEMENT"

    counts = Counter()
    review._teramo_page_reader_comparison(Page(), Rendered(), TextPage(), counts)
    assert counts["table_identifier_occurrences"] == 3
    assert counts["independent_text_occurrences"] == 6
    assert counts["page_multiset_common_occurrences"] == 2
    assert counts["table_only_occurrences"] == 1
    assert counts["text_only_occurrences"] == 4
    assert counts["surplus_embedded_digits"] == counts["surplus_unlocated_digits"] == 1
    assert counts["surplus_letters_only"] == counts["surplus_unlocated_mixed"] == 1
    assert counts["pages_with_disagreement"] == 1
    assert counts["position_exact"] == counts["position_disagrees"] == counts["position_unavailable"] == 1
    assert token not in repr(counts) and other not in repr(counts) and "SYNTHETIC" not in repr(counts)


def test_teramo_independent_reader_rejects_unpinned_original():
    with pytest.raises(ValueError, match="pin mismatch"):
        review.teramo_independent_pdf_clues(b"%PDF-synthetic", "listed")


def test_teramo_independent_comparison_is_role_gated(monkeypatch):
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    when = review.PINS["teramo"][0]
    monkeypatch.setattr(review, "PINS", {"teramo": review.PINS["teramo"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 0,
    })
    monkeypatch.setattr(review, "document_clues", lambda *args: {"conflicting_heading_role": False})
    monkeypatch.setattr(preflight, "scan_pdf", lambda *args: {"counts": {"physical_rows": 2}})
    calls = []

    def independent(raw, role):
        calls.append(role)
        if role == "applicant":
            raise ValueError("PRIVATE SOURCE")
        return {"state": "compared", "logical_record_census_approved": False}

    monkeypatch.setattr(review, "teramo_independent_pdf_clues", independent)
    ledger = {"prefectures": [{"authority_key": "teramo", "selected_public_sources": []}]}
    state = {"robots": {"teramo": {"authority_key": "teramo", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    listed, applicant = report["results"][0]["populations"]
    assert calls == ["listed", "applicant"]
    assert listed["independent_identifier_comparison"]["state"] == "compared"
    assert applicant["independent_identifier_comparison"] == {"state": "unverified"}
    assert "PRIVATE SOURCE" not in repr(report)
    assert report["approvals"] == report["publications"] == 0
    calls.clear()
    monkeypatch.setattr(review, "link_clues", lambda *args: {
        "exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 1,
    })
    review.inspect(ledger, state, None)
    assert not calls


def test_savona_successor_exact_pins_and_role_labels():
    when, day, purpose, pins = review.PINS["savona"]
    assert when == "2026-12-18T10:39:57.443001+00:00"
    assert day is None and purpose == "expansion"
    assert [p[0] for p in pins] == ["listed", "applicant"]
    assert pins[0][1:4] == pins[1][1:4]
    assert [p[5:] for p in pins] == [
        ("2a1cc92579061b2d374db85a9f8f2dbd6d8ed7c2375f1dcc5ead7df9e5bb1ed2", 347003),
        ("b8893f4a9ddb8fe092e334c980679957b9d39dffa8b2a6c32efc3f903d2dacf7", 27738),
    ]
    for pin, label in zip(pins, ("Elenco imprese iscritte", "Elenco richiedenti iscrizione")):
        raw = f'<a href="{pin[4]}">{label}</a>'.encode()
        clues = review.link_clues(raw, review.HOST+pin[1], review.HOST+pin[4], pin[0], day, "savona")
        assert clues["exact_links"] == clues["matching_role_labels"] == 1
        assert clues["explicit_date_labels"] == clues["conflicting_role_labels"] == 0
    with pytest.raises(ValueError, match="pin mismatch"):
        review.savona_successor_clues(b"%PDF-synthetic", "listed")


def test_savona_successor_role_gate_and_no_transfer(monkeypatch):
    when, _, _, pins = review.PINS["savona"]
    monkeypatch.setattr(review, "PINS", {"savona": review.PINS["savona"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    monkeypatch.setattr(review, "document_clues", lambda *args: {"conflicting_heading_role": False})
    calls = []
    def profile(raw, role):
        calls.append(role)
        return {"state": "diagnostic", "margins": {"margin_counts": {"opposite_title_pages": 0}},
                "logical_record_count_approved": False}
    monkeypatch.setattr(review, "savona_successor_clues", profile)
    link = {"exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 0}
    monkeypatch.setattr(review, "link_clues", lambda *args: dict(link))
    ledger = {"prefectures": [{"authority_key": "savona", "selected_public_sources": []}]}
    state = {"robots": {"savona": {"authority_key": "savona", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    assert calls == ["listed", "applicant"]
    assert report["results"][0]["state"] == "linked_originals_for_review"
    assert report["approvals"] == report["publications"] == 0
    calls.clear()
    link["matching_role_labels"] = 0
    _, report = review.inspect(ledger, state, None)
    assert not calls and report["results"][0]["state"] == "incomplete_review"
    link["matching_role_labels"] = 1
    link["conflicting_role_labels"] = 1
    _, report = review.inspect(ledger, state, None)
    assert not calls and report["results"][0]["state"] == "incomplete_review"


def test_savona_independent_candidate_positions():
    from collections import Counter
    from types import SimpleNamespace

    header = ["N", "Ragione sociale", "Codice fiscale", "Esito"]
    values = ["1", "SYNTHETIC PRIVATE", "12345678901", "synthetic outcome"]
    boxes = [(10, 20, 40, 30), (40, 20, 100, 30), (100, 20, 160, 30), None]

    class Table:
        rows = [SimpleNamespace(cells=[]), SimpleNamespace(cells=boxes)]

        def extract(self):
            return [header, values]

    class Page:
        width, height, rotation, bbox = 200, 300, 0, (0, 0, 200, 300)

        def find_tables(self):
            return [Table()]

    class Rendered:
        def get_size(self):
            return 200, 300

        def get_rotation(self):
            return 0

    class TextPage:
        def count_chars(self):
            return 100

        def get_text_bounded(self, left, bottom, right, top, **kwargs):
            return {10: "1", 40: "SYNTHETIC PRIVATE", 100: "99999999999"}[left]

    counts = Counter()
    review._savona_position_comparison(Page(), Rendered(), TextPage(), "listed", counts)
    assert counts["candidate_rows"] == counts["rows_different"] == 1
    assert counts["cells_exact"] == 2
    assert counts["identifier_cells_different"] == counts["outcome_cells_unavailable"] == 1
    assert counts["cells_different"] == counts["cells_unavailable"] == 1
    assert "SYNTHETIC" not in repr(counts) and "12345678901" not in repr(counts)
    # A rotated page is not positionally comparable.
    page = Page()
    page.rotation = 90
    counts = Counter()
    review._savona_position_comparison(page, Rendered(), TextPage(), "listed", counts)
    assert counts["rows_unavailable"] == 1 and counts["cells_unavailable"] == 4


def test_savona_independent_position_rejects_unpinned_original():
    with pytest.raises(ValueError, match="pin mismatch"):
        review.savona_independent_position_clues(b"%PDF-synthetic", "listed", 1)


def test_treviso_independent_reader_rejects_unpinned_original_and_other_scope():
    with pytest.raises(ValueError, match="pin mismatch"):
        review.treviso_independent_pdf_clues(b"%PDF-synthetic", "listed")
    with pytest.raises(ValueError, match="pin mismatch"):
        review.treviso_independent_pdf_clues(b"%PDF-synthetic", "combined")
    with pytest.raises(ValueError, match="Unreviewed independent reader scope"):
        review._bounded_identifier_pdf_clues(b"%PDF-synthetic", "listed", "genova")


def test_treviso_current_listed_profile_requires_both_exact_current_role_receipts(monkeypatch):
    from white_list_archive.acquisition import single_pdf_intake as single
    from copy import deepcopy
    first, _, _, pins = review.PINS["treviso"]
    checked = "2026-12-28T15:41:25.652084+00:00"
    report = dict(authority_key="treviso", checked_at=checked, last_successful_check_at=checked,
                  errors=[], pending_urls=[], discovered_documents=[], captured_urls=[],
                  document_observations={}, resources={})
    for role, page, _, _, path, digest, size in pins:
        url = review.HOST + path
        report["discovered_documents"].append(url)
        report["captured_urls"].append(url)
        report["document_observations"][url] = dict(
            landing_page=review.HOST+page, first_seen_at=first, last_seen_at=checked)
        receipt = dict(checked_at=checked, population_scope=role,
                       source_key="treviso-listed" if role == "listed" else "treviso-applicants",
                       sha256=digest, byte_size=size, content_type="application/pdf",
                       http_status=200, reference_date=None)
        report["resources"][url] = dict(resolved_url=url, sha256=digest, byte_size=size,
                                        content_type="application/pdf", reviewed_capture_history=[receipt])
    calls = []
    def strict(role, raw, digest, size, ceiling, **kwargs):
        calls.append((role, raw, digest, size, ceiling, kwargs))
        return {"status": "diagnostic_only", "threshold_met": True, "candidate_keys": 12}
    monkeypatch.setattr(single, "profile_pinned", strict)
    result = review.treviso_current_listed_profile(report, b"%PDF-test")
    assert result == {"status": "diagnostic_only", "threshold_met": True, "candidate_keys": 12}
    assert calls == [("listed", b"%PDF-test", pins[0][5], pins[0][6], first, {"strict_headers": True})]
    for change in ("missing", "wrong_role", "dated", "duplicate", "stale", "pending"):
        bad = deepcopy(report)
        applicant = review.HOST+pins[1][4]
        receipts = bad["resources"][applicant]["reviewed_capture_history"]
        if change == "missing": receipts.clear()
        if change == "wrong_role": receipts[0]["population_scope"] = "listed"
        if change == "dated": receipts[0]["reference_date"] = "2026-12-28"
        if change == "duplicate": receipts.append(dict(receipts[0]))
        if change == "stale": bad["document_observations"][applicant]["last_seen_at"] = first
        if change == "pending": bad["pending_urls"] = [applicant]
        with pytest.raises(ValueError):
            review.treviso_current_listed_profile(bad, b"%PDF-test")
    assert len(calls) == 1


def test_treviso_successor_independent_comparison_is_role_gated(monkeypatch):
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    when, day, purpose, _ = review.PINS["treviso"]
    assert day is None and purpose == "expansion"
    monkeypatch.setattr(review, "PINS", {"treviso": review.PINS["treviso"]})
    monkeypatch.setattr(review, "_read", lambda *args: (b"%PDF-private", {"sha256": args[-2]}))
    link = {"exact_links": 1, "matching_role_labels": 1, "conflicting_role_labels": 0}
    monkeypatch.setattr(review, "link_clues", lambda *args: dict(link))
    monkeypatch.setattr(review, "document_clues", lambda *args: {"conflicting_heading_role": False})
    physical_calls, comparison_calls = [], []

    def scanner(raw, authority, role):
        physical_calls.append((authority, role))
        return {"counts": {"physical_rows": 2, "candidate_date_margin_clue_pages": 1},
                "logical_record_census_approved": False}

    def independent(raw, role):
        comparison_calls.append(role)
        if role == "applicant":
            raise ValueError("PRIVATE SOURCE")
        return {"state": "compared", "logical_record_census_approved": False,
                "official_edition_date_approved": False}

    monkeypatch.setattr(preflight, "scan_pdf", scanner)
    monkeypatch.setattr(review, "treviso_independent_pdf_clues", independent)
    ledger = {"prefectures": [{"authority_key": "treviso", "selected_public_sources": []}]}
    state = {"robots": {"treviso": {"authority_key": "treviso", "checked_at": when,
                                  "last_successful_check_at": when, "status": "changed"}}}
    _, report = review.inspect(ledger, state, None)
    pair, = report["results"]
    listed, applicant = pair["populations"]
    assert physical_calls == [("treviso", "listed"), ("treviso", "applicant")]
    assert comparison_calls == ["listed", "applicant"]
    assert listed["independent_identifier_comparison"]["state"] == "compared"
    assert applicant["independent_identifier_comparison"] == {"state": "unverified"}
    assert "candidate_date_margin_clue_pages" not in listed["physical_profile"]["counts"]
    assert pair["candidate_date_clue"] is None
    assert "PRIVATE SOURCE" not in repr(report)
    assert report["approvals"] == report["publications"] == 0
    physical_calls.clear()
    comparison_calls.clear()
    link["conflicting_role_labels"] = 1
    _, rejected = review.inspect(ledger, state, None)
    assert not physical_calls and not comparison_calls
    assert rejected["results"][0]["state"] == "incomplete_review"


def test_verona_current_hub_pins_preserve_the_old_review():
    old_when, old_day, _, old = review.PINS["verona"]
    assert old_when.startswith("2026-12-13") and old_day == "2026-12-04"
    assert review.VERONA_HUB_WHEN == "2026-12-22T11:55:43.757782+00:00"
    by_role = {p[0]: p for p in review.VERONA_HUB_PINS}
    assert set(by_role) == {"listed", "applicant"}
    assert len({p[2] for p in by_role.values()}) == 2
    assert len({p[5] for p in by_role.values()}) == 2
    assert not {p[5] for p in by_role.values()} & {p[5] for p in old}
    assert by_role["listed"][5:] == (
        "eaf28cd789e67ab24d9f5bb8509df8ed6cf1023ac01dabc5b423eacfc7eee827", 1057355)
    assert by_role["applicant"][5:] == (
        "774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c", 334446)


@pytest.mark.parametrize("role,title,label", [
    ("listed", "White List - elenco imprese iscritte", "iscritte-21-12-2026.pdf"),
    ("applicant", "White List - elenco imprese richiedenti iscrizione", "Scarica il PDF"),
])
def test_verona_current_hub_role_is_from_heading_not_filename(role, title, label):
    page, target = review.HOST + "/hub", review.HOST + "/source.pdf"
    good = f'<h1>{title}</h1><a href="/source.pdf">{label}</a>'.encode()
    got = review.verona_hub_link_review(good, page, target, role)
    assert got["accepted"] and got["visible_exact_link"] and got["unique_role_heading"]
    bad = f'<h1>White List</h1><a href="/source.pdf">{label}</a>'.encode()
    assert not review.verona_hub_link_review(bad, page, target, role)["accepted"]


@pytest.mark.parametrize("html", [
    '<h1>White List elenco imprese iscritte</h1><a hidden href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><div aria-hidden="true"><a href="/source.pdf">PDF</a></div>',
    '<h1>White List elenco imprese iscritte</h1><a style="display: none !important" href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><details><a href="/source.pdf">PDF</a></details>',
    '<h1>White List elenco imprese iscritte</h1><a class="d-md-none" href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><a style="display: /* hidden */ none" href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf"> </a>',
    '<h1>White List elenco imprese iscritte</h1><section id="archivio"><a href="/source.pdf">PDF</a></section>',
    '<h1>White List elenco imprese iscritte</h1><section><h2>Archivio precedente</h2><a href="/source.pdf">PDF</a></section>',
    '<h1 hidden>White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><h1 hidden>Old</h1><a href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a><a href="/source.pdf">duplicate</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a><a hidden href="/old.pdf">old</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a><a href="https://other.test/x%2Epdf">other</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf?old=1">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><a href="/source.pdf">Elenco imprese richiedenti</a>',
    '<h1>White List elenco imprese iscritte</h1><a title="Archivio" href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese iscritte</h1><a aria-label="domanda di iscrizione" href="/source.pdf">PDF</a>',
    '<h1>Archivio White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a>',
    '<h1>White List elenco imprese richiedenti</h1><a href="/source.pdf">iscritte.pdf</a>',
])
def test_verona_current_hub_rejects_conflicting_extra_or_hidden_evidence(html):
    page, target = review.HOST + "/hub", review.HOST + "/source.pdf"
    assert not review.verona_hub_link_review(html.encode(), page, target, "listed")["accepted"]


def test_verona_current_hub_does_not_read_hidden_role_text_or_base_override():
    page, target = review.HOST + "/hub", review.HOST + "/source.pdf"
    for html in (
        '<h1>White List elenco<span hidden> imprese iscritte</span></h1><a href="/source.pdf">PDF</a>',
        '<base href="https://other.test"><h1>White List elenco imprese iscritte</h1><a href="/source.pdf">PDF</a>',
    ):
        with pytest.raises(ValueError):
            review.verona_hub_link_review(html.encode(), page, target, "listed")


@pytest.fixture
def verona_hub_trial(monkeypatch):
    when = review.VERONA_HUB_WHEN
    bodies, pins, reads = {}, [], []
    report = {"authority_key": "verona", "checked_at": when,
              "last_successful_check_at": when, "status": "changed",
              "resources": {}, "discovered_documents": [],
              "captured_urls": [], "document_observations": {}}
    for role, wording in (("listed", "iscritte"), ("applicant", "richiedenti")):
        page, path = f"/hub-{role}", f"/{wording}-21-12-2026.pdf"
        raw = f'<h1>White List elenco imprese {wording}</h1><a href="{path}">PDF</a>'.encode()
        pdf = b"%PDF-FAKE-SYNTHETIC-PRIVATE-" + role.encode()
        pin = (role, page, sha256(raw).hexdigest(), len(raw), path, sha256(pdf).hexdigest(), len(pdf))
        pins.append(pin)
        for sub, body, kind in ((page, raw, "text/html"), (path, pdf, "application/pdf")):
            full = review.HOST + sub
            bodies[full] = body
            report["resources"][full] = {"resolved_url": full, "sha256": sha256(body).hexdigest(),
                                         "byte_size": len(body), "content_type": kind}
            if kind == "application/pdf":
                report["document_observations"][full] = {"landing_page": review.HOST+page,
                                                         "first_seen_at": when, "last_seen_at": when}
                report["discovered_documents"].append(full)
                report["captured_urls"].append(full)
    monkeypatch.setattr(review, "VERONA_HUB_PINS", tuple(pins))
    def entry(rep, url, kind, start):
        assert rep is report and start == review.rotation.transform._capture_timestamp_utc(rep["checked_at"])
        row = dict(report["resources"][url])
        assert kind == ("landing" if url.split("/")[-1].startswith("hub-") else "candidate")
        return {"url": url, "state": row}
    def verify(store, entry):
        url = entry["url"]
        reads.append(url)
        body = bodies[url]
        return body, {"sha256": sha256(body).hexdigest(), "byte_size": len(body),
                      "capture_id": "SYNTHETIC-PRIVATE-RECEIPT"}
    monkeypatch.setattr(review.rotation, "_entry", entry)
    monkeypatch.setattr(review.rotation, "_verify", verify)
    def pdf_profile(raw, path, role, day):
        assert day is None and raw.startswith(b"%PDF-")
        return {"pdf_pages": 2, "matching_heading_role": True,
                "conflicting_heading_role": False, "explicit_heading_date": False}
    monkeypatch.setattr(review, "document_clues", pdf_profile)
    return report, bodies, reads


def test_verona_current_hub_four_verified_reads_only_diagnostic(verona_hub_trial):
    report, bodies, reads = verona_hub_trial
    proofs, result = review.inspect(
        {"prefectures": [{"authority_key": "verona", "selected_public_sources": []}]},
        {"robots": {"verona": report}}, None)
    row = next(r for r in result["results"] if r["authority"] == "verona")
    assert row["state"] == "not_current" and row["populations"] == []
    diagnostic = row["current_role_hubs"]
    assert diagnostic["state"] == "diagnostic_role_hubs_verified"
    assert diagnostic["candidate_date_clue"] is None
    assert not diagnostic["distribution"] and not diagnostic["edition_approved"]
    assert not diagnostic["parser_binding_approved"] and not diagnostic["privacy_approved"]
    assert result["approvals"] == result["publications"] == diagnostic["publications"] == 0
    assert sorted(reads) == sorted(bodies) and len(proofs["verona"]) == 4
    assert "SYNTHETIC-PRIVATE" not in repr(result) and "capture_id" not in repr(result)


@pytest.mark.parametrize("mutation", ["drift", "wrong_hub", "extra_link", "old_observation",
                                     "mixed_check", "wrong_pdf_bytes", "redirect", "wrong_type",
                                     "wrong_archive_type", "wrong_receipt_size"])
def test_verona_current_hub_requires_exact_fresh_role_receipts(verona_hub_trial, mutation, monkeypatch):
    report, bodies, reads = verona_hub_trial
    target = review.HOST + "/iscritte-21-12-2026.pdf"
    hub = review.HOST + "/hub-listed"
    if mutation == "drift":
        bodies[hub] += b"<!-- changed -->"
    elif mutation == "wrong_hub":
        report["document_observations"][target]["landing_page"] = review.HOST + "/hub-applicant"
    elif mutation == "extra_link":
        report["discovered_documents"].append(review.HOST + "/old.pdf")
    elif mutation == "old_observation":
        report["document_observations"][target]["last_seen_at"] = "2026-12-21T11:55:43+00:00"
    elif mutation == "mixed_check":
        report["last_successful_check_at"] = "2026-12-21T11:55:43+00:00"
    elif mutation == "wrong_pdf_bytes":
        bodies[target] += b"x"
    elif mutation == "redirect":
        report["resources"][target]["resolved_url"] = review.HOST + "/elsewhere.pdf"
    elif mutation == "wrong_type":
        report["resources"][target]["content_type"] = "application/octet-stream"
    elif mutation == "wrong_archive_type":
        entry = review.rotation._entry
        def wrong_archive(*args):
            result = entry(*args)
            if result["url"] == target:
                result["state"]["content_type"] = "application/octet-stream"
            return result
        monkeypatch.setattr(review.rotation, "_entry", wrong_archive)
    elif mutation == "wrong_receipt_size":
        verify = review.rotation._verify
        def wrong_receipt(*args):
            body, proof = verify(*args)
            if args[1]["url"] == target:
                proof["byte_size"] -= 1
            return body, proof
        monkeypatch.setattr(review.rotation, "_verify", wrong_receipt)
    result = review.inspect_verona_hubs(report, None, {})
    assert result["state"] != "diagnostic_role_hubs_verified"
    assert result["publications"] == 0 and not result["distribution"]
    if mutation not in {"wrong_pdf_bytes", "wrong_receipt_size"}:
        assert target not in reads


@pytest.mark.parametrize("mutation", ["wrapper_only", "changed_attachment", "changed_role", "unverified_wrapper", "bad_size", "not_successful"])
def test_verona_later_successful_wrapper_requires_fresh_exact_review(verona_hub_trial, mutation):
    report, bodies, reads = verona_hub_trial
    later = "2026-12-22T15:59:36.158567+00:00"
    report["checked_at"] = report["last_successful_check_at"] = later
    for observation in report["document_observations"].values():
        observation["last_seen_at"] = later
    hub, target = review.HOST + "/hub-listed", review.HOST + "/iscritte-21-12-2026.pdf"
    bodies[hub] += b"<!-- changed wrapper -->"
    if mutation == "changed_role":
        bodies[hub] = bodies[hub].replace(b"iscritte</h1>", b"richiedenti</h1>")
    if mutation != "unverified_wrapper":
        report["resources"][hub].update(sha256=sha256(bodies[hub]).hexdigest(), byte_size=len(bodies[hub]))
    if mutation == "changed_attachment":
        bodies[target] += b"x"
        report["resources"][target].update(sha256=sha256(bodies[target]).hexdigest(), byte_size=len(bodies[target]))
    if mutation == "bad_size":
        report["resources"][hub]["byte_size"] = review.rotation.MAX_HTML + 1
    if mutation == "not_successful":
        report["status"] = "partial"
    result = review.inspect_verona_hubs(report, None, {})
    assert result["publications"] == 0 and not result["distribution"] and not result["edition_approved"]
    if mutation == "wrapper_only":
        assert result["state"] == "diagnostic_role_hubs_verified"
        assert result["populations"][0]["pinned_landing_matches"] is False
        assert sorted(reads) == sorted(bodies)
    else:
        assert result["state"] != "diagnostic_role_hubs_verified"


@pytest.mark.parametrize("line,expected", [
    ("Aggiornato al 21/12/2026", {"2026-12-21"}),
    ("Data di aggiornamento: 21 dicembre 2026", {"2026-12-21"}),
    ("21 dicembre 2026", set()), ("iscritte-21-12-2026.pdf", set()),
    ("Data iscrizione 21/12/2026", set()), ("Aggiornato al 31/02/2026", set()),
    ("row value aggiornato al 21/12/2026", set()),
])
def test_verona_update_date_clues_only_explicit_margins(line, expected):
    assert review._verona_labelled_margin_dates(line) == expected


def test_verona_pdf_comparison_requires_exact_pinned_original():
    with pytest.raises(ValueError):
        review.verona_independent_pdf_clues(b"%PDF-synthetic", "listed")


def test_verona_two_independent_margin_readers_and_private_aggregate(monkeypatch):
    from test_vibo_successor_review import pdf
    raw = pdf("listed", footer="Aggiornato al 21/12/2026")
    role, page, ph, ps, dest, digest, size = review.VERONA_HUB_PINS[0]
    monkeypatch.setattr(review, "VERONA_HUB_PINS", ((role, page, ph, ps, dest, sha256(raw).hexdigest(), len(raw)),))
    result = review.verona_independent_pdf_clues(raw, "listed")
    assert result["state"] == "compared" and result["counts"]["pages"] == 1
    assert result["unique_agreed_margin_date_clue"] == "2026-12-21"
    assert not result["official_edition_date_approved"] and not result["logical_record_census_approved"]
    assert "SYNTHETIC PRIVATE" not in repr(result) and "00000000001" not in repr(result)


def test_verona_embedded_positions_compare_same_cell_multiplicity_without_values():
    from collections import Counter
    from types import SimpleNamespace

    token = "12345678901"
    mixed = "1BCDEFGHIJKLMNOP"

    class Table:
        rows = [SimpleNamespace(cells=[(10, 10, 80, 20)]),
                SimpleNamespace(cells=[(10, 20, 80, 30)]),
                SimpleNamespace(cells=[None]),
                SimpleNamespace(cells=[(10, 40, 80, 50)])]
        def extract(self):
            return [["SYNTHETIC " + token + " " + token],
                    ["SYNTHETIC " + mixed + " " + mixed],
                    ["SYNTHETIC " + token],
                    ["SYNTHETIC ABCDEFGHIJKLMNOP"]]

    class Page:
        width, height, rotation, bbox = 200, 300, 0, (0, 0, 200, 300)
        def find_tables(self):
            return [Table()]

    class Rendered:
        def get_size(self):
            return 200, 300
        def get_rotation(self):
            return 0

    class TextPage:
        def count_chars(self):
            return 100
        def get_text_bounded(self, *args, **kwargs):
            if not args:
                return " ".join((token, token, mixed, token, "ABCDEFGHIJKLMNOP"))
            if args == (10, 280, 80, 290):
                return token + " " + token
            if args == (10, 270, 80, 280):
                return mixed
            raise AssertionError("Unexpected cell crop")

    counts = Counter()
    review._teramo_page_reader_comparison(Page(), Rendered(), TextPage(), counts,
                                           embedded_positions=True)
    for unit in ("cells", "rows"):
        key = "embedded_position_" + unit
        assert counts[key] == 3
        assert [counts[key + "_" + outcome] for outcome in
                ("exact", "disagrees", "unavailable")] == [1, 1, 1]
    assert counts["embedded_position_occurrences"] == 5
    assert [counts["embedded_position_occurrences_" + outcome] for outcome in
            ("exact", "disagrees", "unavailable")] == [2, 2, 1]
    assert token not in repr(counts) and mixed not in repr(counts)
    assert "SYNTHETIC" not in repr(counts)


def test_siena_current_pair_requires_both_routes_and_never_uses_old_edition(monkeypatch):
    old = review.PINS["siena"]
    monkeypatch.setattr(review, "PINS", {"siena": old})
    assert old[0] < review.SIENA_WHEN and old[1] is None
    assert {p[5] for p in old[3]}.isdisjoint(p[5] for p in review.SIENA_PINS)
    when = review.SIENA_WHEN
    ledger = {"prefectures": [{"authority_key": "siena", "selected_public_sources": []}]}
    targets = [review.HOST+p[4] for p in review.SIENA_PINS]
    report = dict(authority_key="siena", checked_at=when, status="changed",
                  last_successful_check_at=when, discovered_documents=targets, captured_urls=targets,
                  document_observations={review.HOST+p[4]: dict(landing_page=review.HOST+p[1],
                                         last_seen_at=when) for p in review.SIENA_PINS})
    labels = ["Elenco dei fornitori, prestatori di servizi ed esecutori di lavori "
              "non soggetti a tentativo di infiltrazione mafiosa", "Elenco imprese richiedenti"]
    reads = []
    def read(report, store, start, url, kind, digest, size, *, expected_mime):
        reads.append((digest, size, expected_mime))
        if kind == "landing":
            i, = [i for i, p in enumerate(review.SIENA_PINS) if review.HOST+p[1] == url]
            return f'<a href="{targets[i]}">{labels[i]}</a>'.encode(), {}
        return b"synthetic", {}
    monkeypatch.setattr(review, "_read", read)
    monkeypatch.setattr(review, "document_clues", lambda *a: dict(
        matching_heading_role=True, conflicting_heading_role=False))
    def run():
        _, result = review.inspect(ledger, {"robots": {"siena": report}}, None)
        assert not result["publications"] and not result["approvals"]
        row, = result["results"]
        return row
    from white_list_archive.acquisition import single_pdf_intake
    calls = []
    def profile(role, raw, digest, size, first, *, strict_headers):
        calls.append((role, raw, digest, size, first, strict_headers))
        return {"status": "diagnostic_only", "threshold_met": False}
    monkeypatch.setattr(single_pdf_intake, "profile_pinned", profile)
    row = run()
    assert not calls and "listed_observation_review" not in row["populations"][0]
    report["document_observations"][targets[0]]["first_seen_at"] = review.SIENA_LISTED_FIRST
    reads.clear()
    row = run()
    assert len(calls) == 1
    assert calls[0] == ("listed", b"synthetic", *review.SIENA_PINS[0][5:],
                        review.SIENA_LISTED_FIRST, True)
    assert row["populations"][0]["listed_observation_review"]["status"] == "diagnostic_only"
    assert row["state"] == "linked_originals_for_review" and row["candidate_date_clue"] is None
    assert row["pin_checked_at"] == when
    listed, applicant = review.SIENA_PINS
    assert reads == [(*listed[2:4], "text/html"), (*listed[5:], "application/pdf"),
                     (*applicant[2:4], "text/html"), (*applicant[5:], "application/msword")]
    labels[1] = "richiedenti.doc"
    assert run()["state"] == "incomplete_review"
    reads.clear()
    report["document_observations"][targets[1]]["landing_page"] = review.HOST+listed[1]
    assert run()["state"] == "not_current" and not reads


def test_siena_doc_agreement_only_for_bound_original_and_explicit_heading(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake as doc
    raw = b"pinned"
    listed, applicant = review.SIENA_PINS
    monkeypatch.setattr(review, "SIENA_PINS", (listed, (*applicant[:5], sha256(raw).hexdigest(), len(raw))))
    rows = [("Denominazione", "Codice fiscale", "Data istanza"),
            ("PRIVATE", "12345678901", "01/12/2026")]
    reader = lambda raw: (rows, ["Elenco imprese richiedenti"])
    monkeypatch.setattr(doc, "_native", reader)
    monkeypatch.setattr(doc, "_docbook", reader)
    result = review.document_clues(raw, applicant[4], "applicant", None)
    assert result["dated_intersection"]["common_dated_keys"] == 1
    assert "PRIVATE" not in repr(result) and "12345678901" not in repr(result)
    assert "dated_intersection" not in review.document_clues(raw+b"x", applicant[4], "applicant", None)
    monkeypatch.setattr(doc, "_docbook", lambda raw: (rows, ["Ditte iscritte"]))
    assert "dated_intersection" not in review.document_clues(raw, applicant[4], "applicant", None)


def test_verona_dated_applications_require_a_shared_header_and_agreement_in_every_cell():
    from collections import Counter
    from types import SimpleNamespace
    header = ("Denominazione", "Sede legale", "Data istanza", "Note")
    data = [(f"PRIVATE {i}", "Town", "22/12/2026", "-") for i in range(13)]
    primary = [header, *data, data[-1], ("Other", "Town", "23/12/2026", "-")]
    secondary = list(primary)
    secondary[1] = (*primary[1][:3], "changed note")
    grid = [SimpleNamespace(cells=[(j, i, j+1, i+1) for j in range(4)]) for i in range(len(primary))]
    def run():
        review_state = Counter(), Counter(), set()
        reader = SimpleNamespace(get_text_bounded=lambda x,y,X,Y,**kwargs: secondary[20-Y][x])
        review._verona_application_grid(primary, grid, 4, 20, reader, review_state)
        return review._verona_application_summary(review_state)
    assert run() == {"tables": 1, "verified_headers": 1, "threshold_met": True, "candidate_keys": 11}
    grid[2].cells[0] = None
    assert run()["candidate_keys"] == 10
    secondary[3] = primary[4]
    assert run() == {"tables": 1, "verified_headers": 1, "threshold_met": False}
    secondary[0] = ("Other", *header[1:])
    assert run()["verified_headers"] == 0
    secondary[0] = primary[0] = ("Denominazione", "Sede", "Data iscrizione", "Note")
    assert run()["verified_headers"] == 0


@pytest.mark.parametrize("problem", [None, "secondary", "position", "date", "second_header",
                                     "opposite", "repeat", "no_witness", "gap", "nonkey", "seed",
                                     "seed_opposite", "seed_alternate", "second_alternate"])
def test_verona_continuation_does_not_change_direct_reading_or_use_width_alone(problem):
    from collections import Counter
    from types import SimpleNamespace
    header = ("Denominazione", "Sede legale", "Data istanza", "Note")
    data = [(f"PRIVATE {i}", "Town", "22/12/2026", "-") for i in range(12)]
    first, second = [header, *data[:4]], data[4:]
    incompatible = ("Denominazione", "Sede legale", "Data iscrizione", "Note")
    if problem == "seed_opposite":
        first.insert(2, incompatible)
    if problem == "second_header":
        second.insert(0, header)
    if problem == "opposite":
        second.insert(0, (header[0], header[1], "Data iscrizione", header[3]))
    if problem == "repeat":
        second[-1] = first[1]
    if problem == "date":
        second[1] = (*second[1][:2], "23/12/2026", "-")
    if problem == "seed":
        first = [header, ("Other", "", "21/12/2026", "")]
    if problem == "no_witness":
        second = [(*r[:2], "31/02/2026", "-") for r in second]
    chain = {}
    primary = (Counter(), Counter(), set())
    for i, rows in enumerate([first, second], 1):
        alternate = list(rows)
        if (i, problem) in {(1, "seed_alternate"), (2, "second_alternate")}:
            alternate[2] = incompatible
        if i == 2 and problem == "secondary":
            alternate[1] = (rows[1][0], "Different", *rows[1][2:])
        if i == 2 and problem == "nonkey":
            alternate[1] = (*rows[1][:3], "variation")
        offset = 1 if i == 2 and problem == "position" else 0
        boxes = [SimpleNamespace(cells=[(j+offset, k, j+offset+1, k+1) for j in range(4)])
                 for k in range(len(rows))]
        reader = SimpleNamespace(get_text_bounded=lambda x,y,X,Y,**kwargs: alternate[20-Y][x-offset])
        review._verona_application_grid(rows, boxes, 5, 20, reader, primary, chain=chain,
                                        page=i+int(i == 2 and problem == "gap"))
    direct = review._verona_application_summary(primary)
    assert direct["threshold_met"] == (problem == "second_header")
    result = review._verona_continuation_summary(chain, 2, direct["verified_headers"])
    assert "PRIVATE" not in repr(result) and "22/12/2026" not in repr(result)
    if problem in {"position", "gap", "opposite", "second_header", "no_witness", "seed",
                   "seed_opposite", "seed_alternate", "second_alternate"}:
        assert result["complete"] is False and "candidate_keys" not in result
    else:
        expected = 12 if problem is None else 10 if problem == "repeat" else 11
        assert result == dict(complete=True, seed_verified=True, consecutive_pages=2, bound_rows=12,
                              threshold_met=True, candidate_keys=expected, held_bound_rows=12-expected)
