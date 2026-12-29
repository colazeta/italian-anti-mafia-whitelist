"""Synthetic source rows only. Real inputs here are the aggregate selection and its frozen pins."""
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_residual_names
    return fiscal_residual_names


def test_exact_seven_series_and_no_alternative_capture(check):
    from white_list_archive.publishing import presences

    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    scope = [item for item in selected if item["source_key"] in check.PINS]
    assert len(scope) == len(check.PINS) == 7
    assert len({i["authority_key"] for i in scope}) == 6
    assert sum(i["presences"] for i in scope) == 5281
    assert sum(n for _, n, _ in check.PINS.values()) == 11
    for item in scope:
        size, count, pin = check.PINS[item["source_key"]]
        assert size > 0 and count > 0 and check._digest(item) == pin
        assert check._digest(dict(item, reference_date="2099-12-01")) != pin
        assert check._digest(dict(item, sha256="f" * 64)) != pin


@pytest.mark.parametrize("name, result", [
    ("", "blank_both"), ("TEST SRL", "literal_review"), ("TEST$ SRL", "syntax_hold"),
    ("TEST PEC SRL", "mixed_field"), ("TEST VIA SACRA SRL", "address_clue"),
    ("TEST WWW.INVALID.IT", "embedded_value"), ("TEST 12345", "embedded_value"),
    *((mark + "TEST SRL", "csv_prefix") for mark in ("-", "+", "=", "@")),
])
def test_no_cleanup_or_replacement(check, name, result):
    assert check._reason(name) == result


@pytest.mark.parametrize("scope", ["listed", "applicants"])
@pytest.mark.parametrize("change, result", [
    ("none", "csv_prefix"), ("dates", "anchor_disagreement"), ("codes", "anchor_disagreement"),
    ("date", "anchor_disagreement"), ("second_code", "anchor_disagreement"),
    ("other_name", "name_disagreement"), ("other_date", "anchor_disagreement"),
    ("invalid_code", "anchor_disagreement"), ("outside_band", "name_disagreement"),
])
def test_avellino_code_and_date_are_unique_in_both_roles(check, scope, change, result):
    def word(x, text):
        return dict(x0=x, x1=x + 20, top=13, bottom=18, text=text)

    code = next(f"1234567800{i}" for i in range(10) if check.companies.valid_number(f"1234567800{i}"))
    if change == "invalid_code":
        code = "0" * 11
    listed = scope == "listed"
    layout = check.avellino._LISTED if listed else check.avellino._APPLICANTS
    record = dict(identifier_field_raw=code, identifiers=[code], name="-TEST")
    record["observed_expiry_date" if listed else "application_date"] = "2026-03-01"
    words = [word(105, "-TEST"), word(283, code), word(620 if listed else 700, "01/03/2026")]
    anchor = dict(top=13, value="01/03/2026")
    dates, codes, other = [anchor], [words[1]], list(map(dict, words))
    if change == "dates":
        dates.append(dict(top=15))
    if change == "codes":
        codes.append(dict(top=14))
    if change == "date":
        anchor["value"] = "02/03/2026"
    if change == "second_code":
        other[1]["text"] = "OTHER"
    if change == "other_name":
        other[0]["text"] = "TEST"
    if change == "other_date":
        other[2]["text"] = "02/03/2026"
    if change == "outside_band":
        other[0].update(top=30, bottom=40)
    assert check._avellino_line(record, layout, words, other, codes, dates, anchor, (10, 20)) == result


def _documentary_case(check, monkeypatch, source):
    day = "2026-12-21"
    item = dict(source_key=source, reference_date=day, population_scope="listed", presences=2,
                register_key="demo-white-list", authority_key="demo")
    rows, summary = [], []
    for i in (1, 2):
        stamp = f"2026-03-0{i}"
        position = f"{source}/{day}/{i}"
        card = dict(position=position, listed=stamp)
        if i == 2:
            card.update(name="", form="", identifier="", source_codes=[], sections=[], expiry="",
                        application="", status="documented_listing", status_text="documented_listing")
        summary.append(card)
        row = dict(item, name="TEST")
        if source == check.REGGIO:
            row.update(record_locator=f"{source}/p1/r{i}", observed_listing_date=stamp)
        else:
            occurrence = dict(page=1, table=1, row=i, cells=["TEST", "", "", f"0{i}/03/2026"] + [""] * 12)
            row.update(record_locator=position, occurrences=[occurrence])
        rows.append(row)
    pin = check._digest(sorted(summary, key=check.companies.encode))
    monkeypatch.setitem(check.DOCUMENTARY, source, ({(1, 2)}, pin))
    return item, rows


