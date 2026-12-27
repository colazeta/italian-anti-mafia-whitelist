from hashlib import sha256
import json
from white_list_archive.acquisition.cagliari_archive_preflight import audit, profile_pages, PINS


class Page:
    def extract_text(self):
        return "ELENCO DELLE IMPRESE RICHIEDENTI 15/11/2026 DATA ISCRIZIONE DATA SCADENZA"

    def extract_tables(self):
        return [[["1", "Sez. 1", "PRIVATE NAME", "PRIVATE ADDRESS", "",
                  "12345678901", "01/11/2026", "01/11/2027", ""],
                 ["2", "Sez. 2", "PRIVATE NAME", "PRIVATE ADDRESS", "",
                  "12345678901", "01/11/2026", "01/11/2027", ""],
                 ["1", "PRIVATE APPLICANT", "PRIVATE ADDRESS", "12345678901",
                  "I", "31/11/2026", "In istruttoria"],
                 ["other"], [""]]]


def test_population_shape_conflict_preserved_without_record_approval():
    result = profile_pages([Page()], "2026-11-15")
    c = result["counts"]
    assert c["physical_rows"] == 5
    assert c["listed_shaped_rows"] == 2 and c["applicant_shaped_rows"] == 1
    assert c["applicant_rows_invalid_date"] == 1
    assert c["applicant_title_clue_pages"] == 1
    assert c["filename_date_marker_pages"] == 1
    assert result["listed_shape_groups_not_entities"] == 1
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result)
    assert "12345678901" not in json.dumps(result)


def test_exact_pairs_fail_closed_and_redact():
    assert len(PINS) == 4 and len({p[2] for p in PINS}) == 4
    raw = b"synthetic"
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _):
            return raw

    result = audit(Store(), pins=(("2026-11-08", "listed", digest, len(raw)),
                                ("2026-11-08", "applicant", "0" * 64, len(raw))),
                   scanner=lambda *_: profile_pages([Page()], "2026-11-15"))
    assert result["originals_sha_verified"] == 1
    assert result["physical_profiles_completed"] == 1
    assert not result["public_release_eligible"]
    assert not result["privacy_approved"]
    assert "PRIVATE" not in json.dumps(result)


def test_residuals_and_notes_remain_unapproved_and_reconciled():
    class ResidualPage(Page):
        def extract_tables(self):
            return [super().extract_tables()[0] + [
                ["Ragione sociale", "Codice fiscale", "PRIVATE HEADING"],
                ["PRIVATE", "other"],
                ["3", "Sez. 1", "PRIVATE NAME", "PRIVATE ADDRESS", "",
                 "12345678901", "01/11/2026", "01/11/2027", ""],
                ["4", "Sez. 3", "PRIVATE NAME", "PRIVATE ADDRESS", "",
                 "12345678901", "01/11/2026", "01/11/2027", "AGGIORNAMENTO IN CORSO"],
                ["5", "Sez. 4", "PRIVATE NAME", "PRIVATE ADDRESS", "",
                 "12345678901", "01/11/2026", "01/11/2027", "PRIVATE NOTE"],
            ]]
    result = profile_pages([ResidualPage()], "2026-11-15")
    assert result["counts"]["unclassified_rows"] == 3
    assert result["residual_shape_clues_not_classifications"] == {
        "single_nonblank_cell": 1, "multiple_known_header_labels": 1, "other_multicell": 1,
    }
    assert result["listed_note_clues_not_statuses"] == {
        "blank_note": 3, "explicit_update_in_progress": 1, "other_note_requires_review": 1,
    }
    assert result["counts"]["repeated_same_section_rows"] == 1
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result)
    assert "12345678901" not in json.dumps(result)



def test_candidate_group_notes_and_cross_population_evidence_are_aggregate():
    result = profile_pages([Page()], "2026-11-15")
    assert result["listed_group_note_clues_not_statuses"] == {"blank_note": 1}
    assert result["applicant_shape_evidence_not_classifications"] == {
        "legacy_outcome_invalid_date": 1, "request_tokens_known_roman": 1,
    }
    assert result["applicant_repeated_ordinal_rows"] == 0
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result)


