"""Only synthetic marks, in-memory readers and the already released aggregate baseline."""
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pdfplumber
import pypdfium2 as pdfium
import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_anchor_glyphs
    return fiscal_anchor_glyphs


@pytest.fixture
def fitz():
    return pytest.importorskip("fitz")


AV_L, AV_A = "avellino-listed", "avellino-applicants"
VALUE = "01234567897"
DAY = "01/03/2026"
ISO = "2026-03-01"
PROTECTED = "PRIVATE"


def write_pieces(fitz, page, x, y, value, split=0, gap=0):
    chunks = [value[:split], value[split:]] if split else [value]
    for part in chunks:
        page.insert_text((x, y), part, fontsize=8)
        x += fitz.get_text_length(part, fontsize=8) + gap


def tiny(fitz, value=DAY, **kwargs):
    with fitz.open() as pdf:
        page = pdf.new_page(width=842, height=595)
        page.insert_text((65, 87), PROTECTED, fontsize=8)
        write_pieces(fitz, page, 380, 87, value, **kwargs)
        page.insert_text((715, 87), PROTECTED, fontsize=8)
        return pdf.tobytes()


@contextmanager
def readers(fitz, blob, number=0):
    with pdfplumber.open(BytesIO(blob)) as first, fitz.open(stream=blob, filetype="pdf") as second, \
            closing(pdfium.PdfDocument(blob)) as reader, closing(reader[number]) as third, \
            closing(third.get_textpage()) as text:
        yield first.pages[number], second[number], third, text


def project(api, pages, box=(355, 75, 456, 95)):
    first, other, third, text = pages
    x, _, _, y = third.get_bbox()
    clip = x+box[0], y-box[3], x+box[2], y-box[1]
    raw = pdfplumber.utils.extract_text(api._selected(first.chars, box))
    views = (api._miner(first, box, True), api._mupdf(other, box), api._pdfium(third, text, box))
    readings = (raw, other.get_textbox(box), text.get_text_bounded(*clip, errors="strict"))
    return readings, views


@pytest.mark.parametrize("value,split,gap,cause", [
    (DAY, 0, 0, "generated_spacing"), (DAY, 3, 2, "generated_spacing"),
    ("01/ 03/2026", 0, 0, "encoded_space"), (DAY + " ", 0, 0, "encoded_space"),
    ("31/02/2026", 0, 0, "shape_review"), ("01/03-2026", 0, 0, "shape_review"),
])
def test_three_bounded_engines_distinguish_encoded_and_generated_spaces(api, fitz, value, split, gap, cause):
    with readers(fitz, tiny(fitz, value, split=split, gap=gap)) as pages:
        readings, views = project(api, pages)
        assert tuple(v.rendered for v in views) == readings
        assert {v.printed for v in views} == {value}
        assert api._diagnose("date", readings, views, readings[1]) == cause
        if split:
            assert len(set(readings)) == 3 and views[1].synthetic and views[2].synthetic


def test_two_line_breaks_are_not_rewritten_as_one(api, fitz):
    with fitz.open() as pdf:
        page = pdf.new_page(width=842, height=595)
        page.insert_text((380, 87), DAY[:6], fontsize=8)
        page.insert_text((380, 97), DAY[6:], fontsize=8)
        blob = pdf.tobytes()
    with readers(fitz, blob) as pages:
        readings, views = project(api, pages, (355, 74, 456, 104))
        assert readings[1] != readings[2]
        assert "\r\n" in readings[2] and "\n" in readings[1]
        assert api._diagnose("date", readings, views, readings[1]) == "generated_break"


def avellino(fitz, source, width=842, spaced=False):
    listed = source == AV_L
    rows = []
    with fitz.open() as pdf:
        for i in range(9 if listed else 5):
            page = pdf.new_page(width=width, height=595)
            if i:
                continue
            for index, code in enumerate((VALUE, "12345678903"), 1):
                y = 55 + index*28
                name = "-" + PROTECTED
                page.insert_text((111, y), name, fontsize=8)
                # A gap large enough for a MuPDF word split can still be
                # inside the two-point tolerance of the historic PDF reader.
                gap = 1.8 if listed and index == 2 else 0
                write_pieces(fitz, page, 264 if listed else 282, y, (" " if spaced and gap else "") + code,
                             5 if gap else 0, gap)
                value = DAY
                if spaced and not listed:
                    value = " " + DAY if spaced == "leading" else DAY + " "
                page.insert_text((614 if listed else 692, y), value, fontsize=8)
                rows.append(dict(identifier_field_raw=code, identifiers=[code], application_date=ISO,
                                 observed_expiry_date=ISO, name=name, record_locator=f"fixture-{index}"))
        blob = pdf.tobytes()
    return blob, rows, dict(enumerate(rows, 1))


