"""Synthetic Grosseto sheets, including all 797 section occurrences. No live sources."""
from copy import deepcopy
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_grosseto_grid
    return fiscal_grosseto_grid


def _book(mod, role, change=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Foglio1"
    listed = role == "listed"
    limit = 406 if listed else 12
    prefix = "_EXPECTED_" + role.upper()
    original = mod.original
    n = 0
    roman = dict(zip(range(1, 11), "I II III IV V VI VII VIII IX X".split()))
    ws["A1"] = "Documento sintetico"
    ws.cell(*(getattr(original, prefix + "_SHAPE"))).number_format = "@"
    for r, k in getattr(original, prefix + "_MARKERS"):
        ws.cell(r, 1, "Sezione " + roman[k])
    for k, row in getattr(original, prefix + "_HEADER_ROWS").items():
        ws.cell(row - 1, 1, original._SECTION_LABELS[k])
        for j, value in enumerate(mod.HEADERS[role], 1):
            ws.cell(row, j, value.upper())
        size = getattr(original, prefix + "_SECTOR_COUNTS").get(k, 0)
        assert row + size <= getattr(original, prefix + "_END_ROWS")[k]
        for i in range(row + 1, row + size + 1):
            group = n % limit
            n += 1
            values = [f"Griglia sintetica {group}", "Comune di prova", None,
                      f"{group:011}" if group < 371 else "indeterminato",
                      None if listed and group < 8 else datetime(2026, 8, 1)]
            if listed:
                values.extend([None if group < 8 else "01/08/2027", "rinnovo" if group < 78 else "iscrizione"])
            for col, value in enumerate(values, 1):
                ws.cell(i, col, value)
    if change:
        change(ws)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.mark.parametrize("role,physical,groups", [("listed", 762, 406), ("applicant", 35, 12)])
def test_complete_office_replay_and_section_balance(audit, monkeypatch, role, physical, groups):
    raw = _book(audit, role)
    scan = audit._scan(role, *audit._sheet(raw))
    assert audit._covered(scan) and scan.sectors.total() == physical and len(scan.groups) == groups
    cfg = audit._config()[role]
    with pytest.raises(ValueError):
        audit._selected(raw, cfg, scan)
    cfg["sha256"] = sha256(raw).hexdigest()
    # Keep the real production edition veto intact and use its parser as the independent oracle.
    batch = audit.original.PARSERS[cfg["parser"]](BytesIO(raw), cfg)
    positions = audit.office_positions._grosseto(BytesIO(raw), batch, role, audit.original)
    assert positions == [[f"s1:r{n}" for _, n in cells] for cells in scan.groups.values()]
    pin = audit.office_positions.EDITIONS[cfg["source_key"]]
    monkeypatch.setitem(audit.office_positions.EDITIONS, cfg["source_key"], pin._replace(sha=cfg["sha256"]))
    assert audit._selected(raw, cfg, scan)
    assert audit._compare(scan, scan, True)["typed_sector_rows"] == dict(selected_only=0, shared=physical,
                                                                       candidate_only=0)
    assert "Griglia sintetica" not in repr(scan)


@pytest.mark.parametrize("address,text,reason", [
    ("A5", "Nuova intestazione", "unknown"), ("A12", "Sede legale", "unknown"),
    ("A54", "Sezione IX", "sequence_breaks"), ("A56", "Anagrafica", "unknown"),
    ("A7", "Ragione sociale", "unknown"), ("E7", "31/02/2026", "held_date"),
    ("A7", None, "held_profile"), ("D7", "=A1", "cell_disagreements"),
    ("D7", False, "cell_disagreements"), ("K7", "altra colonna", "trailing"),
    ("F7", 0, "trailing"), ("E7", datetime(2026, 8, 1, 5), "cell_disagreements"),
])
def test_held_rows_do_not_become_a_change(audit, address, text, reason):
    def replace(sheet):
        sheet[address] = text
    raw = _book(audit, "applicant", replace)
    scan = audit._scan("applicant", *audit._sheet(raw))
    assert scan.counts[reason] and not audit._covered(scan)
    comparison = audit._compare(scan, scan, True)
    assert not comparison["complete_comparison"] and "groups_with_sections" not in comparison


def test_note_and_hidden_row_are_not_filled(audit):
    def edit(ws):
        ws["G7"] = "senza classificazione"
        ws.row_dimensions[8].hidden = True
    raw = _book(audit, "listed", edit)
    scan = audit._scan("listed", *audit._sheet(raw))
    assert scan.counts["held_note"] == scan.counts["hidden_content"] == 1
    assert not audit._covered(scan) and scan.sectors.total() == 760


def test_exact_multiset_does_not_conflate_types_or_expand_per_role(audit):
    def edit(ws):
        ws["D6"] = 100
        ws["D6"].number_format = "00000000000"
    raw = _book(audit, "applicant")
    newer = _book(audit, "applicant", edit)
    first, second = [audit._scan("applicant", *audit._sheet(x)) for x in (raw, newer)]
    pair = audit._compare(first, second, True)
    assert pair["typed_sector_rows"] == dict(selected_only=1, shared=34, candidate_only=1)
    assert pair["groups_with_sections"] == dict(selected_only=1, shared=11, candidate_only=2)
    assert not audit._compare(first, second, False)["complete_comparison"]
    assert "Griglia sintetica" not in json.dumps(pair)


def test_multiplicity_and_sequence(audit):
    def edit(ws):
        for letter in "ABCDE":
            ws[letter+"6"] = ws[letter+"7"].value
    raw = _book(audit, "applicant", edit)
    scan = audit._scan("applicant", *audit._sheet(raw))
    assert scan.summary()["repeated_group_sections"] == 1 and not audit._covered(scan)
    assert scan.sectors.total() == 35 and len(scan.sectors) == 34


def test_exact_anchors_are_not_edition_dates(audit):
    raw = f'<a href="{audit.FILES["listed"][2]}">Elenco imprese iscritte</a>'
    assert audit._anchors(raw.encode())["listed"] == dict(explicit_role=True, anchors=1, labelled_date=False)
    assert not audit._anchors((raw * 2).encode())["listed"]["explicit_role"]
    assert not audit._anchors(raw.encode())["applicant"]["explicit_role"]
    assert not audit._anchors(raw.replace("imprese iscritte", "richiedenti").encode())["listed"]["explicit_role"]


def test_incomplete_index_or_missing_store_do_not_imply_zero(audit):
    with pytest.raises(ValueError):
        audit.verify_index(b"{}")
    class Store:
        def read_digest_verified(self, key):
            raise RuntimeError("private message")
    report = audit.run(Store())
    assert not audit._complete(report)
    assert "private" not in json.dumps(report)
    assert report["series"]["listed"] == {"unverified": "selected_original"}


def test_untrusted_event_never_opens_store(audit, monkeypatch):
    from white_list_archive.storage import evidence
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("unwanted store"))
    monkeypatch.setenv("GITHUB_REPOSITORY", "colazeta/italian-anti-mafia-whitelist")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert audit.main() == 1


