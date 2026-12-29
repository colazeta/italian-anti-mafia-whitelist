"""Synthetic perimeter and literal anchor diagnostics. Never need real records or credentials."""
from collections import Counter
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from pdfplumber.table import Table
import pytest

from white_list_archive.publishing import presences


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_name_boundaries
    return fiscal_name_boundaries


def test_exact_scope_without_archive(check):
    current = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    cfgs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    total = 0
    for source, (_, n, digest) in check.PINS.items():
        item, = (r for r in current if r["source_key"] == source)
        assert check.prior._digest(item) == digest
        if source in check.CONFIGS:
            cfg, = (s for s in cfgs if s["source_key"] == source)
            assert check.prior._digest(cfg) == check.CONFIGS[source]
        assert sum(check.BASELINE[source].values()) == n
        total += item["presences"]
    assert total == 3506
    store = Mock()
    for scope in (current, [], current * 2):
        report = check.run(store, None, scope, [])
        assert report["unverified"] == report["expected"] == 16
        assert report["reviewed"] == report["approvals"] == report["publications"] == 0
        assert len(report["blocked"]) == 5
    store.read_digest_verified.assert_not_called()


def test_reference_must_be_unique_even_when_name_differs(check):
    def item(i, refs, name=""):
        return dict(source_row_ordinal=i, name=name, capture_sha256=check.selected.MC_SHA,
                    registered_office="OFFICE", secondary_office="", identifier_field_raw="SYNTHETIC",
                    outcome_raw="", source_fields=dict(in_aggiornamento="", physical_locators=refs,
                    listing_date_raw_variants=["1"], expiry_date_raw_variants=["2"]))
    rows = [item(i+1, [str(i)]) for i in range(8)]
    rows[0]["source_fields"]["physical_locators"] += [str(i) for i in range(8, 13)]
    targets = {r["source_row_ordinal"]: r for r in rows}
    rows.append(item(9, [str(i) for i in range(13, 2150)], name="OTHER"))
    assert len(check._macerata_index(rows, targets)) == 13
    # Another observation on the same page and in the same section remains ambiguous.
    rows[-1]["source_fields"]["physical_locators"][0] = "3"
    with pytest.raises(ValueError):
        check._macerata_index(rows, targets)


@pytest.mark.parametrize("vertical", [True, False])
def test_vector_rule_not_inferred_across_a_gap(check, vertical):
    def segment(start, end, pos=5):
        return (pos, start, pos, end) if vertical else (start, pos, end, pos)
    view = lambda segments: check._vector(segments, vertical, 5, 0, 20)
    assert view([segment(0, 20, 6), segment(-5, 0)]) == "clear"
    assert view([segment(0, 9), segment(10, 20)]) == "partial"
    assert view([segment(0, 9), segment(8, 15), segment(20, 15)]) == "continuous"
    assert view([(5, 0, 5.2, 20)]) == "clear"


@pytest.mark.parametrize("vertical", [True, False])
def test_raster_continuity_excludes_single_marks(check, vertical):
    assert check._pixels(bytes([255]*9), 3, 3, vertical) == "clear"
    assert check._pixels(bytes([159]+[255]*8), 3, 3, vertical) == "partial"
    samples = [160]*9
    for i in ([0, 3, 6] if vertical else [0, 1, 2]):
        samples[i] = 159
    assert check._pixels(bytes(samples), 3, 3, vertical) == "continuous"
    assert check._pixels(bytes(samples), 3, 3, not vertical) == "partial"
    with pytest.raises(ValueError):
        check._pixels(b"", 3, 3, vertical)


@pytest.mark.parametrize("vertical,clip,crop", [
    (True, (4.5, 12, 5.5, 28), (4.5, 272, 494.5, 12)),
    (False, (12, 4.5, 28, 5.5), (12, 294.5, 472, 4.5)),
])
def test_renderers_see_only_the_perimeter_strips(check, monkeypatch, vertical, clip, crop):
    from contextlib import nullcontext
    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(Rect=lambda *args: args, csGRAY="gray"))
    def mu(**kwargs):
        assert kwargs["clip"] == clip and kwargs["dpi"] == 576 and not kwargs["annots"]
        return SimpleNamespace(width=2, height=2, samples=bytes([0]*4))
    def render(**kwargs):
        assert kwargs["crop"] == crop and kwargs["scale"] == 8 and not kwargs["draw_annots"]
        image = SimpleNamespace(mode="L", width=2, height=2, tobytes=lambda: bytes([255]*4))
        return SimpleNamespace(to_pil=lambda: nullcontext(image), close=lambda: None)
    other = SimpleNamespace(rect=SimpleNamespace(width=500, height=300), get_pixmap=mu)
    third = SimpleNamespace(get_size=lambda: (500, 300), render=render)
    assert check._render(other, third, vertical, 5, 10, 30) == ("continuous", "clear")
    with pytest.raises(ValueError):
        check._render(other, third, vertical, 0, 10, 30)


