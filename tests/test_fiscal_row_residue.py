"""Only synthetic PDF content and previously disclosed whole-map commitments."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import pdfplumber
import pytest

from test_fiscal_grid_anchors import FIRST, HEADER, LISTED, SECOND, _cfg, _review
from test_venezia_intake import _pdf


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_row_residue
    return fiscal_row_residue


@pytest.fixture
def precision(reader):
    import fiscal_row_precision
    return fiscal_row_precision


def _published(precision, reader):
    # Rebuild the public #1038 aggregates independently of the new measurement.
    results = {}
    for key, (n, initial, _) in precision.PINS.items():
        rows, geo, digest = precision.FIRST[key]
        rules = {}
        if key.startswith("napoli-"):
            reviewed = 17 if key == "napoli-listed" else 12
            rules.update({"napoli-printed-and-reviewed-v1": reviewed, "napoli-printed-row-v1": rows-reviewed})
        elif key in precision.grid.SOURCES:
            rules[precision.grid.SOURCES[key].rule] = rows + geo
        elif key in precision.profiles.PROFILES:
            rules["profile-table-row-v1" if rows else "profile-date-anchor-v1"] = rows + geo
        else:
            rule = {"agrigento": "agrigento-grid-v1", "cagliari": "cagliari-application-grid-v1",
                    "cosenza": "cosenza-name-start-v1", "forli": "forli-record-start-v1",
                    "genova": "genova-split-grids-v1", "gorizia": "gorizia-fiscal-glyph-v1"
                    }.get(key.split("-")[0], "combined-grid-v1")
            rules[rule] = rows + geo
        if key in reader.RESIDUE:
            left, digest = reader.RESIDUE[key]
            additional = initial - rows - geo - left
            if additional:
                rules[precision.SUPPLEMENT[key]] = additional
                geo += additional
        row = dict(status="checked", previous=initial, prior_rows=n-initial, rows=rows, geometry=geo,
                   remaining_pages=initial-rows-geo, mapping_sha256=digest, rules=rules)
        if key.startswith("ascoli-"):
            row["supplement_veto"] = dict(added=0, pdfium_xref_valid=False, poppler_warnings=False,
                                          pages_confirmed=precision.grid.SOURCES[key].pages, reason="pymupdf_repair")
        results[key] = row
    return results


def _reports(precision, reader):
    results = _published(precision, reader)
    for key, (n, digest) in reader.RESIDUE.items():
        if key.startswith("ascoli-"):
            delta = dict(held={"index_veto": n}, native_index="bad_pointer", added=0, mapping_sha256=digest)
        elif key == "avellino-listed":
            delta = dict(held={"repeated_signature": n}, added=0, mapping_sha256=digest)
        else:
            delta = dict(held={"literal_geometry": n}, added=0, mapping_sha256=digest)
        results[key]["extension"] = delta
    return results


def test_reproduce_named_job_and_prior_denominators(reader, precision):
    reports = _published(precision, reader)
    assert reader._digest(reports) == reader.SERIES
    original = precision.validate(reports)
    unchanged = reader.finish(_reports(precision, reader), precision.validate)
    assert unchanged["series"] == original["series"]
    assert unchanged["summary"] == original["summary"] == dict(checked=25, rows=8465, geometry=4678,
                                                                 remaining_pages=131, prior_rows=104)
    assert unchanged["residue"]["reviewed"] == 51 and unchanged["residue"]["unchanged_veto"] == 80
    assert sum(reader.RESIDUE[k][0] for k in reader.RULES) == 48


@pytest.mark.parametrize("key", ["ancona-combined", "asti-listed", LISTED,
                                 "barletta-andria-trani-listed", "gorizia-applicants"])
def test_additive_proof_credits_once_and_keeps_old_result_immutable(reader, precision, key):
    reports = _reports(precision, reader)
    n = reader.RESIDUE[key][0]
    reports[key]["extension"] = dict(added=n, held={}, mapping_sha256="b"*64)
    before = deepcopy(reports)
    result = reader.finish(reports, precision.validate)
    assert reports == before
    assert result["series"][key]["rules"] == {**before[key]["rules"], reader.RULES[key]: n}
    assert result["series"][key]["remaining_pages"] == 0
    assert result["summary"] == dict(checked=25, prior_rows=104, rows=8465, geometry=4678+n, remaining_pages=131-n)
    assert result["residue"]["added"] == n
    assert result["series"]["ascoli-piceno-listed"]["supplement_veto"]["added"] == 0


@pytest.mark.parametrize("defect", [
    "old_digest", "unchanged_other_digest", "old_reason", "old_counts", "old_rule", "veto", "xref", "missing",
    "extra", "float", "negative", "double_count", "same_map", "bad_hash", "no_change", "unknown", "unrelated",
    "held_bool", "held_zero", "personal", "personal_xref", "unverified_signature",
])
def test_preceding_commitments_and_output_whitelist_are_mandatory(reader, precision, defect):
    reports = _reports(precision, reader)
    row = reports[reader.ANCONA]
    delta = row["extension"]
    earlier = reports["ascoli-piceno-listed"]
    if defect == "old_digest":
        row["mapping_sha256"] = "6"*64
    elif defect == "unchanged_other_digest":
        reports["cremona-combined"]["mapping_sha256"] = "7"*64
    elif defect == "old_reason":
        earlier["supplement_veto"]["poppler_warnings"] = True
    elif defect == "old_counts":
        row["geometry"] -= 1
        row["remaining_pages"] += 1
        row["rules"]["combined-unaltered-field-v2"] -= 1
    elif defect == "old_rule":
        row["rules"]["grid-table-row-v1"] = row["rules"].pop("combined-grid-v1")
    elif defect == "veto":
        earlier["extension"].update(added=1, held={"index_veto": 75}, mapping_sha256="e"*64)
    elif defect == "xref":
        earlier["supplement_veto"]["pdfium_xref_valid"] = True
    elif defect == "missing":
        row.pop("extension")
    elif defect == "extra":
        reports["genova-applicants"]["extension"] = {}
    elif defect == "float":
        delta["added"] = 0.0
    elif defect == "negative":
        delta.update(added=-1, held={"changed_field": 5}, mapping_sha256="f"*64)
    elif defect == "double_count":
        delta["held"]["literal_geometry"] += 1
    elif defect == "same_map":
        delta.update(added=4, held={})
    elif defect == "bad_hash":
        delta.update(added=4, held={}, mapping_sha256="not a hash")
    elif defect == "no_change":
        delta["mapping_sha256"] = "a"*64
    elif defect == "unknown":
        delta["held"] = {"private": 4}
    elif defect == "unrelated":
        delta["held"] = {"index_veto": 4}
    elif defect == "held_bool":
        delta["held"] = {"changed_field": True, "literal_geometry": 3}
    elif defect == "held_zero":
        delta["held"]["changed_field"] = 0
    elif defect == "personal":
        delta["raw"] = "private"
    elif defect == "personal_xref":
        earlier["extension"]["native_index"] = "private"
    else:
        reports["avellino-listed"]["extension"]["held"] = {"changed_field": 3}
    with pytest.raises(ValueError):
        reader.finish(reports, precision.validate)


@pytest.mark.parametrize("defect,expected", [
    ("none", "offsets_match"), ("pointer", "bad_pointer"), ("stream", "object_at_xref"), ("trailer", "missing_trailer"),
    ("offset", "bad_object_offset"), ("multiple", "multiple_indexes"), ("table", "unreadable"),
    ("width", "irregular_entries"), ("size", "irregular_entries"),
])
def test_native_index_never_scans_for_or_rebuilds_an_object(reader, monkeypatch, defect, expected):
    def forbidden(*args, **kwargs):
        pytest.fail("No document-level fallback")
    from pdfminer.pdfdocument import PDFDocument
    monkeypatch.setattr(PDFDocument, "__init__", forbidden)
    data = _pdf()
    if defect == "pointer":
        data = data.replace(b"\nxref\n", b"\nbadx\n")
    elif defect == "stream":
        data = data.replace(b"\nxref\n", b"\n6 0 obj\n")
    elif defect == "trailer":
        data += b"trailing"
    elif defect == "offset":
        data = data.replace(b"0000000009 00000 n", b"0000000010 00000 n")
    elif defect == "multiple":
        data = data.replace(b"/Root 1 0 R", b"/Root 1 0 R /Prev 1")
    elif defect == "table":
        data = data.replace(b"xref\n0 6\n", b"xref\nbad\n")
    elif defect == "width":
        data = data.replace(b" 00000 n \n", b" 00000 n\n")
    elif defect == "size":
        data = data.replace(b"/Size 6", b"/Size 7")
    assert reader._index_status(data) == expected


def _grid(rows=(FIRST,), **options):
    return _pdf(rows=list(rows), header=HEADER, **options)


def _line(reader, body, raw=FIRST):
    with pdfplumber.open(BytesIO(body)) as pdf:
        page = pdf.pages[0]
        bounds = page.find_tables()[0].rows[1].cells[3:6]
        field = reader._aligned(page, 1, reader._words(page), raw[3:6], bounds, physical="p1:t1:r2")
    return field


@pytest.mark.parametrize("defect", ["none", "shift", "column", "identifier", "date", "clipped",
                                    "adjacent", "duplicate", "intrusion", "broken", "padded"])
def test_one_exact_line_must_support_the_date_field(reader, defect):
    body = _grid()
    if defect == "shift":
        body = body.replace(b"512 488 Td", b"512 487 Td")
    if defect == "adjacent":
        body = _grid([(*FIRST[:3], "A" + FIRST[3], *FIRST[4:])])
    with pdfplumber.open(BytesIO(body)) as pdf:
        page = pdf.pages[0]
        words = reader._words(page)
        rects = list(page.find_tables()[0].rows[1].cells[3:6])
        literals = list(FIRST[3:6])
        if defect == "column":
            rects[0] = rects[1]
        elif defect == "identifier":
            literals[0] = SECOND[3]
        elif defect == "date":
            literals[-1] = SECOND[-3]
        elif defect == "clipped":
            rects[0] = (313, 75, 410, 100)
        elif defect == "duplicate":
            words.append(next(w for w in words if w["text"] == FIRST[3]))
        elif defect == "intrusion":
            c = next(w for w in words if w["text"] == FIRST[3])["chars"][0]
            page.chars.append(dict(c, text="A"))
        elif defect == "broken":
            c = next(w for w in words if w["text"] == FIRST[3])["chars"][0]
            c["text"] = "1"
        elif defect == "padded":
            literals[0] = FIRST[3][1:]
        field = reader._aligned(page, 1, words, literals, rects)
    if defect == "none":
        assert field.position == "p1:x412000-452032:y85656-93656"
        assert len(field.glyphs) == 31
    else:
        assert field is None


def _old(page="p1"):
    return dict(precision="page", positions=[page], rule="source-replay-v1", parser="demo", version="1",
                capture_sha256="b"*64)


@pytest.mark.parametrize("defect", ["none", "taken", "overlap", "page", "repeat", "no_glyph", "bounds",
                                    "wrong_page", "old_precision", "old_rule", "alias", "empty", "wrong_row"])
def test_new_occurrences_cannot_reuse_old_rows_boxes_or_each_other(reader, defect):
    field = _line(reader, _grid())
    before = {"a": _old()}
    possible = {"a": [field]}
    if defect == "taken":
        before["b"] = dict(precision="row", positions=[field.physical_row])
    elif defect == "overlap":
        before["b"] = dict(precision="geometry", positions=["p1:t2:x410000-470000:y85000-97000"])
    elif defect == "page":
        before["a"]["positions"] = ["p1", "p2"]
    elif defect == "repeat":
        possible["a"].append(field)
    elif defect == "no_glyph":
        possible["a"] = [field._replace(glyphs=())]
    elif defect == "bounds":
        possible["a"] = [field._replace(width=12)]
    elif defect == "wrong_page":
        possible["a"] = [field._replace(position=field.position.replace("p1:", "p2:"))]
    elif defect == "old_precision":
        before["a"]["precision"] = "row"
    elif defect == "old_rule":
        before["a"]["rule"] = "some-other-rule"
    elif defect == "alias":
        before["b"] = dict(precision="geometry", positions=[field.position.replace("p1:", "p1:t1:")])
    elif defect == "empty":
        possible["a"] = []
    elif defect == "wrong_row":
        possible["a"] = [field._replace(physical_row="p2:t1:r2")]
    if defect == "none":
        reader._check_positions(before, possible)
    else:
        with pytest.raises(ValueError):
            reader._check_positions(before, possible)


@pytest.mark.parametrize("defect", ["none", "xref", "poppler", "independent", "unexpected", "prior_decline"])
def test_supplement_never_uses_an_alternative_to_a_decline(reader, monkeypatch, defect):
    data = _grid()
    field = _line(reader, data)
    old = {"a": _old()}
    calls = []
    def confirm(body, pages, todo):
        calls.append(True)
        assert body == data and pages == 39 and todo == {"a": [field]}
        return {"unknown"} if defect == "unexpected" else set() if defect == "independent" else {"a"}
    monkeypatch.setattr(reader.grid, "confirm_pdf", confirm)
    monkeypatch.setattr(reader.grid, "inspect_structure",
                        lambda *_: dict(pdfium_xref_valid=defect != "xref", poppler_warnings=defect == "poppler"))
    proposed = {"a": "secondary_disagreement" if defect == "prior_decline" else [field]}
    if defect == "unexpected":
        with pytest.raises(ValueError):
            reader._confirm(data, LISTED, proposed, old)
        return
    improved, reasons = reader._confirm(data, LISTED, proposed, old)
    assert old == {"a": _old()}
    assert len(calls) == int(defect in ("none", "independent"))
    if defect == "none":
        assert not reasons and improved["a"]["positions"] == [field.position]
    else:
        assert improved == old and sum(reasons.values()) == 1


def test_native_secondary_reader_checks_character_codes_and_coordinates(reader):
    pytest.importorskip("pymupdf")
    body = _grid()
    field = _line(reader, body)
    assert reader.grid.confirm_pdf(body, 1, {"ok": [field]}) == {"ok"}
    changed = field._replace(glyphs=tuple(("?", *g[1:]) for g in field.glyphs))
    assert not reader.grid.confirm_pdf(body, 1, {"invalid": [changed]})


@pytest.mark.parametrize("source", ["barletta-andria-trani-listed", LISTED])
@pytest.mark.parametrize("defect", ["none", "wrong_member", "repeated", "different", "missing_day", "reused"])
def test_each_sector_is_required_with_the_literal_key(reader, monkeypatch, source, defect):
    implementation = reader.grid.brindisi if source == LISTED else reader.grid.bat
    repeat = defect == "repeated"
    _review(monkeypatch, implementation, *([("I", 2)] if repeat else [("I", 1), ("II", 1)]))
    variant = (FIRST[0], "VARIANTE", *FIRST[2:])
    body = _pdf(dates=("", ""), per_page={1: [FIRST], 2: [variant]}, header=HEADER)
    record = dict(source_key=source, source_status="listed", identifier_field_raw=FIRST[3],
                  observed_listing_date="2026-01-01", observed_expiry_date="2027-01-01",
                  source_fields={"sections": ["Sezione 1", "Sezione 2"]})
    if defect == "wrong_member":
        record["source_fields"]["sections"] = ["Sezione 1"]
    if defect == "different":
        record["identifier_field_raw"] = SECOND[3]
    if defect == "missing_day":
        record["observed_listing_date"] = ""
    with pdfplumber.open(BytesIO(body)) as pdf:
        pdf.pages[0].extract_text = lambda: "Sezione I"
        pdf.pages[1].extract_text = lambda: "" if repeat else "Sezione II"
        records = [record] * (2 if defect == "reused" else 1)
        result = reader._sector_checks(pdf, source, records, {"a": record})["a"]
        if defect == "none":
            assert [v.page for v in result] == [1, 2]
            assert [v.physical_row for v in result] == ["p1:t1:r2", "p2:t1:r2"]
        else:
            assert result == {"repeated": "repeated_section", "wrong_member": "unbound_member",
                              "different": "unbound_member", "missing_day": "incomplete_key",
                              "reused": "ambiguous_key"}[defect]


@pytest.mark.parametrize("defect", ["none", "continuation", "more_dates", "invalid_column", "unlocated"])
def test_sector_extension_keeps_the_continuation_and_admin_vetoes(reader, defect):
    with pdfplumber.open(BytesIO(_grid())) as pdf:
        page = pdf.pages[0]
        item = dict(base=list(FIRST), continuations=[], page=1, row=2, section="Sezione 1",
                    first=FIRST[4], last=FIRST[5], raw=FIRST[3], position="p1:t1:r2")
        if defect == "continuation":
            item["continuations"].append(["", "", "P.IVA " + SECOND[3]])
        elif defect == "more_dates":
            item["continuations"].append(["data " + SECOND[4]])
        elif defect == "invalid_column":
            item["base"][2] = SECOND[3]
        elif defect == "unlocated":
            item["position"] = None
        row = dict(source_key=reader.BAT, source_status="listed")
        result = reader._sector_anchor(page, page.find_tables(), reader._words(page), item, row)
        assert isinstance(result, reader.grid.Field) == (defect == "none")


@pytest.mark.parametrize("defect", ["none", "spill", "charge", "collision", "date", "shift", "selector"])
def test_ancona_date_geometry_uses_one_unique_printed_procedure(reader, monkeypatch, defect):
    cfg = _cfg(reader.ANCONA)
    # The identifier is physically printed in the correct column. Simulate the
    # legacy grid assigning text to another cell before the reviewed correction.
    row = [*FIRST[:6], "VI", "", ""]
    before = [*row[:3], "", *row[4:]]
    if defect == "date":
        before[4] = "03/06/2023"
    if defect == "selector":
        before[3] = row[3]
        before[0] = "SPILL"
    header = ["Nome", "Luogo", "Altro", "Codice", "Dal", "Al", "Settori", "Note", "Data"]
    body = _pdf(rows=[row], header=header).replace(b"840 580", b"940 580")
    if defect == "shift":
        body = body.replace(b"312 488 Td", b"312 468 Td")
    with pdfplumber.open(BytesIO(body)) as pdf:
        page = pdf.pages[0]
        table = page.find_tables()[0]
        monkeypatch.setattr(table, "extract", lambda: [header, before])
        monkeypatch.setattr(page, "find_tables", lambda: [table])
        monkeypatch.setattr(reader.ancona, "_company_table", lambda *args: [header, before])
        monkeypatch.setattr(reader.ancona, "_EXPECTED_PAGE_ROWS", [1])
        monkeypatch.setattr(reader.ancona, "_repair_reviewed_extraction", lambda *args: [row])
        projected = reader.ancona._record_from_cells(row, cfg, 1)
        records = [projected]
        if defect == "spill":
            extra = dict(page.chars[-1], text="A", x0=740, x1=742, top=80, bottom=85)
            page.chars.append(extra)
        elif defect == "charge":
            records.append(dict(projected, name="ALTRO"))
        elif defect == "collision":
            records.append(dict(projected, name="ALTRO", identifier_field_raw=SECOND[3]))
        result = reader._ancona(pdf, cfg, records, {"a": projected})["a"]
        if defect in {"none", "selector"}:
            assert len(result) == 1 and result[0].position.startswith("p1:x412000-")
            assert result[0].physical_row == "p1:t1:r2"
        else:
            assert result in {"ambiguous_key", "literal_geometry", "changed_field"}


@pytest.mark.parametrize("defect", ["none", "different", "overlap", "absent", "duplicated", "adjacent"])
def test_gorizia_reads_an_isolated_token_without_the_adjoining_punctuation(reader, defect):
    code = FIRST[3]
    row = [*FIRST[:3], "CF:" + code, *FIRST[4:]]
    if defect == "adjacent":
        row[3] = "CFX"+code
    if defect == "absent":
        row[3] = ""
    if defect == "overlap":
        row[3] = code+"0"
    if defect == "different":
        row[3] = SECOND[3]
    body = _pdf(header=HEADER, dates=("", ""), per_page={1: [row], 2: [row if defect == "duplicated" else SECOND]})
    records = [dict(identifier_field_raw=f"{i:011d}") for i in range(10)]
    with pdfplumber.open(BytesIO(body)) as pdf:
        proposed = reader._gorizia(pdf, records, {"a": records[0]})["a"]
    if defect == "none":
        assert proposed[0].page == 1 and "".join(v[0] for v in proposed[0].glyphs) == code
    else:
        assert proposed == "literal_geometry"


@pytest.mark.parametrize("defect", ["none", "activity", "expiry", "office", "table", "other_date", "other_row"])
def test_asti_anchor_uses_actual_printed_line_for_every_section(reader, monkeypatch, defect):
    header = list(HEADER)
    data = _pdf(rows=[("", "", "", "", FIRST[3], FIRST[4], FIRST[5], "")], header=header)
    data = data.replace(b"612 488 Td", b"620 488 Td")
    item = dict(page=1, section="Sezione I", activity="Attivita", name="A", office="B", secondary="",
                identifier=FIRST[3], update="", source_status="listed", expiry=FIRST[5], listing_date=FIRST[4])
    row = dict(name="A", registered_office="B", secondary_office="", identifier_field_raw=FIRST[3],
               requested_activities=["Attivita"], observed_expiry_date="2027-01-01", source_status="listed",
               outcome_raw="")
    if defect == "activity":
        row["requested_activities"] = []
    elif defect == "expiry":
        row["observed_expiry_date"] = "2026-01-01"
    elif defect == "office":
        row["registered_office"] = "C"
    elif defect == "other_date":
        item["listing_date"] = "02/01/2026"
    elif defect == "other_row":
        data = data.replace(b"620 488 Td", b"620 468 Td")
    monkeypatch.setattr(reader.grid.asti, "_section_info", lambda _: ("Sezione I", "Attivita"))
    monkeypatch.setattr(reader.grid.asti, "_header_bottom", lambda _: 75)
    with pdfplumber.open(BytesIO(data)) as pdf:
        page = pdf.pages[0]
        options = page.find_tables() * (2 if defect == "table" else 1)
        result = reader._asti_anchor(page, options, reader._words(page), item, row)
    assert isinstance(result, reader.grid.Field) == (defect == "none")


@pytest.mark.parametrize("defect", ["none", "veto", "digest", "file", "snapshot"])
def test_ascoli_only_checks_native_index_and_never_uses_an_alternate_reader(
        reader, monkeypatch, tmp_path, defect):
    def forbidden(*args, **kwargs):
        pytest.fail("No identity or coordinate may be drawn from an Ascoli restoration")
    for module, name in [(reader.grid, "confirm_pdf"), (reader.grid, "inspect_structure"),
                         (reader, "_proposals"), (reader.pdfplumber, "open")]:
        monkeypatch.setattr(module, name, forbidden)
    path = tmp_path / "synthetic.pdf"
    raw = _grid()
    path.write_bytes(raw)
    cfg = dict(source_key="ascoli-piceno-listed", sha256=sha256(raw).hexdigest())
    records = [dict(record_locator="one")]
    old = {"one": _old()}
    digest = reader._digest(old)
    monkeypatch.setitem(reader.RESIDUE, cfg["source_key"], (1, digest))
    veto = dict(added=0, pdfium_xref_valid=defect == "veto", poppler_warnings=False, pages_confirmed=110,
                reason="pymupdf_repair")
    report = dict(status="checked", remaining_pages=1, mapping_sha256=digest, supplement_veto=veto)
    if defect == "digest":
        report["mapping_sha256"] = "e"*64
    elif defect == "file":
        path.write_bytes(raw+b"X")
    elif defect == "snapshot":
        old["one"]["positions"] = ["p2"]
    if defect != "none":
        with pytest.raises(ValueError):
            reader.measure(path, cfg, records, old, report, {})
    else:
        result = reader.measure(path, cfg, records, old, report, {})
        assert result == dict(mapping_sha256=digest, added=0, held={"index_veto": 1}, native_index="offsets_match")


def test_previously_rejected_word_never_returned_to_the_third_pass(reader, monkeypatch):
    cfg = dict(source_key=reader.ANCONA)
    monkeypatch.setattr(reader.fields, "_identity", lambda *args: "already attempted")
    monkeypatch.setattr(reader.pdfplumber, "open", lambda *args: pytest.fail("Must not reopen"))
    assert reader._proposals(b"", cfg, [], {}, {"a": {}}, {"already attempted": []}) == {
        "a": "prior_decline"}


def test_private_map_retained_while_only_a_commitment_leaves_worker(reader, monkeypatch, tmp_path):
    key = reader.BRINDISI
    body = _grid()
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(body)
    field = _line(reader, body)
    cfg = dict(source_key=key, sha256=sha256(body).hexdigest())
    record = dict(record_locator="private", source_key=key)
    old = {"private": _old()}
    previous = reader._digest(old)
    monkeypatch.setitem(reader.RESIDUE, key, (1, previous))
    monkeypatch.setattr(reader, "_proposals", lambda *args: {"private": [field]})
    monkeypatch.setattr(reader.grid, "inspect_structure",
                        lambda *_: dict(pdfium_xref_valid=True, poppler_warnings=False))
    monkeypatch.setattr(reader.grid, "confirm_pdf", lambda *args: {"private"})
    report = dict(status="checked", remaining_pages=1, mapping_sha256=previous)
    result = reader.measure(path, cfg, [record], old, report, {})
    new = {"private": dict(_old(), positions=[field.position], precision="geometry", rule=reader.RULES[key])}
    assert result == {"mapping_sha256": reader._digest(new), "added": 1, "held": {}}
    assert reader._digest(old) == previous
    assert "private" not in repr(result) and field.position not in repr(result)


def test_archive_reuses_one_staged_copy_and_checks_all_old_results_in_parent(reader, precision, tmp_path, monkeypatch):
    body = _grid()
    digest = sha256(body).hexdigest()
    raw = _reports(precision, reader)
    monkeypatch.setattr(precision, "selection", lambda _: ({digest: len(body)}, []))
    calls = []
    def fetch(expected):
        calls.append(expected)
        return body
    folders = []
    def child(cmd, **kwargs):
        assert cmd[1:3] == ["scripts/fiscal_row_precision.py", "--residue"]
        assert kwargs["timeout"] == 600 and kwargs["check"]
        assert set(kwargs["env"]) == {"PATH", "PYTHONPATH", "HOME", "TMPDIR", "LANG"}
        directory = Path(cmd[-1])
        folders.append(directory)
        assert (directory / digest).read_bytes() == body
        return Obj(stdout=json.dumps(dict(series=raw)).encode())
    monkeypatch.setattr(precision.subprocess, "run", child)
    run = lambda: precision.run(Obj(read_verified=fetch), tmp_path / "registry.json", residue=True)
    stats = run()
    assert stats["summary"]["remaining_pages"] == 131
    assert stats["residue"]["previous_job"] == 162242835016
    assert calls == [dict(sha256=digest, byte_size=len(body))]
    assert not folders[0].exists()
    raw["genova-applicants"]["mapping_sha256"] = "0"*64
    with pytest.raises(ValueError):
        run()
    assert not folders[-1].exists()


@pytest.mark.parametrize("markers,allowed", [
    ("[row-precision] [row-residue]", True), ("[row-residue]", False),
    ("[row-precision] [row-residue] [row-residue]", False),
    ("[row-precision] not[row-residue]", False), ("[row-precision] [row-precision] [row-residue]", False),
])
def test_new_measurement_needs_both_markers_before_any_credentials(precision, monkeypatch, tmp_path, capsys,
                                                                   markers, allowed):
    from white_list_archive.storage import evidence
    path = tmp_path / "event"
    path.write_text(json.dumps({"head_commit": dict(id="c"*40, message=markers)}))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="push", REF="refs/heads/main", JOB="protected-pairs",
                     SHA="c"*40, REPOSITORY="colazeta/italian-anti-mafia-whitelist").items():
        monkeypatch.setenv("GITHUB_"+k, v)
    calls = []
    def evaluate(store, file, *, residue):
        assert file == path and residue is True
        print("private")
        return dict(summary=dict(checked=25, prior_rows=104),
                    originals=dict(objects_requested=25, objects_verified=25, bytes_verified=23476769))
    monkeypatch.setattr(precision, "run", evaluate)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: calls.append(True))
    monkeypatch.setattr(evidence, "client_for", lambda _: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: object())
    assert precision.archive(path) == int(not allowed)
    assert len(calls) == int(allowed)
    assert "private" not in repr(capsys.readouterr())
