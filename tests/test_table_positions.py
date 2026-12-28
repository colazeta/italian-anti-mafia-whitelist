"""Private replay tests with fictional tables only."""
from contextlib import nullcontext
from types import SimpleNamespace as Stub

import pytest

from white_list_archive.parsers import (
    ascoli_piceno_labels, asti_positioned, barletta_andria_trani_tables as bat,
    belluno_combined, brindisi_tables, crotone_tables, trapani_tables,
)
from white_list_archive.semantic import table_positions as tp


def test_pinned_pdf_inventory():
    assert len({pin.sha for pin in tp.EDITIONS.values()}) == len(tp.EDITIONS) == 14
    assert sum(pin.count for pin in tp.EDITIONS.values()) == 3644
    assert sum(tp.EDITIONS[k].count for k in tp.TABLE_PAGE_ONLY) == 2101
    assert tp.MULTI_PAGE < tp.TABLE_PAGE_ONLY
    assert not {"firenze-listed", "asti-applicants"}.intersection(tp.EDITIONS)


@pytest.mark.parametrize("source,pin", tp.EDITIONS.items())
def test_edition_change_rejected_before_reader(source, pin):
    cfg = dict(source_key=source, authority_key=pin.authority, register_key=pin.register,
               population_scope=pin.role, parser=pin.parser, reference_date=pin.day,
               expected_source_rows=pin.count, sha256=pin.sha)
    for field in cfg:
        with pytest.raises(ValueError, match="Unreviewed table edition"):
            tp.evidence(None, {**cfg, field: "changed"})


@pytest.mark.parametrize("listed,label", [(True, "Ragione Sociale:"), (False, "Azienda:")])
def test_ascoli_only_block_start_page(monkeypatch, listed, label):
    pages = [Stub(extract_text=lambda **kw: label),
             Stub(extract_text=lambda **kw: "continuation"),
             Stub(extract_text=lambda **kw: label + " TEST " + label)]
    monkeypatch.setattr(ascoli_piceno_labels.pdfplumber, "open", lambda _: nullcontext(Stub(pages=pages)))
    batch = Stub(records=[{}] * 3, diagnostics={"page_line_counts": [1, 1, 1]})
    assert tp._ascoli(None, batch, listed) == [["p1"], ["p3"], ["p3"]]
    batch.diagnostics["page_line_counts"][0] = 2
    with pytest.raises(ValueError):
        tp._ascoli(None, batch, listed)


@pytest.mark.parametrize("module,source", [
    (brindisi_tables, "brindisi-listed"), (bat, "barletta-andria-trani-listed"),
])
def test_all_sector_starts_and_date_boundaries(monkeypatch, module, source):
    rows = []
    for p, s, d in [(1, "I", "01/01/2025"), (2, "I", "01/01/2026"), (3, "II", "01/01/2025")]:
        rows.append(dict(page=p, section=s, row=1, name="TEST", identifier_raw="",
                         listing_raw=d, expiry_raw="", note_raw="",
                         base=["TEST", "", "", d], continuations=[]))
    monkeypatch.setattr(module, "_listed_sector_rows", lambda *_: (rows, module._EXPECTED_SECTION_MARKERS))
    records = [dict(name="TEST", identifier_field_raw="", source_status="listed",
                    source_fields=dict(sections=s)) for s in [["Sezione 1", "Sezione 2"], ["Sezione 1"]]]
    batch = Stub(records=records, diagnostics={"sector_rows": 3})
    assert tp._sector_pages(module, None, batch, source) == [["p1", "p3"], ["p2"]]
    records.reverse()
    with pytest.raises(ValueError):
        tp._sector_pages(module, None, batch, source)


def test_asti_deduplicates_pages_only_in_same_group(monkeypatch):
    rows = [dict(name="TEST", identifier="TEST", section=s, activity=s, source_page=p)
            for s, p in [("I", "1"), ("II", "1"), ("III", "2")]]
    monkeypatch.setattr(asti_positioned, "_listed_sector_rows", lambda _: (rows, [2, 1], 0))
    record = dict(name="TEST", identifier_field_raw="TEST", source_fields=dict(sections=["I", "II", "III"]))
    batch = Stub(records=[record], diagnostics=dict(page_rows=[2, 1], sector_rows=3))
    assert tp._asti(None, batch) == [["p1", "p2"]]
    rows[0]["source_page"] = "2"
    with pytest.raises(ValueError):
        tp._asti(None, batch)