@pytest.mark.parametrize("area", ["REGGIO", "RIMINI"])
def test_full_projection_not_ordinal_alone(check, monkeypatch, area):
    source = getattr(check, area)
    item, rows = _documentary_case(check, monkeypatch, source)
    assert check._documentary_targets(item, rows) == {(1, 2): ("TEST", "2026-03-02")}
    for bad in [rows[:1], rows[::-1], [rows[1], rows[1]], [dict(rows[0], population_scope="applicant"), rows[1]],
                [dict(rows[0], record_locator="OTHER"), rows[1]]]:
        with pytest.raises(ValueError):
            check._documentary_targets(item, bad)
    if area == "REGGIO":
        rows[0]["observed_listing_date"] = "2026-03-04"
    else:
        rows[0]["occurrences"][0]["cells"][3] = "04/03/2026"
    with pytest.raises(ValueError):
        check._documentary_targets(item, rows)


@pytest.mark.parametrize("change", ["duplicate", "moved", "other_table", "other_name", "invalid_date"])
def test_rimini_rejects_repeated_or_moved_occurrences(check, monkeypatch, change):
    item, rows = _documentary_case(check, monkeypatch, check.RIMINI)
    occurrence = rows[1]["occurrences"][0]
    if change == "duplicate":
        rows[1]["occurrences"].append(occurrence)
    if change == "moved":
        occurrence["row"] = 3
    if change == "other_table":
        occurrence["table"] = 2
    if change == "other_name":
        occurrence["cells"][0] = "OTHER"
    if change == "invalid_date":
        occurrence["cells"][3] = "31/02/2026"
    with pytest.raises(ValueError):
        check._documentary_targets(item, rows)


@pytest.mark.parametrize("result", ["anchor_disagreement", "unequal_boundary", "missing_boundary", "literal_review",
                                    "glyph_only_review", "name_disagreement", "mixed_field"])
def test_documentary_name_requires_aligned_boundaries_and_date(check, monkeypatch, result):
    import documentary_fiscal

    cells = ["TEST PEC" if result == "mixed_field" else "TEST", "01/03/2026"]
    boxes = [(0, 0, 40, 20), (40, 0, 80, 20)]
    other = dict(zip(boxes, cells, strict=True))
    reader = SimpleNamespace(get_textbox=other.__getitem__)
    if result in {"name_disagreement", "glyph_only_review", "anchor_disagreement"}:
        other[boxes[0]] = "DIFFERENT"
        glyphs = "TEST" if result == "glyph_only_review" else "OTHER"
        monkeypatch.setattr(documentary_fiscal, "character_readback", lambda *_: glyphs)
    if result == "anchor_disagreement":
        other[boxes[1]] = "02/03/2026"
    if result == "missing_boundary":
        boxes[0] = None
    if result == "unequal_boundary":
        boxes[0] = (0, 0, 40, 40)
    assert check._documentary_read(reader, boxes, cells, 1) == result


@pytest.mark.parametrize("change", ["text", "inline", "formula", "foreign", "negative", "entity", "duplicate"])
def test_catania_only_two_explicit_cells_without_formulas(check, tmp_path, change):
    path = tmp_path / "source.xlsx"
    name = '<c r="A3" t="s"><v>0</v></c>'
    if change == "inline":
        name = '<c r="A3" t="inlineStr"><is><t>TEST</t></is></c>'
    if change == "formula":
        name = '<c r="A3" t="s"><f>OTHER</f><v>0</v></c>'
    if change == "negative":
        name = '<c r="A3" t="s"><v>-1</v></c>'
    if change == "duplicate":
        name *= 2
    header = '<!DOCTYPE a>' if change == "entity" else ''
    code = '<c r="E4"><v>123</v></c>' if change == "foreign" else '<c r="E3"><v>123</v></c>'
    with ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", "<sst><si><r><t>TE</t></r><r><t>ST</t></r></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'{header}<s><sheetData><row r="3">{name}{code}</row></sheetData></s>')
    if change in {"text", "inline"}:
        assert check._excel_values(path, 3) == ["TEST", "123"]
    else:
        with pytest.raises(ValueError):
            check._excel_values(path, 3)