@pytest.mark.parametrize("bad", ["sha", "robot", "fewer", "none"])
def test_verify_checkout_and_complete_capture_before_archive(monkeypatch, audit, bad):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("PRIVATE_KEY", "never")
    calls = []

    def git(args, *, env, timeout):
        assert set(env) == {"GIT_NO_LAZY_FETCH", "PATH"} and env["GIT_NO_LAZY_FETCH"] == "1"
        calls.append(args)
        if args == ["git", "rev-parse", "HEAD"]:
            return (b"a" if bad != "sha" else b"b") * 40 + b"\n"
        assert args == ["git", "show", audit.REVISION + ":state.json"]
        return b"fixture"

    monkeypatch.setattr(audit.subprocess, "check_output", git)
    if bad != "robot":
        monkeypatch.setattr(audit, "verify_index", lambda data: 5 if bad == "none" and data == b"fixture" else 4)
    if bad == "none":
        assert audit._index() == 5
    else:
        with pytest.raises(ValueError):
            audit._index()
    assert len(calls) == (1 if bad == "sha" else 2)


def test_not_a_number(audit):
    row = ("Test", None, None, True, datetime(2026, 1, 1))
    assert audit._candidate_key(row, "applicant") == (None, "profile")


_SHEET = "xl/worksheets/sheet1.xml"
_RELS = "xl/worksheets/_rels/sheet1.xml.rels"
_PRINT = "xl/printerSettings/printerSettings1.bin"
_CT = "[Content_Types].xml"
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.printerSettings"


