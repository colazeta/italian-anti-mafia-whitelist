from hashlib import sha256

import pytest

from white_list_archive.acquisition import vercelli_archive_preflight as check


class Page:
    width = 500
    height = 700

    def __init__(self, text, tables=()):
        self.text = text
        self.tables = tables
        self.closed = False

    def crop(self, box):
        return self

    def extract_text(self):
        return self.text

    def extract_tables(self):
        return self.tables

    def close(self):
        self.closed = True


def test_separate_population_signals_and_explicit_date():
    pages = [Page("Elenco delle\nimprese iscritte\nAggiornamento al 27 novembre 2026",
                  [[["Nome", "Data di scadenza"], ["PRIVATE_PAYLOAD", "27/11/2026"]]]),
             Page("Elenco delle ditte richiedenti",
                  [[["Nome", "Data presentazione istanza"], ["PRIVATE_PAYLOAD", "27/11/2026"]]])]
    result = check.profile_pages(pages)
    assert result["heading_signal_pages"] == result["field_signal_tables"] == {"listed": 1, "applicant": 1}
    assert result["pages_with_explicit_date"] == 1
    assert result["pages_with_both_heading_signals"] == 0
    assert result["physical_nonblank_rows"] == 4
    assert "PRIVATE_PAYLOAD" not in repr(result)
    assert all(p.closed for p in pages)


def test_date_in_rows_and_procedural_mentions_do_not_count():
    result = check.profile_pages([Page(
        "Si ricorda che le imprese richiedenti devono presentare istanza\n27/11/2026",
        [[["Ragione sociale"], ["uno"], ["due"], ["tre"], ["data istanza"]]],
    )])
    assert result["heading_signal_pages"] == result["field_signal_tables"] == {"listed": 0, "applicant": 0}
    assert result["pages_with_explicit_date"] == 0


def test_mixed_fields_are_not_two_population_approval_signals():
    result = check.profile_pages([Page("",
        [[["Ragione sociale", "Data di iscrizione", "Data domanda"]]])])
    assert result["tables_with_both_field_signals"] == 1
    assert result["heading_signal_pages"] == {"listed": 0, "applicant": 0}


def test_readback_receipt_fails_closed_and_does_not_log_messages(monkeypatch):
    raw = b"%PDF- fake private data"
    pin = (sha256(raw).hexdigest(), len(raw))
    monkeypatch.setattr(check, "PIN", pin)

    class Store:
        data = raw

        def read_digest_verified(self, key):
            assert key == pin[0]
            return self.data

    store = Store()
    result = check.audit(store, scanner=lambda _: {"pages": 1})
    assert result["pdf_sha_verified"] and result["pdf_profile"]["pages"] == 1
    assert not result["publication_eligible"] and result["rows_released"] == 0
    store.data = b"wrong bytes"
    denied = check.audit(store, scanner=lambda _: pytest.fail("unverified bytes were parsed"))
    assert denied["profile_unverified"] and not denied["pdf_sha_verified"]
    assert "wrong bytes" not in repr(denied)
