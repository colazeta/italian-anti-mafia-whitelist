"""Scouting only, with bounded counts and no domain or source promotion."""
import json
from types import SimpleNamespace

import pytest

from test_coverage_census import c
from test_rotating_coverage import _fixture, LEFT, RIGHT, PAGE
from white_list_archive.acquisition import replacement_evidence as reader, worksheet_titles as wt


def test_separate_words_from_explicit_headings_and_fields():
    parts = [["White List - elenco delle ditte", "iscritte", "Data di iscrizione"],
             ["Elenco imprese richiedenti", "Data presentazione dell'istanza", "Testo riservato"],
             ["Indicazioni per le imprese richiedenti", "Modulo di rinnovo", "Data scadenza"],
             ["12345678901 dati privati", "Data di presentazione della domanda"], []]
    result = reader.section_counts(parts)
    assert result == dict(parts=5, with_text=4, listed_caption=1, applicant_caption=1,
                          applicant_word=2, renewal_word=1, application_field=2,
                          listing_field=2, application_field_and_caption=1,
                          applicant_row_status=0, listed_row_status=0, updating_row_status=0)
    assert "riservato" not in json.dumps(result) and "12345678901" not in json.dumps(result)


def test_combined_row_signals_count_pages_without_disclosing_rows_or_promoting_captions():
    prefix = "PRIVATE 12345678901 II PR_MSUTG_Ingresso_0000001_20261222 "
    result = reader.section_counts([
        [prefix + "richiedente iscrizione", prefix + "richiedente iscrizione",
         prefix + "01/01/2025 01/01/2026 ISCRITTA"],
        [prefix + "in aggiornamento", prefix + " | richiedente   iscrizione |"],
        ["12345678901 richiedente iscrizione", prefix, "iscritta",
         prefix + "richiedente rinnovo", prefix + "non iscritta", prefix + "richiedente iscrizione altro"],
    ])
    assert result["applicant_row_status"] == 2
    assert result["listed_row_status"] == result["updating_row_status"] == 1
    assert not any(result[k] for k in ("applicant_caption", "listed_caption", "application_field"))
    assert not any(value in json.dumps(result) for value in ("PRIVATE", "12345678901", "PR_MSUTG"))
    assert all(type(count) is int and count <= result["parts"] for count in result.values())


def test_separate_pages_rows_and_renewals():
    result = reader.section_counts([["Imprese richiedenti rinnovo"],
                                    ["Domande di iscrizione"], ["Data istanza"]])
    assert result["renewal_word"] == result["applicant_caption"] == 1
    assert result["application_field_and_caption"] == 0
    assert reader.section_counts([["Data", "domanda"]], join_lines=False)["application_field"] == 0
    with pytest.raises(ValueError):
        reader.section_counts([[]] * 181)


@pytest.mark.parametrize("bad", ["", "partial", "stale", "two", "foreign", "unlinked",
                                   "wrong_mime", "no_page", "unreviewed_multi", "no_capture"])
def test_verify_one_bound_document_independently(monkeypatch, bad):
    args, reads = _fixture(monkeypatch)
    monkeypatch.setattr(c, "SINGLE", {"prova"})
    monkeypatch.setattr(reader, "section_profile", lambda raw: reader.section_counts([["testo"]]))
    report = args[0]["robots"]["prova"]
    report["discovered_documents"] = [LEFT]
    pages = {PAGE: [LEFT]}
    resource = report["resources"][LEFT]
    resource["content_type"] = "application/pdf"
    if bad == "partial":
        report["status"] = "partial"
    if bad == "stale":
        resource["last_checked_at"] = None
    if bad == "two":
        pages[PAGE].append(RIGHT)
    if bad == "foreign":
        resource["resolved_url"] = RIGHT
    if bad == "unlinked":
        pages[PAGE].clear()
    if bad == "wrong_mime":
        resource["content_type"] = "text/plain"
    if bad == "no_page":
        pages.clear()
    if bad == "unreviewed_multi":
        monkeypatch.setattr(c, "SPECIAL", {"prova": "c" * 64})
    if bad == "no_capture":
        report["captured_urls"].remove(LEFT)
    proof = {}
    out = c.inspect_sections(args[4]["robots"][0], report, None, proof, pages)
    if bad:
        assert not proof and not reads and out["status"] != "diagnostic_only"
    else:
        assert reads == [LEFT] and set(proof) == {"section_document"}
        assert out["status"] == "diagnostic_only" and out["page_signals"]["parts"] == 1
        assert out["original"] == resource["sha256"]
    assert not any(t in json.dumps(out) for t in (LEFT, "capture_id", "private source", "testo"))


def test_exact_terni_rectangle_does_not_transfer(monkeypatch):
    sheet = SimpleNamespace(sheet_state="visible")
    book = SimpleNamespace(worksheets=[sheet])
    assert wt._terni_section_hints(book, b"wrong edition") is None
    monkeypatch.setattr(wt, "sha256", lambda data: SimpleNamespace(
        hexdigest=lambda: "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494"))
    check = dict(greatest_payload_marker_row=794, greatest_payload_marker_column=256,
                 cell_row_coordinate_conflicts=0, cells_outside_row=0)
    monkeypatch.setattr(wt, "coordinate_counts", lambda data: [check])

    def rows(**scope):
        assert scope == dict(min_row=1, max_row=794, max_col=256, values_only=True)
        return [[None, "Elenco delle imprese iscritte"], ["=richiedenti"], ["Data iscrizione"]]

    sheet.iter_rows = rows
    out = wt._terni_section_hints(book, b"test")
    assert out["listed_caption"] == 1 and out["applicant_word"] == 0
    check["greatest_payload_marker_row"] += 1
    with pytest.raises(ValueError):
        wt._terni_section_hints(book, b"test")
