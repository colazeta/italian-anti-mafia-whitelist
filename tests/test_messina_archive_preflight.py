from hashlib import sha256
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import messina_archive_preflight as check


class Table:
    bbox = (50, 0, 539, 100)

    def __init__(self, rows):
        self.data = rows
        self.rows = [SimpleNamespace(bbox=(50, n * 10, 539, (n + 1) * 10))
                     for n in range(len(rows))]

    def extract(self):
        return self.data


class Page:
    width = 650
    height = 750

    def __init__(self, tables=(), words=(), margin=""):
        self.tables = tables
        self.words = words
        self.margin = margin

    def find_tables(self):
        return self.tables

    def extract_words(self):
        return self.words

    def crop(self, box):
        return self

    def extract_text(self):
        return self.margin

    def close(self):
        pass


def test_landing_pins_distinguish_titles_from_filenames_and_dates():
    listed, applicant = (pin[0] for pin in check.PINS.values())
    html = (
        f'<a href="{listed}">Elenco Iscritti White List - tutte le sezioni al 27/11/2026</a>'
        f'<a href="{applicant}">ELENCO RICHIEDENTI ISCRIZIONE AL 27/11/2026</a>'
        f'<a href="{applicant}">richieste-iscrizione-white-list-27.11.2026.pdf</a>'
    ).encode()
    got = check.landing_profile(html)
    assert got["listed"] == {"exact_anchors": 1, "role_labels": 1,
                             "conflicting_labels": 0, "exact_date_labels": 1}
    assert got["applicant"] == {"exact_anchors": 2, "role_labels": 1,
                                "conflicting_labels": 0, "exact_date_labels": 1}
    conflicts = f'<a href="{listed}">Richiedenti iscrizione al 27/11/2026</a>'
    assert check.landing_profile(conflicts.encode())["listed"]["conflicting_labels"] == 1


def test_listed_count_flags_identity_markers_and_date_drift_without_values():
    data = ["private name", "private place", "", "00000000001", "12/11/2025", "12/11/2026", "SI", "II"]
    invalid = ["other private", "private place", "", "00000000001", "01/01/2026", "31/11/2026", "NOT REVIEWED", "2"]
    report = check.profile_pages([Page([Table([check._LISTED_HEADER, data, invalid])],
                                       margin="ULTIMO AGGIORNAMENTO 26/11/2026")], "listed")
    assert report["shaped_rows"] == 2 and report["repeated_identifier_values"] == 1
    assert report["invalid_listed_date_rows"] == report["invalid_section_rows"] == 1
    assert report["unrecognized_listed_marker_rows"] == 1
    assert report["listed_status_signal_counts"] == {"renewal_update_in_progress": 1}
    assert report["listed_margin_update_date_pages"] == {"2026-11-26": 1}
    assert all(value not in repr(report) for value in ("private", "00000000001", "NOT REVIEWED", "31/11"))


def test_applicant_equal_count_is_not_alignment_and_blank_is_not_malformed():
    applicant = ["private name", "private place", "", "", "II"]
    another = [*applicant[:3], "bad identifier", "II"]
    words = [{"text": "04/01/2025", "x0": 560, "top": 11, "bottom": 14},
             {"text": "31/11/2026", "x0": 560, "top": 15, "bottom": 18}]
    report = check.profile_pages([Page([Table([check._APPLICANT_HEADER, applicant, another])],
                                       words=words)], "applicant")
    assert report["date_tokens"] == report["shaped_rows"] == 2
    assert report["rows_with_exactly_one_date_token"] == 0
    assert report["invalid_date_tokens"] == 1
    assert report["blank_identifier_rows"] == report["malformed_identifier_rows"] == 1


def test_exact_digests_are_enforced_and_failure_detail_never_leaves_store(monkeypatch):
    raw = b"%PDF- private"
    digest, size = sha256(raw).hexdigest(), len(raw)
    monkeypatch.setattr(check, "PINS", {"listed": ("source.example", digest, size)})

    class Store:
        def read_digest_verified(self, key):
            if key == digest:
                return raw
            raise RuntimeError("PRIVATE SOURCE DETAIL")

    got = check.audit(Store(), scanner=lambda contents, role: {"right": contents == raw and role == "listed"})
    assert got["pdfs"]["listed"] == {"pdf_sha_verified": True, "profile": {"right": True}}
    assert not got["publication_eligible"] and got["rows_released"] == 0
    assert "PRIVATE SOURCE DETAIL" not in repr(got)
    monkeypatch.setattr(check, "PINS", {"listed": ("source.example", digest, size + 1)})
    bad = check.audit(Store(), scanner=lambda *_: pytest.fail("unverified bytes were parsed"))
    assert not bad["pdfs"]["listed"]["pdf_sha_verified"]


def test_date_overlap_is_only_a_candidate_and_not_nearest_row_guess():
    row = ["private name", "private place", "", "0123456789", "II"]
    table = Table([check._APPLICANT_HEADER, row])
    legend = Table([["Legenda", ""], ["A", "A descriptive label"]])
    base = {"text": "04/01/2025", "x0": 560, "top": 4, "bottom": 11}
    report = check.profile_pages([Page([table, legend], [base])], "applicant")
    assert report["rows_without_center_date"] == 1
    assert report["pages_with_single_unique_date_glyph_overlap"] == 1
    assert report["rows_with_exactly_one_date_token"] == 0
    assert report["malformed_identifier_shapes"] == {"digits_short": 1}
    assert report["other_tables_with_explicit_legend_shape"] == 1
    assert all(value not in repr(report) for value in ("private", "0123456789", "04/01/2025", "descriptive"))
    near = check.applicant_date_profile(Page(words=[dict(base, bottom=10)]), table, [1])
    invalid = check.applicant_date_profile(Page(words=[dict(base, text="31/02/2025")]), table, [1])
    double = check.applicant_date_profile(Page(words=[base, dict(base)]), table, [1])
    assert not any(got["pages_with_single_unique_date_glyph_overlap"] for got in (near, invalid, double))
    assert not check._explicit_legend([["Legend-ish", ""], ["A", "B"]])
    assert not check._explicit_legend([["Legenda", ""], ["A", "B", "C"]])


