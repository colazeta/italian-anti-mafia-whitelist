"""Bounded candidate readback and privacy regression; no real source rows."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from white_list_archive.acquisition import late_november_pdf_preflight as qa


class FakePage:
    width = 600
    height = 800

    def __init__(self, rows, text=""):
        self.rows = rows
        self.text = text

    def crop(self, _rect):
        return self

    def extract_text(self):
        return self.text

    def find_tables(self):
        return [self]

    def extract(self):
        return self.rows

    def close(self):
        pass


def test_seven_cell_shapes_never_stitch_or_emit_values():
    private = "PRIVATE PERSON"
    rows = [
        ["Ragione Sociale", "Sede", "", "Codice Fiscale", "Data", "Data", ""],
        [private, "", "", "RSSMRA85M01H501Z", "", "", ""],
        ["", "", "", "", "continuation", "", ""],
        [""] * 7,
    ]
    report = qa.profile_pages([FakePage(rows, "Elenco imprese iscritte aggiornato al 26/11/2026")],
                              "perugia", "listed")
    assert report["counts"]["physical_rows"] == 4
    assert report["counts"]["labelled_candidate_date_clue_pages"] == 1
    assert report["positional_clues_not_logical_rows"]["seven_cell_exact_header"] == 1
    assert report["positional_clues_not_logical_rows"]["nonheader_blank_first_cell"] == 1
    assert report["logical_record_census_approved"] is False
    assert report["official_edition_date_approved"] is False
    assert private not in json.dumps(report)
    assert "RSSMRA85M01H501Z" not in json.dumps(report)
    assert "continuation" not in json.dumps(report)


def test_date_without_label_and_number_only_remain_clues():
    report = qa.profile_pages([FakePage([["1", ""], ["2", "PRIVATE"]], "24/11/2026")],
                              "reggio-calabria", "listed")
    assert report["counts"]["candidate_date_margin_clue_pages"] == 1
    assert report["counts"]["labelled_candidate_date_clue_pages"] == 0
    assert report["positional_clues_not_logical_rows"]["numeric_only_rows"] == 1
    assert report["positional_clues_not_logical_rows"]["numeric_with_other_cells_rows"] == 1
    assert "PRIVATE" not in json.dumps(report)


def test_finite_pairs_and_mismatch_never_approve(monkeypatch):
    objects = {}
    pins = {}
    for authority in qa.PINS:
        pair = []
        for population in ("listed", "applicant"):
            raw = (authority + population).encode()
            digest = sha256(raw).hexdigest()
            objects[digest] = raw
            pair.append((population, digest, len(raw)))
        pins[authority] = tuple(pair)
    monkeypatch.setattr(qa, "PINS", pins)
    corrupt = pins["perugia"][0][1]
    class Store:
        def read_digest_verified(self, digest):
            return b"WRONG" if digest == corrupt else objects[digest]
    report = qa.audit(Store(), scanner=lambda *_: {"logical_record_census_approved": False})
    assert report["originals_expected"] == 6
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 5
    assert report["privacy_approved"] is report["public_release_eligible"] is False
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "WRONG" not in json.dumps(report)


def test_source_exceptions_redacted_and_bounds(monkeypatch):
    class Store:
        def read_digest_verified(self, _):
            raise RuntimeError("PRIVATE SOURCE VALUE")
    report = qa.audit(Store())
    assert report["originals_sha_verified"] == 0
    assert "PRIVATE SOURCE VALUE" not in json.dumps(report)
    with pytest.raises(ValueError):
        qa.scan_pdf(b"not PDF", "perugia", "listed")
    with pytest.raises(ValueError):
        qa.profile_pages([FakePage([])], "perugia", "listed")


def test_existing_worker_only():
    workflow = (Path(__file__).resolve().parents[1] /
                ".github/workflows/transform-reviewed-captures.yml").read_text()
    block = workflow.split("- name: Audit finite late-November Perugia Reggio Savona PDFs (source only)", 1)[1].split("- name:", 1)[0]
    assert "matrix.shard == 2 && !cancelled()" in block
    assert "continue-on-error: true" in block
    assert "python -m white_list_archive.acquisition.late_november_pdf_preflight" in block


def test_alessandria_current_independent_census_and_redaction():
    rows = [["PRIVATE BUSINESS", "", "", "12345678901", "30/11/2026", "30/11/2027", ""],
            ["SEZIONE 1", "", "", "", "", "", ""]]
    result = qa.alessandria_physical_profile(
        [FakePage(rows, "White List 30 novembre 2026")], "listed")
    assert result["counts"]["physical_rows"] == 2
    assert result["counts"]["identity_bearing_rows"] == 1
    assert result["counts"]["labelled_header_date_clue_pages"] == 1
    assert len(result["all_physical_rows_sha256"]) == 64
    assert "PRIVATE BUSINESS" not in json.dumps(result)
    assert "12345678901" not in json.dumps(result)


def test_alessandria_exact_pair_review_never_approves_and_isolates_bad_input():
    originals = {p: ("%PDF-" + p).encode() for p in ("listed", "applicant")}
    pins = tuple((p, sha256(raw).hexdigest(), len(raw)) for p, raw in originals.items())
    blobs = {sha256(raw).hexdigest(): raw for raw in originals.values()}
    class Store:
        def read_digest_verified(self, digest):
            return blobs[digest]
    result = qa.audit_alessandria_current(
        Store(), pins=pins, scanner=lambda *_: {"candidate_contract_passed": True})
    assert result["originals_sha_verified"] == result["candidate_contracts_passed"] == 2
    assert not result["source_edition_approved"] and not result["privacy_approved"]
    assert not result["public_release_eligible"]
    bad = (pins[0], (pins[1][0], pins[1][1], pins[1][2] + 1))
    result = qa.audit_alessandria_current(
        Store(), pins=bad, scanner=lambda *_: {"candidate_contract_passed": True})
    assert result["originals_sha_verified"] == result["candidate_contracts_passed"] == 1
    with pytest.raises(ValueError):
        qa.audit_alessandria_current(Store(), pins=pins[:1])


def test_alessandria_unresolved_nonidentity_rows_are_not_silently_removed():
    rows = [
        ["PRIVATE ENTITY", "", "", "", "30/11/2026", "30/11/2027", ""],
        [""] * 7,
        ["Ragione Sociale", "", "", "Codice Fiscale", "", "", ""],
        ["SEZIONE 1", "", "", "", "", "", ""],
    ]
    report = qa.alessandria_physical_profile([FakePage(rows)], "listed")
    counts = report["counts"]
    assert counts["physical_rows"] == 4
    assert counts["unresolved_nonidentity_rows"] == 1
    assert counts["identity_bearing_rows"] == 0
    assert counts["blank_rows"] == counts["column_heading_shape_rows"] == counts["section_heading_shape_rows"] == 1
    assert "PRIVATE ENTITY" not in json.dumps(report)


def test_alessandria_incomplete_date_donor_must_preserve_known_component():
    def row(listing, expiry):
        return ["PRIVATE BUSINESS", "", "", "12345678901", listing, expiry, ""]
    report = qa._alessandria_date_pair_review([
        row("01/11/2026", "01/11/2027"),
        row("01/11/2026", "invalid"),
        row("02/11/2026", "invalid"),
        row("invalid", "invalid"),
    ])
    assert report["incomplete_rows"] == 3
    assert report["compatible_unique_donor_rows"] == 1
    assert report["contradictory_unique_donor_rows"] == 1
    assert report["no_unique_donor_rows"] == 1
    assert "PRIVATE" not in json.dumps(report)
    assert "12345678901" not in json.dumps(report)


def test_alessandria_residual_census_does_not_assign_or_discard_rows():
    rows = [
        ["PRIVATE ENTITY", "", "", "", "30/11/2026", "", ""],
        ["", "", "", "12345678901", "", "", ""],
        ["", "PRIVATE CONTINUATION", "", "", "", "", ""],
    ]
    report = qa.alessandria_physical_profile([FakePage(rows)], "listed")
    assert report["counts"]["unresolved_nonidentity_rows"] == 3
    assert report["residual_shapes_not_dispositions"] == {
        "date_field_year_present": 1,
        "identifier_field_present_without_date_year": 1,
        "other_nonidentity_fields_only": 1,
    }
    assert report["residual_positions"] == {"table_leading": 1, "within_table": 2}
    assert "PRIVATE" not in json.dumps(report)
    assert "12345678901" not in json.dumps(report)


def test_alessandria_residual_continuity_separates_header_and_other_evidence():
    title = ("White List aggiornata al 28 ottobre 2026", "", "")
    new_title = ("White List aggiornata al 30 novembre 2026", "", "")
    header = ("Intestazione amministrativa", "", "")
    prior_other = ("PRIVATE PRIOR RECORD", "", "")
    unknown = ("PRIVATE CURRENT RECORD", "", "")
    result = qa._alessandria_residual_continuity(
        [header, new_title, prior_other, unknown,
         ("White List diversa aggiornata al 30 novembre 2026", "", "")],
        [header, prior_other], [header, title])
    assert result == {"exact_reviewed_header_tuple": 1,
                      "reviewed_title_template_date_only_change": 1,
                      "exact_prior_other_residual_tuple": 1, "not_matched": 2}
    assert "PRIVATE" not in json.dumps(result)


def test_alessandria_private_collectors_not_emitted():
    rows = [["PRIVATE HEADER", "", "", "", "", "", ""],
            ["Ragione Sociale", "", "", "Codice Fiscale", "", "", ""],
            ["PRIVATE RESIDUAL", "", "", "", "", "", ""]]
    residuals, prefix = [], []
    report = qa.alessandria_physical_profile(
        [FakePage(rows)], "listed", private_residuals=residuals, private_prefix=prefix)
    assert len(prefix) == 3 and len(residuals) == 2
    assert "PRIVATE" not in json.dumps(report)


def test_alessandria_continuity_failure_redacts_and_never_approves():
    class Store:
        def read_digest_verified(self, _):
            raise RuntimeError("PRIVATE SOURCE VALUE")
    result = qa.audit_alessandria_residual_continuity(Store())
    assert result["originals_verified"] == result["comparisons_completed"] == 0
    assert result["source_edition_approved"] is result["privacy_approved"] is False
    assert "PRIVATE" not in json.dumps(result)


def test_genova_date_clue_does_not_inherit_the_historical_parser():
    rows = [["PRIVATE COMPANY", "12345678901"]]
    report = qa.profile_pages(
        [FakePage(rows, "Prefettura di Genova\nElenco imprese iscritte aggiornato al 03-12-26"),
         FakePage(rows, "03/12/2026"), FakePage(rows, "Elenco imprese iscritte al 13/12/2026")],
        "genova", "listed",
    )
    counts = report["counts"]
    assert counts["authority_header_clue_pages"] == 1
    assert counts["candidate_date_margin_clue_pages"] == 2
    assert counts["labelled_candidate_date_clue_pages"] == 1
    assert counts["physical_rows"] == 3
    assert report["logical_record_census_approved"] is report["official_edition_date_approved"] is False
    assert "PRIVATE COMPANY" not in json.dumps(report)


def test_genova_checks_pinned_pair_bytes_and_redacts_independent_failure(monkeypatch):
    objects = {population: ("%PDF-" + population).encode() for population in ("listed", "applicant")}
    pins = tuple((population, sha256(raw).hexdigest(), len(raw)) for population, raw in objects.items())
    monkeypatch.setattr(qa, "GENOVA_PINS", pins)
    calls = []

    class Store:
        def read_digest_verified(self, digest):
            if digest == pins[0][1]:
                raise RuntimeError("PRIVATE STORAGE DETAIL")
            assert digest == pins[1][1]
            return objects["applicant"]

    def scan(raw, authority, population):
        calls.append((authority, population))
        assert raw == objects["applicant"]
        return {"counts": {"physical_rows": 1}}

    monkeypatch.setattr(qa, "scan_pdf", scan)
    report = qa.audit_genova(Store())
    assert calls == [("genova", "applicant")]
    assert report["originals_expected"] == 2
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert report["privacy_approved"] is report["public_release_eligible"] is False
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE STORAGE DETAIL" not in json.dumps(report)



def test_genova_residual_clues_partition_without_stitching_or_values():
    rows = [
        ["PRIVATE FIRM", "12345678901", "", "", "", "", ""],
        ["Legenda Sez. I - Test Sez. II - Test", "", "", "", "", "", ""],
        ["Pagina 3 di 21", "", "", "", "", "", ""],
        ["", "11/12/2026", "", "", "", "", ""],
        ["PRIVATE APPLICANT", "Sez. IX", "", "", "", "", ""],
        ["PRIVATE RESIDUAL", "", "", "", "", "", ""],
        ["PRIVATE RESIDUAL", "unknown", "", "", "", "", ""],
        [""] * 7,
    ]
    report = qa.profile_pages([FakePage(rows)], "genova", "applicant")
    actual = report["genova_unanchored_shape_clues_not_record_dispositions"]
    assert actual == {
        "section_legend_clue": 1, "page_marker_clue": 1,
        "field_clue_blank_first_cell": 1, "field_clue_nonblank_first_cell": 1,
        "unclassified_single_cell": 1, "unclassified_multicell": 1,
    }
    assert sum(actual.values()) == report["row_shape_clues"]["unanchored_nonheader_nonblank_rows"]
    assert report["counts"]["physical_rows"] == 8
    assert report["logical_record_census_approved"] is False
    output = json.dumps(report)
    for private in ("PRIVATE", "12345678901", "11/12/2026", "Pagina 3 di 21"):
        assert private not in output


@pytest.mark.parametrize(("next_date", "shift", "gap", "category"), [
    ("01/12/2026", 0, 0, "one_compatible_neighbour_clue"),
    ("", 0, 0, "competing_compatible_neighbour_clues"),
    ("01/12/2026", 2, 0, "no_compatible_neighbour"),
    ("01/12/2026", 0, 2, "no_compatible_neighbour"),
])
def test_genova_geometry_is_conservative_and_emits_only_counts(next_date, shift, gap, category):
    from types import SimpleNamespace
    rows = [
        ["PRIVATE ANCHOR", "12345678901", ""],
        ["", "", "03/12/2026"],
        ["PRIVATE OTHER", "12345678902", next_date],
    ]
    coordinates = [
        [(10*col + (shift if i == 1 else 0), (10+gap)*i,
          10*(col+1) + (shift if i == 1 else 0), (10+gap)*i+10) for col in range(3)]
        for i in range(3)
    ]
    class TablePage(FakePage):
        def find_tables(self):
            return [SimpleNamespace(rows=[SimpleNamespace(cells=r) for r in coordinates],
                                    extract=lambda: self.rows)]
    report = qa.profile_pages([TablePage(rows)], "genova", "applicant")
    assert report["genova_same_table_geometry_clues_not_record_dispositions"] == {category: 1}
    encoded = json.dumps(report)
    for value in ("PRIVATE", "12345678901", "12345678902", "03/12/2026"):
        assert value not in encoded
    assert report["logical_record_census_approved"] is False


def test_genova_geometry_missing_does_not_infer_alternative():
    result = qa.profile_pages([FakePage([["", "Sez. VI"], ["PRIVATE", "03/12/2026"]])],
                              "genova", "listed")
    assert result["genova_same_table_geometry_clues_not_record_dispositions"] == {
        "geometry_unavailable": 1, "no_eligible_blank_first_field_clue": 1,
    }


@pytest.mark.parametrize("applicant_date_text,expected", [
    ("Elenco richiedenti aggiornato al 24/11/2026", True),
    ("richiedenti-del-24-nov-2026.pdf", False),
    ("Elenco richiedenti aggiornato al 23/11/2026", False),
])
def test_reggio_landing_checks_exact_roles_without_edition_approval(
        monkeypatch, applicant_date_text, expected):
    targets = qa._REGGIO_TARGETS
    landing = (
        '<p>Ultimo aggiornamento del 24/11/2026</p>'
        f'<a href="{targets["listed"]}">Elenco iscritti al 24/11/2026</a>'
        f'<a href="{targets["applicant"]}">{applicant_date_text}</a>'
        '<p>PRIVATE SOURCE TEXT</p>'
    ).encode()
    listed, applicant = b"%PDF-LISTED", b"%PDF-APPLICANT"
    digest = lambda raw: sha256(raw).hexdigest()
    monkeypatch.setattr(qa, "REGGIO_LANDING", (qa.REGGIO_LANDING[0], digest(landing), len(landing)))
    monkeypatch.setitem(qa.PINS, "reggio-calabria", (
        ("listed", digest(listed), len(listed)), ("applicant", digest(applicant), len(applicant))))
    blobs = {digest(raw): raw for raw in (listed, applicant, landing)}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    report = qa.audit_reggio_landing(Store())
    assert report["exact_pairs_linked"] == 1
    assert report["both_roles_explicitly_date_labelled"] is expected
    assert not report["official_edition_date_approved"]
    assert not report["public_release_eligible"]
    assert "PRIVATE SOURCE TEXT" not in json.dumps(report)
    del blobs[digest(applicant)]
    report = qa.audit_reggio_landing(Store())
    assert report["attachment_readbacks_verified"] == 1
    assert not report["both_roles_explicitly_date_labelled"]


class _SavonaMargin:
    def __init__(self, text):
        self.text = text

    def extract_text(self):
        return self.text


class _SavonaPage:
    width = 800
    height = 600

    def __init__(self, header, footer):
        self.header, self.footer = header, footer

    def crop(self, box):
        return _SavonaMargin(self.header if box[1] == 0 else self.footer)

    def close(self):
        pass


def test_savona_requires_an_explicit_unanimous_label_and_own_title():
    listed = "Prefettura di Savona\nELENCO DITTE ISCRITTE NELLA WHITE LIST"
    footer = "Aggiornato a lunedì 16 novembre 2026\nPagina 1 di 2"
    profile = qa.savona_margin_pages([_SavonaPage(listed, footer), _SavonaPage(listed, footer)], "listed")
    assert profile["unanimous_printed_update_date"] == "2026-11-16"
    assert profile["labelled_dates"] == {"2026-11-16": 2}
    assert profile["binding_or_date_approved"] is False
    assert qa.savona_margin_pages([_SavonaPage(listed, footer)], "applicant")["unanimous_printed_update_date"] is None
    assert qa.savona_margin_pages([_SavonaPage(listed, footer), _SavonaPage(listed, "16/11/2026")], "listed")["unanimous_printed_update_date"] is None


def test_savona_date_conflicts_invalid_weekday_and_unresolved_shapes_are_distinct():
    applicant = "Prefettura di Savona\nElenco delle ditte che hanno richiesto l'iscrizione"
    profile = qa.savona_margin_pages([
        _SavonaPage(applicant, "Aggiornato a lunedì 30 novembre 2026\nAggiornato al 27 novembre 2026"),
        _SavonaPage(applicant, "Aggiornato a giovedì 30 novembre 2026\nAggiornato al 30/11/26"),
    ], "applicant")
    assert profile["first_page_title_and_authority_match"] is True
    assert profile["labelled_dates"] == {"2026-11-27": 1, "2026-11-30": 1}
    assert profile["margin_counts"]["contradictory_update_pages"] == 1
    assert profile["margin_counts"]["invalid_labelled_date_lines"] == 1
    assert profile["margin_counts"]["unresolved_update_label_lines"] == 1
    assert profile["unanimous_printed_update_date"] is None


def test_savona_four_exact_pins_fail_closed_without_verified_archive():
    class Unavailable:
        def read_digest_verified(self, digest):
            return b"not original data"

    receipt = qa.audit_savona_printed_dates(Unavailable())
    assert receipt["originals_expected"] == 4
    assert receipt["originals_sha_verified"] == receipt["margin_profiles_completed"] == 0
    assert receipt["public_release_eligible"] is False
    assert [pair["robot_revision"] for pair in receipt["pairs"]] == [qa.ROBOT_REVISION, qa.SAVONA_SECOND_REVISION]
    assert [result["original_sha256"] for pair in receipt["pairs"] for result in pair["results"]] == [
        pin[1] for pin in (*qa.PINS["savona"], *qa.SAVONA_SECOND_PINS)
    ]


def test_savona_landing_requires_exact_variant_and_both_roles():
    from hashlib import sha256

    def pin(raw):
        return sha256(raw).hexdigest(), len(raw)

    listed, applicant = b"example listed", b"example applicant"
    pins = (("listed", *pin(listed)), ("applicant", *pin(applicant)))
    root = "/sites/default/files/0/2026-11/"
    good = (
        f'<a href="{root}whitelist-485.pdf">Elenco imprese iscritte</a>'
        f'<a href="{root}richieste-485.pdf">Elenco richiedenti iscrizione</a>'
    ).encode()
    swapped = good.replace(b"whitelist-485", b"temporary").replace(
        b"richieste-485", b"whitelist-485").replace(b"temporary", b"richieste-485")
    other_variant = good.replace(b"485", b"501")
    pdf_only_labels = good.replace(b"Elenco imprese iscritte", b"whitelist-485.pdf").replace(
        b"Elenco richiedenti iscrizione", b"richieste-485.pdf")

    class Store:
        def read_digest_verified(self, key):
            return {pin(v)[0]: v for v in (listed, applicant, good, swapped, other_variant, pdf_only_labels)}[key]

    variants = [("fixture", "485", "2026-11-30", *pin(h), pins)
                for h in (good, swapped, other_variant, pdf_only_labels)]
    receipt = qa.audit_savona_landings(Store(), variants)
    assert [p["strict_role_links"] for p in receipt["pairs"]] == [True, False, False, False]
    assert receipt["strict_role_pairs"] == 1
    assert receipt["pairs"][0]["provenance"]["results"][0]["results"][0]["explicit_candidate_date_label_matches"] == 0
    assert receipt["source_edition_approved"] is receipt["public_release_eligible"] is False


def test_savona_485_candidate_uses_local_header_and_keeps_outcomes_disjoint():
    class Table:
        def extract(self):
            return [
                ["Prefettura di Savona", "", "", ""],
                ["N.", "Ragione sociale", "Cod. fiscale / Partita IVA", "Esito"],
                ["1", "Fixture A", "11111111111", "Nulla Osta"],
                ["2", "Fixture B", "11111111111", "Nulla Osta scaduto"],
                ["4", "Fixture C", "synthetic outside shape", "Rinnovo scaduto"],
                ["4", "Fixture D", "", "Unknown private fixture text"],
                ["", "Fixture residual", "", "Rinnovo"],
                ["5", "Fixture width", "11111111111"],
                ["", "", "", ""],
            ]

    class Page(_SavonaPage):
        def find_tables(self):
            return [Table()]

    value = qa.savona_logical_candidate_pages([Page("", "")], "listed")
    assert value["counts"]["physical_rows"] == 9
    assert value["counts"]["ordinal_name_candidate_rows"] == 4
    assert value["counts"]["unresolved_ordinal_or_name_rows"] == 1
    assert value["counts"]["unresolved_width_rows"] == 1
    assert value["counts"]["id_blank_candidates"] == value["counts"]["id_other_candidates"] == 1
    assert value["candidate_ordinal_gaps"] == value["candidate_ordinal_duplicates"] == 1
    assert value["repeated_nonblank_identifier_occurrences"] == 1
    assert value["explicit_listed_outcome_wording_counts"] == {
        "nulla_osta": 1, "nulla_osta_scaduto": 1, "rinnovo_scaduto": 1, "other": 1,
    }
    assert not value["logical_record_count_approved"]
    assert "Fixture" not in repr(value) and "11111111111" not in repr(value)


def test_savona_485_never_inherits_a_header_on_the_next_table_or_page():
    header = ["N.", "Ragione sociale", "Cod. fiscale / Partita IVA", "Note"]
    payload = ["1", "Example", "22222222222", "Unknown private fixture text"]

    class Table:
        def __init__(self, rows):
            self.rows = rows

        def extract(self):
            return self.rows

    class Page(_SavonaPage):
        def __init__(self, *tables):
            self.tables = tables

        def find_tables(self):
            return [Table(rows) for rows in self.tables]

    p = qa.savona_logical_candidate_pages([
        Page([header, payload], [payload]),
        Page([payload], [header, header, payload]),
    ], "applicant")
    assert p["counts"]["tables_with_one_exact_header"] == 1
    assert p["counts"]["tables_without_one_exact_header"] == 3
    assert p["counts"]["ordinal_name_candidate_rows"] == 1
    assert p["counts"]["unresolved_without_unique_header"] == 3
    assert p["explicit_listed_outcome_wording_counts"] == {}


def test_savona_485_reviews_identifier_shapes_duplicates_and_expiry_without_raw_values():
    class Table:
        def extract(self):
            return [
                ["N.", "Ragione sociale", "Cod. fiscale / Partita IVA", "Scadenza prima iscrizione",
                 "Fine rinnovo", "Esito"],
                ["1", "Fixture Alpha", "11111111111", "29/11/2026", "", "Nulla osta scaduto"],
                ["2", "fixture ALPHA", "11111111111", "29/11/2026", "01/12/2026", "Rinnovo"],
                ["3", "Fixture Beta", "CHE-000.000.000", "30/11/2026", "31/11/2026", "In fase di rinnovo"],
                ["4", "Fixture Gamma", "ABCDEF00A00A000A / IT 11111111111", "30/11/26", "",
                 "Unmapped private wording"],
            ]

    class Page(_SavonaPage):
        def find_tables(self):
            return [Table()]

    value = qa.savona_logical_candidate_pages([Page("", "")], "listed")
    assert value["identifier_shape_counts"] == {
        "eleven_digits": 2, "swiss_identifier_shape": 1, "tax_code_and_vat_shape": 1,
    }
    assert value["repeated_identifier_name_comparison"] == {"same": 1}
    assert value["repeated_identifier_listed_outcome_comparison"] == {"different": 1}
    assert value["repeated_identifier_listed_expiry_comparison"] == {"different": 1}
    assert value["listed_expiry_header_table_counts"] == {"first_inscription_end": 1, "renewal_expiry": 1}
    first = value["listed_expiry_relation_by_explicit_outcome"]["first_inscription_end"]
    renew = value["listed_expiry_relation_by_explicit_outcome"]["renewal_expiry"]
    assert first == {"nulla_osta_scaduto": {"before": 1}, "rinnovo": {"before": 1},
                     "in_fase_di_rinnovo": {"on": 1}, "other": {"unparsed": 1}}
    assert renew == {"nulla_osta_scaduto": {"blank": 1}, "rinnovo": {"after": 1},
                     "in_fase_di_rinnovo": {"unparsed": 1}, "other": {"blank": 1}}
    for raw in ("Fixture", "11111111111", "CHE-000", "29/11/2026", "Unmapped private"):
        assert raw not in repr(value)
    assert not value["identifier_privacy_approved"] and not value["status_approved"]


def test_savona_485_never_treats_an_inscription_start_or_ambiguous_expiry_as_expiry():
    assert qa._savona_expiry_slots(
        ["Data prima iscrizione", "Scadenza", "Fine rinnovo", "Scadenza rinnovo"], {},
    ) == {}
    assert qa._savona_identifier_shape("ABCDEF00A00A000A") == "personal_tax_code_shape"
    assert qa._savona_identifier_shape("000-000-00000") == "grouped_eleven_digits"
    assert qa._savona_identifier_shape("other private fixture") == "unclassified"


def test_savona_485_duplicate_expiry_comparison_needs_matching_resolved_headers():
    assert qa._savona_compare_expiries(("29/11/2026", ""), ("29/11/2026", None)) == "not_comparable"
    assert qa._savona_compare_expiries(("29/11/2026", ""), ("29.11.2026", "")) == "same"
    assert qa._savona_compare_expiries(("29/11/2026", None), ("30/11/2026", None)) == "different"
    assert qa._savona_compare_expiries(("29/11/2026", ""), ("31/11/2026", "")) == "not_comparable"
    assert qa._savona_compare_expiries(("", ""), (None, None)) == "not_comparable"


def test_savona_485_continuity_preserves_ambiguity_and_exposes_only_counts():
    previous = {
        "11111111111": qa.Counter({"same fixture": 1, "other fixture": 1}),
        "22222222222": qa.Counter({"same fixture": 1, "changed identifier fixture": 1}),
        "": qa.Counter({"no id fixture": 1}),
    }
    current = {
        "11111111111": qa.Counter({"same fixture": 1, "changed identifier fixture": 1, "no id fixture": 1}),
        "33333333333": qa.Counter({"new fixture": 2}),
        "": qa.Counter({"blank fixture": 2}),
        "44444444444": qa.Counter({"irrelevant fixture": 1}),
    }
    report = qa._savona_repeated_id_continuity(previous, current)
    assert report == {
        "current_repeated_identifier_groups": 2,
        "group_evidence": {"prior_id_has_multiple_names": 1, "prior_id_has_other_names": 1,
                           "same_id_absent": 1, "same_id_seen": 1},
        "current_distinct_name_evidence": {"same_id_and_name_also_other_id": 1,
                                           "name_only_with_other_nonblank_ids": 1,
                                           "name_only_without_identifier": 1, "name_not_seen": 1},
    }
    assert "fixture" not in repr(report) and "11111111111" not in repr(report)


def test_savona_485_continuity_does_not_read_prior_if_current_pin_is_unavailable():
    class Unavailable:
        def __init__(self):
            self.reads = []

        def read_digest_verified(self, key):
            self.reads.append(key)
            raise RuntimeError("private fixture secret")

    store = Unavailable()
    current, continuity = qa.audit_savona_485_candidate_census(store)
    assert store.reads == [pin[1] for pin in qa.SAVONA_SECOND_PINS]
    assert current["originals_sha_verified"] == 0
    assert continuity["scope"] == qa.SAVONA_CONTINUITY_SCOPE
    assert not continuity["previous_source_bytes_verified"] and not continuity["continuity_completed"]
    assert continuity["review_code"] == "current_listed_pair_comparison_not_applicable"
    assert "private fixture" not in repr((current, continuity))


def test_savona_485_continuity_ignores_no_unresolved_table_payload():
    assert qa._savona_complete_candidate_scan({"counts": {"ordinal_name_candidate_rows": 2}})
    assert not qa._savona_complete_candidate_scan({
        "counts": {"ordinal_name_candidate_rows": 2, "unresolved_ordinal_or_name_rows": 1},
    })
    assert not qa._savona_complete_candidate_scan({
        "counts": {"ordinal_name_candidate_rows": 2}, "candidate_ordinal_gaps": 1,
    })


def test_alessandria_december_compares_only_one_date_in_reviewed_title_envelope():
    header = ["Ragione sociale", "Codice fiscale", "Data della domanda"]
    october = [["White List 28 ottobre 2026", ""], header]
    december = [["White List 4 dicembre 2026", ""], header]
    result = qa._alessandria_december_title_evidence(october, december, "applicant")
    assert result["single_printed_title_matches_reviewed_template"] and result["date_clue_only"]

    wrong_title = [["Non White List 04/12/2026", ""], header]
    note_in_record = [["Riga di prova 4 dicembre 2026", ""], header]
    duplicated = [["White List 4 dicembre 2026", "04/12/2026"], header]
    for wrong in (wrong_title, note_in_record, duplicated, december[:-1]):
        report = qa._alessandria_december_title_evidence(october, wrong, "applicant")
        assert not report["single_printed_title_matches_reviewed_template"]
        assert "Riga" not in repr(report) and "04/12" not in repr(report)


def test_alessandria_december_exact_two_pins_fail_closed_independently():
    class Unavailable:
        def __init__(self):
            self.reads = []

        def read_digest_verified(self, key):
            self.reads.append(key)
            raise RuntimeError("private fixture secret")

    store = Unavailable()
    report = qa.audit_alessandria_december(store)
    assert store.reads == [
        "facdea91811faa206932a2dc083f98f40a4e64b71f253ebc57242c457722fc8f",
        "49025d59acc38a0a70f45a636ed655d3448e0779be2106d78a7917d62048cc57",
    ]
    assert report["originals_expected"] == 2 and report["originals_sha_verified"] == 0
    assert report["scope"] == qa.ALESSANDRIA_DECEMBER_SCOPE
    assert not report["privacy_approved"] and not report["official_edition_date_approved"]
    assert report["public_promotions"] == 0 and "private fixture" not in repr(report)


def test_alessandria_margin_printed_dates_compare_as_templates_only_outside_table():
    class Page:
        width, height = 800, 600

        def __init__(self, lines, table_top):
            self.lines, self.table_top = lines, table_top

        def find_tables(self):
            if self.table_top is None:
                return []
            return [type("Table", (), {"bbox": (20, self.table_top, 780, 400)})()]

        def crop(self, box):
            assert box == (0, 0, 800, 150)
            return self

        def extract_text_lines(self, *, return_chars):
            assert not return_chars
            return [{"text": line, "top": top, "bottom": bottom} for line, top, bottom in self.lines]

    october = Page([("White List aggiornata al 28 ottobre 2026", 20, 33)], 67)
    new_text = "White List aggiornata al 4 dicembre 2026"
    old = qa._alessandria_first_page_margin_clues(october, qa._OCTOBER_DATE)
    exact = qa._alessandria_first_page_margin_clues(
        Page([(new_text, 20, 33), ("entry 4 dicembre 2026", 90, 110)], 67),
        qa._ALESSANDRIA_DECEMBER_DATE,
    )
    good = qa._alessandria_compare_margin_clues(old, exact)
    assert good["single_template_match_strictly_outside_table"]
    assert good["december"] == {"label_counts": {"explicit_update": 1},
                               "placement_counts": {"strictly_above_first_table": 1}}
    for page in [Page([(new_text, 63, 76)], 67), Page([(new_text, 20, 33)], None),
                 Page([(new_text, 20, 33), (new_text, 40, 55)], 67),
                 Page([("Different White List aggiornata al 4 dicembre 2026", 20, 33)], 67)]:
        reject = qa._alessandria_first_page_margin_clues(page, qa._ALESSANDRIA_DECEMBER_DATE)
        r = qa._alessandria_compare_margin_clues(old, reject)
        assert not r["single_template_match_strictly_outside_table"]
        assert "Different" not in repr(r) and "dicembre" not in repr(r)


@pytest.mark.parametrize("role,width,index", [("listed", 7, 3), ("applicant", 6, 2)])
def test_alessandria_update_inside_grid_but_before_heading_and_identity(role, width, index):
    from types import SimpleNamespace
    heading, identity = [""] * width, [""] * width
    heading[0], heading[index] = "Denominazione", "P. IVA"
    identity[0], identity[index] = "Synthetic private text", "00123456789"

    class Page:
        width, height = 800, 600

        def __init__(self, date, place=(20, 33), duplicate_heading=False, missing_heading=False):
            self.date, self.place = date, place
            self.rows = [[""] * width, [""] * width, heading, identity]
            if duplicate_heading:
                self.rows[1] = heading
            if missing_heading:
                self.rows[2] = [""] * width

        def find_tables(self):
            bboxes = [(20, lo, 780, hi) for lo, hi in [(10, 36), (36, 44), (44, 60), (60, 84)]]
            return [SimpleNamespace(bbox=(20, 10, 780, 84), rows=[SimpleNamespace(bbox=b) for b in bboxes],
                                    extract=lambda: self.rows)]

        def crop(self, box):
            return self

        def extract_text_lines(self, *, return_chars):
            return [{"text": f"White List aggiornata al {self.date}",
                     "top": self.place[0], "bottom": self.place[1]}]

    prior = qa._alessandria_first_page_margin_clues(Page("28 ottobre 2026"), qa._OCTOBER_DATE, population=role)
    for args, passed, placement in [
        ({}, True, "above_heading_and_first_identity"),
        ({"place": (40, 52)}, False, "overlaps_heading_above_first_identity"),
        ({"place": (60, 73)}, False, "not_above_first_identity_row"),
        ({"duplicate_heading": True}, False, "above_first_identity_heading_unresolved"),
        ({"missing_heading": True}, False, "above_first_identity_heading_unresolved"),
    ]:
        new = qa._alessandria_first_page_margin_clues(Page("4 dicembre 2026", **args),
                                                     qa._ALESSANDRIA_DECEMBER_DATE, population=role)
        report = qa._alessandria_compare_margin_clues(prior, new)
        assert not report["single_template_match_strictly_outside_table"]
        assert report["same_explicit_update_template_above_heading_and_first_identity"] is passed
        assert report["december"]["row_placement_counts"] == {placement: 1}
        assert "Synthetic" not in repr(report) and "dicembre" not in repr(report)


def test_alessandria_december_residuals_use_exact_multiplicity_and_reviewed_header_boundary():
    h, a, b, c, u = (("sensitive-" + tag,) for tag in "habcu")
    heading = ("Ragione sociale", "Codice fiscale")
    r = qa._alessandria_december_residual_comparison(
        [h, a, a, b, c, u], [a, b], [a, c], [h, heading], "applicant",
    )
    assert r["october_header_envelope_recognised"]
    assert r["december_tuple_continuity"] == {
        "exact_october_header_envelope_tuple": 1,
        "exact_residual_in_both_priors": 1,
        "exact_residual_in_october_only": 1,
        "exact_residual_in_november_only": 1,
        "no_exact_prior_tuple": 2,
    }
    assert not r["dispositions_approved"] and "sensitive" not in repr(r)
    bad = qa._alessandria_december_residual_comparison([h], [], [], [h], "applicant")
    assert bad["december_tuple_continuity"] == {"no_exact_prior_tuple": 1}


def test_alessandria_december_residual_comparison_rejects_profile_drift():
    profile = {"counts": {"physical_rows": 2, "identity_bearing_rows": 1,
                          "unresolved_nonidentity_rows": 1}, "all_physical_rows_sha256": "fixture"}
    pin = (2, 1, "fixture")
    qa._alessandria_require_residual_profile(profile, [("fixture",)], pin)
    for rows, tested_pin in [([], pin), ([("fixture",)], (2, 1, "other"))]:
        with pytest.raises(ValueError, match="residual census drift"):
            qa._alessandria_require_residual_profile(profile, rows, tested_pin)


def test_savona_december_edition_requires_both_roles_and_advance():
    def row(role, day):
        return {"population": role, "margins": {"unanimous_printed_update_date": day}}
    for first, second in [(None, "2026-12-03"), ("2026-12-03", "2026-12-04"),
                          ("2026-11-30", "2026-11-30")]:
        assert qa._savona_newer_shared_printed_date(
            [row("listed", first), row("applicant", second)], "2026-11-30") is None
    listed = row("listed", "2026-12-03")
    assert qa._savona_newer_shared_printed_date([listed, listed], "2026-11-30") is None
    assert qa._savona_newer_shared_printed_date(
        [listed, row("applicant", "2026-12-03")], "2026-11-30") == "2026-12-03"


def test_savona_december_ambiguous_official_links_stop_before_pdf_scan(monkeypatch):
    def landing(_store, bindings):
        assert tuple(entry[4] for entry in bindings["savona"][1]) == (None, None)
        return {"exact_pairs_linked": 1, "results": [{"results": [
            {"matched_exact_attachment_anchors": 1, "population_label_matches": 1},
            {"matched_exact_attachment_anchors": 2, "population_label_matches": 1},
        ]}]}

    monkeypatch.setattr(qa, "audit_landings", landing)
    receipt = qa.audit_savona_december_reconciliation(object())
    assert receipt["strict_role_links"] is False
    assert receipt["sources"] == []
    assert receipt["public_promotions"] == 0
    assert receipt["postgresql_writes"] == 0


def test_savona_older_conflict_remains_detectable_when_newer_source_splits_identifier():
    result = qa._savona_repeated_id_continuity(
        {"example1": {"name one": 1}, "example2": {"name two": 1}},
        {"example1": {"name one": 1, "name two": 1}},
    )
    assert result["current_repeated_identifier_groups"] == 1
    assert result["current_distinct_name_evidence"] == {
        "name_only_with_other_nonblank_ids": 1, "same_id_and_name_only": 1,
    }
    assert "name two" not in json.dumps(result)


def test_savona_december_uses_archive_bounded_margins_without_widening_november():
    from datetime import date

    listed = "Prefettura di Savona — Elenco ditte iscritte"
    day = "Aggiornato a giovedì 3 dicembre 2026"
    assert qa.savona_margin_pages([_SavonaPage(listed, day)], "listed")["unanimous_printed_update_date"] is None
    reviewed = qa.savona_margin_pages([_SavonaPage(listed, day)], "listed", latest_date=date(2026, 12, 5))
    assert reviewed["unanimous_printed_update_date"] == "2026-12-03"
    future = "Aggiornato a domenica 6 dicembre 2026"
    rejected = qa.savona_margin_pages([_SavonaPage(listed, future)], "listed", latest_date=date(2026, 12, 5))
    assert rejected["unanimous_printed_update_date"] is None
    assert rejected["margin_counts"]["invalid_labelled_date_lines"] == 1


def test_savona_preheader_shares_no_raw_text_and_requires_exact_role_and_authority():
    from datetime import date
    from types import SimpleNamespace

    class EmbeddedTitlePage(_SavonaPage):
        def __init__(self, title):
            super().__init__("", "Aggiornato a giovedì 3 dicembre 2026")
            self.title = title

        def find_tables(self):
            rows = [
                [self.title, None, None, None],
                ["N.", "RAGIONE SOCIALE", "COD. FISCALE / PARTITA IVA", "ESITO"],
                ["1", "do not emit this ordinary body row", "test fixture", "simulated"],
            ]
            return [SimpleNamespace(extract=lambda: rows, rows=[
                SimpleNamespace(bbox=(0, 140, 800, 170)),
                SimpleNamespace(bbox=(0, 170, 800, 180)),
                SimpleNamespace(bbox=(0, 180, 800, 250)),
            ])]

        def crop(self, box):
            if box[1] > 0:
                return _SavonaMargin(self.footer)
            if box[3] <= self.height * .18:
                return _SavonaMargin("")
            assert box[3] == 170, "The ordinary rows must be outside the crop"
            return _SavonaMargin(self.title)

    instance = EmbeddedTitlePage("Prefettura di Savona — Elenco ditte iscritte")
    cutoff = date(2026, 12, 5)
    assert qa.savona_margin_pages([instance], "listed", latest_date=cutoff)[
        "unanimous_printed_update_date"] is None
    reviewed = qa.savona_margin_pages([instance], "listed", latest_date=cutoff, try_first_preheader=True)
    assert reviewed["unanimous_printed_update_date"] == "2026-12-03"
    assert reviewed["margin_counts"]["bounded_preheader_pages"] == 1
    assert "do not emit" not in repr(reviewed) and "Prefettura di Savona" not in repr(reviewed)
    for title in ("Prefettura di Savona — Elenco delle imprese richiedenti",
                  "Elenco ditte iscritte", "Prefettura di Genova — Elenco ditte iscritte"):
        negative = qa.savona_margin_pages([EmbeddedTitlePage(title)], "listed",
                                         latest_date=cutoff, try_first_preheader=True)
        assert negative["unanimous_printed_update_date"] is None
        assert negative["binding_or_date_approved"] is False


def test_savona_optical_receipt_has_only_a_fixed_enum_and_keeps_roles_distinct(monkeypatch):
    from types import SimpleNamespace
    import subprocess

    calls = []
    monkeypatch.setattr(qa, "_savona_december_header_image", lambda *_: b"header-only")
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(stdout=b"Prefettura - Ufficio territoriale del Governo di Savona\nprivate unused words")
    monkeypatch.setattr(qa.subprocess, "run", run)
    assert qa._savona_december_optical_authority(b"%PDF-x", object(), "listed") == "exact_authority_clue"
    assert calls[0][1]["input"] == b"header-only"
    assert calls[0][1]["stderr"] == subprocess.DEVNULL
    assert set(calls[0][1]["env"]) == {"PATH", "LANG", "OMP_THREAD_LIMIT"}
    monkeypatch.setattr(qa.subprocess, "run", lambda *_a, **_kw: SimpleNamespace(
        stdout=b"Prefettura di Savona\nElenco ditte richiedenti l'iscrizione nella white list"
    ))
    assert qa._savona_december_optical_authority(b"%PDF-x", object(), "listed") == "conflicting_role_clue"
    monkeypatch.setattr(qa.subprocess, "run", lambda *_a, **_kw: SimpleNamespace(
        stdout=b"Provincia di Savona\nMinistero dell'Interno"
    ))
    assert qa._savona_december_optical_authority(b"%PDF-x", object(), "listed") == "not_found"
    def unavailable(*_a, **_kw):
        raise subprocess.TimeoutExpired(cmd="do not emit", timeout=8)
    monkeypatch.setattr(qa.subprocess, "run", unavailable)
    assert qa._savona_december_optical_authority(b"%PDF-x", object(), "listed") == "unavailable"


def test_savona_header_png_stops_before_body_on_real_pdf(monkeypatch):
    from io import BytesIO
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (410, 600), "white")
    ImageDraw.Draw(image).rectangle((0, 130, 409, 599), fill="red")
    pdf = BytesIO()
    image.save(pdf, format="PDF", resolution=72.0)
    monkeypatch.setattr(qa, "_savona_first_preheader_bottom", lambda *_: 130)
    with qa.pdfplumber.open(BytesIO(pdf.getvalue())) as document:
        result = qa._savona_december_header_image(pdf.getvalue(), document.pages[0], "listed")
    with Image.open(BytesIO(result)).convert("RGB") as cropped:
        assert cropped.size == (1230, 384)
        assert all(low >= 245 for low, _ in cropped.getextrema())

    monkeypatch.setattr(qa, "_savona_first_preheader_bottom", lambda *_: None)
    with qa.pdfplumber.open(BytesIO(pdf.getvalue())) as document:
        assert qa._savona_december_header_image(pdf.getvalue(), document.pages[0], "listed") is None


def test_savona_optical_archive_readback_refuses_unpinned_bytes_without_rendering(monkeypatch):
    sought = []
    class Store:
        def read_digest_verified(self, key):
            sought.append(key)
            return b"%PDF-1.7 private unpinned test data"

    def should_not_render(*_a):
        raise AssertionError("Wrong bytes should not reach the reviewer")
    monkeypatch.setattr(qa.pdfplumber, "open", should_not_render)
    result = qa.audit_savona_december_optical_authority(Store())
    assert sought == [digest for _, _, digest, _ in qa.SAVONA_DECEMBER_SOURCES]
    assert set(result["sources"]) == {"listed", "applicant"}
    assert all(not x["original_verified"] and x["visual_result"] == "unavailable"
               for x in result["sources"].values())
    assert result["review_only"] and not result["source_edition_approved"]
    assert result["public_promotions"] == result["postgresql_writes"] == 0
    assert "private unpinned" not in repr(result)


def test_foggia_profile_counts_embedded_shapes_without_exporting_cells():
    from collections import Counter
    from white_list_archive.acquisition.late_november_pdf_preflight import _foggia_grid_slots

    c = Counter()
    _foggia_grid_slots(c, ["N.", "Ragione sociale", "", "Codice fiscale\nPartita IVA",
                           "Data iscrizione", "Scadenza", "Esito", "", ""], True)
    _foggia_grid_slots(c, ["1", "PRIVATE NAME", "", "CF / 01234567890",
                           "10/12/2026", "11/12/2026", "PRIVATE NOTE", "", ""], False)
    _foggia_grid_slots(c, ["unknown width"], False)
    assert c["w9c2_header_name"] == c["w9c4_header_identity"] == 1
    assert c["w9c4_body_identifier_shape"] == c["w9c5_body_date_shape"] == 1
    assert c["w9c7_body_nonempty"] == c["unexpected_width_rows"] == 1
    assert all(value not in repr(c) for value in ("NAME", "NOTE", "01234567890", "10/12/2026"))


def test_foggia_applicants_partition_does_not_infer_dates_or_status():
    from white_list_archive.acquisition.late_november_pdf_preflight import (
        _foggia_applicant_partition, row_shape_clues,
    )

    row = ["EXAMPLE", "", "", "01234567890", "ACTIVITY", "16/12/2026", "ISTRUTTORIA"]

    def partition(**changes):
        names = {"identity": 3, "activity": 4, "day": 5, "outcome": 6}
        cells = list(row)
        for key, value in changes.items():
            cells[names[key]] = value
        return _foggia_applicant_partition(cells, row_shape_clues(cells))

    assert partition() == "pending_with_one_identifier_shape"
    assert partition(identity="") == "pending_without_identifier_shape"
    assert partition(identity="01234567890 / 01234567891") == "pending_with_multiple_identifier_shapes"
    assert partition(day="17/12/2026") == "application_after_edition"
    assert partition(day="31/11/2026") == "missing_or_invalid_application_date"
    assert partition(outcome="OTHER") == "unreviewed_outcome"
    assert partition(activity="") == "required_field_missing"
    one_cell = ["pagina", "", "", "", "", "", ""]
    assert _foggia_applicant_partition(one_cell, row_shape_clues(one_cell)) == "single_cell_unassigned"