@pytest.mark.parametrize("change, result", [
    ("none", "blank_both"), ("name", "name_disagreement"), ("date", "anchor_disagreement"),
    ("merged", "anchor_disagreement"), ("missing", "anchor_disagreement"), ("extra", "anchor_disagreement")
])
def test_chieti_all_sector_repetitions_must_agree(check, monkeypatch, change, result):
    from white_list_archive.parsers import chieti_legacy_doc as source

    row = ["", "SEAT", "TEST FIELD", "01/03/2026", "01/03/2027", ""]
    monkeypatch.setattr(source, "_antiword_docbook", lambda _: None)
    monkeypatch.setattr(source, "_listed_rows", lambda _: [("A", row), ("B", row)])
    second = [(row.copy(), change == "merged"), (row.copy(), False)]
    if change == "name":
        second[1][0][0] = "OTHER"
    if change == "date":
        second[1][0][3] = "OTHER"
    if change == "missing":
        second.pop()
    if change == "extra":
        second.append((row.copy(), False))
    monkeypatch.setattr(check, "_writer_rows", lambda _: iter(second))
    assert check._chieti(None, dict(name="", identifier_field_raw="TEST FIELD")) == result


@pytest.mark.parametrize("error, gate", [
    ("selection", "selection"), ("registry", "registry"), ("length", "original"), ("digest", "original"),
    ("storage", "original"), ("physical", "physical"), ("leak", "physical"), ("missing", "physical"),
])
def test_hold_and_redact_one_series_while_reviewing_the_next(check, monkeypatch, capsys, caplog, error, gate):
    private = "PRIVATE"
    payload = b"pinned"
    sha = check.companies.digest(payload)
    item = dict(source_key="bari-applicants", authority_key="bari", register_key="demo", sha256=sha,
                population_scope="applicant", reference_date="2026-08-31", presences=1)
    doc, rows = _documentary_case(check, monkeypatch, check.REGGIO)
    doc["sha256"] = check.companies.digest(b"other")
    monkeypatch.setattr(check, "PINS", {item["source_key"]: (len(payload), 1, check._digest(item)),
                                        check.REGGIO: (5, 1, check._digest(doc))})

    def fail():
        print(private)
        logging.error(private)
        raise SystemExit(private)

    def registry(_):
        if error == "registry":
            fail()
        return [dict(item, capture_sha256=sha)], [item]

    def read(digest):
        if digest == doc["sha256"]:
            return b"other"
        if error == "storage":
            fail()
        return {"length": b"short", "digest": b"copied"}.get(error, payload)

    def historical(path, *_):
        assert path.read_bytes() == payload
        if error == "physical":
            fail()
        return [private] if error == "leak" else []

    monkeypatch.setattr(check, "_registry", registry)
    monkeypatch.setattr(check, "_historical", historical)
    monkeypatch.setattr(check, "_documentary", lambda *_: ["literal_review"])
    first = dict(item, reference_date="2099-01-01") if error == "selection" else item
    prior = logging.root.manager.disable
    result = check.run(SimpleNamespace(read_digest_verified=read), None, [first, doc], rows)
    assert logging.root.manager.disable == prior
    assert result["series"][first["source_key"]] == dict(expected=1, unverified=True, gate=gate)
    assert result["series"][check.REGGIO] == dict(expected=1, outcomes={"literal_review": 1})
    assert result["expected"] == 2 and result["reviewed"] == result["unverified"] == 1
    assert result["approvals"] == result["publications"] == 0
    assert capsys.readouterr() == ("", "") and private not in caplog.text + json.dumps(result)