def test_identity_cell_geometry_needs_both_columns_and_full_bijection():
    def row(a, b):
        return SimpleNamespace(cells=[(20, *a[:1], 40, a[1]), (42, *b[:1], 60, b[1])])
    geom = [row((10, 20), (10, 20)), row((20, 30), (20, 30))]
    dates = [(14, 16, True), (24, 26, True)]
    hits = [[0, 1], [1]]
    key = "pages_with_single_ambiguous_band_supported_by_both_identity_cells"
    positive = check._identity_cell_date_profile(geom, [0, 1], dates, hits)
    assert positive[key] == 1 and positive["rows_with_identity_cell_and_row_band_agreement"] == 1
    assert check._identity_cell_date_profile(geom, [0, 1], [(14, 16, False), dates[1]], hits)[key] == 0
    assert check._identity_cell_date_profile(geom, [0, 1], [dates[0], dates[0]], hits)[key] == 0
    geom[1] = row((20, 30), (10, 30))
    assert check._identity_cell_date_profile(geom, [0, 1], dates, hits)[key] == 0
    geom[1].cells[1] = None
    assert check._identity_cell_date_profile(geom, [0, 1], dates, hits) == {
        "pages_with_unavailable_identity_cell_geometry": 1
    }


def test_ancillary_table_diagnostic_distinguishes_geometry_and_reviewable_shapes():
    main = (20, 30, 530, 500)
    box = (545, 30, 620, 500)
    dates = [["Data di presentazione dell’istanza"], ["01/10/2025"], ["02/10/2025"]]
    report = check._other_applicant_table(dates, box, main)
    assert report["ancillary_tables_date_column_candidate"] == 1
    assert report["ancillary_rows_with_standalone_date"] == 2
    assert "01/10/2025" not in repr(report)
    assert check._other_applicant_table(dates, (10, 30, 40, 500), main)["ancillary_tables_date_column_candidate"] == 0
    assert check._other_applicant_table([*dates, ["Private field"]], box, main)["ancillary_tables_date_column_candidate"] == 0
    legend = [["Sezione I", "sector one"], ["II", "sector two"], ["III", "sector three"]]
    assert check._other_applicant_table(legend, box, main)["ancillary_tables_section_key_candidate"] == 1
    assert check._other_applicant_table([*legend, ["II", "another"]], box, main)["ancillary_tables_section_key_candidate"] == 0
    assert check._other_applicant_table([*legend, ["IV", "00000000001"]], box, main)["ancillary_tables_section_key_candidate"] == 0


def test_ancillary_identity_checks_exact_membership_and_independent_geometry_without_values():
    unique, missing, multiple, paired = "00000000001", "00000000002", "00000000003", "00000000004"
    main_id_cell = (400, 10, 500, 20)
    main = {unique: [(0, True, main_id_cell)],
            multiple: [(0, False, main_id_cell)],
            paired: [(0, False, main_id_cell)]}
    got = check._ancillary_identity_summary([
        (0, [unique], (410, 11, 483, 19)),
        (0, [unique], (480, 20, 511, 30)),  # contact alone is not overlap
        (1, [unique], (410, 11, 483, 19)),
        (0, [missing], (410, 11, 483, 19)),
        (0, [multiple], (410, 11, 483, 19)),
        (0, [paired, "private text"], (410, 11, 483, 19)),
    ], main)
    assert got["ancillary_identifier_only_rows"] == 5
    assert got["ancillary_identifier_rows_all_tokens_in_main"] == 5
    assert got["ancillary_identifier_rows_any_token_missing_from_main"] == 1
    assert got["ancillary_identifier_only_rows_unique_single_id_main_match"] == 3
    assert got["ancillary_identifier_only_rows_unique_match_same_page"] == 2
    assert got["ancillary_identifier_only_rows_unique_match_overlaps_main_id_cell"] == 1
    assert all(value not in repr(got) for value in (unique, missing, paired, "private text"))


def test_ancillary_identity_comparison_is_document_wide_but_geometry_is_not():
    identifier = "00000000001"
    main = Table([check._APPLICANT_HEADER, ["Name", "Place", "", identifier, "II"]])
    main.rows[1].cells = [None, None, None, (400, 10, 500, 20), None]
    ancillary = Table([[identifier]])
    ancillary.rows[0].bbox = (400, 10, 500, 20)
    got = check.profile_pages([Page([main, ancillary]), Page([ancillary])], "applicant")
    assert got["ancillary_identifier_rows_all_tokens_in_main"] == 2
    assert got["ancillary_identifier_only_rows_unique_single_id_main_match"] == 2
    assert got["ancillary_identifier_only_rows_unique_match_same_page"] == 1
    assert got["ancillary_identifier_only_rows_unique_match_overlaps_main_id_cell"] == 1
    assert identifier not in repr(got)
