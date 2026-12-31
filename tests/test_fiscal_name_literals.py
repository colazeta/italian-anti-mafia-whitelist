"""Synthetic anchors, workbook, supplement and receipt boundaries only."""
from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
import logging
from pathlib import Path
from struct import pack_into
import subprocess
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import pytest


@pytest.fixture
def witness(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_name_literals
    return fiscal_name_literals


PRIVATE = "SYNTHETIC PRIVATE CELL"
IDENTIFIER = "01234567897"
HEADING = ("Sede legale", "C.F. / P.IVA", "Data iscrizione", "Scadenza", "Note")
FIELDS = ("Sede fittizia", IDENTIFIER, "01/09/2026", "31/08/2027", "")
CLUE = "Esempio Via Prova"


def word_streams(rows):
    # Minimal Word 97 FIB, CLX and PAPX with one FKP. The trailing 0x07
    # carries sprmPFTtp. A blank sixth cell has an independent mark.
    text, cuts = "", [512]
    for row in rows:
        text += "\x07".join(row) + "\x07\x07"
        cuts.extend((510 + 2*len(text), 512 + 2*len(text)))
    word = bytearray(4608)
    pack_into("<HH", word, 0, 0xa5ec, 0xc1)
    for pos, value in ((32, 14), (62, 22), (152, 93)):
        pack_into("<H", word, pos, value)
    pack_into("<I", word, 76, len(text))
    pack_into("<II", word, 154+13*8, 0, 12)
    pack_into("<II", word, 154+33*8, 12, 21)
    table = bytearray(33)
    pack_into("<III", table, 0, 512, cuts[-1], 8)
    pack_into("<BIII", table, 12, 2, 16, 0, len(text))
    pack_into("<I", table, 27, 512)
    word[512:cuts[-1]] = text.encode("utf-16le")
    pack_into(f"<{len(cuts)}I", word, 4096, *cuts)
    for i in range(len(rows)):
        word[4096+4*len(cuts)+13*(2*i+1)] = 150
    word[4396:4402] = bytes.fromhex("030000172401")
    word[-1] = len(cuts)-1
    return word, table, b""


def test_native_omits_first_column_and_keeps_real_boundaries(witness, monkeypatch):
    rows = [("Titolo\rRagione sociale", *HEADING), (PRIVATE, *FIELDS), ("Altro\r" + PRIVATE, *FIELDS)]
    clean = witness._clean

    def guarded(text):
        assert PRIVATE not in text
        return clean(text)

    monkeypatch.setattr(witness, "_clean", guarded)
    data = list(witness._native_rows(*word_streams(rows)))
    assert data == [(True, HEADING), (False, FIELDS), (True, FIELDS)]
    closed = witness._census(data, Counter({FIELDS: 1}), FIELDS)[0]
    assert closed["header"] == "review" and closed["anchors"] == "header_review"
    assert witness._census(data[:2], Counter({FIELDS: 1}), FIELDS)[0]["header"] == "local"


@pytest.mark.parametrize("drift", ["short", "long", "lost_mark", "encrypted"])
def test_native_unresolved_boundaries_are_never_completed_by_position(witness, drift):
    row = (PRIVATE, *FIELDS)
    if drift == "short":
        row = row[:-1]
    if drift == "long":
        row += ("",)
    word, table, data = word_streams([row])
    if drift == "lost_mark":
        word[4096+12+13] = 0
    if drift == "encrypted":
        pack_into("<H", word, 10, 0x100)
    with pytest.raises(ValueError):
        list(witness._native_rows(word, table, data))


def test_large_doc_exception_is_exclusive_to_the_selected_original(witness, monkeypatch):
    from xlrd import compdoc

    monkeypatch.setattr(compdoc, "CompDoc", lambda *a, **k: pytest.fail("No unbound DOC reader"))
    for size in (2_552_320, 2_600_448):
        with pytest.raises(ValueError):
            witness._native(bytes(size))


def writer_table(rows):
    root = ET.Element("document")
    table = ET.SubElement(root, "tbl")
    for fields in rows:
        row = ET.SubElement(table, "tr")
        for value in (PRIVATE, *fields):
            cell = ET.SubElement(row, "tc")
            paragraph = ET.SubElement(cell, "p")
            ET.SubElement(ET.SubElement(paragraph, "r"), "t").text = value
    return root


@pytest.mark.parametrize("flag", ["gridSpan", "vMerge", "instrText", "vanish", "del", "drawing"])
def test_writer_skip_undecidable_rows_before_reading_any_field(witness, monkeypatch, flag):
    root = writer_table([HEADING, (PRIVATE, *FIELDS[1:]), FIELDS])
    ET.SubElement(root[0][1][2], flag)
    clean = witness._clean

    def guarded(value):
        assert PRIVATE not in value
        return clean(value)

    monkeypatch.setattr(witness, "_clean", guarded)
    assert list(witness._writer_anchors(root)) == [(True, HEADING), (True, None), (True, FIELDS)]


def test_writer_run_splits_do_not_invent_spaces_or_change_cell_boundaries(witness):
    root = writer_table([HEADING, FIELDS])
    row = root[0][1]
    paragraph = row[2][0]
    paragraph[0][0].text = IDENTIFIER[:5]
    ET.SubElement(ET.SubElement(paragraph, "r"), "t").text = IDENTIFIER[5:]
    # Formatting-only tabs are not visible characters.
    properties = ET.SubElement(paragraph, "pPr")
    ET.SubElement(ET.SubElement(properties, "tabs"), "tab")
    assert list(witness._writer_anchors(root)) == [(True, HEADING), (False, FIELDS)]


@pytest.mark.parametrize("separator", ["space", "tab", "br", "cr", "paragraph"])
def test_writer_retains_explicit_separators_instead_of_joining_identifiers(witness, separator):
    root = writer_table([HEADING, FIELDS])
    cell = root[0][1][2]
    paragraph = cell[0]
    paragraph[0][0].text = IDENTIFIER[:5] + (" " if separator == "space" else "")
    if separator == "paragraph":
        paragraph = ET.SubElement(cell, "p")
    elif separator != "space":
        ET.SubElement(paragraph[0], separator)
    ET.SubElement(ET.SubElement(paragraph, "r"), "t").text = IDENTIFIER[5:]
    actual = list(witness._writer_anchors(root))[1][1]
    assert actual[1] == IDENTIFIER[:5] + " " + IDENTIFIER[5:]
    assert actual != FIELDS


@pytest.mark.parametrize("tag", ["sym", "noBreakHyphen", "softHyphen", "footnoteReference", "page_break"])
def test_writer_unsupported_run_content_holds_row_and_resets_context(witness, tag):
    root = writer_table([HEADING, FIELDS, FIELDS])
    run = root[0][1][2][0][0]
    if tag == "page_break":
        ET.SubElement(run, "br", {"type": "page"})
    else:
        ET.SubElement(run, tag)
    assert list(witness._writer_anchors(root)) == [(True, HEADING), (True, None), (True, FIELDS)]


def test_literal_sector_ledger_requires_every_occurrence_and_comparison_field(witness):
    expected = Counter({FIELDS: 1333})
    header = [(True, HEADING)]
    rows = header + [(False, FIELDS)]*1352
    state, _ = witness._census(rows, expected, FIELDS)
    assert state == dict(coverage="literal_cover", anchors="literal", header="local")
    assert witness._census(rows[:-1], expected, FIELDS)[0]["coverage"] == "incomplete"
    assert witness._census(rows[:5], expected, FIELDS)[0]["anchors"] == "below_minimum"
    rows[-1] = (False, (FIELDS[0].upper(), *FIELDS[1:]))
    state, _ = witness._census(rows, expected, FIELDS)
    assert state["anchors"] == state["coverage"] == "compacted_only"
    rows[-1] = (False, (FIELDS[0], IDENTIFIER + " ", *FIELDS[2:]))
    assert witness._census(rows, expected, FIELDS)[0]["anchors"] == "key_variant"
    rows[-1] = (False, (*FIELDS[:-1], "Altro"))
    assert witness._census(rows, expected, FIELDS)[0]["anchors"] == "other_fields"


@pytest.mark.parametrize("other,decision", [
    ([FIELDS], "literal"), ([FIELDS, FIELDS], "multiplicity"), ([], "review"),
    ([(FIELDS[0].upper(), *FIELDS[1:])], "compacted_only"), ([(*FIELDS[:-1], "Altro")], "other_fields"),
])
def test_word_comparisons_do_not_reconstruct_names(witness, monkeypatch, other, decision):
    monkeypatch.setattr(witness, "_reference", lambda rows, target: (Counter({FIELDS: 1}), FIELDS))
    monkeypatch.setattr(witness, "_native", lambda raw: [(True, HEADING), (False, FIELDS)])
    monkeypatch.setattr(witness, "_writer", lambda path: [(True, HEADING)] + [(False, row) for row in other])
    report = witness._chieti(None, None, [], {})
    assert report["comparison"] == decision
    assert IDENTIFIER not in json.dumps(report) and FIELDS[0] not in json.dumps(report)


@pytest.mark.parametrize("failure", ["native", "writer"])
def test_failed_word_reader_preserves_the_independent_measurement(witness, monkeypatch, failure):
    def fail(_):
        raise ValueError(PRIVATE)

    monkeypatch.setattr(witness, "_reference", lambda rows, target: (Counter({FIELDS: 1}), FIELDS))
    for role in ("native", "writer"):
        monkeypatch.setattr(witness, "_" + role, fail if role == failure else
                            lambda _: [(True, HEADING), (False, FIELDS)])
    result = witness._validate(witness.WORD, witness._chieti(None, None, [], {}))
    other = "writer" if failure == "native" else "native"
    assert result[failure] == "reader_hold" and result[other]["anchors"] == "literal"
    assert result["comparison"] == "review" and PRIVATE not in json.dumps(result)
    report = dict(witness.CLOSED, originals={witness.WORD: result, witness.SHEET: "layout_review"},
                  supplement=dict(syntax="character_class", name_validated=False, original_reads=0))
    assert not witness.complete(report)


def sheet_data(value=CLUE, edit=None):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Foglio1"
    sheet["A2"], sheet["E2"] = "RAGIONE SOCIALE", "CODICE FISCALE/PARTITA IVA"
    sheet["A3"], sheet["E3"] = value, IDENTIFIER
    sheet["B3"] = PRIVATE
    if edit:
        edit(sheet)
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def target(name=CLUE):
    return dict(name=name, identifier_field_raw=IDENTIFIER, source_row_ordinal=1)


@pytest.mark.parametrize("value,kind", [(CLUE, "continuous_text"), ("  " + CLUE, "spacing_only"),
                                         ("Esempio\nVia Prova", "control_or_break")])
def test_address_clue_preserves_breaks_and_never_uses_adjacent_cells(witness, monkeypatch, value, kind):
    get = witness.excel._value

    def guarded(node, shared):
        assert node.get("r") in {"A2", "E2", "A3", "E3"}
        return get(node, shared)

    monkeypatch.setattr(witness.excel, "_value", guarded)
    assert witness._catania(sheet_data(value), target()) == kind


def test_rich_text_is_held_even_if_the_complete_string_agrees(witness):
    out = BytesIO()
    with ZipFile(BytesIO(sheet_data())) as source, ZipFile(out, "w") as archive:
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content = content.replace(b"<t>Esempio Via Prova</t>", b"<r><t>Esempio </t></r><r><t>Via Prova</t></r>")
            archive.writestr(name, content)
    assert witness._catania(out.getvalue(), target()) == "rich_text"


@pytest.mark.parametrize("problem", ["hidden", "height", "merged", "formula", "mask", "anchor", "header",
                                     "conditional"])
def test_geometry_and_fiscal_anchor_precede_name_query(witness, monkeypatch, problem):
    def edit(sheet):
        if problem == "hidden":
            sheet.column_dimensions["A"].hidden = True
        if problem == "height":
            sheet.row_dimensions[3].hidden = True
        if problem == "merged":
            sheet.merge_cells("A3:B3")
        if problem == "formula":
            sheet["E3"] = "=1234"
        if problem == "mask":
            sheet["A3"].number_format = ";;;"
        if problem == "anchor":
            sheet["E3"] = "unrelated"
        if problem == "header":
            sheet["A2"] = "Nuova colonna"
        if problem == "conditional":
            from openpyxl.formatting.rule import FormulaRule
            sheet.conditional_formatting.add("A3:B4", FormulaRule(formula=["A3=1"]))

    get = witness.excel._value

    def guarded(node, shared):
        assert node.get("r") != "A3"
        return get(node, shared)

    monkeypatch.setattr(witness.excel, "_value", guarded)
    raw = sheet_data(edit=edit)
    if problem == "header":
        with pytest.raises(ValueError):
            witness._catania(raw, target())
    else:
        assert witness._catania(raw, target()) == ("anchor_review" if problem == "anchor" else "layout_review")


def rimini_case(witness, monkeypatch):
    import documentary_fiscal

    item = dict(source_key=witness.prior.RIMINI, reference_date="2026-12-21", authority_key="rimini",
                register_key="demo", population_scope="listed", presences=2)
    cards, rows = [], []
    for i, name in enumerate(("TEST", "TEST$ SRL"), 1):
        locator = f"{item['source_key']}/{item['reference_date']}/{i}"
        card = dict(position=locator, listed=f"2026-03-0{i}")
        if i == 2:
            card.update(name="", form="", identifier="", source_codes=[], sections=[], expiry="",
                        application="", status="documented_listing", status_text="documented_listing")
        cards.append(card)
        occurrence = dict(page=1, table=1, row=i, cells=[name, "", "", f"0{i}/03/2026"] + [""]*12)
        rows.append(dict(item, name=name, record_locator=locator, occurrences=[occurrence]))
    monkeypatch.setattr(documentary_fiscal, "scope", lambda area, series: item)
    prior = witness.prior
    monkeypatch.setitem(prior.PINS, prior.RIMINI, (1000, 1, prior._digest(item)))
    pin = prior._digest(sorted(cards, key=witness.companies.encode))
    monkeypatch.setitem(prior.DOCUMENTARY, prior.RIMINI, ({(1, 2)}, pin))
    return [item], rows


@pytest.mark.parametrize("drift", ["extra", "name", "table", "date", "role", "risk"])
def test_supplement_verifies_the_full_ledger_without_any_original(witness, monkeypatch, drift):
    current, rows = rimini_case(witness, monkeypatch)
    assert witness._rimini(current, rows) == "character_class"
    if drift == "extra":
        rows.append(rows[1])
    if drift == "name":
        rows[1]["name"] = "DERIVED"
    if drift == "table":
        rows[1]["occurrences"][0]["table"] = 2
    if drift == "date":
        rows[0]["occurrences"][0]["cells"][3] = "03/03/2026"
    if drift == "role":
        rows[0]["population_scope"] = "applicant"
    if drift == "risk":
        rows[1]["name"] = rows[1]["occurrences"][0]["cells"][0] = "-TEST"
    with pytest.raises(ValueError):
        witness._rimini(current, rows)


@pytest.mark.parametrize("value,outcome", [("A", "length"), ("TEST$ SRL", "character_class"),
                                            ("TEST\u200b", "nonprintable"), ("12", "alphabet"),
                                            ("OMISSIS", "other_syntax")])
def test_syntax_is_a_category_only(witness, value, outcome):
    assert witness._syntax(value) == outcome


@pytest.fixture
def case(witness, monkeypatch):
    records, configs, current, blobs = [], [], [], {}
    prior = witness.prior
    for source in witness.PINS:
        word = source == witness.WORD
        raw = bytes.fromhex("d0cf11e0a1b11ae1") if word else b"PK\x03\x04"
        digest = witness.companies.digest(raw)
        blobs[digest] = raw
        if word:
            monkeypatch.setattr(witness, "DOC", digest)
        attrs = dict(source_key=source, authority_key=source.split("-")[0], register_key="demo",
                     reference_date="2026-09-18" if word else "2026-11-06", population_scope="listed")
        cfg, item = dict(attrs, sha256=digest), dict(attrs, sha256=digest, presences=2)
        selected = [dict(attrs, source_row_ordinal=i, capture_sha256=digest, identifier_field_raw=IDENTIFIER,
                         name=PRIVATE if i == 1 else "" if word else CLUE) for i in (1, 2)]
        monkeypatch.setitem(witness.PINS, source, (prior._digest(cfg), prior._digest(selected), 2))
        monkeypatch.setitem(prior.PINS, source, (len(raw), 1, prior._digest(item)))
        configs.append(cfg)
        current.append(item)
        records.extend(selected)
    monkeypatch.setattr(prior, "_vacant", lambda r: r["source_row_ordinal"] == 2)
    monkeypatch.setattr(prior, "_registry", lambda path: (records, configs))
    return SimpleNamespace(records=records, configs=configs, current=current, blobs=blobs)


@pytest.mark.parametrize("drift", ["series", "config", "name", "other_row", "order", "duplicate_card"])
def test_selection_binds_all_historical_rows_not_only_vacancy(witness, case, drift):
    args = witness.WORD, case.current, case.records, case.configs
    assert witness._selection(*args) == case.configs[0]
    if drift == "series":
        case.current[0]["reference_date"] = "2026-12-28"
    if drift == "config":
        case.configs[0]["population_scope"] = "applicant"
    if drift == "name":
        case.records[1]["name"] = PRIVATE
    if drift == "other_row":
        case.records[0]["name"] = ""
    if drift == "order":
        case.records.reverse()
    if drift == "duplicate_card":
        case.current.append(case.current[0])
    with pytest.raises(ValueError):
        witness._selection(*args)


def word_result():
    row = dict(coverage="literal_cover", anchors="literal", header="local")
    return dict(native=row.copy(), writer=dict(row, anchors="other_fields"), comparison="other_fields")


def test_isolated_child_envelope_validates_before_and_after_read(witness, case, monkeypatch):
    calls = []

    def execute(command, **opts):
        assert opts["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert opts["stderr"] == subprocess.DEVNULL and opts["timeout"] <= 200 and opts["check"]
        assert command[1:3] == ["-I", "-B"] and command[-2:] == ["--read", witness.WORD]
        calls.append(True)
        return SimpleNamespace(stdout=json.dumps(word_result()).encode())

    monkeypatch.setattr(subprocess, "run", execute)
    cfg = case.configs[0]
    raw = case.blobs[cfg["sha256"]]
    report = witness._compare(raw, cfg)
    assert report == word_result()
    with pytest.raises(ValueError):
        witness._compare(raw + b"!", cfg)
    assert len(calls) == 1
    report["writer"]["data"] = PRIVATE
    with pytest.raises(ValueError):
        witness._validate(witness.WORD, report)


@pytest.mark.parametrize("problem", [None, "selection", "raw", "conversion", "field", "syntax", "extra"])
def test_comparison_is_read_only_sanitized_and_independent(witness, case, monkeypatch, capsys, problem):
    seen = []

    class Store:
        def read_digest_verified(self, digest):
            assert digest not in seen
            seen.append(digest)
            if problem == "raw" and digest == witness.DOC:
                return bytes(len(case.blobs[digest]))
            return case.blobs[digest]

    def compare(raw, cfg):
        print(PRIVATE)
        logging.error(IDENTIFIER)
        if cfg["source_key"] == witness.SHEET:
            return "continuous_text"
        if problem == "conversion":
            raise RuntimeError(PRIVATE)
        report = word_result()
        if problem == "extra":
            report["native"]["value"] = PRIVATE
        if problem == "field":
            report["native"]["anchors"] = IDENTIFIER
        return report

    monkeypatch.setattr(witness, "_compare", compare)
    monkeypatch.setattr(witness, "_rimini", lambda *args: PRIVATE if problem == "syntax" else "character_class")
    if problem == "selection":
        case.records[0]["reference_date"] = "2026-12-28"
    out = witness.run(Store(), "synthetic", case.current, [])
    assert len(seen) == (1 if problem == "selection" else 2)
    assert witness.complete(out) is (problem is None)
    assert out["originals"][witness.SHEET] == "continuous_text"
    assert out["supplement"]["name_validated"] is False and out["supplement"]["original_reads"] == 0
    assert (out["supplement"]["syntax"] == "unverified") is (problem == "syntax")
    assert capsys.readouterr() == ("", "")
    assert not any(v in json.dumps(out) for v in (PRIVATE, IDENTIFIER, CLUE, *case.blobs))


def test_complete_rejects_misleading_values_and_side_effects(witness):
    report = dict(witness.CLOSED, originals={witness.WORD: word_result(), witness.SHEET: "layout_review"},
                  supplement=dict(syntax="character_class", name_validated=False, original_reads=0))
    assert witness.complete(report)
    for extra in (dict(approvals=1), dict(writes=False), dict(corrections=1), dict(publication_approved=True),
                  dict(extra=PRIVATE), dict(originals={witness.WORD: word_result()})):
        assert not witness.complete(dict(report, **extra))
    for k, value in (("name_validated", True), ("original_reads", 1), ("syntax", PRIVATE)):
        changed = deepcopy(report)
        changed["supplement"][k] = value
        assert not witness.complete(changed)


@pytest.mark.parametrize("drift", ["none", "literal_only", "supplement", "second_marker", "suffix",
                                   "missing", "bad_job", "after", "ref", "repository", "overlap", "display"])
def test_name_measurements_require_single_trusted_push(witness, monkeypatch, tmp_path, drift):
    from white_list_archive.semantic import brescia_replay as runner

    head = "b" * 40
    request = tmp_path / "event.json"
    repo = "colazeta/italian-anti-mafia-whitelist"
    for key, value in dict(EVENT_NAME="push", REF="refs/heads/main", JOB="protected-pairs",
                           REPOSITORY=repo, SHA=head, EVENT_PATH=str(request)).items():
        monkeypatch.setenv("GITHUB_" + key, value)
    message = "[name-boundaries] [anchor-glyphs] [name-literals]"
    if drift == "literal_only":
        message = "[name-literals]"
    elif drift == "supplement":
        message = "[name-boundaries] [anchor-glyphs]"
    elif drift == "second_marker":
        message += " [anchor-glyphs]"
    elif drift == "suffix":
        message += " [name-literals]x"
    elif drift == "missing":
        message = "[anchor-glyphs]"
    elif drift == "bad_job":
        monkeypatch.setenv("GITHUB_JOB", "main")
    elif drift == "overlap":
        message += " [name-residue]"
    elif drift == "display":
        message += " [fiscal-display]"
    event = dict(head_commit=dict(id=head, message=message), ref="refs/heads/main", after=head,
                 repository=dict(full_name=repo))
    if drift in {"after", "ref", "repository"}:
        event[drift] = {} if drift == "repository" else "unexpected"
    request.write_text(json.dumps(event))
    store = object()
    if drift in {"none", "literal_only", "supplement"}:
        assert runner._field_source(store) == (store, message.split())
    else:
        with pytest.raises(SystemExit, match="Unverified"):
            runner._field_source(store)


@pytest.mark.parametrize("drift", ["none", "baseline", "anchor", "word", "extra", "exception"])
def test_one_pdf_callback_and_separate_word_checks(witness, monkeypatch, capsys, drift):
    from white_list_archive.semantic import brescia_replay as runner
    import fiscal_anchor_glyphs as glyphs
    import fiscal_name_boundaries as boundaries

    report = dict(witness.CLOSED, originals={witness.WORD: word_result(), witness.SHEET: "type_review"},
                  supplement=dict(syntax="character_class", name_validated=False, original_reads=0))
    if drift == "word":
        report["originals"][witness.WORD] = {"native": "reader_hold", "writer": word_result()["writer"],
                                            "comparison": "review"}
    elif drift == "extra":
        report["originals"][witness.WORD]["comment"] = PRIVATE
    calls = []

    def boundary(*args, witness):
        assert isinstance(witness, glyphs.Witness)
        calls.append("witness")
        return dict(expected=16, reviewed=15 if drift == "baseline" else 16, unverified=0,
                    approvals=0, publications=0, boundary_cards={"a": 9}, boundary_occurrences={"a": 14},
                    anchors={"b": 7}, disagreements={"b": 2})

    def literal(*args):
        calls.append("literals")
        if drift == "exception":
            raise ValueError(PRIVATE)
        return report

    monkeypatch.setattr(boundaries, "run", boundary)
    monkeypatch.setattr(glyphs.Witness, "finish", lambda *_: glyphs._report("shape_review") if drift != "anchor"
                        else {"error": PRIVATE})
    monkeypatch.setattr(witness, "run", literal)
    errors = runner._field_checks(["[name-boundaries]", "[anchor-glyphs]", "[name-literals]"],
                                  None, None, None, None, None)
    out, err = capsys.readouterr()
    assert not err and PRIVATE not in out
    assert calls == ["witness", "literals"]
    assert ("name-boundaries" in errors) == (drift == "baseline")
    assert ("anchor-glyphs" in errors) == (drift in {"baseline", "anchor"})
    assert ("name-literals" in errors) == (drift in {"word", "extra", "exception"})
    if drift == "word":
        assert "reader_hold" in out and "writer" in out
