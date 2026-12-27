from collections import Counter
from types import SimpleNamespace
import json

from white_list_archive.acquisition import avellino_livorno_grid_census as census
from white_list_archive.parsers import avellino_positioned as positioned


def _row(y, cells=5):
    return SimpleNamespace(bbox=(100, y, 850, y + 20), cells=[None] * cells)


def test_independent_grid_counts_and_anchor_reconciliation(monkeypatch):
    values = [
        ["Denominazione", "Codice fiscale", "Sede", "Attività", "Data"],
        ["Synthetic confidential", "ABCDEFGHIJKLMNOP", "office", "activity", "01/12/2026"],
        ["Other", "", "office", "activity", ""],
        ["", "", "", "", ""],
    ]
    table = SimpleNamespace(rows=[_row(y) for y in (0, 20, 40, 60)],
                            extract=lambda: values)
    page = SimpleNamespace(find_tables=lambda: [table], extract_words=lambda **kw: [])
    monkeypatch.setattr(positioned, "_date_spans", lambda words: [
        {"x0": 620, "x1": 660, "top": 25, "bottom": 30},
        {"x0": 620, "x1": 660, "top": 90, "bottom": 95},
    ])
    counts, widths = census.grid_page(page, positioned._LISTED)
    assert counts["physical_rows"] == 4
    assert counts["header_shaped_rows"] == counts["blank_rows"] == 1
    assert counts["other_nonblank_rows"] == 2
    assert counts["other_rows_with_date_shape"] == counts["other_rows_with_16char_token"] == 1
    assert counts["anchors_in_one_other_row"] == counts["anchors_outside_other_rows"] == 1
    assert counts["other_rows_without_anchor"] == 1
    assert widths == Counter({"5": 4})
    assert "Synthetic confidential" not in json.dumps(counts)
    assert "ABCDEFGHIJKLMNOP" not in json.dumps(counts)


def test_missing_grid_does_not_certify_absence(monkeypatch):
    class Page:
        def find_tables(self):
            return []
        def close(self):
            pass
    class PDF:
        pages = [Page()]
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    monkeypatch.setattr(census.pdfplumber, "open", lambda *args: PDF())
    result = census.profile_pdf(b"%PDF-synthetic", "livorno", "listed")
    assert result["pages"] == 1 and result["pages_with_grid"] == 0
    assert result["grid_detected_on_all_pages"] is False
    assert result["logical_census_approved"] is False


def test_receipt_requires_exact_marker_and_frozen_revision(monkeypatch):
    saved = []
    monkeypatch.setenv("GITHUB_JOB", "transform")
    monkeypatch.setattr(census.Path, "read_text", lambda *a, **k: "{}")
    monkeypatch.setattr(census.prior, "audit", lambda *a, **k: ({}, {"approvals": 0}))
    monkeypatch.setattr(census.transform, "persist_operational_report",
                        lambda store, out: saved.append(out))
    selected = lambda *, marker: marker == census.MARKER
    assert census.run_if_selected({}, None, census.prior.REVISION, "workflow_run", selected) is None
    assert not census.run_if_selected({}, None, "1" * 40, "push", selected)["report_verified"]
    assert not saved
    assert census.run_if_selected({}, None, census.prior.REVISION, "push", selected)["report_verified"]
    assert saved[0]["summary"]["scope"] == census.SCOPE



def test_identifier_visual_lines_are_independent_of_dates():
    def word(text, x, y):
        return {"text": text, "x0": x, "x1": x + 20, "top": y, "bottom": y + 4}

    words = [
        word("12345678901", 270, 10),
        word("ABCDEF12G34H567I", 270, 30),
        word("12345", 270, 50),
        word("678901", 290, 51),
        word("not-an-identifier", 270, 70),
        word("12345678901", 500, 90),
    ]
    centres, lines = census.identifier_lines(words, 260, 320)
    assert centres == [12, 32, 52.5]
    assert lines == 4
    counts = census.alignment_counts(centres, [12, 32, 90], 3)
    assert counts["mutual_unique"] == 2
    assert counts["identifier_unmatched"] == counts["date_unmatched"] == 1
    assert counts["identifier_multiple_dates"] == counts["date_multiple_identifiers"] == 0


def test_alignment_does_not_greedily_resolve_ambiguous_pairs():
    counts = census.alignment_counts([10, 12], [11, 13, 30], 2)
    assert counts["mutual_unique"] == 0
    assert counts["identifier_multiple_dates"] == 1
    assert counts["date_multiple_identifiers"] == 1
    assert counts["date_unmatched"] == 1


def test_livorno_column_clues_do_not_output_cells():
    values = [
        ["Denominazione", "Codice fiscale", "Sede", "Data scadenza"],
        ["Synthetic confidential", "ABCDEFGHIJKLMNOP", "office", "01/12/2026"],
        ["Another", "", "rinnovo", "domanda di iscrizione"],
        ["", "", "", ""],
    ]
    table = SimpleNamespace(rows=[_row(y, 4) for y in (0, 20, 40, 60)], extract=lambda: values)
    page = SimpleNamespace(find_tables=lambda: [table])
    counts = census.column_page(page)
    assert counts["physical_rows"] == 4
    assert counts["header_shaped_rows"] == counts["blank_rows"] == 1
    assert counts["other_nonblank_rows"] == 2
    assert counts["column_4_header_expiry_clue"] == 1
    assert counts["column_4_date_shape"] == 1
    assert counts["column_2_token16"] == 1
    assert counts["column_3_other_renewal_clue"] == 1
    assert counts["column_4_other_application_clue"] == 1
    assert "Synthetic confidential" not in json.dumps(counts)
    assert "ABCDEFGHIJKLMNOP" not in json.dumps(counts)


def test_band_receipt_requires_frozen_revision_and_does_not_approve(monkeypatch):
    saved = []
    calls = []
    monkeypatch.setenv("GITHUB_JOB", "transform")
    monkeypatch.setattr(census.Path, "read_text", lambda *a, **k: "{}")
    def audit(*args, **kwargs):
        calls.append(kwargs["scanner"])
        return {}, {"approvals": 0, "publications": 0}
    monkeypatch.setattr(census.prior, "audit", audit)
    monkeypatch.setattr(census.transform, "persist_operational_report",
                        lambda store, out: saved.append(out))
    selected = lambda *, marker: marker == census.BAND_MARKER
    assert census.run_if_selected({}, None, census.prior.REVISION, "workflow_run", selected) is None
    assert not census.run_if_selected({}, None, "1" * 40, "push", selected)["report_verified"]
    assert not census.run_if_selected({}, None, census.prior.REVISION, "push",
                                      lambda **kw: True)["report_verified"]
    assert not saved
    result = census.run_if_selected({}, None, census.prior.REVISION, "push", selected)
    assert result["report_verified"] and result["approvals"] == result["publications"] == 0
    assert calls == [census.profile_bands_and_columns]
    assert saved[0]["summary"]["scope"] == census.BAND_SCOPE


def test_band_receipt_does_not_certify_incomplete_profiles():
    base = {"scope": census.BAND_SCOPE, "report_verified": True,
            "originals_expected": 3, "originals_verified": 3, "profiles_completed": 3}
    assert census.band_review_complete(base)
    assert not census.band_review_complete({**base, "profiles_completed": 2})
    assert not census.band_review_complete({**base, "report_verified": False})
    assert not census.band_review_complete({**base, "originals_expected": 0,
                                            "originals_verified": 0, "profiles_completed": 0})
    assert not census.band_review_complete({"report_verified": True})
