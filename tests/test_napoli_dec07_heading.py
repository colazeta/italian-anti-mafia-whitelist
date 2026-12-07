from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import napoli_dec07_heading as heading
from white_list_archive.acquisition.napoli_dec07_heading import audit, heading_evidence


@pytest.mark.parametrize("role,title,accepted", [
    ("listed", "Prefettura di Napoli Elenco Ditte Iscritte aggiornato al 07/12/2026", True),
    ("listed", "Elenco ditte iscritte White List Napoli 7 dicembre 2026", True),
    ("applicant", "Prefettura di Napoli Elenco ditte richiedenti aggiornato al 07/12/2026", True),
    ("applicant", "Prefettura di Napoli Elenco ditte richiedenti aggiornato al 07/12/26", False),
    ("listed", "Prefettura di Napoli Elenco ditte richiedenti aggiornato al 07/12/2026", False),
    ("listed", "Prefettura di Caserta Elenco ditte iscritte aggiornato al 07/12/2026", False),
    ("listed", "Prefettura di Napoli Elenco ditte iscritte aggiornato al 07/12/2026 01/12/26", False),
    ("listed", "Prefettura di Napoli Elenco ditte iscritte Data di protocollo del 07/12/2026", False),
    ("listed", "Prefettura di Napoli Elenco ditte iscritte 07/12/2026", False),
])
def test_heading_requires_role_authority_and_a_unique_edition_date(role, title, accepted):
    assert heading_evidence(title, role)["explicit_edition_heading"] == accepted


def test_readback_does_not_log_private_text_or_approve():
    original = b"%PDF-PRIVATE"
    digest = sha256(original).hexdigest()

    class Store:
        def read_digest_verified(self, key):
            return original if key == digest else b"%PDF-other"

    sources = (
        ((), ("listed", "", digest, len(original), "")),
        ((), ("applicant", "", "0" * 64, len(original), "")),
    )
    result = audit(Store(), sources, inspect=lambda *_: {"explicit_edition_heading": True})
    assert [row["attachment_readback_verified"] for row in result["results"]] == [True, False]
    assert [row["explicit_edition_heading"] for row in result["results"]] == [True, False]
    assert "PRIVATE" not in json.dumps(result)
    assert not result["public_release_eligible"] and result["postgresql_writes"] == 0

def test_only_extracts_text_strictly_before_first_table(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    class Page:
        width, height = 600, 800

        def find_tables(self):
            return [SimpleNamespace(bbox=(0, 170, 600, 500)),
                    SimpleNamespace(bbox=(0, 96, 600, 100))]

        def crop(self, bbox):
            assert bbox == (0, 0, 600, 96)
            return SimpleNamespace(extract_text=lambda: "Prefettura di Napoli Elenco ditte iscritte aggiornato al 07/12/2026")

    monkeypatch.setattr(heading.pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=[Page()])))
    assert heading.inspect_heading(b"%PDF-ignored", "listed")["explicit_edition_heading"]
    monkeypatch.setattr(Page, "find_tables", lambda _: [])
    assert heading.inspect_heading(b"%PDF-ignored", "listed") == {"safe_heading_crop_available": False}
