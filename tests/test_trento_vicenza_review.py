from white_list_archive.acquisition import trento_vicenza_review as review


class Table:
    def extract(self):
        return [["Ragione sociale", "", "", "Identificativo"], ["", "", "", ""],
                ["SYNTHETIC_PRIVATE_TEXT", "", "", "12345678901", "01.01.2026",
                 "", "AGGIORNAMENTO IN CORSO"]]


class Page:
    closed = False

    def find_tables(self):
        return [Table()]

    def extract_text(self):
        return "Elenco imprese iscritte aggiornato al 11 dicembre 2026"

    def close(self):
        self.closed = True


def test_pdf_physical_rows_and_redaction():
    page = Page()
    result = review.pdf_pages([page], "listed")
    assert page.closed
    assert result["counts"]["physical_rows"] == 3
    assert result["counts"]["blank_rows"] == 1
    assert result["counts"]["header_shaped_rows"] == 1
    assert result["counts"]["identifier_slot_shape_rows"] == 1
    assert result["counts"]["update_marker_rows"] == 1
    assert "SYNTHETIC_PRIVATE_TEXT" not in repr(result)
    assert "12345678901" not in repr(result)
    assert not result["logical_record_census_approved"]


def test_exact_scope_rejects_replaced_bytes():
    import pytest
    role, url, digest, size, _ = review.PINS["trento"][1][0]
    report = {"checked_at": "time", "resources": {url: {
        "role": "candidate", "sha256": "0"*64, "archived_sha256": digest,
        "byte_size": size, "last_checked_at": "time"}}}
    with pytest.raises(ValueError, match="Pinned current resource mismatch"):
        review._entry(report, "trento", role, (url, digest, size), None)


def test_strict_workbook_refusal_remains_visible(monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("Empty physical worksheet")
    monkeypatch.setattr(review.workbook, "workbook_structure", fail)
    monkeypatch.setattr(review.workbook, "workbook_coordinate_diagnostic",
                        lambda raw: {"xml_parts": [{"encoded_row_elements": 2, "private": "never"}]})
    result = review.workbook_profile(b"x")
    assert not result["strict_structure_passed"]
    assert result["strict_review_code"] == "empty_sheet"
    assert result["diagnostic_completed"]
    assert result["coordinate_parts"] == [{"encoded_row_elements": 2}]
    assert result["sparse_review_code"] == "empty_sheet"


def test_incomplete_receipt_does_not_count_as_completion():
    assert not review.complete({"report_verified": True, "originals_verified": 4,
                                "profiles_completed": 3, "results": []})
