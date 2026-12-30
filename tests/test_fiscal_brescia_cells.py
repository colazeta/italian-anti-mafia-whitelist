"""Public pins and synthetic books only. No protected files, credentials or network."""
from copy import deepcopy
from datetime import date
from io import BytesIO
import json
import logging
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
from openpyxl.formatting.rule import CellIsRule
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_brescia_cells
    return fiscal_brescia_cells


MIXED = "CODICE FISCALE / PARTITA IVA"
NUMBER, VAT = "01234567897", "12345678903"  # established synthetic test vectors
CF = "RSSMRA85T10A562S"


def test_public_pins_exclude_historical_and_successor_editions(check):
    cfgs, changes = check._selection()
    assert [cfg["source_key"] for cfg in cfgs] == ["brescia-listed", "brescia-applicants"]
    assert {cfg["reference_date"] for cfg in cfgs} == {"2026-12-15"}
    assert [changes[cfg["source_key"]]["count"] for cfg in cfgs] == [2191, 996]
    assert set(check.PINS).isdisjoint(check.display.PINS)
    assert sum(p[0] for p in check.PINS.values()) == 406001
    assert sum(p[1] for p in check.PINS.values()) == 4540
    assert check.run({}, []) == {"status": "held_records"}


def _book(listed):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Foglio1"
    for extra in (("Foglio3", "Foglio2") if listed else ("Foglio2", "Foglio3")):
        book.create_sheet(extra)
    if not listed:
        sheet.append([None, "Ragione sociale", "Sede", MIXED, "Attività", "Data istanza"])
    return book, sheet


def _bytes(book):
    buffer = BytesIO()
    book.save(buffer)
    book.close()
    return buffer.getvalue()


def _full_book(check, listed):
    book, sheet = _book(listed)
    if listed:
        for i, (roman, activity) in enumerate(check.reader._EXPECTED_SECTIONS.items()):
            sheet.append([None, "Sezione " + roman])
            sheet.append([None, activity])
            sheet.append([None, None, "Ragione sociale", "Sede legale", MIXED,
                          "Data iscrizione", "Data scadenza", "Aggiornamento"])
            # 2,191 groups, including 1,352 repeated in the following sector.
            ids = list(range(i, 2191, 10))
            ids.extend(range((i-1) % 10, 1352, 10))
            for n in ids:
                value = (123 if n < 20 else "000123" if n < 40 else "123456789012" if n < 60
                         else None if n == 1900 else NUMBER)
                name = f"PRIVATE LISTED {n}"
                shifted = n == 0
                sheet.append([name if shifted else None, None, None if shifted else name, f"OFFICE {i}",
                              value, date(2026, 1, 1), date(2027, 1, 1), None])
    else:
        for n in [*range(996), 0]:
            value = "PIVA" + VAT if n < 20 else NUMBER
            sheet.append([None, f"PRIVATE APPLICATION {n}", "OFFICE", value, "Attività", None])
    return _bytes(book)


def _pair(check, monkeypatch):
    sources, changes = deepcopy(check._selection())
    originals, records = {}, []
    for cfg in sources:
        key = cfg["source_key"]
        listed = cfg["population_scope"] == "listed"
        raw = originals[key] = _full_book(check, listed)
        cfg["sha256"] = check.companies.digest(raw)
        if listed:
            monkeypatch.setattr(check.reader, "_DECEMBER_LISTED", cfg["sha256"])
        with check._Workbook(raw) as stream:
            batch = check.reader.measure(stream, cfg)
        pin = (key, cfg["reference_date"], cfg["sha256"])
        monkeypatch.setitem(check.reader._REVIEWED_EDITIONS, pin, check.reader.profile_digest(batch))
        monkeypatch.setitem(check.PINS, key, (len(raw), *check.PINS[key][1:]))
        check.registry._apply_parser_lineage(batch, cfg["parser"], "2")
        rows = [check.public_record(r) for r in batch.records]
        changes[key]["records_sha256"] = check.records_digest(rows)
        records.extend(rows)
    monkeypatch.setattr(check, "_selection", lambda: (sources, changes))
    return originals, records