def test_current_pair_is_separate_and_rehashed(monkeypatch):
    from white_list_archive.acquisition import cagliari_archive_preflight as qa
    assert len(qa.CURRENT_PINS) == 2
    assert {p[1] for p in qa.CURRENT_PINS} == {"listed", "applicant"}
    assert {p[2] for p in qa.CURRENT_PINS}.isdisjoint(p[2] for p in qa.PINS)
    raw = b"synthetic-current"
    digest = sha256(raw).hexdigest()
    monkeypatch.setattr(qa, "CURRENT_PINS", (
        ("2026-11-30", "listed", digest, len(raw)),
        ("2026-11-30", "applicant", "0" * 64, len(raw)),
    ))

    class Store:
        def read_digest_verified(self, _):
            return raw

    report = qa.audit_current(Store(), scanner=lambda *_: profile_pages([Page()], "2026-11-30"))
    assert report["scope"] == "cagliari_november_30_archived_pair_source_only"
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert not report["official_edition_date_approved"]
    assert not report["source_edition_approved"] and not report["privacy_approved"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(report)


def test_cross_document_comparison_has_disjoint_redacted_buckets():
    from white_list_archive.acquisition.cagliari_archive_preflight import _cross_document_counts

    one = ("12345678901", "PRIVATE A", "PRIVATE OFFICE", "01/11/2026")
    repeated = ("12345678902", "PRIVATE B", "PRIVATE OFFICE", "01/11/2026")
    changed = ("12345678901", "PRIVATE C", "PRIVATE OFFICE", "01/11/2026")
    absent = ("12345678903", "PRIVATE D", "PRIVATE OFFICE", "01/11/2026")
    result = _cross_document_counts([one, repeated, changed, absent, None],
                                    [one, repeated, repeated])
    assert result == {"comparison_completed": True, "listed_shapes": 5, "applicant_shapes": 3,
                      "no_row_dispositions": True, "invalid_identity": 1,
                      "exact_unique_identity": 1, "repeated_exact_identity": 1,
                      "identifier_only": 1, "no_identifier_match": 1}
    assert "PRIVATE" not in json.dumps(result) and "12345678901" not in json.dumps(result)
    assert not _cross_document_counts([one], [None])["comparison_completed"]


def test_collector_validates_literal_fields_without_using_ordinals_or_status():
    from white_list_archive.acquisition.cagliari_archive_preflight import _applicant_identity

    a = ["1", "PRIVATE NAME", "PRIVATE OFFICE", "12345678901", "I", "30/11/2026", "istruttoria"]
    b = ["4", "Private Name", "Private Office", "", "12345678901", "Other", "30/11/2026", ""]
    assert _applicant_identity(a) == _applicant_identity(b)
    assert _applicant_identity(a[:3] + ["123"] + a[4:]) is None


def test_exact_current_pair_reconciles_four_and_twenty_seven(monkeypatch):
    from white_list_archive.acquisition import cagliari_archive_preflight as qa

    listed, applicant = b"synthetic listed", b"synthetic applicant"
    blobs = {sha256(raw).hexdigest(): raw for raw in (listed, applicant)}
    pins = tuple(("2026-11-30", role, sha256(raw).hexdigest(), len(raw))
                 for role, raw in (("listed", listed), ("applicant", applicant)))
    monkeypatch.setattr(qa, "CURRENT_PINS", pins)
    one = ("12345678901", "PRIVATE A", "PRIVATE OFFICE", "01/11/2026")
    other = ("12345678902", "PRIVATE B", "PRIVATE OFFICE", "01/11/2026")

    def scanner(raw, _clue, *, applicant_identities):
        applicant_identities.extend([one, other, other, other] if raw == listed
                                     else [one] + [("99999999999", "PRIVATE C", "PRIVATE OFFICE", "18/11/2026")] * 26)
        return {}

    class Store:
        def read_digest_verified(self, key):
            return blobs[key]

    monkeypatch.setattr(qa, "profile_pdf", scanner)
    result = qa.audit_current(Store(), scanner=scanner)
    comparison = result["applicant_shape_cross_document"]
    assert comparison["comparison_completed"] and comparison["no_row_dispositions"]
    assert comparison["exact_unique_identity"] == 1 and comparison["no_identifier_match"] == 3
    assert "PRIVATE" not in json.dumps(result) and "12345678901" not in json.dumps(result)
    monkeypatch.setattr(qa, "CURRENT_PINS", (pins[0], (*pins[1][:3], len(applicant) + 1)))
    assert not qa.audit_current(Store(), scanner=scanner)["applicant_shape_cross_document"]["comparison_completed"]


def test_current_four_shapes_only_use_local_nonconflicting_heading_or_table():
    from white_list_archive.acquisition import cagliari_archive_preflight as qa

    # Synthetic unrelated reference cells must never be logged.
    candidate = ["1", "PRIVATE NAME", "PRIVATE OFFICE", "12345678901", "I", "15/11/2026", ""]
    listed = ["1", "Sez. 1", "PRIVATE NAME", "PRIVATE OFFICE", "",
              "12345678901", "01/11/2026", "01/11/2027", ""]
    class Table:
        def __init__(self, rows, bounds):
            self.rows = rows
            self.bbox = bounds
        def extract(self):
            return self.rows
    class GeometryPage:
        width, height = 600, 800
        def __init__(self, tables=(), lines=()):
            self.tables, self.lines = list(tables), lines
        def find_tables(self):
            return self.tables
        def crop(self, box, *, strict):
            assert strict
            return self
        def extract_text_lines(self, *, return_chars):
            assert not return_chars
            return [{"text": txt, "top": top, "bottom": top + 8} for txt, top in self.lines]

    title = "Elenco delle imprese richiedenti l’iscrizione nella white list"
    normal = (10, 100, 550, 170)
    tests = [
        GeometryPage([Table([candidate], normal)], [(title, 75)]),
        GeometryPage([Table([candidate, listed], normal)], [(title, 75)]),
        GeometryPage([Table([listed], (10, 30, 550, 93)), Table([candidate], normal)], [(title, 74)]),
        GeometryPage([Table([candidate], normal)], [
            (title, 63), ("Elenco delle imprese iscritte nella white list", 85),
        ]),
    ]
    report = qa.current_listed_layout_evidence(tests + [GeometryPage()] * 21)
    assert report["four_shape_denominator_reconciled"]
    assert report["heading_clues_not_row_dispositions"] == {
        "separate_table_with_explicit_applicant_heading": 1,
        "interleaved_with_listed_shapes": 1,
        "separate_table_without_exact_role_heading": 1,
        "ambiguous_or_repeated_heading": 1,
    }
    assert not qa.current_listed_layout_evidence(tests[:-1] + [GeometryPage()] * 22)[
        "heading_clues_not_row_dispositions"
    ]
    assert "PRIVATE" not in repr(report) and "12345678901" not in repr(report)
    assert qa._prefecture_title_role("Elenco imprese iscritte e richiedenti") is None
    assert qa._prefecture_title_role("White List - Elenco Ditte richiedenti iscrizione al 30/11/2026") == "applicant"


def test_current_four_shapes_refuses_nonmatching_bytes_without_scanning(monkeypatch):
    from white_list_archive.acquisition import cagliari_archive_preflight as qa
    called = []
    class Store:
        def read_digest_verified(self, key):
            called.append(key)
            return b"%PDF-1.7 private unreviewed content"
    def forbidden(*_args):
        raise AssertionError("Should not inspect mismatched PDF bytes")
    monkeypatch.setattr(qa.pdfplumber, "open", forbidden)
    result = qa.audit_current_listed_layout(Store())
    assert called == [qa.CURRENT_PINS[0][2]]
    assert result["review_code"] == "bounded_layout_review_unavailable"
    assert not result["source_bytes_verified"] and not result["source_edition_approved"]
    assert not result["parser_or_population_approved"] and result["public_promotions"] == 0
    assert "private unreviewed" not in repr(result)
