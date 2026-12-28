from collections import Counter
from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import pytest

from test_venezia_intake import _pdf, LISTED, APPLICANT
from white_list_archive.parsers import venezia_selective as v
from white_list_archive.parsers import selective
from white_list_archive.acquisition import first_delivery

LIST = ("Attivita", "EXAMPLE SRL", "LUOGO", "12345678903", "123/WL/2024", "01-dic-26", "01-dic-27", "")
REQ = LIST[:5] + ("01/12/2026",)
DAY = date(2026, 12, 18)


@pytest.mark.parametrize("role,values,status", [("listed", LIST, "listed"), ("applicant", REQ, "pending")])
def test_two_independent_readers_and_continuation_keep_occurrences(role, values, status, monkeypatch):
    docs = _pdf(role, [values], ("18/12/2026",)*2, repeat_header=False, pagination=False)
    items = v._items(docs, role, 2, 2, DAY)
    assert [i[0] for i in items] == ["page-1!group-1", "page-2!group-1"]
    assert all(i[1:] == ("EXAMPLE SRL", "12345678903", status, "", "") for i in items)
    with pytest.raises(ValueError):
        v._items(docs, role, 2, 2, date(2026, 12, 17))
    with pytest.raises(ValueError):
        v._items(docs, role, 2, 1, DAY)
    monkeypatch.setattr(v, "_agrees", lambda *args: False)
    items = v._items(docs, role, 2, 2, DAY)
    output, counts = selective.partition(dict(selective.config("venezia", role), expected_source_rows=2), items)
    assert counts == {"reader": 2}
    assert "EXAMPLE" not in repr(output) and "12345678903" not in repr(output)
    assert all(r["source_status"] == "other_or_unknown" for r in output)


@pytest.mark.parametrize("role,values,header,why", [
    ("listed", LIST[:-1]+("in aggiornamento",), LISTED, "status"),
    ("listed", LIST[:-1]+("NON CHIARO",), LISTED, "status"),
    ("listed", LIST[:-2]+("10-dic-26", ""), LISTED, "calendar"),
    ("listed", LIST[:3]+("00000000001",)+LIST[4:], LISTED, "identity"),
    ("listed", LIST[:3]+("ABCDEF00A00B000C",)+LIST[4:], LISTED, "identity"),
    ("listed", LIST[:-2]+("31-feb-27", ""), LISTED, "fields"),
    ("listed", LIST[:4]+(None,)+LIST[5:], LISTED, "structure"),
    ("applicant", REQ, APPLICANT[:-1]+("Data",), "calendar"),
    ("applicant", REQ[:-1]+("19/12/2026",), APPLICANT, "calendar"),
    ("applicant", REQ, (), "header"),
])
def test_unknown_or_contradictory_rows_are_held(role, values, header, why):
    row = v.vi._Row(1, 1, values, True, header)
    assert v._item(row, role, DAY, True)[4] == why


def test_replay_needs_two_complete_verified_populations():
    pins = {p["population_scope"]: p for p in json.loads(
        Path("data/source_registry/reviewed_capture_bindings.json").read_bytes())["bindings"]
            if p["authority_key"] == "venezia"}
    if {p["sha256"] for p in pins.values()} != {p[2] for p in v.vi._DEC18}:
        # Keep the 18 December fixture valid after a later capture change.
        for role, url, digest, size, _ in v.vi._DEC18:
            pins[role].update(url=url, sha256=digest, byte_size=size)
    physical = {"same_header_date": True, "state": "diagnostic_only", "selective": {}}
    for role, (pages, total, failures) in v.PROFILE.items():
        physical[role] = dict(pages=pages, header_date=v.DAY, header_within_capture=True,
            counts=dict(title_pages=pages, grid_pages=pages, grid_tables=pages, column_headers=1,
                        outside_grid_identifiers=0, opposite_title_pages=0, conflicting_header_pages=0,
                        conflicting_page_numbers=0, continuation_blocked_rows=0,
                        observed_rows=total, unresolved_rows=failures, reconciled_rows=total-failures))
        physical["selective"][role] = dict(total=total, statuses={"other_or_unknown": total-1,
            "listed" if role == "listed" else "pending": 1}, partition={"candidate": 1, "fields": total-1},
            corporate=1, held=total-1, records_sha256="b"*64)
    row = dict(authority="venezia", verified={r: [p["sha256"]] for r, p in pins.items()},
               pages=3, expected=3, status="distinct_labelled_pair", links=dict.fromkeys(pins, 1),
               intake=dict(status="receipts_verified", physical=physical))
    robot = dict(authority_key="venezia", capture_bindings=list(pins.values()))
    args = robot, "a"*40, {}, {"sources": []}
    action, packet = first_delivery.route(row, *args)
    assert action["next_action"] == "review_selective_trial" and not packet["publication_approved"]
    assert packet["request"]["trial"]["expansion_authorities"] == ["venezia"]
    for change in ({"pages": 2}, {"status": "ambiguous"}, {"links": {}}, {"verified": {}}):
        assert "request" not in first_delivery.route({**row, **change}, *args)[1]
    other = deepcopy(row)
    other["intake"]["physical"]["applicant"]["header_date"] = "2026-12-17"
    assert "request" not in first_delivery.route(other, *args)[1]
    with pytest.raises(ValueError):
        selective.config("venezia", "listed", "2026-12-17")


