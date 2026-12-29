"""Synthetic, privacy-preserving checks of the physical PDF residual audit."""
from copy import deepcopy
from dataclasses import replace
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from white_list_archive.publishing import presences


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_pdf_literals
    return fiscal_pdf_literals


def test_six_cohorts_selected_before_any_read(check):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    docs = [doc for k in check.PINS for doc in check._selection(k, selected)[1]]
    assert len(docs) == len({sha for _, sha, *_ in docs}) == 15
    assert sum(doc[-1] for doc in docs) == 507
    assert sum(pin.rows for pin in check.PINS.values()) == 7140
    assert tuple(map(sum, zip(*(p.shapes for p in check.PINS.values()), strict=True))) == (785, 18, 18)
    store = Mock()
    bad = [dict(item, population_scope="DIFFERENT") for item in selected]
    for current in ([], selected * 2, bad):
        report = check.run(store, None, current, [])
        assert report["unverified_series"] == 6 and report["unverified_cases"] == 821
        assert {r["gate"] for r in report["series"].values()} == {"selection"}
    report = check.run(store, None, selected, [])
    assert report["series"][check.LIVORNO]["gate"] == "supplement"
    assert report["series"][check.PORDENONE]["gate"] == "registry"
    assert report["observations"] == report["same_glyphs"] == 0
    store.read_digest_verified.assert_not_called()


def glyphs(text, x=102, y=12):
    return [(v, (x + 4*i, y, x + 4*i + 4, y+7), True) for i, v in enumerate(text) if v != " "]


def proof(check, raw="0123456789", first=None, second=None, *, anchors=None):
    if anchors is None:
        anchors = (("ALFA", (0, 10, 100, 25)), ("1/1", (180, 10, 210, 25)))
    cell = check.Cell("address", "p1", (raw, (100, 10, 180, 25)), anchors)
    start = glyphs("ALFA", 10) + glyphs("1/1", 185)
    return check._proof("roma-listed", {"identifier_field_raw": raw}, cell,
                        (start + (first if first is not None else glyphs(raw)),
                         start + (second if second is not None else glyphs(raw))))[0]


@pytest.mark.parametrize("text,shape", [
    ("0123456789", "short_digits"), ("00000000", "short_digits"),
    ("001234567890", "long_digits"), ("A12-345", "other"), ("123/456", "other")
])
def test_literal_inventory_not_a_correction(check, text, shape):
    assert check._shape({"identifier_field_raw": text}) == shape
    assert proof(check, text) == "same_glyphs"
    assert proof(check, text, second=glyphs("0"+text)) == "reader_disagreement"
    assert proof(check, text, glyphs("0"+text), glyphs("0"+text)) == "extra_glyph_review"


def test_reject_crossings_wrong_geometry_and_substitutions(check):
    assert proof(check, second=glyphs("0123456789", 107)) == "geometry_review"
    assert proof(check, second=glyphs("0123456789", 99)) == "boundary_review"
    assert proof(check, second=glyphs("0123456789") + glyphs("0", 179)) == "boundary_review"
    assert proof(check, second=glyphs("0123456789") + glyphs("0", y=23)) == "boundary_review"
    assert proof(check, second=glyphs("123456789")) == "reader_disagreement"
    assert proof(check, first=glyphs("0123456788"), second=glyphs("0123456788")) == "literal_review"
    assert proof(check, second=glyphs("0123456789", y=27)) == "reader_disagreement"
    for item in ("", "ALFA2"):
        assert proof(check, anchors=((item, (0, 10, 90, 25)),)) == "anchor_review"
    for box in (None, (0, 10, 101, 25), (0, 11, 90, 25), (100, 10, 100, 25)):
        assert proof(check, anchors=(("ALFA", box),)) == "boundary_review"


def test_no_stitching_lines_or_blocks_or_invisible_digits(check):
    for tail in (glyphs("6789", y=16), glyphs("6789", x=140), glyphs("6789", x=110)):
        split = glyphs("012345") + tail
        assert proof(check, first=split, second=split) == "line_review"
    chars = glyphs("0123456789")
    chars[0] = (*chars[0][:2], False)
    assert proof(check, second=chars) == "boundary_review"