def _parts(raw):
    with ZipFile(BytesIO(raw)) as z:
        return {name: ET.fromstring(z.read(name)) for name in z.namelist()}


def _zip(parts):
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for name, value in parts.items():
            z.writestr(name, value if isinstance(value, bytes) else ET.tostring(value))
    return out.getvalue()


def _print(parts, *, override=False, absolute=False):
    parts[_PRINT] = b"inert, never open"
    if override:
        ET.SubElement(parts[_CT], _TYPES+"Override", PartName="/"+_PRINT, ContentType=_MIME)
    else:
        ET.SubElement(parts[_CT], _TYPES+"Default", Extension="bin", ContentType=_MIME)
    parts[_RELS] = ET.Element(_PACKAGE+"Relationships")
    target = "/"+_PRINT if absolute else "../printerSettings/printerSettings1.bin"
    ET.SubElement(parts[_RELS], _PACKAGE+"Relationship", Id="rId3", Type=_REL+"/printerSettings", Target=target)
    ET.SubElement(parts[_SHEET], _NS+"pageSetup", {"{"+_REL+"}id": "rId3"})


def _styled(parts, *, empty=False):
    blank = parts[_SHEET].findall("{*}sheetData/{*}row/{*}c")[-1]
    assert blank.get("s") and not len(blank)
    blank.set("t", "s")
    if empty:
        ET.SubElement(blank, _NS+"v")
    return blank


def _forbid_binary_access(monkeypatch):
    opened = []
    original = ZipFile.open
    def guard(self, member, *args, **kwargs):
        name = member if isinstance(member, str) else member.filename
        if name.casefold().endswith(".bin"):
            opened.append(name)
            pytest.fail("No binary settings read")
        return original(self, member, *args, **kwargs)
    monkeypatch.setattr(ZipFile, "open", guard)
    return opened


@pytest.mark.parametrize("role", ["listed", "applicant"])
@pytest.mark.parametrize("mode", ["print", "style", "empty", "all"])
def test_print_metadata_and_styled_blanks_keep_every_original_row_and_address(audit, role, mode, monkeypatch):
    raw = _book(audit, role)
    original = audit._sheet(raw)
    parts = _parts(raw)
    if mode in {"print", "all"}:
        _print(parts, override=mode == "all", absolute=mode == "all")
    if mode != "print":
        _styled(parts, empty=mode in {"empty", "all"})
    updated = _zip(parts)
    opened = _forbid_binary_access(monkeypatch)
    trace = audit._Trace()
    seen = audit._sheet(updated, trace)
    assert seen == original
    assert trace.package == ("print_settings" if mode in {"print", "all"} else "xml")
    assert trace.styled_blanks == "present"
    assert trace.empty_shared == ("absent" if mode == "print" else "present")
    scan = audit._scan(role, *seen)
    assert audit._covered(scan)
    assert audit._compare(audit._scan(role, *original), scan, True)["typed_sector_rows"]["shared"] == (
        762 if role == "listed" else 35)
    cfg = audit._config()[role]
    cfg["sha256"] = sha256(updated).hexdigest()
    pin = audit.office_positions.EDITIONS[cfg["source_key"]]
    monkeypatch.setitem(audit.office_positions.EDITIONS, cfg["source_key"], pin._replace(sha=cfg["sha256"]))
    assert audit._selected(updated, cfg, scan)
    assert not opened