@pytest.mark.parametrize("vectors,rasters,outcome", [
    (["continuous"]*2, ["continuous"]*2, "supported"),
    (["clear", "continuous"], ["continuous"]*2, "raster_only"),
    (["clear"]*2, ["clear"]*2, "gap"),
    (["continuous", "clear"], ["clear"]*2, "vector_only"),
    (["continuous"]*2, ["continuous", "partial"], "render_disagreement"),
    (["partial"]*2, ["partial"]*2, "interrupted"),
])
def test_two_independent_renders_required(check, vectors, rasters, outcome):
    assert check._side(vectors, rasters) == outcome


def frame():
    return SimpleNamespace(get_bbox=lambda: (0, 0, 500, 300), get_rotation=lambda: 0)


@pytest.mark.parametrize("gap,expected", [(0, "outside_open"), (1, "inside_open"),
                                          (2, "horizontal_open"), (3, "horizontal_open")])
def test_no_text_lookup_or_crop_inside_missing_box(check, monkeypatch, gap, expected):
    top = [(25*i+3, 10, 25*i+28, 30) for i in range(18)]
    lower = [(25*i+3, 30, 25*i+28, 50) for i in range(18)]
    cells = ["", "OTHER", "", "", "CODE"] + [""]*11 + ["DATE", ""]
    values = {lower[i]: cells[i] for i in (4, 16)}
    edges = [(3, 30, 3, 50), (28, 30, 28, 50), (3, 30, 28, 30), (3, 50, 28, 50)]
    segments = [e for i, e in enumerate(edges) if i != gap]
    miner = [dict(x0=a, top=b, x1=c, bottom=d, orientation="v" if a == c else "h")
             for a, b, c, d in segments]
    table = Table(SimpleNamespace(edges=miner), top + lower[1:])
    other = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=500, height=300),
                            get_textbox=values.__getitem__)
    monkeypatch.setattr(check.selected, "_segments", lambda page: segments)
    rendered = []
    def probe(page, third, vertical, pos, a, b):
        line = (pos, a, pos, b) if vertical else (a, pos, b, pos)
        assert line in edges
        rendered.append(line)
        return ("continuous" if line in segments else "clear",)*2
    monkeypatch.setattr(check, "_render", probe)
    status, sides = check._boundary(check.BA, table, table.rows[1].cells, cells, other, frame())
    assert status == expected and rendered == edges and sides[gap] == "gap"
    assert sides.count("supported") == 3


def test_shared_box_and_unproven_anchor_always_stop(check, monkeypatch):
    upper = [(50*i, 10, 50*i+50, 30) for i in range(8)]
    lower = [(50*i, 30, 50*i+50, 50) for i in range(8)]
    upper[0] = (0, 10, 50, 50)
    cells = ["", "", "", "", "CODE", "", "", "DAY"]
    # Simulate the Bari width so both independent anchor cells exist.
    upper.extend((50*i, 10, 50*i+50, 30) for i in range(8, 18))
    lower.extend((50*i, 30, 50*i+50, 50) for i in range(8, 18))
    cells.extend([""]*8 + ["DATE", ""])
    values = {lower[i]: cells[i] for i in (4, 16)}
    table = Table(None, upper + lower[1:])
    third = frame()
    third.get_bbox = lambda: (0, 0, 1000, 300)
    other = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=1000, height=300),
                            get_textbox=values.__getitem__, get_drawings=lambda: [])
    monkeypatch.setattr(check, "_render", lambda *args: pytest.fail("No shared cell raster"))
    boxes = list(table.rows[1].cells)
    assert check._boundary(check.BA, table, boxes, cells, other, third) == ("shared_or_offset", [])
    boxes[16] = None
    assert check._boundary(check.BA, table, boxes, cells, other, third) == ("anchor_open", [])