def reggio(api, fitz, *, spaced=False):
    points = api.previous.prior.DOCUMENTARY[api.REGGIO][0]
    targets = {}
    with fitz.open() as pdf:
        for p in range(1, 48):
            page = pdf.new_page(width=842, height=595)
            for i, (n, r) in enumerate(sorted(points)):
                if p != n:
                    continue
                x0, y0 = 30, 30
                for j in range(10):
                    x = x0+80*j
                    page.draw_line((x,y0), (x,y0+22*(r+1)))
                for j in range(r+2):
                    y = y0+22*j
                    page.draw_line((x0,y), (x0+720,y))
                y = y0 + 22*r - 8
                name = PROTECTED + " 12345"
                page.insert_text((x0+3,y), name, fontsize=7)
                write_pieces(fitz, page, x0+4*80+7, y, (" " if spaced and i == 0 else "") + DAY,
                             3 if i == 0 else 0, 2)
                page.insert_text((x0+5*80+7,y), PROTECTED, fontsize=8)
                targets[p,r] = (name,ISO)
        blob = pdf.tobytes()
    return blob, [], targets


def samples(api, fitz, spaced=False):
    return {AV_L: avellino(fitz, AV_L, spaced=spaced), AV_A: avellino(fitz, AV_A, spaced=spaced),
            api.REGGIO: reggio(api, fitz, spaced=spaced)}


def test_verified_groups_are_identical_with_and_without_callback(api, fitz):
    old = api.previous
    witness = api.Witness()
    for source, args in samples(api, fitz).items():
        before, after = set(), set()
        prior = old._review(source, *args, before)
        assert old._review(source, *args, after, witness) == prior
        assert before == after
    assert not witness._failed and not witness._pending and len(witness._seen) == 7
    assert witness._baseline == {k: old.BASELINE[k] for k in api.SOURCES}
    assert witness._outcomes <= {"generated_spacing", "stream_break", "literal"}


def setup_review(api, fitz, monkeypatch, spaced=True):
    """Simulate archive reads. Reuse fixed published aggregates for the unrelated perimeters."""
    old = api.previous
    samples_by_key = samples(api, fitz, spaced=spaced)
    at = {k: v[0] for k, v in samples_by_key.items()}
    at.update({old.MC: b"first", old.BA: b"second"})
    blobs, items, seen = {}, [], []
    for source, data in at.items():
        size = len(data)
        digest = sha256(data).hexdigest()
        blobs[digest] = data
        item = dict(source_key=source, sha256=digest)
        items.append(item)
        monkeypatch.setitem(old.PINS, source, (size, old.PINS[source][1], old.prior._digest(item)))

    def read(digest):
        seen.append(digest)
        return blobs[digest]

    def historic(item, _):
        return None, samples_by_key.get(item["source_key"], (None, None, {}))[2]

    review = old._review
    def measure(source, *args):
        if source == old.BA:
            return dict(boundary_cards={"anchor_review": 1}, boundary_occurrences={"anchor_review": 1})
        if source == old.MC:
            return dict(boundary_cards={"horizontal_open": 4, "multiple_open_edges": 1,
                                        "render_review": 1, "repeat_disagreement": 2},
                        boundary_occurrences={"horizontal_open": 7, "multiple_open_edges": 3, "render_review": 3},
                        sides={"gap": 16, "supported": 24, "vector_only": 12})
        return review(source, *args)

    monkeypatch.setattr(old, "_registry", lambda path: {s: data[1] for s, data in samples_by_key.items()} | {old.MC: [], old.BA: []})
    monkeypatch.setattr(old, "_historic", historic)
    monkeypatch.setattr(old, "_replay", lambda *args: None)
    monkeypatch.setattr(old.prior, "_documentary_targets", lambda item, rows: samples_by_key[api.REGGIO][2])
    monkeypatch.setattr(old, "_review", measure)
    return (SimpleNamespace(read_digest_verified=read), None, items, []), seen


def discreet(value):
    out = json.dumps(value)
    assert not any(v in out for v in (PROTECTED, VALUE, DAY, ISO, AV_A, AV_L, "reggio", "location", "box", "sha256"))


