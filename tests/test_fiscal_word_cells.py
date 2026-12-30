"""Frozen public metadata, synthetic rows, documents and memory-only store doubles."""
from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
import logging
import os
from pathlib import Path
from struct import pack, pack_into
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from docx import Document
from docx.oxml import OxmlElement
import pytest

from white_list_archive.publishing import presences


VALUES = dict(short_digits="1234", long_digits="0123456789012", split_review="1234 567", other_format="123.4x")


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_word_cells
    return fiscal_word_cells


def _row(source, text="1234", n=1):
    return dict(name=f"Sample {n}", registered_office="Seat", secondary_office="//", source_key=source,
                population_scope="listed" if source.endswith("-listed") else "applicant",
                identifier_field_raw=text, identifiers=[], outcome_raw="", source_row_ordinal=n,
                source_fields=dict(listing_date_raw_variants=["01"], expiry_date_raw_variants=["02"],
                                   requested_activities_source="Activity", application_date_raw_variants=["03"]))


def _map(check):
    groups = {k: Counter(short_digits=n) for k, n in check.mapping.REMAINING.items()}
    groups["word"] = Counter(check.PRIOR)
    separate = Counter(failed_only=386, failed_with_valid=78, no_column=95, no_field_review=114, held=21)
    report = check.mapping._report(separate, groups, groups)
    assert check.mapping.complete(report)
    return report


def _selection():
    return json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]


def test_exact_six_public_configs_both_roles_and_legacy_position_readers(check):
    current = _selection()
    families = check.mapping._families(current)
    selected = {check.fiscal.key(s): s for s in current}
    configs = check._sources()
    assert len(configs) == 6 and {s["source_key"] for s in configs} == check.PINS.keys()
    assert {s["authority_key"] for s in configs} == {"bolzano-bozen", "chieti", "pescara"}
    assert sum(check.PRIOR.values()) == check.mapping.REMAINING["word"] == 98
    for cfg in configs:
        item = selected[check.fiscal.key(cfg)]
        source = cfg["source_key"]
        assert families[source] == "word" and cfg["sha256"] == item["sha256"]
        assert cfg["expected_source_rows"] == item["presences"]
        assert source not in check.mapping.READBACK | set(check.mapping.residual.FOCUS)
        if cfg["authority_key"] != "pescara":
            assert check.positions.reviewed(cfg)
    assert check.MIN_GROUP == 10


def _population(check, monkeypatch):
    current = _selection()
    groups = {check.fiscal.key(s): [] for s in current}
    raw_causes = list(Counter(check.PRIOR).elements())
    for i, cfg in enumerate(check._sources()):
        subset = raw_causes[i::6]
        source = cfg["source_key"]
        rows = groups[check.fiscal.key(cfg)]
        for n in range(cfg["expected_source_rows"]):
            raw = VALUES[subset[n]] if n < len(subset) else "12345678002"
            row = _row(source, raw, n + 1)
            for key in ("authority_key", "register_key", "reference_date"):
                row[key] = cfg[key]
            rows.append(dict(row, capture_sha256=cfg["sha256"]))
        monkeypatch.setitem(check.PINS, source, (check.PINS[source][0], check.mapping._digest(rows)))
    return current, groups, _map(check)


def test_integrated_scope_no_mutation_reads_once_per_digest(check, monkeypatch, capsys, caplog):
    args = _population(check, monkeypatch)
    before = deepcopy(args)
    expected = check._population(*args)
    assert sum(c.total() for _, c in expected) == 98
    values = {s["sha256"]: c for s, c in expected}
    calls = []

    def read(digest):
        print("PRIVATE")
        logging.error("PRIVATE")
        calls.append(digest)
        return digest

    monkeypatch.setattr(check, "_bytes", lambda cfg, value: None)
    monkeypatch.setattr(check, "_isolated", lambda digest: Counter(
        {(cause, "same_text"): n for cause, n in values[digest].items()}))
    level = logging.root.manager.disable
    result = check.run(SimpleNamespace(read_digest_verified=read), *args)
    assert check.complete(result) and result["evidence"] == dict(same_text=98, pooled=0)
    assert result["writes"] == result["corrections"] == result["approvals"] == 0
    assert result["publication_approved"] is False
    assert before == args and calls == list(values) and logging.root.manager.disable == level
    assert not any(capsys.readouterr()) and not caplog.records
    assert not any(k in json.dumps(result) for k in (*check.PINS, *VALUES.values(), *values, "Sample", "Seat"))


