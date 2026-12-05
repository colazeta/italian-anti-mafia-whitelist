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
