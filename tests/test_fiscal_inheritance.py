"""Private diagnostics exercised on synthetic XLSX packages and public metadata only."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from io import BytesIO
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
from openpyxl.styles import Font, NamedStyle
import pytest

from test_fiscal_display import rewrite, scope, workbook


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_inheritance
    return fiscal_inheritance


def _probe(check, monkeypatch, path, *, repeat=False):
    cfg, records = scope(check.prior, monkeypatch, repeat=repeat)
    inspected = []

    def observe(source, archive, book, cache, physical):
        styles = check._Styles(archive)
        paths = check.prior._paths(archive, book.sheetnames)
        for (i, n), (record, fact) in physical.items():
            root = check._part(archive, paths[i-1])
            row, = root.findall("{*}sheetData/{*}row[@r='"+str(n)+"']")
            sheets = book.worksheets[i-1], cache.worksheets[i-1]
            inspected.append(check._inspect(styles, sheets, root, row, "D"+str(n), [], record, fact))

    before = path.read_bytes()
    result = check.prior._read(path, cfg, records, records, observe=observe)
    assert result == check.prior._read(path, cfg, records, records)
    assert path.read_bytes() == before and not records[0]["identifiers"]
    assert records[0]["identifier_field_raw"] == "123"
    return result, inspected


def _dimensions(tmp_path, *, direct="General", row=None, column=None, value=123, grouped=False):
    path = workbook(tmp_path, value=value, fmt=direct)
    book = openpyxl.load_workbook(path)
    sheet = book.active
    if row == "font":
        sheet.row_dimensions[3].font = Font(bold=True)
    elif row:
        sheet.row_dimensions[3].number_format = row
    if column:
        if grouped:
            sheet.column_dimensions.group("B", "F", hidden=False)
        sheet.column_dimensions["B" if grouped else "D"].number_format = column
    book.save(path)
    book.close()
    return path


@pytest.mark.parametrize("direct,row,column,value,expected", [
    ("General", "font", None, 123, "numeric_default_plain"),
    ("General", "@", "0", 123, "numeric_default_plain"),
    ("General", None, "@", 123, "numeric_default_plain"),
    ("0", "font", None, 123, "numeric_cell_plain"),
    ("@", "@", "0", 123, "numeric_cell_plain"),
    ("@", None, "@", "123", "literal_text_plain"),
    ("General", "0", None, "123", "literal_text_plain"),
    ("@", None, "0"*11, 123, "mask_review"),
    ("General", "0"*11, None, 123, "mask_review"),
    ("General", None, "0"*11, 123, "mask_review"),
    ("0"*11, "0", None, 123, "mask_review"),
    ("0"*11, None, "0"*11, "123", "mask_review"),
    ("0"*10, "0", None, 123, "format_review"),
    ("General", ";;;", None, 123, "format_review"),
    ("General", None, '"11111111111"', 123, "literal_format_review"),
    ("General", '"11111111111"', None, "123", "literal_format_review"),
    ("General", '"11111111111";0', None, 123, "format_review"),
    ("General", '"1111111111"', None, 123, "format_review"),
    ("General", None, '"0"0000000000', 123, "format_review"),
    ("@", "[Red]0", "0", 123, "format_review"),
    ("000-000-00000", None, "0", 123, "format_review"),
])
@pytest.mark.parametrize("grouped", [True, False])
def test_three_format_scopes_and_grouped_columns(check, monkeypatch, tmp_path, direct, row, column,
                                                  value, expected, grouped):
    path = _dimensions(tmp_path, direct=direct, row=row, column=column, value=value, grouped=grouped)
    result, readings = _probe(check, monkeypatch, path)
    assert result["outcomes"] == {"inherited_style": 1}
    assert check._judge(readings) == expected
    assert readings and all(repr(r) == "<_Reading redacted>" for r in readings)
    assert "123" not in repr(readings) and "PRIVATE" not in repr(readings)


@pytest.mark.parametrize("defect", ["hidden_sheet", "hidden_row", "hidden_column", "conditional", "merged",
                                    "name", "formula_anchor", "lexical", "cached", "different_cache", "uncached"])
def test_new_comparison_never_overrides_an_existing_cell_veto(check, monkeypatch, tmp_path, defect):
    value = "=120+3" if defect in {"cached", "different_cache", "uncached"} else 123
    path = workbook(tmp_path, value=value, change=defect)
    _, readings = _probe(check, monkeypatch, path)
    assert check._judge(readings) in {"literal_review", "visibility_review"}


@pytest.mark.parametrize("change,expected", [
    ("row_disabled", "hierarchy_review"), ("row_flag_missing", "mask_review"),
    ("row_disabled_xf", "hierarchy_review"), ("row_enabled_xf", "mask_review"),
    ("column_overlap", "hierarchy_review"), ("missing_xf", "hierarchy_review"),
    ("zero_height", "visibility_review"), ("height", "visibility_review"),
    ("width", "visibility_review"), ("metadata", "literal_review"),
])
def test_non_local_styles_visibility_and_ambiguity(check, monkeypatch, tmp_path, change, expected):
    path = _dimensions(tmp_path, row=check.MASK, column="@")
    if change in {"row_disabled_xf", "row_enabled_xf"}:
        def edit(root):
            xf, = root.findall("{*}cellXfs/{*}xf[@numFmtId='164']")
            xf.set("applyNumberFormat", "0" if change == "row_disabled_xf" else "1")
        rewrite(path, "xl/styles.xml", edit)
    else:
        def edit(root):
            line = root.find("{*}sheetData/{*}row[@r='3']")
            col = root.find("{*}cols/{*}col")
            if change == "row_disabled":
                line.set("customFormat", "false")
            elif change == "row_flag_missing":
                del line.attrib["customFormat"]
            elif change == "column_overlap":
                other = deepcopy(col)
                other.set("min", "3")
                root.find("{*}cols").append(other)
            elif change == "missing_xf":
                del line.attrib["s"]
            elif change == "zero_height":
                root.find("{*}sheetFormatPr").set("zeroHeight", "true")
            elif change == "height":
                line.set("ht", "0")
            elif change == "width":
                col.set("width", "0")
            elif change == "metadata":
                line.find("{*}c[@r='D3']").set("vm", "1")
        rewrite(path, "xl/worksheets/sheet1.xml", edit)
    _, reports = _probe(check, monkeypatch, path)
    assert check._judge(reports) == expected


@pytest.mark.parametrize("flag,expected", [(None, "mask_review"), ("0", "mask_review"),
                                            ("false", "mask_review"), ("1", "hierarchy_review"),
                                            ("true", "hierarchy_review")])
def test_cell_style_parent_and_application_flag_cannot_invent_a_literal(check, monkeypatch, tmp_path, flag, expected):
    path = _dimensions(tmp_path, row="font")
    book = openpyxl.load_workbook(path)
    book.active["D3"].style = NamedStyle(name="test", number_format=check.MASK)
    book.save(path)
    book.close()

    def edit(root):
        xf, = root.findall("{*}cellXfs/{*}xf[@xfId='1']")
        xf.set("numFmtId", "0")
        if flag is not None:
            xf.set("applyNumberFormat", flag)

    rewrite(path, "xl/styles.xml", edit)
    result, readings = _probe(check, monkeypatch, path)
    old = "format_disabled" if flag in {"0", "false"} else "general"
    assert result["formats"] == {old: 1}
    assert check._judge(readings) == expected


@pytest.mark.parametrize("defect", ["duplicate", "count", "non_bool", "unknown_base", "recursive_base"])
def test_unbound_xf_records_never_earn_credit(check, tmp_path, defect):
    path = _dimensions(tmp_path, row=check.MASK)

    def edit(root):
        row = root.find("{*}cellXfs/{*}xf[@numFmtId='164']")
        if defect == "duplicate":
            formats = root.find("{*}numFmts")
            formats.append(deepcopy(formats[0]))
            formats.set("count", "2")
        elif defect == "count":
            root.find("{*}cellXfs").set("count", "99")
        elif defect == "non_bool":
            row.set("applyNumberFormat", "unexpected")
        elif defect == "unknown_base":
            row.set("xfId", "999")
        elif defect == "recursive_base":
            root.find("{*}cellStyleXfs/{*}xf").set("xfId", "0")

    rewrite(path, "xl/styles.xml", edit)
    with ZipFile(path) as archive:
        if defect in {"unknown_base", "recursive_base"}:
            assert check._Styles(archive).declarations(1) is None
        else:
            with pytest.raises((ValueError, KeyError)):
                check._Styles(archive)


@pytest.mark.parametrize("kind,literal,expected", [
    ("s", "00123", "00123"), ("inlineStr", "00123", "00123"),
    ("n", "00123", None), ("n", "123", "123"), ("str", "123", None),
    ("s", "123 ", None), ("s", "12345678901", None), ("s", "１２３", None),
])
def test_literal_source_text_must_be_present_verbatim(check, kind, literal, expected):
    main = check.MAIN
    node = ET.Element(main+"c", t=kind)
    shared = []
    if kind == "s":
        ET.SubElement(node, main+"v").text = "0"
        shared.append(ET.Element(main+"si"))
        ET.SubElement(shared[0], main+"t").text = literal
    elif kind == "inlineStr":
        ET.SubElement(ET.SubElement(node, main+"is"), main+"t").text = literal
    else:
        ET.SubElement(node, main+"v").text = literal
    text = SimpleNamespace(value=literal, data_type="s")
    cell = SimpleNamespace(value=int(literal), data_type="n") if kind == "n" else text
    assert check._literal(node, shared, cell, cell, literal) == expected
    ET.SubElement(node, main+"f").text = "PRIVATE"
    assert check._literal(node, shared, cell, cell, literal) is None


@pytest.mark.parametrize("defect", ["phonetic", "run", "two_nodes", "different", "cached", "duplicate", "formula"])
def test_split_or_uncertain_string_never_establishes_a_source_literal(check, defect):
    main = check.MAIN
    node = ET.Element(main+"c", t="s")
    ET.SubElement(node, main+"v").text = "0"
    shared = ET.Element(main+"si")
    token = ET.SubElement(shared, main+"t")
    token.text = "123"
    cell = saved = SimpleNamespace(value="123", data_type="s")
    if defect == "phonetic":
        ET.SubElement(shared, main+"rPh")
    elif defect == "run":
        ET.SubElement(shared, main+"r")
    elif defect == "two_nodes":
        ET.SubElement(shared, main+"t")
    elif defect == "different":
        token.text = "124"
    elif defect == "cached":
        saved = SimpleNamespace(value=123, data_type="n")
    elif defect == "duplicate":
        ET.SubElement(node, main+"v").text = "0"
    elif defect == "formula":
        ET.SubElement(node, main+"f")
    assert check._literal(node, [shared], cell, saved, "123") is None


@pytest.mark.parametrize("cause,expected", [
    ("dimension", "numeric_default_plain"), ("format", "numeric_default_plain"),
    ("storage", "mixed_storage_plain"), ("value", "literal_review"),
    ("same", "numeric_default_plain"), ("mask", "mask_review"),
])
def test_repeated_cells_preserve_the_logical_hold_and_all_physical_readings(check, tmp_path, monkeypatch, cause, expected):
    path = workbook(tmp_path, repeat="General")
    book = openpyxl.load_workbook(path)
    sheet = book.active
    sheet.row_dimensions[3].font = Font(bold=True)
    if cause != "dimension":
        sheet.row_dimensions[5].font = Font(bold=True)
    if cause == "format":
        sheet["D5"].number_format = "@"
    elif cause == "storage":
        sheet["D5"] = "123"
    elif cause == "value":
        sheet["D5"] = 124
    elif cause == "mask":
        # The first report sees identical cell formats and inherited visibility.
        sheet.row_dimensions[5].number_format = check.MASK
    book.save(path)
    book.close()
    original, readings = _probe(check, monkeypatch, path, repeat=True)
    assert original["occurrences"] == 2 and original["observations"] == 1
    assert original["outcomes"] == {"inherited_style" if cause in ("same", "mask") else "repeat_disagreement": 1}
    assert check._repeat(readings) == ("same" if cause == "mask" else cause)
    assert check._judge(readings) == check._judge(readings[::-1]) == expected


def test_a_different_text_container_is_not_a_different_value(check):
    first = ("short_text", "general", "ordinary", ("inlineStr", "General", "123", None))
    other = (*first[:3], ("s", "General", "123", None))
    readings = [check._Reading(fact, "123", False, frozenset(["General"]), "") for fact in (first, other)]
    assert check._repeat(readings) == "encoding"
    assert check._judge(readings) == "literal_text_plain"


def _trial(check, monkeypatch):
    """Nine synthetic workbooks. Preserve the global margins without copying any private data."""
    prior = check.prior
    captures, groups, slots, calls = {}, {}, {}, []
    current = []
    offset = 0
    for source, pin in prior.PINS.items():
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = "PRIVATE SHEET"
        rows, positions = [], {}
        n = 3
        for i in range(offset, offset+pin.short):
            loc = f"PRIVATE LOCATOR {i}"
            name = f"PRIVATE CORPORATION {i}"
            rows.append(dict(name=name, identifier_field_raw="123", record_locator=loc, identifiers=[]))
            positions[loc] = []
            number_of_rows = 2 if i < 43 or 111 <= i < 126 else 1
            for j in range(number_of_rows):
                positions[loc].append((1, n))
                sheet[pin.name+str(n)] = name
                cell = sheet[pin.field+str(n)]
                text = 56 <= i < 81 or i >= 131
                cell.value = "123" if text else 123
                if text or 43 <= i < 51:
                    cell.number_format = "@"
                if i < 111 or 111 <= i < 113 and j == 0:
                    sheet.row_dimensions[n].font = Font(bold=True)
                n += 1
        offset += pin.short
        data = BytesIO()
        book.save(data)
        book.close()
        body = data.getvalue()
        sha = prior.companies.digest(body)
        current.append(dict(source_key=source, sha256=sha))
        captures[sha] = body
        groups[source], slots[source] = rows, positions
        monkeypatch.setitem(prior.PINS, source, replace(pin, size=len(body)))

    def read(sha):
        calls.append(sha)
        return captures[sha]

    def scope(source, current, groups):
        cfg, = (r for r in current if r["source_key"] == source)
        return cfg, groups[source], groups[source]

    monkeypatch.setattr(prior, "_registry", lambda path: groups)
    monkeypatch.setattr(prior, "_scope", scope)
    monkeypatch.setattr(prior, "_positions", lambda path, cfg, rows, names: slots[cfg["source_key"]])
    return SimpleNamespace(read_digest_verified=read), current, groups, captures, calls


def test_nine_workbook_pilot_one_get_each_and_unchanged_legacy_result(check, monkeypatch, capsys):
    store, current, groups, captures, calls = _trial(check, monkeypatch)
    before = deepcopy((current, groups, captures))
    legacy = check.prior.review(store, current, path=None)
    assert legacy["reviewed"] == 137 and legacy["unverified"] == legacy["display_verified"] == 0
    def totals(field):
        return sum((Counter(item[field]) for item in legacy["series"].values()), Counter())
    assert totals("outcomes") == check.BASE
    assert totals("formats") == {"general": 156, "text_style": 39}
    assert totals("storage") == {"short_number": 164, "short_text": 31}
    assert totals("visibility") == {"inherited_style": 156, "ordinary": 39}
    calls.clear()
    # Synthetic workbooks have a different per-series layout and their own baseline.
    monkeypatch.setattr(check, "PROFILE", check.prior._digest(legacy))
    report, result = check.review(store, current, path=None)
    assert legacy == report and check.complete(result), result
    assert len(calls) == len(set(calls)) == len(captures) == 9
    assert result["outcomes"] == {"no_padding_instruction": 113, "presentation_review": 0}
    assert result["inspected"] == result["inherited_style"] + result["repeat_disagreement"] == 113
    assert result["reviewed"] == result["inspected"]+result["controls"] == 137
    assert result["display_verified"] == result["corrections"] == result["recovered_identifiers"] == 0
    assert result["writes"] == 0 and result["publication_approved"] is result["census_changed"] is False
    assert before == (current, groups, captures)
    assert capsys.readouterr() == ("", "")
    assert not any(token in json.dumps(result) for token in ("PRIVATE", "123", "D3", "sheet-", *captures))


@pytest.mark.parametrize("defect,held", [
    ("current", "baseline"), ("prior", "baseline"), ("original", "baseline"),
    ("reader", "hierarchy"), ("missing", "hierarchy"), ("drift", "hierarchy"), ("summary", "balance"),
])
def test_failure_never_exports_partial_counts_or_changes_the_previous_measurement(check, monkeypatch, capsys, defect, held):
    store, current, groups, captures, calls = _trial(check, monkeypatch)
    prior = check.prior
    legacy = prior.review(store, current, path=None)
    monkeypatch.setattr(check, "PROFILE", prior._digest(legacy))
    original = check._workbook
    if defect == "current":
        current[0]["sha256"] = "0"*64
    elif defect == "prior":
        monkeypatch.setattr(check, "PROFILE", "0"*64)
    elif defect == "original":
        captures[current[0]["sha256"]] += b"x"
    elif defect == "reader":
        def fail(*args):
            print("PRIVATE")
            logging.error("PRIVATE")
            raise SystemExit("PRIVATE")
        monkeypatch.setattr(check, "_workbook", fail)
    elif defect == "missing":
        monkeypatch.setattr(prior, "review", lambda *args, **kwargs: legacy)
    elif defect == "drift":
        def change(*args):
            previous, counts = original(*args)
            previous["observations"] += 1
            return previous, counts
        monkeypatch.setattr(check, "_workbook", change)
    elif defect == "summary":
        monkeypatch.setattr(check, "_summary", lambda *_: dict(corrections=1))
    level = logging.root.manager.disable
    report, result = check.review(store, current, path=None)
    if defect not in ("current", "original"):
        assert legacy == report
    assert result == dict(check.FIXED, status="held_"+held)
    assert not check.complete(result) and capsys.readouterr() == ("", "")
    assert logging.root.manager.disable == level and "PRIVATE" not in repr(result)


@pytest.mark.parametrize("shape", [
    {"numeric_cell_plain": 113}, {"numeric_cell_plain": 111, "mixed_storage_plain": 2},
    {"numeric_default_plain": 87, "literal_text_plain": 25, "mixed_storage_plain": 1},
    {"numeric_cell_plain": 56, "numeric_default_plain": 57},
    {"numeric_cell_plain": 57, "numeric_default_plain": 54, "mask_review": 2},
    {"numeric_cell_plain": 111, "literal_review": 2},
    {"hierarchy_review": 56, "format_review": 57},
    {"numeric_default_plain": 40, "literal_text_plain": 22, "visibility_review": 51},
    {"literal_review": 3, "mask_review": 2, "format_review": 15, "hierarchy_review": 93},
])
def test_one_safe_partition_unions_old_margins_and_complements(check, shape):
    result = check._summary(Counter(shape))
    assert check.complete(result)
    counts = result["outcomes"]
    assert set(counts) == set(check.COARSE if result["partition"] == "format" else check.OUTCOMES)
    visible = [v for v in counts.values() if v is not None]
    assert check._safe(visible) and sum(visible) <= 113
    withheld = [v for v in counts.values() if v is None]
    assert not withheld and sum(visible) == 113 or len(withheld) >= 2 and sum(visible) <= 103
    if "mixed_storage_plain" in counts:
        assert counts["mixed_storage_plain"] in (None, 0)
    if "literal_text_plain" in counts:
        assert counts["literal_text_plain"] in (None, 0)
    assert all(not 0 < min(n, 113-n) < 10 for n in visible)


@pytest.mark.parametrize("field,value", [
    ("status", "held_hierarchy"), ("corrections", 1), ("display_verified", 1),
    ("publication_approved", 0), ("recovered_identifiers", True), ("census_changed", True),
    ("previous_job", 1), ("inspected", 111), ("occurrences", 194), ("series", 8),
    ("reviewed", 113), ("partition", "source"), ("PRIVATE", "text"), ("writes", 0.0),
    ("outcomes", []), ("outcomes", {}), ("outcomes", {"unexpected": 113}),
])
def test_complete_rejects_stale_untrusted_or_identifying_reports(check, field, value):
    report = check._summary(Counter(numeric_cell_plain=113))
    assert check.complete(report)
    report[field] = value
    assert not check.complete(report)


@pytest.mark.parametrize("first,second", [(True, 112), (1, 112), (9, 104), (10, 103),
                                          (0, 0), (-1, 114), (52, 62), (None, 113), (56., 57)])
def test_bad_public_complements_and_totals_are_fatal(check, first, second):
    report = check._summary(Counter(numeric_cell_plain=113))
    report["outcomes"].update(numeric_cell_plain=first, numeric_default_plain=second)
    assert not check.complete(report)


@pytest.mark.parametrize("bad", [
    Counter(other=113), Counter(numeric_cell_plain=112),
    Counter(mixed_storage_plain=3, literal_review=110),
    Counter(literal_text_plain=26, format_review=87),
    Counter(visibility_review=-1, hierarchy_review=114),
    Counter(literal_review=113.0),
])
def test_unbounded_or_unknown_internal_categories_fail_closed(check, bad):
    with pytest.raises(ValueError):
        check._summary(bad)


def test_openxml_parser_does_not_read_external_content_or_duplicate_parts(check):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("a", b'<!DOCTYPE test><test/>')
        archive.writestr("b", b"<test/>")
        with pytest.warns(UserWarning):
            archive.writestr("b", b"<other/>")
    with ZipFile(data) as archive:
        for name in ("a", "b", "missing"):
            with pytest.raises(ValueError):
                check._part(archive, name)


def test_source_and_style_mismatch_abort_before_any_archive_request(check, tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"records":[]}')
    calls = []
    first, second = check.review(SimpleNamespace(read_digest_verified=calls.append), [], path=path)
    assert not calls and first["reviewed"] == 0 and first["unverified"] == 137
    assert second == dict(check.FIXED, status="held_baseline")


@pytest.mark.parametrize("before,after", [(True, True), (True, False), (False, True), (False, False)])
def test_nested_proof_on_the_same_capture_set(check, monkeypatch, capsys, tmp_path, before, after):
    from white_list_archive.semantic.brescia_replay import _fiscal_diagnostics
    ref = "refs/heads/main"
    repo = "colazeta/italian-anti-mafia-whitelist"
    rev = "c"*40
    path = tmp_path / "event.json"
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=rev, EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_"+k, v)

    def invoke(msg):
        path.write_text(json.dumps(dict(after=rev, repository=dict(full_name=repo), ref=ref,
                                       head_commit=dict(id=rev, message=msg))))
        return _fiscal_diagnostics(msg, None, "memory", {}, [])

    inherited = check._summary(Counter({check.OUTCOMES[0]: 113}))
    assert check.complete(inherited)
    if not after:
        inherited["unknown"] = "FOREIGN VALUE"
    display = dict(expected=137, unverified=0, reviewed=137, series={str(i): {} for i in range(9)},
                   corrections=int(not before), display_verified=0, publication_approved=False)
    calls = []

    def measure(store, current, *, path):
        calls.append(path)
        return display, inherited

    monkeypatch.setattr(check.prior, "review", lambda *a, **k: pytest.fail("duplicate review"))
    monkeypatch.setattr(check, "review", measure)
    for msg in ("[fiscal-inheritance]", "x[fiscal-display] [fiscal-inheritance]",
                "[fiscal-display] [fiscal-inheritance] [fiscal-inheritance]"):
        with pytest.raises(SystemExit, match="Unverified"):
            invoke(msg)
    errors = invoke("[fiscal-display] [fiscal-inheritance]")
    assert (("inheritance" in errors) != after and ("display" in errors) != before and calls == ["memory"])
    output = capsys.readouterr().out
    assert "FOREIGN VALUE" not in output
    assert output.count("Fiscal display") == output.count("Fiscal inheritance") == 1
