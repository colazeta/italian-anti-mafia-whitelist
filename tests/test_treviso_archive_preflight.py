from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition.treviso_archive_preflight import audit, labelled_date, role


class MemoryStore(dict):
    def read_digest_verified(self, digest):
        return self[digest]


def fixture(html):
    root = "https://prefettura.example/treviso"
    page = html.encode()
    source = MemoryStore({sha256(page).hexdigest(): page})
    pairs = []
    for pop, date in (("listed", "2026-11-27"), ("applicant", "2026-11-19")):
        data = ("%PDF- fixture header " + pop).encode()
        digest = sha256(data).hexdigest()
        source[digest] = data
        pairs.append((pop, f"https://prefettura.example/{pop}.pdf", digest, len(data), date))
    return source, (root, sha256(page).hexdigest(), len(page)), tuple(pairs)


@pytest.mark.parametrize(("label", "value"), [
    ("imprese in attesa di iscrizione nella white list", "applicant"),
    ("imprese in attesa d’iscrizione", "applicant"),
    ("imprese iscritte e imprese richiedenti", "ambiguous"),
    ("imprese-iscritte-27.11.26.pdf", None),
])
def test_role_is_exact_and_filenames_do_not_qualify(label, value):
    assert role(label) == value


@pytest.mark.parametrize(("label", "value"), [
    ("imprese iscritte nella white list al 27 novembre 2026", True),
    ("imprese iscritte nella white list al 27 novembre 2026 aggiornamento del 26 novembre 2026", False),
    ("imprese iscritte nella white list 27/11/2026", False),
    ("imprese iscritte al 27 novembre 2026 aggiornamento del 26 dicembre 2026", False),
    ("imprese iscritte al 27 novembre 2026 aggiornamento del 26/11/2025", False),
    ("elenco imprese iscritte aggiornato al 27.11.2026", True),
    ("elenco imprese iscritte aggiornato al 27.11.26", False),
    ("documento aggiornato al 19 novembre 2026", False),
])
def test_only_single_explicit_full_date_qualifies(label, value):
    assert labelled_date(label, "2026-11-27") is value


def test_distinct_edition_dates_no_shared_pair_edition_or_approvals():
    args = fixture('''<a href="/listed.pdf">Imprese iscritte nella white list al 27 novembre 2026</a>
      <a href="/applicant.pdf">Imprese in attesa di iscrizione nella white list al 19 novembre 2026</a>''')
    source, landing, pins = args
    out = audit(source, landing=landing, pins=pins, scan=lambda *_: ("no_bounded_header", False, False))
    assert [r["official_edition_date_evidence"] for r in out["results"]] == ["2026-11-27", "2026-11-19"]
    assert out["source_edition_approved"] is False
    assert out["population_complete"] is False
    assert out["public_release_eligible"] is False
    assert out["postgresql_writes"] == out["public_promotions"] == 0
    assert "fixture header" not in json.dumps(out)


def test_header_cannot_supply_missing_or_conflicting_official_link():
    source, landing, pins = fixture('<a href="/listed.pdf">Imprese richiedenti</a>')
    out = audit(source, landing=landing, pins=pins, scan=lambda *_: ("bounded_header_checked", True, True))
    assert [r["official_edition_date_evidence"] for r in out["results"]] == [None, None]


def test_hash_mismatch_cannot_be_promoted_by_valid_label():
    source, landing, pins = fixture('<a href="/listed.pdf">Imprese iscritte al 27 novembre 2026</a>')
    source[pins[0][2]] = b"changed"
    out = audit(source, landing=landing, pins=pins)
    assert out["results"][0]["attachment_readback_verified"] is False
    assert out["results"][0]["official_edition_date_evidence"] is None


def test_conflicting_official_dates_fail_closed_in_either_channel():
    source, landing, pins = fixture(
        '<a href="/listed.pdf">Imprese iscritte al 26 novembre 2026</a>'
        '<a href="/applicant.pdf">Imprese in attesa di iscrizione al 19 novembre 2026</a>'
    )

    def scanned(_raw, population, _date):
        if population == "applicant":
            return "header_date_not_reconciled", True, False
        return "bounded_header_checked", True, True

    out = audit(source, landing=landing, pins=pins, scan=scanned)
    assert out["results"][0]["anchor_date_not_reconciled"] is True
    assert [r["official_edition_date_evidence"] for r in out["results"]] == [None, None]


def test_pdf_reads_only_first_page_above_the_earliest_table(monkeypatch):
    from types import SimpleNamespace
    from white_list_archive.acquisition import treviso_archive_preflight as treviso

    class Page:
        width, height = 300, 600

        @staticmethod
        def find_tables():
            return [SimpleNamespace(bbox=(10, 170, 290, 360)), SimpleNamespace(bbox=(0, 130, 300, 150))]

        @staticmethod
        def crop(box):
            assert box == (0, 0, 300, 130)
            return SimpleNamespace(
                extract_text=lambda: "Prefettura di Treviso\nImprese iscritte nella White List al 27 novembre 2026"
            )

    class Pdf:
        def __enter__(self):
            return SimpleNamespace(pages=[Page(), object()])

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(treviso.pdfplumber, "open", lambda _: Pdf())
    assert treviso.first_header(b"%PDF- fixture", "listed", "2026-11-27") == (
        "bounded_header_checked", True, True
    )
    assert treviso.first_header(b"%PDF- fixture", "applicant", "2026-11-27") == (
        "header_role_conflicts", False, False
    )



def test_conflicting_title_role_vetoes_attested_anchor_date():
    source, landing, pins = fixture(
        '<a href="/listed.pdf">Imprese iscritte al 27 novembre 2026</a>'
    )
    out = audit(source, landing=landing, pins=pins,
                scan=lambda *_: ("header_role_conflicts", False, False))
    assert out["results"][0]["matching_explicit_anchor_date_count"] == 1
    assert out["results"][0]["header_check"] == "header_role_conflicts"
    assert out["results"][0]["official_edition_date_evidence"] is None


def test_date_conflict_on_unclassified_anchor_is_not_ignored():
    source, landing, pins = fixture(
        '<a href="/listed.pdf">Elenco aggiornato al 26 dicembre 2026</a>'
    )
    out = audit(source, landing=landing, pins=pins,
                scan=lambda *_: ("bounded_header_checked", True, True))
    assert out["results"][0]["correct_role_label_count"] == 0
    assert out["results"][0]["anchor_date_not_reconciled"] is True
    assert out["results"][0]["official_edition_date_evidence"] is None