@pytest.mark.parametrize("case,stage", [
    ("macro", "members"), ("upper", "members"), ("ambiguous", "members"), ("unrelated", "members"),
    ("zero", "members"), ("foreign", "members"), ("escape", "members"), ("case_alias", "members"),
    ("duplicate_type", "content_types"), ("override_conflict", "content_types"), ("wrong_type", "content_types"),
    ("no_type", "content_types"), ("type_for_xml", "content_types"), ("dangling_type", "content_types"),
    ("external", "relationships"), ("url", "relationships"), ("alias", "relationships"),
    ("wrong_relation", "relationships"), ("duplicate_id", "relationships"), ("wrong_owner", "relationships"),
    ("external_elsewhere", "relationships"), ("wrong_target", "relationships"), ("orphan", "print_binding"),
    ("unused", "print_binding"), ("forged", "print_binding"), ("twice", "print_binding"),
    ("different_id", "print_binding"), ("reused", "print_binding"), ("two_links", "print_binding"),
])
def test_other_binaries_untyped_or_ambiguous_print_are_held_before_openpyxl(audit, case, stage, monkeypatch):
    parts = _parts(_book(audit, "applicant"))
    _print(parts)
    rel, setup = parts[_RELS][0], parts[_SHEET][-1]
    if case in {"macro", "upper", "ambiguous", "unrelated", "zero", "foreign", "escape", "case_alias"}:
        name = {"macro": "xl/vbaProject.bin", "upper": "xl/vbaProject.BIN",
                "ambiguous": "xl/printerSettings/printerSettings2.bin", "unrelated": "xl/thumbnail.jpeg",
                "zero": "xl/printerSettings/printerSettings0.bin", "foreign": "xl/other/printerSettings1.bin",
                "escape": "xl/../printerSettings/printerSettings1.bin", "case_alias": _PRINT.upper()}[case]
        parts[name] = b"inert"
    elif case == "duplicate_type":
        parts[_CT].append(deepcopy(parts[_CT][-1]))
    elif case == "override_conflict":
        ET.SubElement(parts[_CT], _TYPES+"Override", PartName="/"+_PRINT, ContentType="application/xml")
    elif case == "wrong_type":
        parts[_CT][-1].set("ContentType", "application/xml")
    elif case == "no_type":
        parts[_CT].remove(parts[_CT][-1])
    elif case == "type_for_xml":
        parts[_CT][1].set("ContentType", _MIME)
    elif case == "dangling_type":
        del parts[_PRINT]
    elif case == "external":
        rel.set("TargetMode", "External")
    elif case == "url":
        rel.set("Target", "https://example.invalid/print")
    elif case == "alias":
        rel.set("Target", "../printerSettings/../printerSettings/printerSettings1.bin")
    elif case == "wrong_relation":
        rel.set("Type", _REL+"/comments")
    elif case == "wrong_target":
        rel.set("Target", "../styles.xml")
    elif case in {"duplicate_id", "two_links"}:
        parts[_RELS].append(deepcopy(rel))
        if case == "two_links":
            parts[_RELS][-1].set("Id", "rId4")
    elif case == "wrong_owner":
        rel.set("Id", "rId42")
        rel.set("Target", "/"+_PRINT)
        parts["xl/_rels/workbook.xml.rels"].append(rel)
    elif case == "external_elsewhere":
        parts["_rels/.rels"][0].set("TargetMode", "External")
    elif case == "orphan":
        del parts[_RELS]
    elif case == "unused":
        parts[_SHEET].remove(setup)
    elif case == "forged":
        setup.attrib.clear()
        setup.set("id", "rId3")
    elif case == "twice":
        parts[_SHEET].append(deepcopy(setup))
    elif case == "different_id":
        setup.set("{"+_REL+"}id", "rId4")
    elif case == "reused":
        ET.SubElement(parts[_SHEET], _NS+"drawing", {"{"+_REL+"}id": "rId3"})
    raw = _zip(parts)
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("unsafe workbook"))
    _forbid_binary_access(monkeypatch)
    trace = audit._Trace()
    with pytest.raises(ValueError):
        audit._sheet(raw, trace)
    assert trace.stage == stage and trace.package == "unverified"