@pytest.mark.parametrize("drift", [
    "prior", "residue", "series", "family", "group", "role", "day", "source",
    "field", "ordinal", "name", "extra", "duplicated", "capture", "digest", "targets", "previous",
])
def test_no_originals_before_every_population_gate(check, monkeypatch, drift):
    current, groups, report = args = _population(check, monkeypatch)
    cfg = check._sources()[0]
    key = check.fiscal.key(cfg)
    rows = groups[key]
    if drift == "prior":
        report["prior_job"] += 1
    elif drift == "residue":
        report["remaining"]["word"]["short_digits"] += 1
        report["remaining"]["word"]["long_digits"] -= 1
    elif drift == "series":
        current.reverse()
    elif drift == "family":
        monkeypatch.setattr(check.mapping, "FAMILIES", "unverified")
    elif drift == "group":
        groups.pop(key)
    elif drift == "extra":
        groups["other"] = []
    elif drift == "digest":
        monkeypatch.setattr(check, "CONFIG", "wrong")
    elif drift == "previous":
        monkeypatch.setattr(check.mapping, "_previous", lambda r: "already read")
    elif drift == "duplicated":
        rows[1] = rows[0]
    elif drift == "targets":
        monkeypatch.setattr(check.mapping, "_cause", lambda r: "long_digits")
    else:
        attribute = dict(role="population_scope", day="reference_date", source="source_key",
                         field="identifier_field_raw", ordinal="source_row_ordinal", name="name",
                         capture="capture_sha256")[drift]
        rows[-1][attribute] = "wrong"
    store = Mock()
    assert check.run(store, *args) == dict(check.FIXED, status="held_population")
    store.read_digest_verified.assert_not_called()


@pytest.mark.parametrize("failure", ["archive", "projection", "native", "worker", "malformed", "extra"])
def test_failed_role_never_stops_other_roles_or_counts_as_complete(check, monkeypatch, capsys, caplog, failure):
    args = _population(check, monkeypatch)
    per_input = {s["sha256"]: c for s, c in check._population(*args)}
    calls = []

    def read(digest):
        calls.append(digest)
        if len(calls) == 2 and failure == "archive":
            print("PRIVATE")
            logging.error("PRIVATE")
            raise SystemExit("PRIVATE")
        return digest

    def readback(digest):
        counts = Counter({(k, "same_text"): v for k, v in per_input[digest].items()})
        if len(calls) == 2:
            if failure in ("projection", "native"):
                return failure + "_review"
            if failure == "malformed":
                counts["short_digits", "same_text"] -= 1
            if failure == "extra":
                counts["other", "PRIVATE"] = 1
            if failure == "worker":
                raise TimeoutError("PRIVATE")
        return counts

    monkeypatch.setattr(check, "_bytes", lambda cfg, data: None)
    monkeypatch.setattr(check, "_isolated", readback)
    result = check.run(SimpleNamespace(read_digest_verified=read), *args)
    assert len(calls) == 6 and calls == list(per_input)
    assert check.valid(result) and result["status"] == "partial" and not check.complete(result)
    assert sum(result["evidence"].values()) == 98 and all(v >= 10 or v == 0 for v in result["evidence"].values())
    assert not any(capsys.readouterr()) and not caplog.records and "PRIVATE" not in json.dumps(result)


def _grid(width=2, flags=0, edges=None):
    points = edges or list(range(width + 1))
    value = pack(f"<B{width + 1}h", width, *points) + (pack("<H", flags) + bytes(18)) * width
    return b"\0\0" + pack("<HBHH", 0x2417, 1, 0xD608, len(value) + 1) + value


@pytest.mark.parametrize("flags", [1, 2, 0x20, 0x40, 0x60])
def test_doc_never_confirms_merged_or_implicit_grids(check, flags):
    assert check._plain_grid(_grid(), b"", 2)
    assert not check._plain_grid(_grid(flags=flags), b"", 2)
    assert not check._plain_grid(_grid(), b"", 3)
    assert not check._plain_grid(_grid(edges=[0, 1, 1]), b"", 2)
    assert not check._plain_grid(b"\0\0", b"", 2)
    assert not check._plain_grid(_grid() + _grid()[2:], b"", 2)
    assert not check._plain_grid(_grid() + pack("<HH", 0x5624, 0), b"", 2)