def test_rawdict_rejects_occluded_and_synthetic_text(check, monkeypatch):
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(TEXTFLAGS_RAWDICT=199, TEXT_PRESERVE_IMAGES=4))
    def slot(alpha=255, flags=16, generated=False):
        return dict(alpha=alpha, char_flags=flags,
                    chars=[dict(c="0", bbox=(0, 0, 5, 6), synthetic=generated)])
    spans = [slot(), slot(alpha=0), slot(flags=0), slot(generated=True)]
    page = SimpleNamespace(chars=[dict(text="0", x0=0, x1=5, top=0, bottom=6)])
    other = SimpleNamespace(rotation=0, rotation_matrix=None,
                            get_text=lambda mode, flags: dict(blocks=[dict(lines=[dict(dir=[1, 0], spans=spans)])]))
    left, right = check._glyphs(page, other)
    assert left == [right[0]]
    assert [r[2] for r in right] == [True, False, False, False]


def record(text="0123456789"):
    return dict(name="ALFA", record_locator="ref", source_row_ordinal=1, registered_office="ROMA",
                secondary_office="", source_fields={"listing_date_raw_variants": ["1/1"],
                                                     "expiry_date_raw_variants": ["2/2"]},
                identifiers=[], identifier_field_raw=text)


def roma_page():
    words = [dict(x0=x, top=80, text=s) for x, s in ((10,"ALFA"), (170,"ROMA"), (330,"0123456789"),
                                                      (430,"1/1"), (585,"2/2"))]
    return SimpleNamespace(rotation=0, width=850, height=595, close=lambda: None,
                           extract_words=lambda **kwargs: words)


def test_roma_requires_nonfiscal_signature(check):
    row = record()
    cell, = check._roma(roma_page(), 3, True)
    source = "roma-listed"
    assert check._addresses(source, row) == [cell.address]
    changed = dict(row, identifier_field_raw="0", source_row_ordinal=77)
    assert check._addresses(source, changed) == [cell.address]
    assert check._addresses(source, dict(row, registered_office="BETA")) != [cell.address]
    assert cell.place == "p3:y77.000-540.000"
    assert cell.field == ("0123456789", (325,77,426,540))


def table(*rows):
    return SimpleNamespace(rows=[SimpleNamespace(cells=[(80*i,10,80*i+80,25) for i in range(len(row))])
                                 for row in rows], extract=lambda: list(rows))


def test_caserta_requires_index_name_and_date_or_seat(check):
    row = record()
    data = ["1", "ALFA", "ROMA", "", "0123456789", "1/1", "2/2", "", ""]
    head = ["COLUMN"] * 9
    cell, = check._caserta(table(head, data), 1, True)
    addresses = check._addresses("caserta-listed", row)
    assert addresses == [cell.address] and cell.anchors[-1][0] == "1"
    for i in (0, 1, 2, 5, 6):
        changed = data.copy()
        changed[i] = "2"
        other, = check._caserta(table(head, changed), 1, True)
        assert [other.address] != addresses
    with pytest.raises(ValueError):
        list(check._caserta(table(data), 1, True))
    with pytest.raises(ValueError):
        list(check._caserta(table(head, ["7"] + data[1:]), 1, True))
    applicant, = check._caserta(table(head[:-1], data[:5] + ["1","",""]), 1, False)
    assert [t for t, _ in applicant.anchors] == ["ALFA", "ROMA", "1"]


