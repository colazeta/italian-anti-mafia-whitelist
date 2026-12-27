"""Synthetic seven-column documents, including a real two-engine PDF replay."""
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_ragusa as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def row(i):
    return [f"PRIVATE {i}", "Comune di prova", "", key(i), "03/06/2026", "03/06/2027", ""]


def request(i):
    return [*row(i)[:4], "Attivita", "02/01/2026", ""]


def document(n, applicant):
    fitz = pytest.importorskip("fitz")
    with fitz.open() as pdf:
        page = pdf.new_page(width=842, height=595)
        x = [30, 180, 290, 400, 540, 630, 725, 815]
        y = 60
        table = [[f"Sezione {n}", "", "", "", "", "", ""],
                 ["Ragione sociale", "Sede legale", "Altra sede", "Codice fiscale",
                  "Attivita" if applicant else "Data iscrizione",
                  "Data istanza" if applicant else "Data scadenza", "Note"]]
        table.extend(request(i + 10) if applicant else row(i) for i in range(10))
        for edge in x:
            page.draw_line((edge, y), (edge, y + 24 * len(table)), width=0.5)
        for i in range(len(table) + 1):
            page.draw_line((x[0], y + i * 24), (x[-1], y + i * 24), width=0.5)
        for i, record in enumerate(table):
            for j, text in enumerate(record):
                if text:
                    page.insert_text((x[j] + 5, y + i * 24 + 14), text, fontsize=8)
        return pdf.tobytes()


@pytest.fixture
def docs(reader, monkeypatch):
    files = [document(i, i == 10) for i in range(11)]
    pins = [(name, "", sha256(raw).hexdigest(), len(raw)) for name, raw in zip(reader.census.COUNTS, files)]
    monkeypatch.setattr(reader.census, "PINS", pins)
    monkeypatch.setattr(reader.census, "COUNTS", {k: 10 for k in reader.census.COUNTS})
    monkeypatch.setattr(reader, "_PREVIOUS", 10)
    monkeypatch.setattr(reader, "_BASE", 10)
    return files


def test_replay_pdf_and_preserve_population(reader, docs, capsys):
    values = reader.diagnostics(*docs)
    assert values == dict(listed=10, applicant=10, listed_rows=100, applicant_rows=10, sections=10,
                          header_sections=10, aligned_geometry=100, applicant_agree_rows=10,
                          listed_agree_rows=100, valid_code=100, complete_dates=100, no_note=100,
                          named=100, listed_repetitions=90, listed_excluded_rows=0,
                          legacy_listed=10, legacy_headers=10, column_headers=10, name_headers=10,
                          seat_headers=10, code_headers=10, start_headers=10, expiry_headers=10)
    assert reader.review(*docs) == dict(listed=10, applicant=10, listed_rows=100, applicant_rows=10)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("kind", ["order", "missing", "extra", "bytes", "previous", "counts", "identity"])
def test_failed_checks_are_private(reader, docs, kind, monkeypatch, capsys):
    if kind == "order":
        docs.reverse()
    if kind == "missing":
        docs.pop()
    if kind == "extra":
        docs.append(docs[0])
    if kind == "bytes":
        docs[0] += b"!"
    if kind == "previous":
        monkeypatch.setattr(reader, "_PREVIOUS", 11)
    if kind == "counts":
        monkeypatch.setitem(reader.census.COUNTS, "i", 99)
    if kind == "identity":
        monkeypatch.setattr(reader, "_valid", lambda code: False)
    with pytest.raises(ValueError, match="^Ragusa private review failed$"):
        reader.review(*docs)
    assert capsys.readouterr() == ("", "")


def views(row, eligible=True):
    return tuple(row), tuple(row), True, eligible, eligible


@pytest.mark.parametrize("case", ["seat", "date", "note", "omitted", "number", "zero", "name", "overlap",
                                   "short", "future", "expired", "invalid", "checksum", "second", "same",
                                   "duplicate", "ink", "header"])