@pytest.mark.parametrize("second,last,hold", [
    ("DATE", "DATE", "three_exact"), ("D4TE", "DATE", "third_matches_first"),
    ("D4TE", "D4TE", "third_matches_second"), ("DATE", "DATe", "third_disagrees"),
    ("DATE", "DATE ", "third_disagrees"), ("D4TE", "TEST", "three_different"),
    ("", "DATE", "empty_view"),
])
def test_literal_third_reading_keeps_every_hold(check, second, last, hold):
    other = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=500, height=300), get_textbox=lambda box: second)
    def bounded(*args, errors):
        assert args == (1, 260, 20, 270) and errors == "strict"
        return last
    third = frame()
    third.get_textpage = lambda: SimpleNamespace(get_text_bounded=bounded, count_chars=lambda: 0, close=lambda: None)
    assert check._compare(other, third, [("DATE", (1, 30, 20, 40))]) == hold
    third.get_rotation = lambda: 90
    with pytest.raises(ValueError):
        check._compare(other, third, [("DATE", (1, 30, 20, 40))])


def test_printer_marks_are_never_removed(check, monkeypatch):
    # The PDF engine may invent a zero-area separator. A real mark must not be discarded.
    box = (0, 0, 10, 10)
    markers = [(1, 1, 3, 5), (3, 5, 3, 5)]
    page = SimpleNamespace(count_chars=lambda: 2, get_charbox=markers.__getitem__)
    raw = SimpleNamespace(FPDFText_GetUnicode=lambda page, i: ord("A "[i]), FPDFText_IsGenerated=lambda page, i: i)
    monkeypatch.setitem(sys.modules, "pypdfium2", SimpleNamespace(raw=raw))
    assert check._generated_separator(page, box, "A", "A ")
    markers[1] = (3, 5, 4, 7)
    assert not check._generated_separator(page, box, "A", "A ")
    raw.FPDFText_IsGenerated = lambda page, i: 0
    assert not check._generated_separator(page, box, "A", "A ")
    raw.FPDFText_GetUnicode = lambda page, i: ord("AX"[i])
    assert not check._generated_separator(page, box, "A", "AX")


def test_avellino_no_compensation_across_band_or_neighbour(check, monkeypatch):
    layout = check.prior.avellino._LISTED
    date = dict(top=2, x0=611, x1=665, bottom=8, value="DATE")
    code = dict(top=2, x0=264, x1=302, bottom=8, text="CODE")
    row = dict(identifier_field_raw="CODE")
    words = [code, dict(date, text="DATE")]
    monkeypatch.setattr(check.companies, "_identifier", lambda r: "CODE")
    monkeypatch.setattr(check, "_compare", lambda *args: "three_exact")
    def probe(codes):
        return check._avellino_probe(layout, words, None, None, codes, [date], date, (0, 10), row)
    assert probe([code]) == "three_exact"
    assert probe([code, code]) == "alignment_ambiguous"
    assert probe([dict(code, text="OTHER")]) == "anchor_unproved"
    assert probe([dict(code, x1=325)]) == "band_edge"
    words.append(dict(code, text="OTHER"))
    assert probe([code]) == "full_band_differs"