def test_replay_real_parsers_at_both_denominators_without_touching_input(check, monkeypatch):
    originals, records = _pair(check, monkeypatch)
    before = deepcopy(records)
    report = check.run(originals, records)
    assert check.complete(report), report
    assert {k: n for k, n in report["outcomes"].items() if n} == {
        "short_number": 20, "short_text": 20, "long_text": 20, "literal_vat": 20}
    assert before == records and all("private_workbook_rows" not in row["source_fields"] for row in records)
    assert all(s not in json.dumps(report) for s in ("PRIVATE", "OFFICE", VAT, NUMBER, "Foglio", "brescia"))
    for wrong in (records[:-1], list(reversed(records)), records[1:] + records[:1],
                  [dict(records[0], population_scope="applicant"), *records[1:]],
                  [dict(records[0], reference_date="2026-12-22"), *records[1:]]):
        assert check.run(originals, wrong) == {"status": "held_records"}
    a, b = originals
    for wrong in ({a: originals[a]}, {a: originals[b], b: originals[a]}, dict(originals, extra=b""),
                  {a: b"bad" + originals[a][3:], b: originals[b]}):
        assert check.run(wrong, records) == {"status": "held_records"}


@pytest.mark.parametrize("value,heading,expected", [
    ("P.IVA" + NUMBER, MIXED, "literal_vat"),
    ("P.I.V.A." + NUMBER, MIXED, "literal_vat"),
    ("PARTITA I.V.A." + NUMBER, MIXED, "literal_vat"),
    ("PIVA123", MIXED, "vat_length_review"),
    ("C.F.000123456789012", MIXED, "cf_length_review"),
    ("CODICE FISCALE" + NUMBER, MIXED, "literal_cf"),
    ("CF" + CF, MIXED, "literal_cf"),
    (NUMBER, MIXED, "unqualified_number"),
    (NUMBER, "CODICE FISCALE", "literal_cf"),
    (NUMBER, "PARTITA IVA", "literal_vat"),
    ("PIVA" + NUMBER, "CODICE FISCALE", "multiple_or_mixed"),
    ("CF/P.IVA " + NUMBER, MIXED, "multiple_or_mixed"),
    ("PIVA" + NUMBER + "\nCF" + CF, MIXED, "literal_pair"),
    ("CF" + CF + " / P.IVA" + NUMBER, MIXED, "literal_pair"),
    ("PIVA" + NUMBER + " CF" + NUMBER, MIXED, "multiple_or_mixed"),
    ("CF" + CF + " CF" + NUMBER, MIXED, "multiple_or_mixed"),
    ("PIVA" + CF, MIXED, "check_failed"),
    ("C.F.01234567890", MIXED, "check_failed"),
    ("CF" + CF[:-1] + "Z / PIVA" + NUMBER, MIXED, "check_failed"),
    ("P.IVA 0123 4567897", MIXED, "spacing_hypothesis"),
    (CF[:6] + "\n" + CF[6:], MIXED, "spacing_hypothesis"),
    (NUMBER + VAT, MIXED, "long_text"),
    (NUMBER + " / " + VAT, MIXED, "multiple_or_mixed"),
    ("1234567890", MIXED, "short_text"),
    ("0123-4567897", MIXED, "other_text"),
    ("REF:" + NUMBER, MIXED, "other_text"),
    ("１２３", MIXED, "other_text"),
    ("C.F. " + NUMBER + " Note", MIXED, "other_text"),
])
def test_whole_cell_roles_no_padding_or_mixed_column_transfer(check, value, heading, expected):
    assert check._text(value, heading) == expected


