"""Synthetic XLSX evidence only. No private inputs, rendered codes or workbook exports."""
from dataclasses import replace
from io import BytesIO
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
from openpyxl.formatting.rule import CellIsRule
import pytest

from white_list_archive.publishing import presences


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_display
    return fiscal_display


def test_fixed_nine_selected_editions(check):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    total = 0
    for source, pin in check.PINS.items():
        item, = (r for r in selected if r["source_key"] == source)
        cfg, = (r for r in configs if r["source_key"] == source)
        assert check._digest(item) == pin.selection and check._digest(cfg) == pin.config
        assert item["sha256"] == cfg["sha256"] and check.fiscal.key(item) == check.fiscal.key(cfg)
        assert pin.name != pin.field and pin.size > 0
        total += item["presences"]
    assert len(check.PINS) == 9 and total == 4333
    assert sum(pin.short for pin in check.PINS.values()) == 137


def rewrite(path, part, edit):
    data = BytesIO()
    with ZipFile(path) as old, ZipFile(data, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == part:
                node = ET.fromstring(body)
                edit(node)
                body = ET.tostring(node)
            new.writestr(name, body)
    path.write_bytes(data.getvalue())


def workbook(tmp_path, *, value=123, fmt="General", change=None, repeat=None):
    path = tmp_path / "synthetic.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "PRIVATE SHEET"
    sheet["A3"] = "PRIVATE NAME"
    sheet["D3"] = value
    sheet["D3"].number_format = fmt
    if repeat:
        sheet["A5"] = "PRIVATE NAME"
        sheet["D5"] = value
        sheet["D5"].number_format = repeat
    if change == "hidden_row":
        sheet.row_dimensions[3].hidden = True
    if change == "hidden_column":
        sheet.column_dimensions.group("C", "F", hidden=True)
    if change == "hidden_sheet":
        book.create_sheet("VISIBLE")
        sheet.sheet_state = "hidden"
    if change == "merged":
        sheet.merge_cells("D3:D4")
    if change == "conditional":
        sheet.conditional_formatting.add("D1:D3", CellIsRule(operator="greaterThan", formula=["0"]))
    if change == "inherited":
        sheet.row_dimensions[3].number_format = "@"
    if change == "name":
        sheet["A3"] = "DIFFERENT"
    if change == "formula_anchor":
        sheet["A3"] = '="PRIVATE NAME"'
    if change == "other_formula":
        sheet["E3"] = "=1+2"
    book.save(path)
    book.close()
    if change in {"cached", "lexical", "different_cache"}:
        def edit(root):
            c, = root.findall(".//{*}c[@r='D3']")
            c.find("{*}v").text = {"cached": "123", "lexical": "00123", "different_cache": "321"}[change]

        rewrite(path, "xl/worksheets/sheet1.xml", edit)
    return path


def scope(check, monkeypatch, *, repeat=False):
    key = "arezzo-listed"
    rows = [dict(record_locator="PRIVATE LOCATOR", name="PRIVATE NAME", identifier_field_raw="123",
                 identifiers=[])]
    pin = replace(check.PINS[key], short=1)
    monkeypatch.setattr(check, "PINS", {key: pin})
    positions = [(1, 3), (1, 5)] if repeat else [(1, 3)]
    monkeypatch.setattr(check, "_positions", lambda *_: {"PRIVATE LOCATOR": positions})
    return dict(source_key=key), rows


@pytest.mark.parametrize("value,fmt,change,reason", [
    (123, "General", None, "plain_short_number"),
    (123, "0", "other_formula", "plain_short_number"),
    (123, "@", None, "plain_short_number"),
    (123, "0" * 11, None, "explicit_mask_requires_display"),
    (123, "0" * 10, None, "format_review"),
    (123, "000-000-00000", None, "format_review"),
    (123, ";;;", None, "suppressed"),
    ("123", "0" * 11, None, "text_even_with_mask"),
    ("123", "General", None, "short_text"),
    ("=120+3", "0" * 11, None, "formula_uncached"),
    ("=120+3", "0" * 11, "cached", "formula_cached_number"),
    ("=120+3", "0" * 11, "different_cache", "record_disagreement"),
    (123, "0" * 11, "hidden_sheet", "hidden"),
    (123, "0" * 11, "hidden_row", "hidden"),
    (123, "0" * 11, "hidden_column", "hidden"),
    (123, "0" * 11, "conditional", "conditional"),
    (123, "0" * 11, "inherited", "inherited_style"),
    (123, "0" * 11, "merged", "merged"),
    (123, "0" * 11, "lexical", "xml_leading_zero_review"),
    (123, "General", "name", "anchor_disagreement"),
    (123, "General", "formula_anchor", "anchor_disagreement"),
    (321, "General", None, "record_disagreement"),
])
def test_actual_workbook_fiscal_cell_only(check, monkeypatch, tmp_path, value, fmt, change, reason):
    cfg, records = scope(check, monkeypatch)
    path = workbook(tmp_path, value=value, fmt=fmt, change=change)
    old = path.read_bytes()
    result = check._read(path, cfg, records, records)
    assert result["outcomes"] == {reason: 1}
    assert result["occurrences"] == result["observations"] == 1
    assert path.read_bytes() == old
    assert records[0]["identifier_field_raw"] == "123" and records[0]["identifiers"] == []
    assert all(v not in json.dumps(result) for v in ("PRIVATE", "123", "00000000000", "120+3"))


@pytest.mark.parametrize("other,reason", [
    ("0" * 11, "explicit_mask_requires_display"), ("General", "repeat_disagreement"),
    ("0" * 10, "repeat_disagreement"),
])
def test_all_repetitions_belong_to_one_observation(check, monkeypatch, tmp_path, other, reason):
    cfg, records = scope(check, monkeypatch, repeat=True)
    path = workbook(tmp_path, fmt="0" * 11, repeat=other)
    result = check._read(path, cfg, records, records)
    assert result["occurrences"] == 2 and result["observations"] == 1
    assert result["storage"] == {"short_number": 2}
    assert result["outcomes"] == {reason: 1}


@pytest.mark.parametrize("points", [[], [(1, 3), (1, 3)], [(2, 3)], [(1, 4)], [(1, 0)]])
def test_no_missing_or_duplicate_positions(check, monkeypatch, tmp_path, points):
    cfg, records = scope(check, monkeypatch)
    monkeypatch.setattr(check, "_positions", lambda *_: {"PRIVATE LOCATOR": points})
    with pytest.raises(ValueError):
        check._read(workbook(tmp_path), cfg, records, records)


def test_openxml_shared_strings_and_style_binding(check):
    node = ET.fromstring('<c t="s" s="1"><v>0</v></c>')
    shared = [ET.fromstring("<si><r><t>1</t></r><r><t>23</t></r></si>")]
    assert check._value(node, shared) == "123"
    with pytest.raises(ValueError):
        check._value(node, [])
    assert check._format([("General", False), ("0", True)], node, SimpleNamespace(number_format="0")) == "format_disabled"
    assert check._format([("General", False), ("0", False)], node, SimpleNamespace(number_format="@")) == "format_disagreement"
    with pytest.raises(ValueError):
        check._format([("General", False)], node, SimpleNamespace(number_format="General"))


def test_no_external_or_ambiguous_sheet(check, tmp_path):
    path = workbook(tmp_path)

    def external(root):
        rel, = [r for r in root if r.get("Type").endswith("/worksheet")]
        rel.set("TargetMode", "External")

    rewrite(path, "xl/_rels/workbook.xml.rels", external)
    with ZipFile(path) as z, pytest.raises(ValueError):
        check._paths(z, ["PRIVATE SHEET"])


def test_scope_and_reader_cannot_log_or_modify_values(check, monkeypatch, tmp_path, caplog, capsys):
    cfg, rows = scope(check, monkeypatch)
    source = cfg["source_key"]
    file = workbook(tmp_path, fmt="0" * 11)
    raw = file.read_bytes()
    cfg.update(sha256=check.companies.digest(raw))
    monkeypatch.setitem(check.PINS, source, replace(check.PINS[source], size=len(raw)))
    monkeypatch.setattr(check, "_registry", lambda _: {source: rows})
    monkeypatch.setattr(check, "_scope", lambda *_: (cfg, rows, rows))
    store = Mock()
    store.read_digest_verified.return_value = raw
    prior = logging.root.manager.disable
    result = check.review(store, [], path=None)
    assert result["expected"] == result["reviewed"] == 1 and not result["unverified"]
    assert result["series"][source]["outcomes"] == {"explicit_mask_requires_display": 1}
    assert result["corrections"] == result["display_verified"] == 0 and not result["publication_approved"]
    for payload in (raw[1:], raw[::-1]):
        store.read_digest_verified.return_value = payload
        held = check.review(store, [], path=None)
        assert held["unverified"] == 1 and held["series"][source]["gate"] == "original"

    def failure(*_):
        print("PRIVATE")
        logging.error("PRIVATE")
        raise SystemExit("PRIVATE")

    store.read_digest_verified.return_value = raw
    monkeypatch.setattr(check, "_read", failure)
    held = check.review(store, [], path=None)
    assert held["unverified"] == 1 and held["series"][source]["gate"] == "workbook"
    assert logging.root.manager.disable == prior and capsys.readouterr() == ("", "")
    assert "PRIVATE" not in caplog.text + json.dumps([result, held])


def test_registry_changed_no_readback(check, tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"records":[]}')
    store = Mock()
    current = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    result = check.review(store, current, path=path)
    store.read_digest_verified.assert_not_called()
    assert result["unverified"] == result["expected"] == 137 and result["reviewed"] == 0


def test_six_reviewed_grid_editions_reuse_locator_replay(check, monkeypatch):
    known = check.PINS.keys() & check.office_positions.EDITIONS.keys()
    assert len(known) == 6
    locators = {"test": {"positions": ["s1:r2", "s4:r8"]}}
    monkeypatch.setattr(check.locator_replay, "replay", lambda *_: locators)
    for key in known:
        coords = check._positions(None, {"source_key": key}, [{"record_locator": "test"}], [])
        assert coords == {"test": [(1, 2), (4, 8)]}
    locators["test"]["positions"] = ["p4:r8"]
    with pytest.raises(ValueError):
        check._positions(None, {"source_key": "arezzo-listed"}, [{"record_locator": "test"}], [])


@pytest.mark.parametrize("source", ["sassari-combined", "imperia-listed", "catania-listed"])
def test_other_layouts_require_complete_reproduction_and_sheet_identity(check, monkeypatch, source):
    from white_list_archive.publishing import public_national_registry as registry
    if source == "sassari-combined":
        fields, expected = dict(physical_locator="SECOND!35"), [(2, 35)]
    elif source == "imperia-listed":
        fields, expected = dict(physical_locators=["SECOND:r22", "FIRST:r24"]), [(2, 22), (1, 24)]
    else:
        fields, expected = {}, [(1, 3)]
    sheets = ["FIRST"] if source == "catania-listed" else ["FIRST", "SECOND"]
    length = 1864 if source == "catania-listed" else 1
    rows = [dict(record_locator=f"TEST{i}", source_row_ordinal=i, source_fields=fields)
            for i in range(1, length + 1)]
    cfg = {"source_key": source}
    batch = SimpleNamespace(records=rows, diagnostics=dict(public_records=length))
    monkeypatch.setattr(registry, "_parse_source", lambda *_: batch)
    assert check._positions(None, cfg, rows, sheets)["TEST1"] == expected
    with pytest.raises(ValueError):
        check._positions(None, cfg, rows, ["WRONG"] if len(sheets) > 1 else [])
    with pytest.raises(ValueError):
        check._positions(None, cfg, [dict(rows[0], record_locator="OTHER"), *rows[1:]], sheets)
