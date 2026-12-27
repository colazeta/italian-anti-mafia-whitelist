from hashlib import sha256
import json

from white_list_archive.acquisition import venezia_december_archive_qa as qa


class FakeMargin:
    def __init__(self, value):
        self.value = value

    def extract_text(self):
        return self.value


class FakePage:
    width = 400
    height = 600

    def __init__(self, header, footer):
        self.header, self.footer = header, footer

    def crop(self, b):
        return FakeMargin(self.header if b[1] == 0 else self.footer)

    def close(self):
        pass


def test_only_labelled_dates_and_actual_page_denominator_support_edition_clues():
    h = "Prefettura di Venezia Elenco imprese iscritte"
    pages = [FakePage(h, "Aggiornato al 04/12/2026\nPagina 1 di 2"),
             FakePage(h, "Aggiornato al 4 dicembre 2026\nPagina 2 di 2")]
    profile = qa.profile_margins(pages, "listed")
    assert profile["fully_labelled_date"] == "2026-12-04"
    assert profile["printed_pagination_matches_file"]
    assert profile["margin_counts"]["authority_pages"] == 2

    only_filename = qa.profile_margins([FakePage(h, "whitelist-28-11-2026.pdf\nPagina 1 di 2")], "listed")
    assert only_filename["fully_labelled_date"] is None
    assert not only_filename["printed_pagination_matches_file"]

    mixed = qa.profile_margins([FakePage(h, "Aggiornato al 04/12/2026\nAggiornato al 28/11/2026")], "listed")
    assert mixed["fully_labelled_date"] is None
    assert mixed["margin_counts"]["conflicting_date_pages"] == 1

    conflicting_role = qa.profile_margins([FakePage(h + " Elenco richieste di iscrizione",
                                                   "Aggiornato al 04/12/2026")], "listed")
    assert conflicting_role["fully_labelled_date"] is None


def test_audit_keeps_role_and_dates_separate_without_exposing_text():
    base = "https://example.invalid/"
    role = "listed"
    older, current = b"old PRIVATE", b"new PRIVATE"
    html = b'<a href="current.pdf">Elenco imprese iscritte</a>'
    lookup = {sha256(x).hexdigest(): x for x in (older, current, html)}

    class Store:
        def read_digest_verified(self, key):
            return lookup[key]

    def pin(path, body):
        return role, base + path, sha256(body).hexdigest(), len(body), "2026-12-04"

    result = qa.audit(Store(), pairs={"old": [pin("older.pdf", older)], "new": [pin("current.pdf", current)]},
                      landings={role: (base, sha256(html).hexdigest(), len(html))},
                      scanner=lambda _raw, _role: {"fully_labelled_date": None})
    old, new = result["pairs"]["old"][0], result["pairs"]["new"][0]
    assert old["source_bytes_verified"] and new["source_bytes_verified"]
    assert old["exact_role_page_anchor"]["matched_exact_attachment_anchors"] == 0
    assert new["exact_role_page_anchor"]["population_label_matches"] == 1
    assert new["exact_role_page_anchor"]["explicit_candidate_date_label_matches"] == 0
    assert not result["source_edition_approved"] and result["public_promotions"] == 0
    assert "PRIVATE" not in json.dumps(result)