def test_repeated_evidence_pooled_once(check, monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdfium2", SimpleNamespace(PdfDocument=lambda b: Mock()))
    def checks(*args):
        verdict = ("outside_open", ["gap"]+["supported"]*3)
        rows = {str(i): [verdict]*(2 if i < 5 else 1) for i in range(8)}
        rows["0"][-1] = ("interrupted_rule", ["interrupted"]+["supported"]*3)
        return rows
    monkeypatch.setattr(check, "_macerata", checks)
    report = check._review(check.MC, b"", [], {})
    assert report["boundary_cards"] == {"outside_open": 7, "repeat_disagreement": 1}
    assert report["boundary_occurrences"] == {"outside_open": 12, "interrupted_rule": 1}
    assert report["sides"] == {"gap": 12, "supported": 39, "interrupted": 1}


def test_incomplete_group_suppresses_the_complement(check, monkeypatch, capsys, caplog):
    secrets = "RESTRICTED"
    current = []
    data = {}
    groups = {}
    for source, (_, n, _) in list(check.PINS.items()):
        raw = source.encode()
        sha = check.companies.digest(raw)
        current.append(dict(source_key=source, sha256=sha))
        data[sha] = raw
        groups[source] = [secrets]
        monkeypatch.setitem(check.PINS, source, (len(raw), n, check.prior._digest(current[-1])))
    def read(sha):
        print(secrets)
        logging.error(secrets)
        if data[sha] == check.MC.encode():
            raise SystemExit(secrets)
        return data[sha]
    store = Mock()
    store.read_digest_verified.side_effect = read
    monkeypatch.setattr(check, "_registry", lambda path: groups)
    monkeypatch.setattr(check, "_historic", lambda item, rows: (None, {}))
    monkeypatch.setattr(check, "_replay", lambda *args: None)
    monkeypatch.setattr(check.prior, "_documentary_targets", lambda *args: {})
    def report(source, *args):
        if source == check.BA:
            return dict(boundary_cards={"anchor_open": 1}, boundary_occurrences={"anchor_open": 1})
        return dict(anchors=Counter(three_exact=check.PINS[source][1]))
    monkeypatch.setattr(check, "_review", report)
    previous = logging.root.manager.disable
    result = check.run(store, None, current, [])
    assert result["reviewed"] == 8 and result["unverified"] == 8
    assert result["anchors"] == {"three_exact": 7}
    assert result["boundary_cards"] == result["boundary_occurrences"] == {}
    assert result["blocked"] == {check.MC: "original"}
    assert store.read_digest_verified.call_count == len(store.method_calls) == 5
    assert capsys.readouterr() == ("", "") and secrets not in caplog.text + json.dumps(result)
    assert logging.root.manager.disable == previous


def _generated_applicant(check, width, x=692, extra="", geometry=None):
    """Read an actual landscape PDF, always with an invented CSV-sensitive name."""
    import fitz
    import pdfplumber
    import pypdfium2
    from io import BytesIO
    from contextlib import closing

    code = next(f"1234567800{i}" for i in range(10) if check.companies.valid_number(f"1234567800{i}"))
    row = dict(identifier_field_raw=code, identifiers=[code], application_date="2026-03-01", name="-TEST")
    with fitz.open() as pdf:
        page = pdf.new_page(width=width, height=595.28)
        page.insert_text((111, 87), "-TEST", fontsize=8)
        page.insert_text((282, 87), code, fontsize=8)
        page.insert_text((x, 87), "01/03/2026", fontsize=8)
        if extra:
            page.insert_text((810, 87), extra, fontsize=8)
        raw = pdf.tobytes()
    av = check.prior.avellino
    with pdfplumber.open(BytesIO(raw)) as doc, fitz.open(stream=raw, filetype="pdf") as second, \
            closing(pypdfium2.PdfDocument(raw)) as third, closing(third[0]) as last:
        other = second[0]
        words = doc.pages[0].extract_words(x_tolerance=2, y_tolerance=3)
        date, = av._date_spans(words)
        codes = [w for w in words if w["text"] == code]
        block, = av._row_bounds([date], doc.pages[0].height)
        alt = [dict(x0=a, top=b, x1=c, bottom=d, text=t)
               for a, b, c, d, t, *_ in other.get_text("words", sort=True)]
        args = (codes, [date], date, block)
        baseline = check.prior._avellino_line(row, av._APPLICANTS, words, alt, *args)
        return baseline, check._avellino_probe(av._APPLICANTS, words, other, last, *args, row, doc.pages[0].width, geometry)


@pytest.mark.parametrize("width", [841.89, 842, 849.9, 850, 880])
def test_applicant_terminal_date_on_landscape_media(check, width):
    # PDFium can supply a generated separator. Keep the same diagnosis
    # as a sheet containing all 850 nominal points, never upgrade the name.
    before = _generated_applicant(check, 880)
    assert before[0] == "csv_prefix" and before[1] in ("generated_spacing", "three_exact")
    geometry = set()
    assert _generated_applicant(check, width, geometry=geometry) == before
    assert geometry == ({"outside_page"} if width < 850 else set())


@pytest.mark.parametrize("width", [841.89, 850, 880])
def test_terminal_date_never_trims_other_text(check, width):
    baseline, hold = _generated_applicant(check, width, extra="OTHER")
    assert baseline == "anchor_disagreement" and hold == "full_band_differs"


@pytest.mark.parametrize("start,stop,edge", [
    (687, 837, 841.8), (687, 841.8, None), (700, 842.1, None), (684, 800, None), (790, 760, None)])
def test_terminal_edge_takes_only_blank_exterior(check, start, stop, edge):
    second = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=842, height=595))
    third = SimpleNamespace(get_bbox=lambda: (4, 8, 845.8, 603), get_rotation=lambda: 0)
    assert check._terminal_edge(second, third, dict(x0=start, x1=stop), 687, 850, 841.9) == edge


@pytest.mark.parametrize("width", [840, 842.6, float("nan"), float("inf"), -1])
def test_bad_page_frame_cannot_be_clipped(check, width):
    second = SimpleNamespace(rotation=0, rect=SimpleNamespace(width=842, height=595))
    third = SimpleNamespace(get_bbox=lambda: (0, 0, 842, 595), get_rotation=lambda: 0)
    with pytest.raises(ValueError):
        check._terminal_edge(second, third, dict(x0=700, x1=777), 687, 850, width)
