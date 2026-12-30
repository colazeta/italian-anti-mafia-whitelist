"""Synthetic source tables only. A page is the fallback on a weak anchor."""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as Obj

import pdfplumber
import pytest


@pytest.fixture
def anchors(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_row_anchors
    return fiscal_row_anchors


def row(a, **kwargs):
    r = dict.fromkeys(a.ENTRY, "")
    r.update(record_locator="one", name="Synthetic", registered_office="Office",
             identifier_field_raw="12345678903", source_row_ordinal=1)
    r.update(kwargs)
    return r


def page(n=1):
    return dict(precision="page", positions=[f"p{n}"], rule="source-replay-v1")


def grid(rows, x0=0, x1=50, top=50):
    boxes = [Obj(cells=[(x0, top, x1, top+15)] * len(r)) for r in rows]
    return Obj(extract=lambda: rows, rows=boxes, bbox=(x0, top, x1, top+15))


def pdf(monkeypatch, *pages):
    monkeypatch.setattr(pdfplumber, "open", lambda _: nullcontext(Obj(pages=pages)))


@pytest.mark.parametrize("bad", [(-1, 0, 3, 5), (1, 0, 1, 2), (0, 0, 1, float("inf")),
                                  (0, 0, float("nan"), 1), (0, 1, 5, 1.00001), (0, False, 10, 10)])
def test_bad_area_keeps_page(anchors, bad):
    assert anchors._rectangle(*bad) is None
    assert anchors._promote(page(), 1, None, "geometry", "unused") == page()


@pytest.mark.parametrize("defect", ["none", "page", "reused", "missing", "ambiguous", "value", "extra"])
def test_match_multiset_not_order(anchors, defect):
    a = anchors
    second = row(a, record_locator="two", registered_office="Office" if defect == "ambiguous" else "Other")
    records, old = [row(a), second], dict(one=page(), two=page())
    x, y = [a._identity(r, a.ENTRY) for r in records]
    positions = [(y, 1, "t2:r3"), (x, 1, "t2:r2")]
    if defect == "page":
        old["two"] = page(2)
    if defect == "reused":
        positions[0] = (y, 1, "t2:r2")
    if defect == "missing":
        positions.pop()
    if defect == "value":
        second["source_status"] = "different"
    if defect == "extra":
        positions.append((x, 1, "t2:r4"))
    if defect not in {"none", "ambiguous"}:
        with pytest.raises(ValueError):
            a._join(records, old, positions, a.ENTRY, "row", "synthetic")
        return
    result = a._join(records, old, positions, a.ENTRY, "row", "synthetic")
    if defect == "ambiguous":
        assert result == old
    else:
        assert result["two"]["positions"] == ["p1:t2:r3"]
        assert result["one"]["positions"] == ["p1:t2:r2"]


@pytest.mark.parametrize("listed", [True, False])
@pytest.mark.parametrize("defect", ["none", "ordinal", "name", "office", "outcome", "digit", "page"])
def test_printed_ordinal_has_independent_cell_and_page_checks(anchors, monkeypatch, listed, defect):
    from white_list_archive.parsers import napoli_tables as reader
    a = anchors
    monkeypatch.setattr(reader, "_EXPECTED_LISTED_RECORDS" if listed else "_EXPECTED_APPLICANT_RECORDS", 1)
    monkeypatch.setattr(reader, "_prepare_listed_rows" if listed else "_prepare_applicant_rows", lambda _: None)
    cells = ["1", "Synthetic", "Office", "", "12345678903"] + [""] * (4 if listed else 3)
    index = dict(name=1, office=2, outcome=-1, digit=0)
    if defect in index:
        cells[index[defect]] += "x"
    monkeypatch.setattr(reader, "_physical_rows", lambda *a, **k: {1: dict(cells=cells, page=2, row=17)})
    r = row(a, source_row_ordinal=1 if defect != "ordinal" else 2)
    old = dict(one=page(2 if defect != "page" else 3))
    if defect != "none":
        with pytest.raises(ValueError):
            a._napoli("unused", listed, [r], old)
        return
    result = a._napoli("unused", listed, [r], old)
    assert result["one"]["positions"] == ["p2:t1:r17"]


@pytest.mark.parametrize("defect", ["none", "overlap", "offset", "word", "not_inside", "other", "ambiguous"])
def test_split_tables_require_a_unique_band_and_exact_word(anchors, monkeypatch, defect):
    from white_list_archive.parsers import genova_tables as reader
    a = anchors
    label = "12345678903"
    monkeypatch.setattr(reader, "_EXPECTED_APPLICANT_SPLIT_ROWS", 1)
    monkeypatch.setattr(reader, "_REVIEWED_APPLICANT_PAGE7_IDS", {"Synthetic": label})
    monkeypatch.setattr(reader, "_sections", lambda v, **k: [v])
    monkeypatch.setattr(reader, "_parse_observed_date", lambda v, **k: v)
    monkeypatch.setattr(reader, "_applicant_outcome", lambda v: v)
    left = grid([["Synthetic", "Office", ""]])
    right = grid([["Activity", "Date", ""]], 46 if defect == "overlap" else 151, 240,
                 60 if defect == "offset" else 50)
    word = dict(text="OTHER" if defect == "word" else label, x0=70, x1=135,
                top=10 if defect == "not_inside" else 52, bottom=62)
    words = [word, word] if defect == "ambiguous" else [word]
    pdf(monkeypatch, *([None] * 6), Obj(find_tables=lambda: [left, right], extract_words=lambda: words))
    selected = [row(a, requested_activities_raw="Different" if defect == "other" else "Activity",
                    application_date="Date")]
    old = dict(one=page(7))
    if defect == "other":
        with pytest.raises(ValueError):
            a._genova(None, selected, old)
        return
    checked = a._genova(None, selected, old)
    if defect == "none":
        assert checked["one"]["positions"] == ["p7:t1:r1", "p7:x70000-135000:y52000-62000", "p7:t2:r1"]
    else:
        assert checked == old


@pytest.mark.parametrize("code", ["12345678903", "IT12345678903", "missing", "repeated"])
def test_isolated_identifier_only(anchors, monkeypatch, code):
    from white_list_archive.parsers import gorizia_tables as reader
    a = anchors
    monkeypatch.setattr(reader, "_EXPECTED_APPLICANT_IDENTIFIERS", ["12345678903"])
    words = [dict(text=code if code != "repeated" else "12345678903", x0=4, x1=6, top=2, bottom=9)]
    if code == "repeated":
        words *= 2
    pdf(monkeypatch, *[Obj(extract_words=lambda words=ws, **k: words, close=lambda: None) for ws in (words, [])])
    if code in {"missing", "repeated"}:
        with pytest.raises(ValueError):
            a._gorizia(None, [row(a)], dict(one=page()))
    else:
        result = a._gorizia(None, [row(a)], dict(one=page()))
        assert result["one"]["precision"] == ("page" if code.startswith("IT") else "geometry")


@pytest.mark.parametrize("area", ["ancona", "pesaro-urbino"])
def test_unrelated_tables_and_headings_count_in_physical_index(anchors, monkeypatch, area):
    from white_list_archive.parsers import ancona_combined, pesaro_urbino_combined
    reader = ancona_combined if area == "ancona" else pesaro_urbino_combined
    a = anchors
    skip = 1 if area == "ancona" else 3
    table = [["Header"]] * skip + [["Synthetic"]]
    monkeypatch.setattr(reader, "_company_table", lambda *args: table)
    monkeypatch.setattr(reader, "_EXPECTED_PAGES", 1)
    monkeypatch.setattr(reader, "_EXPECTED_ROWS", 1)
    monkeypatch.setattr(reader, "_record_from_cells", lambda v, *args: row(a, name=v[0]))
    pdf(monkeypatch, Obj(find_tables=lambda: [grid([["Else"]]), grid(table)], close=lambda: None))
    cfg = dict(authority_key=area)
    _, p, loc = next(a._combined(None, cfg))
    assert p == 1 and loc == f"t2:r{skip+1}"
    if area == "ancona":
        monkeypatch.setattr(reader, "_repair_reviewed_extraction", lambda n, rows: [["Changed"]])
        assert next(a._combined(None, cfg))[-1] is None


def test_cagliari_accepts_only_anchored_data(anchors, monkeypatch):
    from white_list_archive.parsers import cagliari_tables as reader
    monkeypatch.setattr(reader, "_APPLICANT_PAGES", 1)
    monkeypatch.setattr(reader, "_requested_sections", lambda s: [s])
    data = ["1", "Synthetic", "Office", "12345678903", "Activity", "01/01/2026", "In istruttoria"]
    pdf(monkeypatch, Obj(find_tables=lambda: [grid([["Header"], data])], close=lambda: None))
    value, = anchors._cagliari(None)
    assert value[0][:4] == ("Synthetic", "Office", "", "12345678903") and value[1:] == (1, "t1:r2")


def test_forli_uses_the_same_text_projection(anchors, monkeypatch):
    from white_list_archive.parsers import forli_cesena_combined as reader
    a = anchors
    monkeypatch.setattr(reader, "_EXPECTED_PAGES", 1)
    lines = [dict(text="  Entry", x0=1, x1=2, top=3, bottom=4)]
    text = Obj(as_string="\n  Entry\n", extract_text_lines=lambda **kw: lines)
    pdf(monkeypatch, Obj(get_textmap=lambda **kw: text, close=lambda: None))
    monkeypatch.setattr(reader, "_record_start", lambda s: ("1", s, "token"))
    monkeypatch.setattr(reader, "_parse_record_block", lambda *args: (row(a), {}))
    assert next(a._forli(None, {}))[2] == "x1000-2000:y3000-4000"
    text.as_string = "Other"
    with pytest.raises(ValueError):
        list(a._forli(None, {}))


def test_cosenza_measures_only_operator_glyphs(monkeypatch, anchors):
    from white_list_archive.parsers import cosenza_combined_v2 as reader
    words = [dict(page=1, xc=x, x0=x-2, x1=x+2, y0=4, y1=5) for x in (100, 130, 244)]
    monkeypatch.setattr(reader, "_bbox_words", lambda _: None)
    monkeypatch.setattr(reader, "_lines", lambda _: [dict(words=words, page=1)])
    monkeypatch.setattr(reader, "_is_row_start", lambda _: True)
    monkeypatch.setattr(reader, "_field_lines", lambda *args: ["Synthetic"])
    monkeypatch.setattr(reader, "_parse_identifiers", lambda x: ("", []))
    monkeypatch.setattr(reader, "_parse_outcome", lambda x: dict(status="", observed_listing_date="", observed_expiry_date=""))
    assert next(anchors._cosenza(None))[2] == "x98000-132000:y4000-5000"


def test_agrigento_excludes_title_but_keeps_physical_row_number(monkeypatch, anchors):
    from white_list_archive.parsers import agrigento_positioned as reader
    monkeypatch.setattr(reader, "_LISTED_PAGE_COUNT", 2)
    monkeypatch.setattr(reader, "_row_vertical_bounds", lambda row: row)
    monkeypatch.setattr(reader, "_values", lambda words, bands, a, b: dict(
        name="Ragione sociale" if a == 5 else "Synthetic", identifier="", office="Office",
        secondary="", activity="Activity", listing="", expiry=""))
    monkeypatch.setattr(reader, "_section_labels", lambda _: ["Activity"])
    main = Obj(rows=[(5, 10), (10, 15)], bbox=(0, 5, 890, 15))
    pdf(monkeypatch, None, Obj(extract_words=lambda **kw: [], find_tables=lambda: [main],
                              height=500, close=lambda: None))
    assert next(anchors._agrigento(None))[1:] == (2, "t1:r2")


def test_every_reader_requires_exact_capture_and_scope(anchors, tmp_path):
    source = tmp_path / "source.pdf"
    source.write_bytes(b"synthetic")
    digest = sha256(source.read_bytes()).hexdigest()
    for key in anchors.SOURCES:
        for checksum in (digest, "0" * 64):
            cfg = dict(source_key=key, sha256=checksum, expected_source_rows=1)
            with pytest.raises(ValueError):
                anchors.refine(source, cfg, [row(anchors, source_key="other", capture_sha256=digest)], dict(one=page()))