def test_pordenone_all_memberships_and_frozen_header(check, monkeypatch):
    base = ["ALFA", "ROMA", "", "0123456789", "1/1", "2/2", ""]
    head = ["Ragione Sociale", "SEDE", "", "FISCALE", "Data di iscrizione", "Data scadenza iscrizione", ""]
    headers = set()
    a, = check._pordenone(table(base, head), "V", 1, headers)
    b, = check._pordenone(table(["9"] + base), "X", 2, headers)
    assert headers == {"V:p1:r2"} and [a.address, b.address] == ["V:p1:r1", "X:p2:r1"]
    with pytest.raises(ValueError):
        list(check._pordenone(table(base, base), "V", 1, set()))
    row = record()
    row["source_fields"].update(sections=["V","X"], physical_locators=[a.address,b.address])
    assert check._addresses(check.PORDENONE, row) == [a.address,b.address]
    for c in (a, b):
        chars = sum((glyphs(text, x=box[0]+2) for text, box in (*c.anchors, c.field)), [])
        assert check._proof(check.PORDENONE, row, c, [chars, chars])[0] == "same_glyphs"
        assert check._proof(check.PORDENONE, dict(row, name="BETA"), c, [chars, chars])[0] == "anchor_review"
    row["source_fields"]["sections"] = ["V"]
    with pytest.raises(ValueError):
        check._addresses(check.PORDENONE, row)
    # 210 distinct physical links for the 161 logical anomalies. No repeated credit.
    pending = {str(i): check.SHAPES[0 if i < 153 else 1 if i < 157 else 2] for i in range(161)}
    def evidence(place, text="0123456789"):
        observed = check._read(glyphs(text), (100,10,180,25), strict=True)
        return "same_glyphs", place, (text, (100,10,180,25)), (), (observed, observed)

    result = {k: [evidence(k, "0123456789" if v == "short_digits" else
                           "012345678901" if v == "long_digits" else "12-A")] for k, v in pending.items()}
    for i in range(49):
        result[str(i)].append(evidence(f"other-{i}"))
    report = check._balance(check.PORDENONE, pending, result)
    assert report["same_glyphs"] == 161 and report["occurrences"] == 210
    assert report["confirmed_characters"] == {"short_digits": 1530, "long_digits": 48, "other": 16}
    result["0"][-1] = evidence("other-0", "0123456788")
    with pytest.raises(ValueError):
        check._balance(check.PORDENONE, pending, result)
    result["0"][-1] = ("reader_disagreement", "other-0")
    report = check._balance(check.PORDENONE, pending, result)
    assert report["same_glyphs"] == 160 and report["by_shape"]["short_digits"]["membership_review"] == 1
    result["0"][-1] = evidence("other-1")
    with pytest.raises(ValueError):
        check._balance(check.PORDENONE, pending, result)


def test_livorno_rechecks_physical_ledger_and_projection(check, monkeypatch):
    cells = ["0123456789", "ALFA", "ISCRITTA", "1-GEN-25"]
    archive = []
    cell, = check._livorno([table(cells)], 1, archive)
    assert cell.address == (1, 1)
    occ = dict(page=1, table=1, row=1, name_agrees=True, cells=cells.copy(), second=cells.copy())
    layout = ((0, "mixed"),)
    row, _ = check.documentary.project([occ], layout)
    row["occurrences"] = [occ]
    grid = Mock(return_value=([[0, 0, "stamp"]], ({}, layout)))
    monkeypatch.setattr(check.documentary, "checked_grid", grid)
    check._check_livorno(archive, [row])
    accepted = grid.call_args.args[-1]
    assert accepted[0][-1].date().isoformat() == "2025-01-01"
    for change in (dict(identifiers=["NEW"]), dict(identifier_field_raw="0")):
        with pytest.raises(ValueError):
            check._check_livorno(archive, [dict(row, **change)])
    for change in (dict(row=0), dict(page=0), dict(cells=["0"]+cells[1:])):
        with pytest.raises(ValueError):
            check._check_livorno(archive, [dict(row, occurrences=[dict(occ, **change)])])