def _shared(parts, cell):
    table = ET.Element(_NS+"sst", count="1", uniqueCount="1")
    ET.SubElement(ET.SubElement(table, _NS+"si"), _NS+"t").text = "TESTO FITTIZIO"
    parts["xl/sharedStrings.xml"] = table
    ET.SubElement(parts["xl/_rels/workbook.xml.rels"], _PACKAGE+"Relationship",
                  Id="rId44", Type=_REL+"/sharedStrings", Target="sharedStrings.xml")
    ET.SubElement(parts[_CT], _TYPES+"Override", PartName="/xl/sharedStrings.xml",
                  ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml")
    ET.SubElement(cell, _NS+"v").text = "0"


@pytest.mark.parametrize("index,issue", [(71, "trailing"), (72, "unknown")])
def test_shared_string_index_zero_in_print_margin_is_real_content(audit, index, issue):
    parts = _parts(_book(audit, "applicant"))
    blank = _styled(parts)
    if index == 71:
        other = parts[_SHEET].find("{*}sheetData/{*}row[@r='71']")
        blank = ET.SubElement(other, _NS+"c", r="K71", s=blank.get("s"), t="s")
    _shared(parts, blank)
    rows, mismatches, hidden = audit._sheet(_zip(parts))
    assert rows[index][10] == "TESTO FITTIZIO" and not mismatches
    scan = audit._scan("applicant", rows, mismatches, hidden)
    assert scan.counts[issue] == 1 and not audit._covered(scan)


@pytest.mark.parametrize("bad", ["formula", "value", "inline", "metadata", "ambiguous", "omitted", "invalid_style",
                                  "unstyled", "wrong_row", "duplicate_row", "duplicate_cell", "orphan_cell"])
def test_empty_cell_exception_cannot_cover_a_conflict_or_introduce_an_address(audit, bad):
    parts = _parts(_book(audit, "applicant"))
    target = _styled(parts)
    data = parts[_SHEET].find("{*}sheetData")
    if bad == "formula":
        ET.SubElement(target, _NS+"f").text = "1+1"
        ET.SubElement(target, _NS+"v").text = "0"
    elif bad == "value":
        _shared(parts, target)
        target[0].text = "9"
    elif bad == "inline":
        ET.SubElement(target, _NS+"is")
    elif bad == "metadata":
        target.set("vm", "1")
    elif bad == "ambiguous":
        ET.SubElement(target, _NS+"v")
        ET.SubElement(target, _NS+"v")
    elif bad == "omitted":
        del target.attrib["r"]
    elif bad == "invalid_style":
        target.set("s", "999999")
    elif bad == "unstyled":
        del target.attrib["s"]
    elif bad == "wrong_row":
        target.set("r", "K71")
    elif bad == "duplicate_row":
        data.append(deepcopy(data[-1]))
    elif bad == "duplicate_cell":
        data[-1].append(deepcopy(target))
    elif bad == "orphan_cell":
        parts[_SHEET].append(deepcopy(target))
    if bad in {"formula", "inline", "ambiguous"}:
        scan = audit._scan("applicant", *audit._sheet(_zip(parts)))
        assert scan.counts["cell_disagreements"] and not audit._covered(scan)
    else:
        with pytest.raises((ValueError, IndexError, TypeError)):
            audit._sheet(_zip(parts))


@lru_cache
def _synthetic(audit, role, version):
    parts = _parts(_book(audit, role))
    _styled(parts, empty=version == "candidate")
    _print(parts, override=version == "candidate")
    return _zip(parts)


@pytest.fixture
def archive(audit, monkeypatch):
    cfg = audit._config()
    files, bodies, calls, keys = {}, {}, [], {}
    omit = set()
    links = "".join(f'<a href="{audit.FILES[r][2]}">Elenco imprese {name}</a>'
                    for r, name in (("applicant", "richiedenti iscrizione"), ("listed", "iscritte"))).encode()

    def install(changes=None, landing=links):
        for role, old in audit.FILES.items():
            pins = []
            for version in ("selected", "candidate"):
                key = role, version
                data = (changes or {}).get(key, _synthetic(audit, role, version))
                digest = keys[key] = sha256(data).hexdigest()
                bodies[digest] = data
                pins.append((digest, len(data)))
            files[role] = (old[0], pins[0][1], old[2], *pins[1])
            cfg[role]["sha256"] = pins[0][0]
            pin = audit.office_positions.EDITIONS[old[0]]
            monkeypatch.setitem(audit.office_positions.EDITIONS, old[0], pin._replace(sha=pins[0][0]))
        keys["landing"] = sha256(landing).hexdigest()
        bodies[keys["landing"]] = landing
        monkeypatch.setattr(audit, "LANDING", (audit.LANDING[0], keys["landing"], len(landing)))
        monkeypatch.setattr(audit, "FILES", files)
        monkeypatch.setattr(audit, "_config", lambda: cfg)

    def read(digest):
        calls.append(digest)
        if digest in omit:
            raise RuntimeError("PRIVATE READER MESSAGE")
        return bodies[digest]

    return SimpleNamespace(install=install, store=SimpleNamespace(read_digest_verified=read), omit=omit,
                           keys=keys, calls=calls, bodies=bodies, links=links)


def _assert_once(archive, report):
    assert len(archive.calls) == 5 and set(archive.calls) == set(archive.keys.values())
    output = json.dumps(report)
    assert all(value not in output for value in ("Documento sintetico", "Comune di prova", "Griglia sintetica",
                                                   "PRIVATE READER MESSAGE", "Foglio1", "printerSettings1.bin",
                                                   *archive.keys.values()))
    assert not any(report[k] for k in ("approvals", "bindings", "writes", "publications", "reference_day"))


@pytest.mark.parametrize("failure", ["both", "selected", "candidate", "parser", "original", "disagreement",
                                     "landing", "links", "readback", "none"])
def test_all_four_versions_run_independently_and_every_failure_holds(audit, archive, failure, monkeypatch, capsys):
    changes = {}
    if failure in {"both", "selected"}:
        parts = _parts(_book(audit, "applicant"))
        _print(parts)
        parts[_RELS][0].set("TargetMode", "External")
        changes["applicant", "selected"] = _zip(parts)
    if failure in {"both", "candidate"}:
        parts = _parts(_book(audit, "applicant"))
        parts[_SHEET].find("{*}sheetData/{*}row/{*}c").set("r", "A99")
        changes["applicant", "candidate"] = _zip(parts)
    if failure == "parser":
        changes["applicant", "selected"] = _book(audit, "applicant", lambda sheet: sheet.cell(6, 1, "Altro"))
    if failure == "disagreement":
        changes["applicant", "candidate"] = _book(audit, "applicant", lambda sheet: sheet.cell(6, 4, "=A1"))
    archive.install(changes, archive.links * (2 if failure == "links" else 1))
    if failure == "original":
        archive.omit.add(archive.keys["applicant", "selected"])
    if failure == "landing":
        archive.omit.add(archive.keys["landing"])
    if failure == "readback":
        digest = archive.keys["applicant", "candidate"]
        archive.bodies[digest] = b"!" + archive.bodies[digest][1:]
    _forbid_binary_access(monkeypatch)
    report = audit.run(archive.store)
    _assert_once(archive, report)
    assert capsys.readouterr() == ("", "")
    assert not audit._complete(report)
    report["indexed_captures"] = 5
    assert audit._complete(report) == (failure == "none")
    state, pair = report["diagnostics"]["applicant"], report["series"]["applicant"]
    assert state["selected"]["stage"] == {
        "both": "relationships", "selected": "relationships", "parser": "selected_parser", "original": "original"
    }.get(failure, "measured")
    assert state["candidate"]["stage"] == {
        "both": "cell_coordinates", "candidate": "cell_coordinates", "readback": "original"
    }.get(failure, "measured")
    assert all(t["stage"] == "measured" for t in report["diagnostics"]["listed"].values())
    if failure not in {"landing", "links"}:
        assert report["series"]["listed"]["prior_parser_matches"]
    if failure == "none":
        assert pair["typed_sector_rows"] == {"selected_only": 0, "candidate_only": 0, "shared": 35}
        assert pair["groups_with_sections"]["shared"] == 12
    else:
        assert not pair.get("complete_comparison")
        assert "typed_sector_rows" not in pair and "groups_with_sections" not in pair
    if failure in {"both", "selected"}:
        assert pair["unverified"] == "selected_grid"
    if failure in {"selected", "original", "parser"}:
        assert pair["candidate"]["sector_rows"] == 35
    if failure in {"candidate", "readback"}:
        assert pair["selected"]["sector_rows"] == 35 and pair["prior_parser_matches"]
    if failure == "disagreement":
        assert state["candidate"]["coverage"] == "held" and pair["candidate"]["cell_disagreements"]
    if failure in {"landing", "links"}:
        assert all(not x["complete_comparison"] for x in report["series"].values())


def test_complete_requires_positive_evidence_and_balances(audit, archive):
    archive.install()
    report = dict(audit.run(archive.store), indexed_captures=5)
    assert audit._complete(report)
    for path, replacement in [
        (("revision",), "other"), (("pair",), "other"), (("indexed_captures",), 4),
        (("links", "listed", "anchors"), True), (("links", "applicant", "explicit_role"), False),
        (("approvals",), False), (("reference_day",), "2026-12-05"),
        (("diagnostics", "listed", "selected", "package"), "unverified"),
        (("diagnostics", "listed", "candidate", "stage"), "original"),
        (("diagnostics", "listed", "candidate", "empty_shared"), "unverified"),
        (("diagnostics", "applicant", "selected", "coverage"), "held"),
        (("series", "listed", "prior_parser_matches"), False),
        (("series", "listed", "complete_comparison"), 1),
        (("series", "applicant", "candidate", "sheet_rows"), 0),
        (("series", "applicant", "candidate", "hidden_content"), 1),
        (("series", "applicant", "typed_sector_rows", "selected_only"), 1),
        (("series", "applicant", "groups_with_sections", "shared"), 0),
    ]:
        broken = deepcopy(report)
        obj = broken
        for key in path[:-1]:
            obj = obj[key]
        backup = obj.pop(path[-1])
        assert not audit._complete(broken), path
        obj[path[-1]] = replacement
        assert backup != replacement or type(backup) is not type(replacement)
        assert not audit._complete(broken), path


@pytest.mark.parametrize("problem,stage", [
    ("size", "zip_limits"), ("count", "zip_limits"), ("invalid", "zip_open"),
    ("sheet_title", "workbook_links"), ("xml", "sheet_xml"), ("shared", "shared_strings"),
    ("styles", "styles"), ("hidden", "column_visibility"), ("width", "sheet_shape"),
    ("too_narrow", "grid_balance"), ("extra_row", "grid_balance"), ("invalid_shared", "row_reader"),
    ("no_pointer", "cell_value"),
])
def test_failures_have_specific_closed_stages(audit, problem, stage):
    parts = _parts(_book(audit, "applicant"))
    if problem == "size":
        parts["xl/extra.xml"] = b" " * 8_000_001
    elif problem == "count":
        parts.update({f"xl/extra{i}.xml": b"<a/>" for i in range(65)})
    elif problem == "sheet_title":
        parts["xl/workbook.xml"].find("{*}sheets/{*}sheet").set("name", "Altro")
    elif problem == "xml":
        parts[_SHEET] = b"<!DOCTYPE x><worksheet/>"
    elif problem == "shared":
        parts["xl/sharedStrings.xml"] = b"<something/>"
    elif problem == "styles":
        parts["xl/styles.xml"] = b"<!DOCTYPE x><bad/>"
    elif problem == "hidden":
        cols = ET.SubElement(parts[_SHEET], _NS+"cols")
        ET.SubElement(cols, _NS+"col", hidden="1", min="1", max="3")
    elif problem in {"width", "too_narrow", "extra_row"}:
        ref = {"width": "A1:AB72", "too_narrow": "A1:E72", "extra_row": "A1:K73"}[problem]
        parts[_SHEET].find("{*}dimension").set("ref", ref)
    elif problem == "invalid_shared":
        blank = _styled(parts)
        _shared(parts, blank)
        blank[0].text = "9"
    elif problem == "no_pointer":
        del _styled(parts).attrib["s"]
    trace = audit._Trace()
    with pytest.raises(Exception):
        audit._sheet(b"not a workbook" if problem == "invalid" else _zip(parts), trace)
    assert trace.report()["stage"] == stage


@pytest.mark.parametrize("mode", ["valid", "multiple", "other", "untrusted", "missing", "both"])
def test_protected_entrypoint_holds_failed_inputs_without_error_text(
    audit, archive, mode, monkeypatch, tmp_path, capsys
):
    from white_list_archive.storage import evidence

    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY="colazeta/italian-anti-mafia-whitelist", GITHUB_JOB="review-914",
                  GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    if mode == "untrusted":
        values["GITHUB_JOB"] = "other"
    message = {"multiple": "[grosseto-grid] [grosseto-grid]", "other": "[grosseto-grid]x"}.get(mode, "[grosseto-grid]")
    event = dict(head_commit=dict(id=head, message=message), ref="refs/heads/main", after=head,
                 repository=dict(full_name=values["GITHUB_REPOSITORY"]))
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    changes = {}
    if mode == "both":
        for role in ("listed", "applicant"):
            changes[role, "selected"] = b"PRIVATE READER MESSAGE " + role.encode()
    archive.install(changes)
    if mode == "missing":
        archive.omit.add(archive.keys["applicant", "candidate"])
    opened = []
    monkeypatch.setattr(audit, "_index", lambda: 5)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: opened.append(1))
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: archive.store)
    monkeypatch.setattr(evidence, "client_for", lambda *_: None)
    assert audit.main() == int(mode != "valid")
    output, err = capsys.readouterr()
    assert not err
    if mode in {"untrusted", "multiple", "other"}:
        assert not opened and not output and not archive.calls
        return
    assert opened == [1] and output.startswith("grosseto_grid {") and len(output.splitlines()) == 1
    report = json.loads(output.split(" ", 1)[1])
    _assert_once(archive, report)
    assert audit._complete(report) == (mode == "valid")
    if mode == "both":
        for role in audit.FILES:
            assert report["series"][role]["unverified"] == "selected_grid"
            assert report["diagnostics"][role]["selected"]["stage"] == "zip_open"
            assert report["diagnostics"][role]["candidate"]["stage"] == "measured"
            assert report["series"][role]["candidate"]["ordered_ten"] == 1