def test_all_occurrences_participate_in_conflicts(reader, case):
    listed = [row(0), row(0)]
    apps = [request(i) for i in range(1, 43)]
    if case == "seat":
        listed[1][1] = "Other"
    if case == "date":
        listed[1][4] = "04/06/2026"
    if case == "note":
        listed[1][6] = "Aggiornamento"
    if case == "omitted":
        listed[1][3] = ""
    if case == "name":
        apps[1][0] = "Private.0"
    if case == "overlap":
        apps[1][3] = key(0)
    if case == "short":
        apps[1][3] = key(0).lstrip("0")
    for item in listed:
        if case == "number":
            item[3] = key(0).lstrip("0")
        if case == "zero":
            item[3] = "00000000000"
        if case == "future":
            item[4] = "15/12/2026"
        if case == "expired":
            item[5] = "25/12/2026"
        if case == "invalid":
            item[5] = "31/02/2027"
        if case == "checksum":
            item[3] = "01234567890"
    groups = [([views(listed[0])], True), ([views(listed[1], case != "ink")], case != "header")]
    if case == "same":
        groups = [([views(r) for r in listed], True)]
    if case == "duplicate":
        groups[0][0].append(views(listed[0]))
    apps = [views(r) for r in apps]
    if case == "second":
        other = request(1)
        other[3] = key(0)
        apps[0] = apps[0][0], tuple(other), True, False, False
    result = reader._counts(groups, apps)
    assert result["listed"] == 0
    assert result["listed_excluded_rows"] == result["listed_rows"]


def test_nine_column_split_headings_read_in_individual_bands(reader):
    fitz = pytest.importorskip("fitz")
    import pdfplumber
    from io import BytesIO

    x = [30, 180, 290, 330, 365, 400, 540, 630, 725, 815]
    rows = [["Sezione", "", "", "", "", "", "", "", ""],
            ["Ragi", "Se", "", "", "", "Codice", "Data", "Data", "Note"],
            ["one", "de", "", "", "", "fis", "iscri", "scad", ""],
            ["socia", "lega", "", "", "", "ca", "zio", "en", ""],
            ["le", "le", "", "", "", "le", "ne", "za", ""],
            ["PRIVATE 0", "Comune", "", "", "", key(0), "03/06/2026", "03/06/2027", ""]]
    with fitz.open() as pdf:
        page = pdf.new_page(width=842, height=595)
        for edge in x:
            page.draw_line((edge, 50), (edge, 50 + 24 * len(rows)), width=0.5)
        for i in range(len(rows) + 1):
            page.draw_line((x[0], 50 + i * 24), (x[-1], 50 + i * 24), width=0.5)
        for i, record in enumerate(rows):
            for j, text in enumerate(record):
                if text:
                    page.insert_text((x[j] + 5, 64 + i * 24), text, fontsize=8)
        with pdfplumber.open(BytesIO(pdf.tobytes())) as source:
            body, previous, signs = reader._page(source.pages[0], page, True, False)
    assert not previous and all(signs) and len(body) == 1 and body[0][-1]


def test_wrong_column_or_text_from_body_cannot_fill_label(reader):
    boxes = [(n * 100, 30, (n + 1) * 100, 60) for n in range(7)]
    chars = [(20, 10, "Ragione"), (120, 10, "Sede"), (320, 10, "Fiscale"),
             (420, 10, "Iscrizione"), (620, 10, "Scadenza"), (520, 31, "Scadenza")]
    assert reader._signals(reader._bands(chars, boxes, 30)) == (True, True, True, True, False)


def test_exact_fourteen_retained_and_unverified_columns_veto(reader):
    apps = [views(request(i)) for i in range(100, 142)]
    legacy = ([views(row(i)) for i in range(14)], True, (False,) * 5)
    extra = ([views(row(i)) for i in range(14, 24)], False, (True,) * 5)
    failed = ([views(row(24))], False, (True, True, True, True, False))
    result = reader._expanded([legacy, extra, failed], apps)
    assert result["legacy_listed"] == 14 and result["listed"] == 24
    assert result["header_sections"] == 2 and result["column_headers"] == 1
    legacy[0].pop()
    with pytest.raises(ValueError):
        reader._expanded([legacy, extra, failed], apps)
