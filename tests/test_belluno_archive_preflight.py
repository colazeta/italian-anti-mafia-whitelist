from white_list_archive.acquisition.belluno_archive_preflight import URL, audit, landing_profile, profile_pages
from white_list_archive.parsers.belluno_combined import _HEADER


class Page:
    width = 500
    height = 700

    def __init__(self, rows, text):
        self.rows = rows
        self.text = text

    def crop(self, box):
        return self

    def extract_text(self):
        return self.text

    def extract_tables(self):
        return self.rows

    def close(self):
        pass


def test_exact_landing_ignores_filename_as_date_label():
    html = f'<a href="{URL}">white_list_01_12_2026.pdf</a><a href="{URL}">Aggiornamento del 1 dicembre 2026</a>'
    assert landing_profile(html.encode(), URL) == {"exact_anchors": 2, "candidate_date_labels": 1}


def test_only_exact_header_and_existing_row_rules_yield_aggregate_counts():
    listed = ["private company", "private office", "private identifier", "1/2/2024",
              "1/2/2025", "I", "", ""]
    applicant = ["other company", "office", "", "", "", "I", "In fase istruttoria", "1/2/2025"]
    unresolved = [*listed[:6], "private ambiguous outcome", ""]
    report = profile_pages([
        Page([[_HEADER, listed, applicant, unresolved]], "Elenco al 01/12/2026"),
        Page([[listed]], "1/12/2026"),
    ])
    assert report["pages_with_explicit_date_clue"] == 1
    assert report["pages_with_other_tables"] == 1
    assert report["rows_under_exact_header"] == 3
    assert report["listed_rule_matches"] == report["applicant_rule_matches"] == report["unresolved_rows"] == 1
    assert "private" not in repr(report)


def test_source_error_does_not_log_detail_or_approve():
    class Store:
        def read_digest_verified(self, key):
            raise ValueError("private source detail")
    receipt = audit(Store())
    assert not receipt["pdf_sha_verified"]
    assert receipt["landing_exact_anchors"] == receipt["rows_released"] == 0
    assert not receipt["publication_eligible"] and "private" not in repr(receipt)
