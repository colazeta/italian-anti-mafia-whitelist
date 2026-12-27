import json
from types import SimpleNamespace

from white_list_archive.acquisition.catanzaro_dec07_residuals import (
    audit, residual_shape, section_above_table,
)


def test_no_guessing_from_sparse_cells():
    def shape(cells, detail=False, header=True):
        return residual_shape(cells, width=5, detail_role=detail, header_present=header)

    assert shape(("Ragione sociale", "", "Codice fiscale", "", "")) == "header_variant"
    assert shape(("Pagina 9/43", "", "", "", "")) == "explicit_layout_marker"
    assert shape(("PRIVATE company", "", "", "", "")) == "nonstandard_single_cell"
    assert shape(("PRIVATE company", "", "*", "", ""), detail=True) == "detail_shape_without_section"
    assert shape(("PRIVATE company", "", "*", "", ""), detail=True, header=False) == "detail_shape_without_matched_header"


def test_section_is_cropped_above_table_and_aggregate_only():
    def page(text):
        def crop(box):
            assert box == (0, 0, 620, 150)
            return SimpleNamespace(extract_text=lambda: text)
        return SimpleNamespace(width=620, height=800, crop=crop,
                               find_tables=lambda: [SimpleNamespace(bbox=(10, 150, 610, 700))])

    assert section_above_table(page("Sezione IX")) == "one_section_code_above_table"
    assert section_above_table(page("Sezione VIII - Sezione IX")) == "multiple_section_codes_above_table"
    assert section_above_table(page("PRIVATE")) == "no_section_code_above_table"


def test_invalid_readback_emits_only_error_type():
    class Mismatch:
        def read_digest_verified(self, key):
            raise RuntimeError("PRIVATE")

    report = audit(Mismatch())
    assert all(not item["verified"] and item["error_type"] == "RuntimeError"
               for item in report["results"])
    assert "PRIVATE" not in json.dumps(report)
    assert report["public_promotions"] == report["postgresql_writes"] == 0
    assert not report["public_release_eligible"]