def test_chieti_private_conversion_does_not_inherit_credentials(check, monkeypatch, tmp_path):
    source = tmp_path / "source.doc"
    source.write_bytes(b"synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "never-inherit")
    monkeypatch.setattr(check.shutil, "which", lambda _: "/usr/bin/libreoffice")
    directories = []

    def convert(command, *, cwd, stdin, stdout, stderr, timeout, check, env):
        base = Path(cwd)
        directories.append(base)
        assert base.stat().st_mode & 0o077 == 0
        assert env["HOME"] == env["TMPDIR"] == cwd and "AWS_SECRET_ACCESS_KEY" not in env
        assert "DisableMacrosExecution" in (base / "profile/user/registrymodifications.xcu").read_text()
        assert check and timeout and stdin == stdout == stderr == -3
        assert command[-1] == str(source) and "--headless" in command
        row = "<tc><t>TEST</t></tc>" * 6
        with ZipFile(base / "source.docx", "w") as archive:
            archive.writestr("word/document.xml", f"<doc><tbl><tr>{row}</tr><tr><vMerge/>{row}</tr></tbl></doc>")

    monkeypatch.setattr(check.subprocess, "run", convert)
    assert list(check._writer_rows(source)) == [(["TEST"] * 6, False), (["TEST"] * 6, True)]
    assert len(directories) == 1 and not directories[0].exists()


@pytest.mark.parametrize("dark,expected", [(True, "blank_ink_review"), (False, "blank_no_dark_marks")])
def test_bari_blank_needs_separate_ink_check(check, monkeypatch, dark, expected):
    import sys
    from contextlib import nullcontext
    import pdfplumber

    cells = [""] * 18
    cells[4], cells[16] = "TEST", "03/04/2026"
    boxes = [(i * 50, 20, i * 50 + 50, 35) for i in range(len(cells))]
    table = SimpleNamespace(extract=lambda: [["header"]] * 3 + [cells],
                            rows=[SimpleNamespace(cells=boxes)] * 4)
    page = SimpleNamespace(rotation=0, width=900, height=50, find_tables=lambda: [table])
    second = SimpleNamespace(rotation=0, rect=page,
                             get_textbox=dict(zip(boxes, cells, strict=True)).__getitem__,
                             get_pixmap=lambda **_: SimpleNamespace(samples=bytes([0 if dark else 255])))

    class Rect:
        is_empty = False

        def __init__(self, value):
            assert value == boxes[0]

        def __add__(self, inset):
            assert inset == (2, 2, -2, -2)
            return self

    monkeypatch.setattr(pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=[page] * 14)))
    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda _: nullcontext([second] * 14),
                                                             Rect=Rect, csGRAY=1))
    row = dict(source_row_ordinal=1, name="", identifier_field_raw="TEST", application_date="2026-04-03")
    assert check._bari(None, row) == expected
    for changes in (dict(source_row_ordinal=2), dict(identifier_field_raw="OTHER"), dict(name="OTHER")):
        with pytest.raises(ValueError):
            check._bari(None, dict(row, **changes))


def test_historical_review_needs_exact_selected_batch_and_blank_card(check, monkeypatch):
    from white_list_archive.publishing import public_national_registry as registry

    day, source = "2026-08-31", "bari-applicants"
    item = dict(source_key=source, authority_key="bari")
    row = dict(source_key=source, source_row_ordinal=1, reference_date=day, source_status="pending",
               name="", application_date="2026-06-30")
    card = dict(position=f"{source}/{day}/1", name="", form="", identifier="", source_codes=[],
                status="pending", status_text="pending", application="2026-06-30", expiry="", listed="", sections=[])
    monkeypatch.setattr(check.small_positions, "APPROVED", {(source, day, 1): ("", check._digest(card))})
    assert check._vacant(row)
    assert not check._vacant(dict(row, application_date="2026-06-29"))
    batch = SimpleNamespace(records=[row], diagnostics=dict(public_records=1))
    monkeypatch.setattr(registry, "_parse_source", lambda *_: batch)
    monkeypatch.setattr(check, "_bari", lambda *_: "blank_ink_review")
    assert check._historical(None, item, [row], item) == ["blank_ink_review"]
    with pytest.raises(ValueError):
        check._historical(None, item, [dict(row, source_row_ordinal=2)], item)
    with pytest.raises(ValueError):
        row["application_date"] = "2026-06-29"
        check._historical(None, item, [row], item)