def test_doc_nested_table_properties_checked_and_bounded(check):
    link = b"\0\0" + pack("<HI", 0x646B, 0)
    value = _grid()[2:]
    assert check._plain_grid(link, pack("<H", len(value)) + value, 2)
    with pytest.raises(ValueError):
        check._plain_grid(link, pack("<H", len(link) - 2) + link[2:], 2)
    with pytest.raises(ValueError):
        check._plain_grid(_grid()[:-1], b"", 2)


@pytest.mark.parametrize("merged", [True, False])
def test_doc_two_piece_main_story_and_actual_row_end_grid(check, monkeypatch, merged):
    # Two synthetic PAPX end marks. Main-story FCs change stride between rows.
    import xlrd.compdoc

    text = "AB\x07\x07\x07CD\x07EF\x07\x07"
    word = bytearray(2048)
    pack_into("<HH", word, 0, 0xA5EC, 0xC1)
    pack_into("<H", word, 32, 14)
    pack_into("<H", word, 62, 22)
    pack_into("<I", word, 76, len(text))
    pack_into("<H", word, 152, 93)
    pack_into("<II", word, 154 + 13 * 8, 0, 12)
    pack_into("<II", word, 154 + 33 * 8, 12, 33)
    table = bytearray(45)
    pack_into("<III", table, 0, 512, 531, 2)
    pack_into("<BIIII", table, 12, 2, 28, 0, 5, len(text))
    pack_into("<I", table, 31, 0x40000000 + 512 * 2)
    pack_into("<I", table, 39, 517)
    word[512:517] = text[:5].encode()
    word[517:531] = text[5:].encode("utf-16le")
    pack_into("<IIIII", word, 1024, 512, 516, 517, 529, 531)
    word[1024 + 20 + 13] = 150
    word[1024 + 20 + 39] = 200
    word[1535] = 4
    for start, grid in ((1324, _grid()), (1424, _grid(flags=int(merged)))):
        word[start:start + 2] = bytes([0, len(grid) // 2])
        word[start + 2:start + 2 + len(grid)] = grid
    streams = dict(WordDocument=bytes(word), Data=b"")
    streams["0Table"] = bytes(table)
    monkeypatch.setattr(xlrd.compdoc, "CompDoc", lambda *a, **kw: SimpleNamespace(get_named_stream=streams.get))
    assert check._doc_rows(bytes.fromhex("d0cf11e0a1b11ae1")) == [(("AB", ""), True), (("CD", "EF"), not merged)]


def _header(check, row):
    expected, column = check._expected(row)
    result = ["Ragione Sociale", "Sede legale"] + [""] * (len(expected) - 2)
    result[column] = "Codice fiscale Partita IVA"
    return tuple(result)


@pytest.mark.parametrize("source,pos", [
    ("chieti-listed", "t1:r2"), ("pescara-listed", "p1:t1:r2"),
])
@pytest.mark.parametrize("case", [
    "split", "name", "outside", "duplicate", "indirect", "nested", "merged", "different_label",
])
def test_native_first_paragraph_recovery_is_heading_only(check, monkeypatch, source, pos, case):
    row = _row(source)
    header = list(_header(check, row))
    values, column = check._expected(row)
    header[0] = "Outside\rRagione\rSociale"
    if case == "different_label":
        header[column] = "Other"
    # All text preceding the final CR disappears in the generic reader.
    # A split company name must stay held even if the remaining suffix matches.
    lines = [header, ("Other\r" + values[0], *values[1:]) if case == "name" else values]
    story = "".join("\x07".join(cells) + "\x07\x07" for cells in lines)
    inside = pack("<HB", 0x2416, 1)
    flag = {"outside": pack("<HB", 0x2416, 0), "duplicate": inside * 2,
            "indirect": pack("<HI", 0x6645, 0), "nested": inside + pack("<HI", 0x6649, 2)}.get(case, inside)
    data = pack("<H", len(inside)) + inside
    word = bytearray(512)
    pack_into("<HH", word, 0, 0xA5EC, 0xC1)
    pack_into("<H", word, 32, 14)
    pack_into("<H", word, 62, 22)
    pack_into("<I", word, 76, len(story))
    pack_into("<H", word, 152, 93)
    # Logical order differs from file order and the CR crosses a CLX boundary.
    split = story.index("Sociale")
    pieces = [(3000, 1, story[:split]), (1000, 2, story[split:])]
    runs = []
    ends = {len("\x07".join(header)) + 1, len(story) - 1}
    position = 0
    for start, stride, text in pieces:
        for i, char in enumerate(text):
            props = b"\0\0"
            if char == "\r" and not text[:i].endswith("Outside"):
                props += flag
            if position + i in ends:
                props = _grid(len(values), flags=int(case == "merged" and i != len(text)-1))
            fc = start + stride*i
            runs.append((fc, fc + stride, props))
        position += len(text)
    monkeypatch.setattr(check.doc, "_streams", lambda raw: (word, b"", data))
    monkeypatch.setattr(check.doc, "_pieces", lambda *args: iter(pieces))
    monkeypatch.setattr(check.doc, "_paragraphs", lambda *args: sorted(runs))
    monkeypatch.setitem(check.PINS, source, (1, "pinned"))
    assert check.doc._read_streams(word, b"", data)[0][0][0] == "Sociale"
    physical = check._doc_rows(b"synthetic")
    if case in {"outside", "duplicate", "indirect", "nested"}:
        with pytest.raises(ValueError):
            check._doc_checks({"source_key": source}, physical, [row], {pos: 0})
    else:
        assert physical[0][0][0] == "Ragione\rSociale"
        checks = check._doc_checks({"source_key": source}, physical, [row], {pos: 0})
        assert checks[0][1][0] == ("same_text" if case == "split" else "layout_review")


@pytest.mark.parametrize("source,prefix", [
    ("chieti-listed", "t1:r"), ("chieti-applicants", "para1:bel"), ("pescara-listed", "p1:t1:r")
])
@pytest.mark.parametrize("case,expected", [
    ("same", "same_text"), ("name", "anchor_review"), ("date", "anchor_review"),
    ("fiscal", "reader_disagreement"), ("merge", "layout_review"), ("column", "layout_review"),
    ("paragraph", "layout_review"), ("control", "layout_review"), ("unbound", "anchor_review"),
    ("placeholder", "anchor_review"),
])
def test_doc_numeric_order_and_independent_anchor_controls(check, monkeypatch, source, prefix, case, expected):
    rows = [_row(source), _row(source, n=2)]
    monkeypatch.setitem(check.PINS, source, (2, "pinned"))
    members = {prefix + "10": 1, prefix + "2": 0}
    header = list(_header(check, rows[0]))
    values, column = check._expected(rows[0])
    line = list(values)
    if case == "name":
        line[0] = "Other"
    elif case == "unbound":
        line[0] = rows[0]["name"] = ""
    elif case == "placeholder":
        line[1] = rows[0]["registered_office"] = "//"
    elif case == "date":
        line[column + 2] = "wrong"
    elif case == "fiscal":
        line[column] = "01234"
    elif case == "column":
        header[column] = "Other"
    elif case == "paragraph":
        line[column] = "12\r34"
    elif case == "control":
        line[column] = "\x13" + line[column]
    physical = [(header, True), (tuple(line), case != "merge"), (check._expected(rows[1])[0], True)]
    checks = check._doc_checks(dict(source_key=source), physical, rows, members)
    assert [i for i, _ in checks] == [0, 1]
    assert checks[0][1][0] == expected
    assert checks[1][1][0] == ("layout_review" if case == "column" else "same_text")
    with pytest.raises(ValueError):
        check._doc_checks(dict(source_key=source), physical[:-1], rows, members)
    with pytest.raises(ValueError):
        check._doc_checks(dict(source_key=source), physical[1:], rows, members)


def test_pescara_reviewed_continuation_can_never_supply_fiscal_text(check, monkeypatch):
    cfg = dict(source_key="pescara-applicants")
    monkeypatch.setitem(check.PINS, cfg["source_key"], (7, "pinned"))
    rows = [_row(cfg["source_key"], n=n) for n in range(1, 7)]
    members = {f"logical-row:{i + 1}": i for i in range(len(rows))}
    physical = [(_header(check, rows[0]), True)] + [(check._expected(r)[0], True) for r in rows]
    physical[5] = ((*physical[5][0][:4], "", ""), True)
    physical.insert(6, (("", "", "//", "", "Activity", "03"), True))
    checks = check._doc_checks(cfg, physical, rows, members)
    assert len(checks) == 6 and checks[4][1][0] == "layout_review" and checks[5][1][0] == "same_text"
    physical[6] = (("", "", "//", "1234", "Activity", "03"), True)
    with pytest.raises(ValueError):
        check._doc_checks(cfg, physical, rows, members)


@pytest.mark.parametrize("repeat", [
    ("same_text", "01234"), ("same_text", " 1234 "), ("run_spacing", "1234"),
    ("layout_review", None), ("reader_disagreement", None), ("anchor_review", None),
])
def test_all_repetitions_must_agree_including_literal_whitespace(check, repeat):
    members = {"first": 0, "another": 1, "again": 0}
    checks = [(0, ("same_text", "1234")), (1, ("same_text", "5678")), (0, repeat)]
    assert check._tally(members, checks, {0: "short_digits"}) == {("short_digits", "repeat_disagreement"): 1}
    with pytest.raises(ValueError):
        check._tally(members, checks[:-1], {0: "short_digits"})


def _docx(case="plain", size=1, listed=False):
    doc = Document()
    table = doc.add_table(rows=2, cols=7)
    labels = ["Ragione Sociale", "Sede legale", "Sede secondaria", "Codice fiscale Partita IVA"]
    labels += (["Data di iscrizione", "Data validità iscrizione", "Aggiornamento in corso"] if listed
               else ["Attività per cui", "Data di presentazione", "Esito"])
    if case == "header":
        labels[3] = "Other"
    for tc, label in zip(table.rows[0].cells, labels, strict=True):
        tc.text = label
    for n in range(1, size + 1):
        cells = table.add_row().cells
        values = [f"Sample {n}", "Seat", "//", "1234", "01" if listed else "Activity",
                  "02" if listed else "01/01/2026", ""]
        for c, value in zip(cells, values, strict=True):
            c.text = value
        field = cells[3]
        p = field.paragraphs[0]
        if case in ("runs", "spaces", "tab", "break"):
            if case == "spaces":
                p.add_run(" ")
            if case == "tab":
                p.add_run().add_tab()
            if case == "break":
                p.add_run().add_break()
            p.add_run("567")
        elif case == "paragraph":
            field.add_paragraph("567")
        elif case in ("vMerge", "hMerge", "gridSpan"):
            prop = OxmlElement("w:" + case)
            if case == "gridSpan":
                prop.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "2")
            field._tc.get_or_add_tcPr().append(prop)
        elif case == "hidden":
            p.runs[0].font.hidden = True
        elif case == "anchor":
            cells[1].text = "Se"
            cells[1].paragraphs[0].add_run("at")
        elif case in ("fldChar", "delText", "instrText", "drawing"):
            p.runs[0]._r.append(OxmlElement("w:" + case))
    data = BytesIO()
    doc.save(data)
    return data.getvalue()


@pytest.mark.parametrize("listed", [True, False])
@pytest.mark.parametrize("case", [
    "plain", "runs", "spaces", "tab", "break", "paragraph", "vMerge", "hMerge", "gridSpan",
    "hidden", "anchor", "header", "fldChar", "delText", "instrText", "drawing",
])
def test_ooxml_direct_grid_stays_distinct_from_historical_text_join(check, case, listed):
    raw = _docx(case, listed=listed)
    field = "1234 567" if case in ("runs", "spaces", "tab", "break", "paragraph") else "1234"
    source = "bolzano-bozen-listed" if listed else "bolzano-bozen-applicants"
    row = _row(source, field)
    row["source_fields"]["application_date_raw_variants"] = ["01/01/2026"]
    if case == "anchor":
        row["registered_office"] = "Se at"
    checks = check._xml_checks(raw, [row], {"t1:r3": 0})
    expected = {"plain": "same_text", "runs": "run_spacing", "spaces": "same_text",
                "anchor": "anchor_review"}.get(case, "layout_review")
    assert checks[0][1][0] == expected
    assert row["identifier_field_raw"] == field and row["identifiers"] == []


def test_xml_unknown_or_missing_coordinates_stop_the_series(check):
    data = _docx()
    row = _row("bolzano-bozen-applicants")
    row["source_fields"]["application_date_raw_variants"] = ["01/01/2026"]
    for locations in ({}, {"t1:r3": 0, "t1:r4": 0}):
        with pytest.raises((KeyError, ValueError)):
            check._xml_checks(data, [row], locations)
    row["name"] = "Different"
    with pytest.raises(ValueError):
        check._xml_checks(data, [row], {"t1:r3": 0})


@pytest.mark.skipif(not hasattr(os, "memfd_create"), reason="Protected replay requires Linux anonymous files")
def test_full_synthetic_bolzano_application_projection_and_literal_check(check, monkeypatch):
    from white_list_archive.parsers import bolzano_docx
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    source = "bolzano-bozen-applicants"
    cfg, = (c for c in check._sources() if c["source_key"] == source)
    raw = _docx(size=cfg["expected_source_rows"])
    cfg["sha256"] = check.companies.digest(raw)
    monkeypatch.setattr(bolzano_docx, "_APPLICANT_SHA256", cfg["sha256"])
    pin = check.positions.EDITIONS[source]
    monkeypatch.setitem(check.positions.EDITIONS, source, pin._replace(sha=cfg["sha256"]))
    monkeypatch.setattr(check, "_sources", lambda: [cfg])
    with check._memory_path(raw) as path:
        assert path.read_bytes() == raw
        batch = registry._parse_source(path, cfg)
        digest = check.mapping._digest([public_record(r) for r in batch.records])
    assert not path.exists()
    monkeypatch.setitem(check.PINS, source, (351, digest))
    assert check._inspect(raw) == {("short_digits", "same_text"): 351}
    monkeypatch.setitem(check.PINS, source, (351, "wrong"))
    with pytest.raises(check._ProjectionError):
        check._inspect(raw)


@pytest.mark.parametrize("reason", ["signature", "changed", "size", "oversize", "type", "source"])
def test_bytes_length_digest_and_family_all_checked_before_child(check, monkeypatch, reason):
    cfg = dict(source_key="chieti-listed", authority_key="chieti")
    data = bytes.fromhex("d0cf11e0a1b11ae1") + b"synthetic"
    cfg["sha256"] = check.companies.digest(data)
    monkeypatch.setitem(check.SIZES, cfg["source_key"], len(data))
    check._bytes(cfg, data)
    if reason == "signature":
        data = b"x" + data[1:]
        cfg["sha256"] = check.companies.digest(data)
    if reason == "changed":
        data = data[:-1] + b"x"
    if reason == "size":
        monkeypatch.setitem(check.SIZES, cfg["source_key"], len(data) + 1)
    if reason == "oversize":
        monkeypatch.setattr(check, "MAX_BYTES", len(data) - 1)
    if reason == "type":
        data = bytearray(data)
    if reason == "source":
        cfg["source_key"] = "other-listed"
    store = Mock()
    store.read_digest_verified.return_value = data
    isolated = Mock()
    monkeypatch.setattr(check, "_isolated", isolated)
    result, ok = check._one(store, cfg, Counter(check.PRIOR))
    assert not ok and result == {(k, "archive_review"): v for k, v in check.PRIOR.items()}
    isolated.assert_not_called()


def test_no_local_exception_for_unknown_oversize_doc(check, monkeypatch):
    import xlrd.compdoc

    parser = Mock()
    monkeypatch.setattr(xlrd.compdoc, "CompDoc", parser)
    with pytest.raises(ValueError):
        check._doc_rows(bytes.fromhex("d0cf11e0a1b11ae1") + bytes(1_000_000))
    parser.assert_not_called()


@pytest.mark.skipif(sys.platform != "linux", reason="Protected replay uses Linux process and descriptor limits")
def test_worker_limits_and_fixed_width_anonymous_channel(check, monkeypatch):
    import resource

    data = b"secret"
    counts = Counter({("short_digits", "same_text"): 12})
    limits = []
    monkeypatch.setattr(check, "_inspect", lambda value: counts if value == data else None)
    monkeypatch.setattr(check.sys, "stdin", SimpleNamespace(buffer=BytesIO(data)))
    monkeypatch.setattr(resource, "setrlimit", lambda kind, pair: limits.append((kind, pair)))
    read, write = os.pipe()
    with os.fdopen(read, "rb") as incoming, os.fdopen(write, "wb"):
        monkeypatch.setattr(check.sys, "argv", ["worker", str(write)])
        assert check._worker() == 0
        assert incoming.read(len(check.WIRE)) == bytes(counts[k] for k in check.WIRE)
    assert limits == [(resource.RLIMIT_CORE, (0, 0)), (resource.RLIMIT_AS, (1024**3, 1024**3)),
                      (resource.RLIMIT_CPU, (90, 90)), (resource.RLIMIT_FSIZE, (check.MAX_BYTES, check.MAX_BYTES))]


@pytest.mark.skipif(sys.platform != "linux", reason="Protected replay uses Linux process and descriptor limits")
def test_real_isolated_interpreter_silently_refuses_unselected_bytes(check, capfd):
    assert check._isolated(b"PRIVATE") == "projection_review"
    assert not any(capfd.readouterr())


@pytest.mark.parametrize("delta", [0, -1, 1])
def test_transport_does_not_inherit_credentials_or_forward_parser_output(check, monkeypatch, delta):
    raw = b"PRIVATE"
    counts = Counter({(k, "same_text"): n for k, n in check.PRIOR.items()})
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "PRIVATE")

    def launch(argv, **kwargs):
        assert "-IB" in argv and not any("PRIVATE" in k for k in argv)
        assert kwargs["input"] == raw and kwargs["timeout"] == 110
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"}
        assert kwargs["stdout"] == kwargs["stderr"] == check.subprocess.DEVNULL
        fd, = kwargs["pass_fds"]
        wire = bytes(counts[k] for k in check.WIRE) + b"x"
        os.write(fd, wire[:len(check.WIRE) + delta])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(check.subprocess, "run", launch)
    if delta:
        with pytest.raises(ValueError):
            check._isolated(raw)
    else:
        assert check._isolated(raw) == counts