@pytest.mark.parametrize("spaced,expected", [(True, "encoded_space"), ("leading", "projection_review")])
def test_same_prior_census_does_not_determine_the_reason(api, fitz, monkeypatch, capsys, caplog, spaced, expected):
    args, reads = setup_review(api, fitz, monkeypatch, spaced)
    old = api.previous
    before = old.run(*args)
    assert len(set(reads)) == len(reads) == 5
    reads.clear()
    witness = api.Witness()
    report = old.run(*args, witness=witness)
    assert len(set(reads)) == len(reads) == 5
    assert before == report and report["terminal_margin_outside_page"] is True
    assert sha256(json.dumps(before, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == api.PIN
    result = witness.finish(report)
    assert api.complete(result) and result["evidence"] == expected
    assert not witness._seen and not witness._outcomes and not witness._baseline
    assert witness.finish(report) == api._report()
    assert capsys.readouterr() == ("", "") and PROTECTED not in caplog.text
    discreet(result)


@pytest.mark.parametrize("fault", ("callback", "bind", "reader", "incomplete", "duplicate", "stale", "blocked"))
def test_observer_errors_or_drift_cannot_change_existing_holds(api, fitz, monkeypatch, capsys, caplog, fault):
    args, reads = setup_review(api, fitz, monkeypatch)
    old = api.previous
    witness = api.Witness()
    original = witness.bind
    def failure(*args, **kwargs):
        print(PROTECTED)
        logging.error(PROTECTED)
        raise SystemExit(PROTECTED)
    if fault == "bind":
        monkeypatch.setattr(witness, "bind", failure)
    if fault == "reader":
        monkeypatch.setattr(api, "_mupdf", failure)
    if fault in {"callback", "incomplete", "duplicate"}:
        def bind(*args, **kwargs):
            receiver = original(*args, **kwargs)
            if args[0] != api.REGGIO:
                return receiver
            if fault == "incomplete":
                return None
            if fault == "duplicate":
                return lambda *v: (receiver(*v), receiver(*v))
            return failure
        monkeypatch.setattr(witness, "bind", bind)
    report = old.run(*args, witness=witness)
    assert len(set(reads)) == len(reads) == 5
    assert sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == api.PIN
    if fault == "stale":
        report["terminal_margin_outside_page"] = False
    if fault == "blocked":
        report["blocked"] = {"unknown": "physical"}
    result = witness.finish(report)
    assert result == api._report() and not api.complete(result)
    assert result["evidence"] is None
    assert capsys.readouterr() == ("", "") and PROTECTED not in caplog.text
    discreet(result)


@pytest.mark.parametrize("name,bad", [("evidence", PROTECTED), ("names_recovered", 1), ("approvals", True),
                                      ("publications", False), ("holds_preserved", 1), ("debug", "forbidden"),
                                      ("scope", "other"), ("status", "unverified")])
def test_no_extra_keys_values_or_decisions(api, name, bad):
    report = api._report("generated_spacing")
    assert api.complete(report)
    report[name] = bad
    assert not api.complete(report)


def view(api, value, *, x=10, y=18):
    return api._View(tuple((c, x+3*i, y) for i, c in enumerate(value)), value)


@pytest.mark.parametrize("kind,value,expected", [
    ("code", VALUE, "literal"), ("code", "01234567890", "shape_review"),
    ("code", "0123456789", "shape_review"), ("code", "01234567897 ", "encoded_space"),
    ("date", "29/02/2024", "literal"), ("date", "29/02/2025", "shape_review"),
    ("date", "31.11.2026", "shape_review"), ("date", "1.11.2026", "literal"),
    ("date", "01-02.2026", "shape_review"), ("date", "1 01-02-2026", "encoded_space"),
])
def test_unmodified_tokens_are_checked_by_field_type(api, kind, value, expected):
    unit = view(api, value)
    assert api._diagnose(kind, (value,)*3, (unit,)*3, value) == expected
    assert unit.rendered == unit.printed == value


@pytest.mark.parametrize("error", ("digit", "case", "punctuation", "space", "missing"))
def test_a_third_dissenting_reading_always_prevents_agreement(api, error):
    value = {"digit": "11/03/2026", "case": "O1/03/2026", "punctuation": "01-03-2026",
             "space": DAY + " ", "missing": DAY[:-1]}[error]
    first = view(api, DAY)
    last = view(api, value)
    cause = api._diagnose("date", (DAY,DAY,value), (first,first,last), DAY)
    assert cause == ("space_disagreement" if error == "space" else "different_glyphs")


@pytest.mark.parametrize("cause", ("unproved_break", "unproved_space", "incomplete", "words",
                                   "origin", "repeated", "reversed", "cid"))
def test_no_compaction_voting_guessing_or_fallback(api, cause):
    original = view(api, DAY)
    last = original
    words = DAY
    if cause == "unproved_break":
        last = replace(original, rendered=DAY + "\r\n")
    if cause == "unproved_space":
        last = replace(original, rendered=DAY + " ")
    if cause == "incomplete":
        last = replace(original, glyphs=())
    if cause == "words":
        words = "11/03/2026"
    if cause == "origin":
        last = view(api, DAY, y=18.51)
    if cause == "repeated":
        chars = list(original.glyphs)
        chars[1] = (chars[1][0], *chars[0][1:])
        last = replace(original, glyphs=tuple(chars))
    if cause == "reversed":
        chars = list(original.glyphs)
        chars[5], chars[2] = chars[2], chars[5]
        last = replace(original, glyphs=tuple(chars))
    if cause == "cid":
        last = replace(original, glyphs=(("(cid:9)",10,18),*original.glyphs[1:]))
    with pytest.raises(api._Hold):
        api._diagnose("date", (DAY,)*3, (original,original,last), words)


def geometry():
    p = SimpleNamespace(rotation=0, page_number=1, bbox=(0,0,842,595), width=842, height=595)
    other = SimpleNamespace(rotation=0, number=0, rect=SimpleNamespace(x0=0, y0=0, width=842, height=595))
    third = SimpleNamespace(get_bbox=lambda: (0,0,842,595), get_rotation=lambda: 0)
    return p, other, third


def bad_scope(*args, **kwargs):
    pytest.fail("A reader was called outside the confirmed anchor")


@pytest.mark.parametrize("case", ("name", "office", "partial", "swapped", "other_band", "terminal",
                                  "misaligned", "missing", "extra", "wrong_page", "other_origin", "nonfinite"))
def test_bad_avellino_envelopes_do_not_read_any_text(api, monkeypatch, case):
    p, other, third = geometry()
    code, day = (278,50,348,74), (687,50,842,74)
    fields = [(VALUE,code,VALUE,VALUE),(DAY,day,DAY,DAY)]
    if case in {"name", "office", "partial", "other_band"}:
        fields[0] = (VALUE, {"name": (100,50,278,74), "office": (348,50,484,74),
                             "partial": (279,50,348,74), "other_band": (260,50,320,74)}[case],VALUE,VALUE)
    if case == "swapped":
        fields.reverse()
    if case == "terminal":
        fields[1] = (DAY,(687,50,850,74),DAY,DAY)
    if case == "misaligned":
        fields[1] = (DAY,(687,51,842,74),DAY,DAY)
    if case == "nonfinite":
        fields[1] = (DAY,(687,float("nan"),842,74),DAY,DAY)
    if case == "missing":
        fields.pop()
    if case == "extra":
        fields.append(fields[1])
    if case == "wrong_page":
        other.number = 1
    if case == "other_origin":
        other.rect.x0 = 20
    monkeypatch.setattr(api, "_probe", bad_scope)
    with pytest.raises(api._Hold, match="boundary_review"):
        api._group(AV_A, p, other, third, None, fields, [], None, "csv_prefix")


@pytest.mark.parametrize("case", ("neighbour", "span", "open", "duplicate", "other_row", "other_page", "shift", "name"))
def test_absent_or_shared_reggio_date_cell_never_requests_text(api, monkeypatch, case):
    p, other, third = geometry()
    page, row = min(api.previous.prior.DOCUMENTARY[api.REGGIO][0])
    p.page_number, other.number = page, page-1
    cells = [(20+80*i,50,100+80*i,74) for i in range(9)]
    rows = [SimpleNamespace(cells=[None]*9) for _ in range(row-1)] + [SimpleNamespace(cells=cells)]
    table = SimpleNamespace(page=p, rows=rows)
    area = cells[4]
    assert api._field_boxes(api.REGGIO, p, other, third, [(DAY,area,DAY,DAY)], table) == (area,)
    if case == "neighbour":
        cells[3] = (260,50,351,74)
    if case == "span":
        cells[3] = (260,50,340,86)
    if case == "open":
        cells[3] = None
    if case == "duplicate":
        rows.append(rows[-1])
    if case == "other_row":
        rows.insert(0,rows[0])
    if case == "other_page":
        p.page_number, other.number = 1, 0
    if case == "shift":
        area = (area[0]+1, *area[1:])
    if case == "name":
        area = cells[0]
    monkeypatch.setattr(api, "_probe", bad_scope)
    with pytest.raises(api._Hold, match="boundary_review"):
        api._group(api.REGGIO, p, other, third, None, [(DAY,area,DAY,DAY)], None, table, "embedded_value")


def test_a_glyph_crossing_the_area_stops_before_reading_any_value(api):
    class Sentinel(dict):
        def __getitem__(self, key):
            if key == "text":
                bad_scope()
            return super().__getitem__(key)
    outside = Sentinel(x0=30,x1=42,top=55,bottom=67)
    edge = Sentinel(x0=277,x1=283,top=55,bottom=67)
    assert not api._selected([outside], (278,50,348,74))
    with pytest.raises(api._Hold):
        api._selected([outside,edge], (278,50,348,74))


@pytest.mark.parametrize("kind", ("horizontal", "hyphen", "unknown", "unicode", "symbol", "flat_numeric", "missing"))
def test_pdfium_generated_flag_alone_never_explains_a_mark(api, monkeypatch, kind):
    page = SimpleNamespace(get_bbox=lambda: (0,0,842,595))
    box = (280,507,280,507) if kind != "horizontal" else (280,507,285,510)
    char = "9" if kind in {"symbol", "flat_numeric"} else " "
    synthetic = -1 if kind == "unknown" else 0 if kind == "flat_numeric" else 1
    text = SimpleNamespace(count_chars=lambda: 1, get_charbox=lambda index: box)
    raw = SimpleNamespace(FPDFText_HasUnicodeMapError=lambda t,i: int(kind=="unicode"),
                          FPDFText_IsHyphen=lambda t,i: int(kind=="hyphen"),
                          FPDFText_GetUnicode=lambda t,i: ord(char), FPDFText_IsGenerated=lambda t,i: synthetic)
    monkeypatch.setattr(pdfium,"raw",raw)
    if kind == "missing":
        del raw.FPDFText_IsGenerated
        with pytest.raises(AttributeError):
            api._pdfium(page,text,(278,70,348,100))
    else:
        with pytest.raises(api._Hold):
            api._pdfium(page,text,(278,70,348,100))


def test_unbounded_glyph_metadata_never_leads_to_unicode_read(api, monkeypatch):
    page = SimpleNamespace(get_bbox=lambda: (0,0,842,595))
    text = SimpleNamespace(count_chars=lambda: 1, get_charbox=lambda index: (30,507,60,510))
    monkeypatch.setattr(pdfium, "raw", SimpleNamespace(FPDFText_GetUnicode=bad_scope))
    assert not api._pdfium(page,text,(278,70,348,100)).glyphs
    text.get_charbox = lambda index: (277,507,280,510)
    with pytest.raises(api._Hold,match="boundary_review"):
        api._pdfium(page,text,(278,70,348,100))


def test_terminal_stream_break_must_be_witnessed_without_rewriting_the_transcript(api, fitz):
    raw = avellino(fitz, AV_A)[0]
    with readers(fitz, raw) as pages:
        readings, views = project(api, pages, (687,70,842,94))
        assert views[-1].terminal and views[-1].rendered == readings[-1] + "\r\n"
        assert api._diagnose("date", readings, views, readings[1]) == "stream_break"
        assert views[-1].rendered == DAY + "\r\n" and readings[-1] == DAY
        modified = views[:-1] + (replace(views[-1], terminal=False),)
        with pytest.raises(api._Hold,match="projection_review"):
            api._diagnose("date", readings, modified, readings[1])


def test_consistency_requires_both_original_paths_and_actual_identity(api, fitz):
    old = api.previous
    raw = avellino(fitz, AV_A)[0]
    with readers(fitz, raw) as (page, other, third, text):
        alt = [dict(x0=x,top=y,x1=u,bottom=v,text=t) for x,y,u,v,t,*_ in other.get_text("words",sort=True)]
        code = (278,70,348,94)
        day = (687,70,842,94)
        readings = [(VALUE, code, VALUE, VALUE+" "), (DAY, day, DAY, DAY)]
        witness = api.Witness()
        probe = witness.bind(AV_A, page, "csv_prefix", alternate=alt)
        probe(other,third,text,readings)
        assert not witness._failed and len(witness._seen) == 1
        assert witness._outcomes == {"stream_break", "generated_spacing"}
        # Two distinct closures cannot claim the same anchor.
        witness.bind(AV_A, page, "csv_prefix", alternate=alt)(other,third,text,readings)
        assert witness._failed
        with pytest.raises(api._Hold, match="baseline_review"):
            api._group(AV_A,page,other,third,text,readings,alt,None,"anchor_disagreement")
        assert old.BASELINE[AV_A] == {"csv_prefix": 2}


def test_callsite_does_not_observe_an_unproved_anchor(api, fitz):
    with readers(fitz, tiny(fitz)) as (_, other, third, _):
        assert api.previous._compare(other,third,[(None,None)],bad_scope) == "anchor_unproved"
    assert not api.complete(api._report("literal"))