def _rewrite(raw, edit):
    result = BytesIO()
    with ZipFile(BytesIO(raw)) as old, ZipFile(result, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                root = ET.fromstring(body)
                edit(root)
                body = ET.tostring(root)
            new.writestr(name, body)
    return result.getvalue()


def _case(check, value=123, fmt="General", change=None, repeat=False):
    book, sheet = _book(False)
    row = [None, "PRIVATE NAME", NUMBER, value, "Attività", None]
    sheet.append(row)
    if repeat:
        sheet.append(row)
        sheet["D3"].number_format = "00000000000"
    sheet["D2"].number_format = fmt
    if change == "anchor":
        sheet["B2"] = "PRIVATE CHANGE"
    if change == "formula":
        sheet["D2"] = "=120+3"
    if change == "neighbor":
        sheet["F2"] = "=120+3"
    if change == "flags":
        sheet.column_dimensions["D"].hidden = True
    if change == "merged":
        sheet.merge_cells("D2:E2")
    if change == "duplicate_header":
        sheet["G1"] = "Partita IVA"
    if change == "duplicate_name":
        sheet["G1"] = "Ragione sociale"
    if change == "conditional":
        sheet.conditional_formatting.add("D1:D2", CellIsRule(operator="greaterThan", formula=["0"]))
    if change in ("row", "conflict"):
        sheet.row_dimensions[2].number_format = "00000000000"
    if change in ("col", "conflict"):
        sheet.column_dimensions["D"].number_format = "0" if change == "conflict" else "00000000000"
    raw = _bytes(book)
    if change in ("xml_zero", "formula", "duplicate", "moved", "missing"):
        def edit(root):
            r, = root.findall(".//{*}row[@r='2']")
            c, = r.findall("./{*}c[@r='D2']")
            if change == "duplicate":
                r.append(deepcopy(c))
            elif change == "moved":
                c.set("r", "D3")
            elif change == "missing":
                r.remove(c)
            else:
                c.find("{*}v").text = "000123" if change == "xml_zero" else "123"
        raw = _rewrite(raw, edit)
    record = dict(record_locator="PRIVATE LOCATOR", population_scope="applicant", name="PRIVATE NAME",
                  identifier_field_raw=str(value), identifiers=[])
    members = {2: (None, record)}
    if repeat:
        members[3] = (None, record)
    return check._read(raw, {"population_scope": "applicant"}, members)["PRIVATE LOCATOR"]


@pytest.mark.parametrize("args,expected", [
    ({}, "short_number"),
    (dict(change="neighbor"), "short_number"),
    (dict(value=123456789012), "long_number"),
    (dict(value=123.25), "other_storage"),
    (dict(value="00123"), "short_text"),
    (dict(value="000123", fmt="00000000000"), "short_text_with_mask"),
    (dict(fmt="00000000000"), "explicit_mask"),
    (dict(fmt="0000"), "short_number_style_review"),
    (dict(fmt="0000", value="00123"), "short_text_style_review"),
    (dict(fmt="0000", value="123456789012"), "long_text_style_review"),
    (dict(fmt="0000", value=123456789012), "long_number_style_review"),
    (dict(fmt="0000", value="PIVA" + NUMBER), "style_review"),
    (dict(fmt=";;;"), "visibility_review"),
    (dict(change="flags"), "visibility_review"),
    (dict(change="merged"), "visibility_review"),
    (dict(change="row"), "inherited_mask"),
    (dict(change="col"), "inherited_mask"),
    (dict(change="conflict"), "short_number_style_review"),
    (dict(change="anchor"), "anchor_review"),
    (dict(change="duplicate_header"), "header_review"),
    (dict(change="duplicate_name"), "header_review"),
    (dict(change="conditional"), "short_number_style_review"),
    (dict(change="formula"), "formula"),
    (dict(change="xml_zero"), "xml_leading_zero"),
])
def test_same_coordinate_storage_and_display_evidence(check, args, expected):
    (reason, _), = _case(check, **args)
    assert reason == expected


@pytest.mark.parametrize("change", ["duplicate", "moved", "missing"])
def test_xml_coordinate_ambiguity_fails_closed(check, change):
    with pytest.raises((KeyError, ValueError)):
        _case(check, change=change)


def test_same_coordinate_independent_literal_disagreement(check, monkeypatch):
    read = check.display._value
    monkeypatch.setattr(check.display, "_value",
                        lambda node, shared: "999" if node.get("r") == "D2" else read(node, shared))
    assert _case(check, value="00123")[0][0] == "reader_disagreement"


def test_repetitions_with_different_formats_stay_on_hold(check):
    readings = _case(check, repeat=True)
    assert [r[0] for r in readings] == ["short_number", "explicit_mask"]
    report = check._summary({n: readings for n in range(80)})
    assert check.complete(report) and report["outcomes"]["repeat_disagreement"] == 80
    assert "123" not in json.dumps(report)


def _report(check, sizes):
    facts = {}
    for key, size in zip(check.OUTCOMES, sizes):
        for _ in range(size):
            facts[len(facts)] = [(key, "PRIVATE")]
    return check._summary(facts)


@pytest.mark.parametrize("sizes", [[80], [40, 40], [10, 70], [1, 79], [8, 2, 70], [1, 1, 78],
                                    [5, 6, 11, 58], [9, 10, 61], [4] * 20, [70] + [1] * 10])
def test_suppression_protects_small_cells_and_subtraction(check, sizes):
    report = _report(check, sizes)
    assert check.complete(report) and "PRIVATE" not in json.dumps(report)
    table = report["outcomes"]
    shown = [n for n in table.values() if n is not None]
    assert all(n == 0 or n >= 10 for n in shown)
    assert sum(shown) == 80 or (sum(shown) <= 70 and len(table)-len(shown) >= 2)
    if len(shown) < len(table):
        assert 80-sum(shown) > len(table)-len(shown)


@pytest.mark.parametrize("edit", [
    {"writes": 1}, {"publication_approved": 0}, {"approvals": False}, {"extra": "PRIVATE"},
    {"rows": 3186}, {"reviewed": 79}, {"members": 4539}, {"status": "held_cells"}, {"outcomes": []},
])
def test_complete_rejects_unexpected_or_unsafe_summaries(check, edit):
    report = _report(check, [40, 40])
    report.update(edit)
    assert not check.complete(report)


@pytest.mark.parametrize("values", [[0, 0], [1, 79], [True, 79], [79, None, None], [70, None], [40, 41]])
def test_complete_rejects_unsafe_partition(check, values):
    report = _report(check, [40, 40])
    report["outcomes"].update(dict(zip(check.OUTCOMES, values)))
    assert not check.complete(report)


@pytest.mark.parametrize("stage", ["selection", "records", "positions", "cells", "summary"])
def test_no_detail_on_failure_and_logging_restored(check, stage, monkeypatch, capsys):
    def fail(*args):
        print("PRIVATE")
        logging.critical("PRIVATE")
        raise SystemExit("PRIVATE")

    calls = [("_selection", ([], {})), ("_groups", [({}, b"", [])]), ("_positions", {}), ("_read", {}),
             ("_summary", {})]
    prior_level = logging.root.manager.disable
    for (name, value), step in zip(calls, ["selection", "records", "positions", "cells", "summary"], strict=True):
        monkeypatch.setattr(check, name, fail if step == stage else lambda *args, v=value: v)
    report = check.run({}, [])
    assert report == {"status": "held_" + stage} and not check.complete(report)
    assert logging.root.manager.disable == prior_level
    assert capsys.readouterr() == ("", "")


def _shared_book():
    """Reference a rich shared string through a real XLSX package relationship."""
    book, sheet = _book(False)
    sheet.append([None, "PRIVATE NAME", NUMBER, "000123", "Attività", None])
    raw = _bytes(book)
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    shared = (f'<sst xmlns="{ns}" count="1" uniqueCount="1">'
              '<si><r><t>000</t></r><r><t>123</t></r></si></sst>')
    buffer = BytesIO()
    with ZipFile(BytesIO(raw)) as old, ZipFile(buffer, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                root = ET.fromstring(body)
                c, = root.findall(".//{*}c[@r='D2']")
                c.remove(c.find("{*}is"))
                c.set("t", "s")
                ET.SubElement(c, "{" + ns + "}v").text = "0"
                body = ET.tostring(root)
            if name == "xl/_rels/workbook.xml.rels":
                body = body.replace(b"</Relationships>", (
                    b'<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                    b'relationships/sharedStrings" Target="sharedStrings.xml" Id="rId90"/></Relationships>'))
            if name == "[Content_Types].xml":
                body = body.replace(b"</Types>", (
                    b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-'
                    b'officedocument.spreadsheetml.sharedStrings+xml"/></Types>'))
            new.writestr(name, body)
        new.writestr("xl/sharedStrings.xml", shared)
    return buffer.getvalue()


def test_shared_rich_text_retains_zeros_and_agrees_across_readers(check):
    record = dict(record_locator="PRIVATE", population_scope="applicant", name="PRIVATE NAME",
                  identifier_field_raw="000123", identifiers=[])
    found = check._read(_shared_book(), {"population_scope": "applicant"}, {2: (None, record)})
    (outcome, signature), = found["PRIVATE"]
    assert outcome == "short_text" and signature[:2] == ("s", "000123")


@pytest.mark.parametrize("change", ["profile", "duplicate_position", "wrong_position", "altered_name"])
def test_profile_and_membership_must_match_prior_replay(check, change, monkeypatch):
    cfg = check._selection()[0][1]
    key = cfg["source_key"]
    book, sheet = _book(False)
    for _ in range(2):
        sheet.append([None, "PRIVATE NAME", NUMBER, 123, "Attività", None])
    raw = _bytes(book)
    cfg.update(expected_source_rows=1, sha256=check.companies.digest(raw))
    with check._Workbook(raw) as stream:
        batch = check.reader.measure(stream, cfg)
    check.registry._apply_parser_lineage(batch, cfg["parser"], "2")
    identity = key, cfg["reference_date"], cfg["sha256"]
    pin = "stale" if change == "profile" else check.reader.profile_digest(batch)
    monkeypatch.setitem(check.reader._REVIEWED_EDITIONS, identity, pin)
    monkeypatch.setitem(check.PINS, key, (len(raw), 2, ""))
    original = check.reader._applicant_batch

    def edited(*args, **kwargs):
        result = original(*args, **kwargs)
        row, = result.records
        if change == "altered_name":
            row["name"] = "PRIVATE CHANGE"
        if change in ("duplicate_position", "wrong_position"):
            row["source_fields"]["private_workbook_rows"] = [2, 2 if change == "duplicate_position" else 4]
        return result

    monkeypatch.setattr(check.reader, "_applicant_batch", edited)
    with pytest.raises(ValueError):
        members = check._positions(raw, cfg, batch.records)
        check._read(raw, cfg, members)


def test_one_missing_duplicate_blocks_the_whole_measurement(check, monkeypatch):
    row = dict(identifier_field_raw="123", identifiers=[], record_locator="PRIVATE")
    monkeypatch.setattr(check, "_selection", lambda: ([], {}))
    monkeypatch.setattr(check, "_groups", lambda *a: [({}, b"", [row])])
    monkeypatch.setattr(check, "_positions", lambda *a: {2: (None, row), 3: (None, row)})
    monkeypatch.setattr(check, "_read", lambda *a: {"PRIVATE": [("short_number", "PRIVATE")]})
    assert check.run({}, []) == {"status": "held_cells"}


def test_one_buffer_only_for_the_exact_requested_push(check, monkeypatch, tmp_path):
    from white_list_archive.semantic import brescia_replay as runner

    path = tmp_path / "request.json"
    # CI itself may be running on the opted-in push, outside protected-pairs.
    # Do not read its event when exercising the local, no-event branch.
    monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)
    assert runner._brescia_inputs() is None
    ref = "refs/heads/main"
    repo = "colazeta/italian-anti-mafia-whitelist"
    rev = "c" * 40
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=rev, EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_" + k, v)

    def invoke(message, sha=rev):
        path.write_text(json.dumps(dict(after=rev, repository=dict(full_name=repo), ref=ref,
                                       head_commit=dict(id=sha, message=message))))
        return runner._brescia_inputs()

    assert invoke("test[brescia-cells]") is None
    assert invoke("test [brescia-cells] [residue-map]") == {}
    with pytest.raises(SystemExit):
        invoke("[brescia-cells] [brescia-cells]")
    with pytest.raises(SystemExit):
        invoke("[brescia-cells]", "d" * 40)


@pytest.mark.parametrize("event,ref,job,owner,outcome", [
    ("pull_request", "main", "protected-pairs", "colazeta", "ignore"),
    ("push", "another", "protected-pairs", "colazeta", "ignore"),
    ("push", "main", "static-and-db", "colazeta", "reject"),
    ("push", "main", "protected-pairs", "other", "reject"),
    ("push", "main", "protected-pairs", "colazeta", "accept"),
])
def test_joint_opt_in_is_bound_to_the_protected_job(
        check, monkeypatch, tmp_path, event, ref, job, owner, outcome):
    from white_list_archive.semantic import brescia_replay as runner

    path = tmp_path / "push.json"
    rev = "e" * 40
    repo = f"{owner}/italian-anti-mafia-whitelist"
    branch = f"refs/heads/{ref}"
    message = "Merge\n\n[fiscal-display] [fiscal-inheritance] [brescia-cells] [residue-map]"
    for k, v in dict(REPOSITORY=repo, JOB=job, EVENT_NAME=event, REF=branch,
                     SHA=rev, EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    if outcome == "ignore":
        # No attempt to read any payload for a non-main or non-push event.
        assert runner._brescia_inputs() is None
        return
    path.write_text(json.dumps(dict(after=rev, repository=dict(full_name=repo), ref=branch,
                                   head_commit=dict(id=rev, message=message))))
    if outcome == "reject":
        with pytest.raises(SystemExit, match="Unverified protected fiscal comparison"):
            runner._brescia_inputs()
    else:
        assert runner._brescia_inputs() == {}


@pytest.mark.parametrize("reason", ["pass", "fail", "private", "raise", "not_requested"])
def test_callback_clears_inputs_and_rejects_noncanonical_output(check, monkeypatch, capsys, reason):
    from white_list_archive.semantic import brescia_replay as runner
    originals = None if reason == "not_requested" else {"input": b"private"}
    records = [object()]
    calls = []

    def diagnostic(given, rows):
        assert given is originals and rows is records
        calls.append(True)
        if reason == "raise":
            raise ValueError("private")
        if reason == "private":
            return {"status": "private"}
        if reason == "fail":
            return {"status": "held_cells", "private": "error"}
        return check._summary({n: [("short_number",)] for n in range(80)})

    monkeypatch.setattr(check, "run", diagnostic)
    errors = runner._brescia_cells(originals, records)
    out, err = capsys.readouterr()
    assert not originals and "private" not in out and not err
    assert calls == ([True] if reason != "not_requested" else [])
    assert (errors == ["brescia-cells"]) == (reason in {"fail", "private", "raise"})
    if reason == "fail":
        assert "held_cells" in out


@pytest.mark.parametrize("bad", [None, "size", "records", "readback", "stale"])
def test_ordinary_replay_never_buffers_a_partial_pair(check, monkeypatch, bad):
    from types import SimpleNamespace
    from white_list_archive.semantic import brescia_replay as runner
    sources, changes = check._selection()
    payloads = {s["source_key"]: s["source_key"].encode() for s in sources}
    digests = {s["sha256"]: s["source_key"] for s in sources}
    counts = {key: changes[key]["count"] for key in payloads}
    seen = []

    def read(digest):
        key = digests[digest]
        seen.append(key)
        return b"x" if len(seen) == 2 and bad == "size" else payloads[key]

    def parser(path, cfg):
        key = cfg["source_key"]
        assert path.read_bytes() == payloads[key]
        return SimpleNamespace(records=[key]*counts[key])

    def retain(store, data):
        if bad == "readback":
            raise ValueError("private")
        return "d"*64

    def digest(rows):
        if bad == "records" and len(seen) == 2:
            return "a"*64
        return changes[rows[0]]["records_sha256"]

    monkeypatch.setattr(runner, "records_digest", digest)
    monkeypatch.setattr(runner, "SIZES", {k: len(v) for k, v in payloads.items()})
    monkeypatch.setattr(runner, "public_record", lambda row: row)
    monkeypatch.setattr(runner, "measure", len)
    monkeypatch.setattr(runner, "save_snapshot", retain)
    monkeypatch.setattr(check.registry, "_parse_source", parser)
    monkeypatch.setattr(check.registry, "_validate_batch", lambda *a: None)
    originals = {} if bad != "stale" else {"previous": b"stale"}
    store = SimpleNamespace(read_digest_verified=read)
    if bad:
        with pytest.raises(ValueError):
            runner.replay(store, originals=originals)
        assert not originals.keys() & payloads.keys()
        if bad == "stale":
            assert not seen
        return
    records, report = runner.replay(store, originals=originals)
    assert originals == payloads and len(seen) == len(set(seen)) == 2
    assert len(records) == report["combined"] == 3187
    seen.clear()
    assert runner.replay(store) == (records, report)
    assert len(seen) == len(set(seen)) == 2