def _counts(check):
    return Counter({(k, "same_text"): n for k, n in check.PRIOR.items()})


def test_mask_protects_every_subdivision_and_its_complement(check):
    for cause, size in check.PRIOR.items():
        for n in range(size + 1):
            counts = _counts(check)
            counts[cause, "same_text"] -= n
            counts[cause, "layout_review"] = n
            result = check._protect(counts, True)
            assert check.complete(result)
            safe = result["evidence"]
            if 0 < min(n, size - n) < 10:
                assert safe == dict(pooled=size, same_text=98 - size)
            else:
                assert safe["pooled"] == 0 and safe.get("layout_review", 0) == n
            assert sum(safe.values()) == 98
            assert all(not part or part >= 10 and not 0 < 98 - part < 10 for part in safe.values())


def test_indistinguishable_rare_disagreements_even_when_combined_above_threshold(check):
    counts = _counts(check)
    for cause in check.PRIOR:
        counts[cause, "same_text"] -= 3
        counts[cause, "layout_review"] += 3
    assert check._protect(counts, True)["evidence"] == {"pooled": 98}
    counts["short_digits", "layout_review"] -= 2
    counts["short_digits", "run_spacing"] += 2
    assert check._protect(counts, True)["evidence"] == {"pooled": 98}
    counts["short_digits", "same_text"] -= 1
    with pytest.raises(ValueError):
        check._protect(counts, True)


@pytest.mark.parametrize("key,value", [
    ("status", "complete"), ("prior_job", 42), ("publication_approved", 0), ("writes", False),
    ("rows", 2801), ("members", 4681), ("unresolved", 97), ("corrections", 1), ("approvals", True),
    ("private", "PRIVATE"), ("evidence", {}), ("evidence", {"unknown": 98, "pooled": 0}),
    ("evidence", {"same_text": 98, "pooled": False}), ("evidence", {"same_text": 99, "pooled": -1}),
    ("evidence", {"anchor_review": 98}), ("evidence", {"anchor_review": 98.0, "pooled": 0}),
    ("evidence", {"reader_disagreement": 9, "same_text": 89, "pooled": 0}),
    ("evidence", {"same_text": 88, "pooled": 10}), ("evidence", {"same_text": 97, "pooled": 0}),
    ("evidence", {"worker_review": 98, "pooled": 0}), ("evidence", {"native_review": 98, "pooled": 0}),
])
def test_closed_report_gate(check, key, value):
    result = check._protect(_counts(check), True)
    assert check.complete(result)
    result[key] = value
    assert not check.valid(result) and not check.complete(result)
    assert not check.complete(None) and not check.valid({})