def test_belluno_grid_keeps_blank_rows_in_numbering(monkeypatch):
    table = Stub(extract=lambda: [[""], ["TEST"]])
    pages = [None, Stub(find_tables=lambda: [table])]
    monkeypatch.setattr(belluno_combined.pdfplumber, "open", lambda _: nullcontext(Stub(pages=pages)))
    monkeypatch.setattr(belluno_combined, "_parse_row", lambda cells, cfg, i: (dict(name=cells[0]), False))
    batch = Stub(records=[dict(name="TEST")])
    assert tp._belluno(None, batch, {}) == [["p2:t1:r2"]]
    batch.records[0]["name"] = "CHANGED"
    with pytest.raises(ValueError):
        tp._belluno(None, batch, {})


@pytest.mark.parametrize("listed", [True, False])
def test_trapani_grid_split_requires_previous_membership(monkeypatch, listed):
    field = "_LISTED_CONTINUATIONS" if listed else "_APPLICANT_CONTINUATIONS"
    previous = dict(page=1, identifier="00000000000")
    split = dict(row=["fragment"], previous=previous)
    monkeypatch.setattr(trapani_tables, field, {(2, 1, 1): split})
    grid = [((1, 1, 7), "p1:t1:r7", ["TEST", "", "", "00000000000"]),
            ((2, 1, 1), "p2:t1:r1", ["fragment"])]
    monkeypatch.setattr(tp, "_grid", lambda *a, **kw: grid)
    batch = Stub(records=[dict(identifier_field_raw="00000000000")], diagnostics=dict(sector_rows=1))
    assert tp._trapani(None, batch, listed) == [["p1:t1:r7", "p2:t1:r1"]]
    previous["page"] = 2
    with pytest.raises(ValueError):
        tp._trapani(None, batch, listed)


@pytest.mark.parametrize("crotone", [False, True])
def test_applicant_splits_are_not_extra_applicants(monkeypatch, crotone):
    reader = crotone_tables if crotone else bat
    monkeypatch.setattr(bat, "_REVIEWED_APPLICANT_LEADING_CONTINUATIONS", {(2, "SECOND")})
    first = ["TEST", "FIRST"] if crotone else ["FIRST", "", "", "I", "01/01/2026"]
    fragment = ["", "SECOND"] if crotone else ["SECOND"]
    grid = [((1, 1, 4), "p1:t1:r4", first), ((2, 1, 1), "p2:t1:r1", fragment),
            ((2, 1, 2), "p2:t1:r2", first)]
    monkeypatch.setattr(tp, "_grid", lambda *_: grid)
    batch = Stub(records=[dict(name="FIRST SECOND"), dict(name="FIRST")],
                 diagnostics=dict(continuation_fragments=1))
    assert tp._applicant_grid(None, batch, reader, crotone) == [["p1:t1:r4", "p2:t1:r1"], ["p2:t1:r2"]]
    grid.pop(1)
    with pytest.raises(ValueError):
        tp._applicant_grid(None, batch, reader, crotone)


def test_crotone_carry_cannot_cross_tables(monkeypatch):
    grid = [((1, 1, 2), "p1:t1:r2", ["TEST", "", "OFFICE", "", "", ""]),
            ((1, 1, 3), "p1:t1:r3", ["", "", "", "", "", "rinnovo"])]
    monkeypatch.setattr(tp, "_grid", lambda *_: grid)
    record = dict(name="TEST", identifier_field_raw="", registered_office="OFFICE")
    batch = Stub(records=[record, record], diagnostics=dict(sector_rows=2))
    assert tp._crotone_listed(None, batch) == [["p1:t1:r2"], ["p1:t1:r3"]]
    grid[1] = ((1, 2, 1), "p1:t2:r1", grid[1][-1])
    with pytest.raises(ValueError):
        tp._crotone_listed(None, batch)
