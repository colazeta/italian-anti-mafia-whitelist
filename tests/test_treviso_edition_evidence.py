from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import treviso_edition_evidence as evidence


@pytest.mark.parametrize(("text", "bucket"), [
    ("Aggiornamento al 27 novembre 2026", "expected_long_edition_wording"),
    ("Aggiornato al\n27/11/26", "expected_short_edition_wording"),
    ("Treviso, 27 novembre 2026", "expected_unlabelled"),
    ("Qualche riferimento aggiornato al\n27/11/26", "expected_unlabelled"),
    ("Pubblicazione del 27.11.2026", "expected_administrative_or_publication"),
    ("Decreto aggiornato al 27.11.2026", "expected_administrative_or_publication"),
    ("Aggiornamento al 26 dicembre 2026", "other_edition_wording"),
    ("Protocollo del 25 gennaio 2025", "other_unlabelled_or_administrative"),
    ("Data 55/16/2026", "unparsed_date_shapes"),
])
def test_date_context_is_distinguished_without_echoing_text(text, bucket):
    classified = evidence.classify_header(text, "2026-11-27")
    assert classified[bucket] == 1
    assert sum(value for value in classified.values() if isinstance(value, int)) == 1
    assert text not in json.dumps(classified)


def test_checks_first_and_last_only_and_strictly_above_tables(monkeypatch):
    class Page:
        width, height = 300, 500

        def __init__(self, value):
            self.value = value

        @staticmethod
        def find_tables():
            return [SimpleNamespace(bbox=(10, 170, 290, 360)), SimpleNamespace(bbox=(0, 130, 300, 150))]

        def crop(self, box):
            assert box == (0, 0, 300, 130)
            return SimpleNamespace(extract_text=lambda: self.value)

    class Pdf:
        @staticmethod
        def __enter__():
            return SimpleNamespace(pages=[
                Page("Aggiornato al 27.11.2026"), None, Page("Treviso, 27.11.2026"),
            ])

        @staticmethod
        def __exit__(*_):
            pass

    monkeypatch.setattr(evidence.pdfplumber, "open", lambda _: Pdf())
    profile = evidence.inspect_pdf(b"%PDF- test", "2026-11-27")
    assert profile["header_positions"]["first"]["expected_long_edition_wording"] == 1
    assert profile["header_positions"]["last"]["expected_unlabelled"] == 1


def test_bad_fingerprint_never_reaches_scanner_and_no_approval_is_possible():
    class Store:
        @staticmethod
        def read_digest_verified(_):
            return b"not original"

    original = b"%PDF- fixture"
    pins = (("listed", "https://prefettura.example/0", sha256(original).hexdigest(),
             len(original), "2026-11-27"),)

    def never(*_):
        pytest.fail("unverified source")
    result = evidence.audit(Store(), pins=pins, scanner=never)
    assert result["results"][0]["finding"] == "source_readback_failed"
    assert result["source_edition_approved"] is False
    assert result["postgresql_writes"] == result["public_promotions"] == 0
