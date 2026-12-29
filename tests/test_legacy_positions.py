"""Reproduce the geometry and grouping using synthetic values only."""
from types import SimpleNamespace
import pytest

from white_list_archive.semantic import legacy_positions as lp
from white_list_archive.parsers import prato_sources as prato
from white_list_archive.parsers import multi_prefecture_tables as f


def test_new_pins_partition_legacy_documents_and_grid_roles():
    assert sum(e.count for e in lp.EDITIONS.values()) == 1731
    assert sum(lp.EDITIONS[k].count for k in lp.DOC) == 959
    assert {e.role for e in lp.EDITIONS.values()} == {"listed", "applicant"}
    assert len({e.sha for e in lp.EDITIONS.values()}) == 7


def test_word_section_repetitions_match_every_column():
    row = ["Test", "Seat", "000", "01", "02", ""]
    head = ["Ragione Sociale", "", "", "", "", ""]
    def markup(values):
        return "<row>" + "".join(f"<entry>{x}</entry>" for x in values) + "</row>"
    grid = "<informaltable>"+markup(head)+markup(row)+"</informaltable>"
    xml = "<book>"+grid*2+"</book>"
    record = dict(name="Test", registered_office="Seat", identifier_field_raw="000", outcome_raw="",
                  source_fields=dict(listing_date_raw_variants=["01"], expiry_date_raw_variants=["02"],
                                     sections=["A", "B"]))
    batch = SimpleNamespace(records=[record], diagnostics=dict(sector_rows=2))
    reader = SimpleNamespace(_listed_rows=lambda _: [("A", row), ("B", row)])
    assert lp._chieti_listed(xml, batch, reader) == [["t1:r2", "t2:r2"]]
    with pytest.raises(ValueError):
        lp._chieti_listed(xml.replace("Seat", "Other", 1), batch, reader)
    record["source_fields"]["sections"] = ["B"]
    with pytest.raises(ValueError):
        lp._chieti_listed(xml, batch, reader)


def test_bel_anchors_use_header_and_physical_token_offsets():
    row = ["Test", "Seat", "", "000", "Activity", "01", ""]
    raw = "\x07".join(["Ragione Sociale", *([""]*7), *(row+[""])*2, ""])
    xml = "<para>Title</para><para>"+raw+"</para>"
    reader = SimpleNamespace(_applicant_rows=lambda _: [row]*2)
    assert list(lp._chieti_forms(xml, reader)) == [("para2:bel9", row), ("para2:bel17", row)]
    with pytest.raises(ValueError):
        list(lp._chieti_forms(xml.replace("Test", "Other", 1), reader))
    with pytest.raises(ValueError):
        list(lp._chieti_forms(xml*2, reader))


def test_pipe_anchors_include_blank_terminators_and_physical_header(monkeypatch):
    row = ["Test", "Seat", "", "000", "Activity", "01", ""]
    values = [*prato._APPLICANT_HEADER, "", row[0], *row[1:], "", "", *(row+[""])*22]
    assert len(values) == 193
    monkeypatch.setattr(prato, "_antiword_paragraphs", lambda _: ["intro"]*5 + ["|".join(values)]+[""]*15)
    forms = list(lp._prato_forms(None, prato))
    assert forms[:2] == [("pipe9", row), ("pipe18", row)]
    values[15] = "unexpected"
    with pytest.raises(ValueError):
        list(lp._prato_forms(None, prato))


@pytest.mark.parametrize("is_prato", [True, False])
def test_application_text_must_agree_with_the_physical_cells(is_prato):
    row = ["Test", "Seat", "", "000", "Activity", "01", ""]
    rec = dict(name="Test", registered_office="Seat", secondary_office="", identifier_field_raw="000",
               outcome_raw="", source_fields=dict(requested_activities_source="Activity",
                                                  application_date_raw="01", application_date_raw_variants=["01"]))
    batch = SimpleNamespace(records=[rec])
    assert lp._forms([("anchor", row)], batch, is_prato) == [["anchor"]]
    row[3] = "001"
    with pytest.raises(ValueError):
        lp._forms([("anchor", row)], batch, is_prato)


def record():
    return dict(name="Test", identifier_field_raw="000", outcome_raw="", registered_office="Seat",
                secondary_office="", observed_listing_date="2026-01-01", observed_expiry_date="2027-01-01",
                source_fields=dict(listing_date_raw_variants=["01.01.2026"], expiry_date_raw_variants=["01.01.2027"],
                                   sections=["Sezione A"], malformed_date_pairs=[],
                                   registered_office_variants=["Seat"], secondary_office_variants=[]))


@pytest.mark.parametrize("alessandria", [False, True])
def test_sector_grid_anchors_keep_office_variants_and_repeated_pages(alessandria):
    rec = record()
    batch = SimpleNamespace(records=[rec], diagnostics=dict(sector_rows=2))
    row = ("Test", "Seat", "", "000", "01.01.2026", "01.01.2027", "")
    rows = [("p1:t1:r1", ("Sezione A", "")), ("p1:t1:r2", row), ("p3:t1:r4", row)]
    assert lp._listed(rows, batch, alessandria) == [["p1:t1:r2", "p3:t1:r4"]]
    rows[2] = ("p3:t1:r4", ("Test", "Other", *row[2:]))
    with pytest.raises(ValueError, match="evidence"):
        lp._listed(rows, batch, alessandria)
    rec["source_fields"]["registered_office_variants"].append("Other")
    assert len(lp._listed(rows, batch, alessandria)[0]) == 2


def test_alessandria_incomplete_date_must_already_be_unique_and_audited():
    rec = record()
    batch = SimpleNamespace(records=[rec], diagnostics=dict(sector_rows=2))
    row = ("Test", "Seat", "", "000", "01.01.2026", "01.01.2027", "")
    rows = [("p1:t1:r1", ("Sezione A", "")), ("p1:t1:r2", row), ("p3:t1:r4", (*row[:5], "bad", ""))]
    with pytest.raises(ValueError, match="Ambiguous"):
        lp._listed(rows, batch, True)
    rec["source_fields"]["malformed_date_pairs"].append("01.01.2026 | bad")
    rec["source_fields"]["expiry_date_raw_variants"].append("bad")
    assert lp._listed(rows, batch, True) == [["p1:t1:r2", "p3:t1:r4"]]
    batch.records.append(record())
    with pytest.raises(ValueError, match="Ambiguous"):
        lp._listed(rows, batch, True)


@pytest.mark.parametrize("alessandria", [False, True])
def test_grid_application_positive_and_negative(alessandria):
    rec = record()
    rec["source_fields"]["requested_activities_source"] = "One"
    rec.update(application_date="2026-01-01", requested_activities=f._activities("One"))
    batch = SimpleNamespace(records=[rec], diagnostics=dict(date_rows=1, dropped_date_rows=0))
    row = ["Test", "Seat", "000", "One", "01.01.2026", ""]
    if not alessandria:
        row.insert(2, "")
    assert lp._applicants([("p2:t1:r9", row)], batch, alessandria) == [["p2:t1:r9"]]
    if not alessandria:
        row[0] = ""
        with pytest.raises(ValueError, match="recovery"):
            lp._applicants([("p2:t1:r9", row)], batch, False)
        batch.diagnostics["recovered_names"] = 1
        assert lp._applicants([("p2:t1:r9", row)], batch, False) == [["p2:t1:r9"]]
    rec["application_date"] = "2026-01-02"
    with pytest.raises(ValueError, match="Changed"):
        lp._applicants([("p2:t1:r9", row)], batch, alessandria)