@pytest.mark.parametrize("role,values,header,reason", [
    ("listed", LIST[:5]+("19-dic-26", "01-dic-27", ""), LISTED, "first_date_after_document"),
    ("listed", LIST[:5]+("01/12/1999", "01-dic-27", ""), LISTED, "first_date_before_supported_window"),
    ("listed", LIST[:5]+("01-dic-25", "10-dic-26", ""), LISTED, "both_dates_before_document"),
    ("applicant", REQ[:-1]+("19/12/2026",), APPLICANT, "first_date_after_document"),
    ("applicant", REQ, APPLICANT[:-1]+("Data",), "applicant_date_label_unbound"),
])
def test_calendar_categories_preserve_closed_gate(role, values, header, reason):
    row = v.vi._Row(1, 1, values, True, header)
    witness = v.vi._witness(row, role)
    assert witness
    assert v._calendar_hold_reason(row, role, DAY, witness) == reason
    assert v._item(row, role, DAY, True)[4] == "calendar"


def test_calendar_diagnostic_preserves_items_and_excludes_prior_holds():
    old = LIST[:5]+("01-dic-25", "10-dic-26", "")
    future = LIST[:5]+("19-dic-26", "01-dic-27", "")
    # Invalid date is a fields hold, not a calendar hold.
    invalid = LIST[:-2]+("31-feb-27", "")
    raw = _pdf("listed", [LIST, old, future, invalid], ("18/12/2026",), pagination=False)
    baseline = v._items(raw, "listed", 1, 4, DAY)
    counts = Counter()
    items = v._items(raw, "listed", 1, 4, DAY, counts)
    assert items == baseline
    assert counts == {"both_dates_before_document": 1, "first_date_after_document": 1}
    cfg = dict(selective.config("venezia", "listed"), expected_source_rows=4)
    records, partition = selective.partition(cfg, items)
    assert sum(counts.values()) == partition["calendar"]
    assert (records, partition) == selective.partition(cfg, baseline)
    assert "EXAMPLE" not in repr(counts) and "12345678903" not in repr(counts)


@pytest.mark.parametrize("labels,note,agreed,expected", [
    (("DATA_ISCRIZIONE", "DATA_VALIDITA", "NOTE"), "In aggiornamento", True,
     "iscrizione_validita|explicit_update_marker|365_or_366_days"),
    (("Data iscrizione", "Data scadenza", "Stato"), "", True,
     "iscrizione_scadenza|note_blank|365_or_366_days"),
    (("Data", "Data", "Note"), "aggiornamento in corso", True,
     "date_labels_unbound|explicit_update_marker|365_or_366_days"),
    (("Data iscrizione", "Data validita", "Stato"), "DETTAGLIO PRIVATO", True,
     "iscrizione_validita|note_other|365_or_366_days"),
    (("Data iscrizione", "Data validita", "Altro"), "In aggiornamento", True,
     "iscrizione_validita|note_column_unbound|365_or_366_days"),
    (("Data iscrizione", "Data validita", "Note"), "In aggiornamento", False,
     "header_unverified|note_unverified|365_or_366_days"),
])
def test_calendar_context_emits_only_closed_labels(labels, note, agreed, expected):
    header = LISTED[:5] + labels
    values = LIST[:5] + ("01-dic-25", "01-dic-26", note)
    row = v.vi._Row(1, 1, values, True, header)
    witness = v.vi._witness(row, "listed")
    assert v._calendar_hold_context(row, witness, agreed) == expected
    assert v._item(row, "listed", DAY, True)[4] == "calendar"


def test_context_replays_first_heading_and_retains_every_hold(monkeypatch):
    header = LISTED[:5] + ("DATA_ISCRIZIONE", "DATA_VALIDITA", "NOTE")
    old = LIST[:5] + ("01-dic-25", "01-dic-26", "in aggiornamento")
    blank = LIST[:5] + ("01-dic-25", "10-dic-26", "")
    future = LIST[:5] + ("19-dic-26", "19-dic-27", "")
    raw = _pdf("listed", [LIST, old, blank, future], ("18/12/2026",)*2,
               header=header, repeat_header=False, pagination=False)
    baseline = v._items(raw, "listed", 2, 8, DAY)
    reasons, context = Counter(), Counter()
    items = v._items(raw, "listed", 2, 8, DAY, reasons, context)
    assert items == baseline
    assert reasons == {"both_dates_before_document": 4, "first_date_after_document": 2}
    assert context == {"iscrizione_validita|explicit_update_marker|365_or_366_days": 2,
                       "iscrizione_validita|note_blank|other_span": 2}
    assert "EXAMPLE" not in repr(context) and "12345678903" not in repr(context)
    # The second reader may reject the heading while all row cells still agree.
    original_agrees = v._agrees
    with monkeypatch.context() as m:
        m.setattr(v, "_agrees", lambda row, *args: row.ordinal != 0 and original_agrees(row, *args))
        reasons, context = Counter(), Counter()
        assert v._items(raw, "listed", 2, 8, DAY, reasons, context) == baseline
        assert context == {"header_unverified|note_unverified|365_or_366_days": 2,
                           "header_unverified|note_unverified|other_span": 2}
    # A missing independent heading witness cannot produce semantic labels.
    monkeypatch.setattr(v, "_header_row", lambda *args: None)
    reasons, context = Counter(), Counter()
    assert v._items(raw, "listed", 2, 8, DAY, reasons, context) == baseline
    assert context == {"header_unverified|note_unverified|365_or_366_days": 2,
                       "header_unverified|note_unverified|other_span": 2}
    with pytest.raises(ValueError, match="requires listed hold reasons"):
        v._items(raw, "listed", 2, 8, DAY, None, Counter())