@pytest.fixture
def scenario(check, monkeypatch):
    from contextlib import nullcontext
    import pdfplumber
    source = "roma-listed"
    raw = b"%PDF-FAKE"
    sha = check.companies.digest(raw)
    item = dict(source_key=source, authority_key="roma", register_key="test", population_scope="test",
                reference_date="2026-01-01", presences=1, sha256=sha)
    rows = [dict(record(), capture_sha256=sha, **item)]
    pin = replace(check.PINS[source], rows=1, shapes=(1, 0, 0), pages=1, sizes=(len(raw),))
    monkeypatch.setattr(check, "PINS", {source: pin})
    monkeypatch.setitem(check.prior.FOCUS, source, (check.prior._digest(item), check.prior._digest(rows)))
    monkeypatch.setattr(check.prior, "_registry", lambda path: {source: rows})
    monkeypatch.setattr(check, "_selection", lambda *args: (item, [("", sha, len(raw), 1)]))
    page = roma_page()
    other = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=850, height=595))
    monkeypatch.setattr(pdfplumber, "open", lambda stream: nullcontext(SimpleNamespace(pages=[page])))
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(open=lambda **kwargs: nullcontext([other])))
    chars = glyphs("ALFA", 10, 80) + glyphs("0123456789", 330, 80) + glyphs("1/1", 430, 80)
    monkeypatch.setattr(check, "_glyphs", lambda *args: [chars, chars])
    store = Mock()
    store.read_digest_verified.return_value = raw
    return store, item, rows, page


def test_private_replay_is_pure_and_deterministic(check, scenario, capsys):
    store, item, rows, _ = scenario
    before = deepcopy(rows)
    report = check.run(store, Path("private"), [item], [])
    assert report["same_glyphs"] == report["unresolved"] == report["occurrences"] == 1
    assert report["confirmed_characters"]["short_digits"] == 10
    assert report["review"] == report["unverified_series"] == 0
    assert len(report["series"]["roma-listed"]["evidence_sha256"]) == 64
    assert report["census_changed"] is False and report["publication_approved"] is False
    assert report == check.run(store, Path("private"), [item], [])
    assert len(store.method_calls) == store.read_digest_verified.call_count == 2
    assert rows == before
    for secret in ("ALFA", "0123456789", "p1:y", "ref", "private"):
        assert secret not in json.dumps(report)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("problem", ["wrong_bytes", "short_read", "system_exit", "changed_registry",
                                     "duplicate_address", "changed_dimensions", "wrong_profile"])
def test_failed_checks_are_not_zero_results(check, scenario, problem, capsys, caplog, monkeypatch):
    store, item, rows, page = scenario
    stage = "original"
    if problem == "system_exit":
        def fail(*args):
            print("PRIVATE")
            logging.error("PRIVATE")
            raise SystemExit("PRIVATE")
        store.read_digest_verified.side_effect = fail
    if problem == "wrong_bytes":
        store.read_digest_verified.return_value = b"%PDF-FAIL"
    if problem == "short_read":
        store.read_digest_verified.return_value = b""
    if problem == "changed_registry":
        stage = "registry"
        rows[0]["name"] = "PRIVATE"
    if problem == "changed_dimensions":
        stage = "readers"
        page.width = 500
    if problem == "duplicate_address":
        stage = "readers"
        single, = check._roma(page, 1, True)
        monkeypatch.setattr(check, "_roma", lambda *args: [single, single])
    if problem == "wrong_profile":
        stage = "registry"
        monkeypatch.setitem(check.PINS, "roma-listed", replace(check.PINS["roma-listed"], shapes=(0, 1, 0)))
    logging_level = logging.root.manager.disable
    report = check.run(store, Path("private"), [item], [])
    status = report["series"]["roma-listed"]
    assert status["unverified"] and status["gate"] == stage
    if stage == "readers":
        assert status["check_lines"] and all(type(n) is int for n in status["check_lines"])
    assert report["unverified_cases"] == 1 and not report["same_glyphs"]
    if stage == "registry":
        store.read_digest_verified.assert_not_called()
    assert logging.root.manager.disable == logging_level
    assert capsys.readouterr() == ("", "")
    assert "PRIVATE" not in json.dumps(report) + caplog.text
