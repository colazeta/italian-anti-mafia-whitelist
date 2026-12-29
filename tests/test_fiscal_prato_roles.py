"""Only synthetic cells and receipts. No provider, network or private files."""
from copy import deepcopy
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from struct import pack_into
import subprocess
from types import SimpleNamespace
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_prato_roles
    return fiscal_prato_roles


@pytest.fixture
def cells(api):
    import fiscal_prato_cells
    return fiscal_prato_cells


OBSERVED = "2026-12-22"
LABELS = {"listed": "Elenco imprese iscritte", "applicant": "Elenco imprese richiedenti"}
CUE = " aggiornato al 22/12/2026"
COMPANY = "ESEMPIO RISERVATO"
ID = "01234567897"
BASE = (COMPANY, "Ufficio fittizio", "", ID)
APPLICATION = (*BASE, "- Attività", "22/12/2026", "")
LISTING = (*BASE, date(2026, 12, 22), date(2027, 12, 21), "")


def workbook(cells, edit=None):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, roman in zip(cells.prato._LISTED_SHEETS, cells.prato._ROMAN, strict=True):
        sheet = book.create_sheet(name)
        sheet["A1"] = LABELS["listed"] + CUE
        sheet["A4"] = f"SEZIONE {roman} - Settore"
        sheet.append(cells.prato._LISTED_HEADER)
        sheet.append(LISTING)
    if edit:
        edit(book, book.worksheets[0])
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def summary(cells, role, a, b):
    return cells._summary(role, a, b, LABELS[role], OBSERVED)[0]


@pytest.mark.parametrize("kind", ["default", "epoch", "iso", "format", "text"])
def test_openxml_independent_addresses_and_dates(cells, kind):
    def edit(book, sheet):
        if kind == "epoch":
            book.epoch = openpyxl.utils.datetime.CALENDAR_MAC_1904
        elif kind == "iso":
            book.iso_dates = True
        elif kind == "format":
            sheet["E6"].number_format = "dd/mm/yyyy"
        elif kind == "text":
            for item in book:
                item["E6"] = "22/12/2026"

    raw = workbook(cells, edit)
    a, b = cells._xml_book(raw), cells._open_book(raw)
    assert a.rows == b.rows and len(a.rows) == 40
    result = summary(cells, "listed", a, b)
    assert result["partition"] == "balanced"
    assert result["readback"] == "openxml_cells"
    assert result["title"] == "matching" and result["edition"] == "margin"
    assert all(result[k] == "checked" for k in ("cells", "identity", "identifiers", "formal",
                                                "dates", "activities", "literal_status", "reconciliation"))
    assert ID not in json.dumps(result) and COMPANY not in json.dumps(result)


def test_same_calendar_day_different_cell_types_do_not_form_a_literal_group(cells):
    raw = workbook(cells, lambda book, sheet: sheet.__setitem__("E6", "22/12/2026"))
    result = summary(cells, "listed", cells._xml_book(raw), cells._open_book(raw))
    assert result["dates"] == result["cells"] == "checked"
    assert result["reconciliation"] == "review"


@pytest.mark.parametrize("problem", ["hidden", "row", "formula", "merged", "extra", "section", "header", "sheet"])
def test_unaccounted_values_and_ambiguous_membership_prevent_reconciliation(cells, problem):
    def edit(book, sheet):
        if problem == "hidden":
            sheet.column_dimensions["D"].hidden = True
        if problem == "row":
            sheet.row_dimensions[6].hidden = True
        if problem == "formula":
            sheet["D6"] = '="' + ID + '"'
        if problem == "merged":
            sheet.merge_cells("C6:D6")
        if problem == "extra":
            sheet["I6"] = "residuo"
        if problem == "section":
            sheet["A4"] = "SEZIONE II - Settore"
        if problem == "header":
            sheet["D5"] = "Nota"
        if problem == "sheet":
            book.remove(book.worksheets[-1])

    raw = workbook(cells, edit)
    result = summary(cells, "listed", cells._xml_book(raw), cells._open_book(raw))
    assert result["partition"] != "balanced" and result["reconciliation"] == "review"
    if problem == "formula":
        assert result["readback"] == "unsupported"


def test_duplicate_coordinates_survive_no_overwriting(cells):
    raw = workbook(cells)
    replacement = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(replacement, "w") as out:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/worksheets/sheet1.xml":
                assert b'r="D6"' in data
                data = data.replace(b'r="D6"', b'r="B6"')
            out.writestr(name, data)
    with pytest.raises(ValueError):
        cells._xml_book(replacement.getvalue())


def test_independent_shared_rich_text_and_ambiguous_excel_day(cells):
    text = ET.fromstring("<si><r><t>00</t></r><r><t>TEST</t></r></si>")
    value = ET.fromstring('<c t="s"><v>0</v></c>')
    assert cells._xml_value(value, [text], [("General", False)], False) == "00TEST"
    with pytest.raises(ValueError):
        cells._xml_value(value, [], [("General", False)], False)
    assert cells._xml_value(value, [text], [(";;;", False)], False) is cells.INVALID
    day = ET.fromstring('<c><v>60</v></c>')
    assert cells._xml_value(day, [], [("dd/mm/yyyy", False)], False) is cells.INVALID


def test_numeric_identifier_is_never_promoted_to_text(cells):
    raw = workbook(cells, lambda book, sheet: sheet.__setitem__("D6", int(ID)))
    out = summary(cells, "listed", cells._xml_book(raw), cells._open_book(raw))
    assert out["cells"] == "checked"
    assert all(out[k] == "review" for k in ("identity", "identifiers", "formal", "reconciliation"))


def streams(rows, title):
    """Minimal Word 97 main story with real PAPX end-of-row flags."""
    text = title + "\r"
    boundaries = [512]
    for row in rows:
        text += "\x07".join(row) + "\x07\x07"
        boundaries.extend((510 + len(text)*2, 512 + len(text)*2))
    word = bytearray(4608)
    pack_into("<HH", word, 0, 0xa5ec, 0xc1)
    for pos, value in [(32, 14), (62, 22), (152, 93)]:
        pack_into("<H", word, pos, value)
    pack_into("<I", word, 76, len(text))
    pack_into("<II", word, 154+13*8, 0, 12)
    pack_into("<II", word, 154+33*8, 12, 21)
    table = bytearray(33)
    pack_into("<III", table, 0, 512, boundaries[-1], 8)
    pack_into("<BIII", table, 12, 2, 16, 0, len(text))
    pack_into("<I", table, 27, 512)
    word[512:boundaries[-1]] = text.encode("utf-16le")
    pack_into(f"<{len(boundaries)}I", word, 4096, *boundaries)
    for i in range(len(rows)):
        word[4096+4*len(boundaries)+13*(2*i+1)] = 150
    word[4396:4402] = bytes.fromhex("030000172401")
    word[-1] = len(boundaries)-1
    return word, table, b""


def pipes(rows):
    return "|".join([part for row in rows for part in (*row, "")] + [""])


@pytest.mark.parametrize("direct", [True, False])
def test_seven_fields_native_terminators_and_docbook(cells, monkeypatch, direct):
    title = LABELS["applicant"] + CUE
    rows = [cells.prato._APPLICANT_HEADER, APPLICATION]
    monkeypatch.setattr(cells.legacy, "_streams", lambda raw: streams(rows, title))
    xml = "<book><para>" + title + "</para><para>"
    if direct:
        xml += "<table>" + "".join("<row>" + "".join(f"<entry>{x}</entry>" for x in row) + "</row>"
                                    for row in rows) + "</table>"
    else:
        xml += "|" + pipes(rows)
    xml += "</para></book>"
    monkeypatch.setattr(cells.legacy, "_docbook", lambda raw: cells.legacy._docbook_rows(xml.encode()))
    a, b = cells._word(b"synthetic")
    assert a.rows == b.rows and a.rows[1, 2] == APPLICATION
    result = summary(cells, "applicant", a, b)
    assert result["readback"] == ("native_and_docbook" if direct else "native_and_pipes")
    assert result["edition"] == "margin" and result["title"] == "matching"
    assert result["literal_status"] == result["activities"] == result["dates"] == result["formal"] == "checked"


def test_intervening_paragraph_cannot_inherit_the_first_header(cells, monkeypatch):
    head = cells.prato._APPLICANT_HEADER
    title = LABELS["applicant"]
    new = ("Altro elenco\r" + COMPANY, *APPLICATION[1:])
    monkeypatch.setattr(cells.legacy, "_streams", lambda raw: streams([head, APPLICATION, new], title))
    monkeypatch.setattr(cells.legacy, "_docbook", lambda raw: ([head, APPLICATION, APPLICATION], [title]))
    a, b = cells._word(b"synthetic")
    assert a.rows == b.rows and a.blocked
    result = summary(cells, "applicant", a, b)
    assert result["partition"] == "partial" and result["reconciliation"] == "review"


@pytest.mark.parametrize("change", ["orphan", "missing", "extra", "duplicate", "width", "substitution"])
def test_flattened_text_is_not_its_own_geometry(cells, change):
    rows = [cells.prato._APPLICANT_HEADER, APPLICATION, APPLICATION]
    text = pipes(rows)
    if change == "orphan":
        text += "residuo"
    if change == "missing":
        text = text.replace("|||", "||", 1)
    if change == "extra":
        text = text.replace("|||", "||||", 1)
    if change == "duplicate":
        text += pipes(rows)
    if change == "width":
        rows[1], rows[2] = rows[1][:-1], ("", *rows[2])
    if change == "substitution":
        rows[1] = ("\ufffd", *rows[1][1:])
    a, b = cells._word_rows(rows, []), cells._converted([], [text])
    result = summary(cells, "applicant", a, b)
    assert result["partition"] != "balanced" and result["cells"] == result["reconciliation"] == "review"


@pytest.mark.parametrize("field,gate", [(0, "identity"), (3, "identifiers"), (4, "activities"),
                                          (5, "dates"), (6, "literal_status")])
def test_same_totals_swapped_positions(cells, field, gate):
    second = ("ALTRA", "Altra sede", "", "12345678903", "Altro", "20/12/2026", "Testo")
    src = [cells.prato._APPLICANT_HEADER, APPLICATION, second]
    drift = [list(row) for row in src]
    drift[1][field], drift[2][field] = drift[2][field], drift[1][field]
    a, b = cells._word_rows(src, []), cells._word_rows(drift, [])
    result = summary(cells, "applicant", a, b)
    assert result["partition"] == "balanced"
    assert result["readback"] == "different_literals"
    assert result[gate] == result["cells"] == result["reconciliation"] == "review"


@pytest.mark.parametrize("field,value,gate", [(3, ID + " 12345678903", "formal"), (3, "01234567898", "formal"),
                                              (2, ID, "identifiers"), (4, "-", "activities"),
                                              (5, "31/02/2026", "dates"), (6, "Esito diverso", "literal_status")])
def test_matching_literals_are_independent_of_interpretation(cells, field, value, gate):
    row = list(APPLICATION)
    row[field] = value
    a = cells._word_rows([cells.prato._APPLICANT_HEADER, row], [])
    result = summary(cells, "applicant", a, a)
    assert result["cells"] == "checked" and result[gate] == "review"
    if field == 3:
        assert result["fiscal_literals"] == "checked"
        assert result["checksums"] == ("checked" if value.startswith(ID) else "review")
    assert result["edition"] == "observation_only"


def test_role_specific_margins_and_unconfirmed_fields(cells):
    cue = LABELS["applicant"] + CUE
    a, b = cells.Reading(margins=[cue]), cells.Reading(margins=[cue])
    assert cells._edition(a, b, cue, OBSERVED) == ("label_and_margin", OBSERVED)
    assert cells._edition(a, b, cue.replace("22/", "21/"), OBSERVED) == ("review", None)
    a.margins.clear()
    assert cells._edition(a, b, None, OBSERVED) == ("margin_not_reconfirmed", None)
    b.margins.clear()
    a.headers.append(cue)
    assert cells._edition(a, b, None, OBSERVED) == ("margin_not_reconfirmed", None)
    a.headers.clear()
    assert cells._edition(a, b, "elenco-21-12-2026.doc", OBSERVED) == ("observation_only", None)
    assert cells._edition(a, b, cue.replace("22/", "21/"), OBSERVED) == ("different_day", "2026-12-21")


@pytest.mark.parametrize("repeated,other,outcome", [(9, 10, "review"), (10, 9, "review"),
                                                  (10, 10, "sector_repetitions")])
def test_sectoral_repetitions_require_exact_literals_and_large_complements(cells, repeated, other, outcome):
    rows = {(1, i): (*BASE[:3], str(12345678000 + i), *LISTING[4:]) for i in range(repeated+other)}
    rows.update({(2, n): rows[1, n] for n in range(repeated)})
    assert cells._reconcile("listed", rows, rows) == (True, outcome)
    assert cells._reconcile("applicant", rows, rows) == (False, "review")
    rows[2, 0] = (*rows[2, 0][:6], cells.prato._UPDATE_RENEWAL)
    assert cells._reconcile("listed", rows, rows) == (False, "review")


def inputs(api, monkeypatch):
    host = "https://prefettura.interno.gov.it"
    base = host + "/sites/default/files/78/2026-12/"
    checked = "2026-12-28T21:54:09+00:00"
    seen = OBSERVED + "T11:50:00+00:00"
    snapshot = dict(authority_key="prato", status="changed", mode="capture", errors=[], pending_urls=[],
                    pending_queue=[], population_mapping_reviewed=True, last_successful_check_at=checked,
                    checked_at=checked, document_observations={}, resources={}, captured_urls=[], discovered_documents=[])
    sources, bindings, meta, chunks, blobs = [], [], {}, {}, {}

    def add(url, raw, role, number, kind):
        entry = dict(source_key="prato-robot-discovery", captured_at=checked, http_status=200,
                     content_type=kind, capture_id=str(UUID(int=number)), sha256=sha256(raw).hexdigest(),
                     byte_size=len(raw), reference_date=None)
        resource = dict(role=role, last_checked_at=checked, resolved_url=url, sha256=entry["sha256"],
                        archived_sha256=entry["sha256"], source_keys=[], capture_history=[entry],
                        capture_ids=[entry["capture_id"]], byte_size=len(raw), content_type=kind)
        snapshot["resources"][url] = resource
        snapshot["captured_urls"].append(url)
        blobs[url] = raw
        return entry, resource

    for n, role in enumerate(api.ROLES, 1):
        suffix = ".xlsx" if role == "listed" else ".doc"
        key = "prato-listed" if role == "listed" else "prato-applicants"
        url, old = base + role + suffix, base + "old-" + role + suffix
        page = host + "/it/prefetture/prato/white-list-" + role
        html = f'<a href="{url}">{LABELS[role]}</a>'.encode()
        raw = api.MAGIC[role] + b"synthetic"
        chunks[role] = html, raw
        first, _ = add(page, html, "landing", n, "text/html")
        entry, item = add(url, raw, "candidate", 100*n, api.MIME[role])
        info = dict(authority_key="prato", source_key=key, population_scope=role)
        snapshot["discovered_documents"].append(url)
        snapshot["document_observations"][url] = dict(landing_page=page, first_seen_at=seen, last_seen_at=checked)
        item["capture_history"].extend(dict(entry, captured_at=seen, capture_id=str(UUID(int=100*n+i)))
                                       for i in range(1, 18))
        item["reviewed_capture_history"] = [dict(entry, source_key=key, checked_at=checked,
                                                population_scope=role, capture_id=str(UUID(int=100*n+19)))]
        old_sha = sha256(old.encode()).hexdigest()
        sources.append(dict(info, sha256=old_sha, source_page_url=page, resource_url=old,
                            reference_date="2026-09-21", register_key="prato-ordinary"))
        bindings.append(dict(info, url=url, landing_url=page, replaces_sha256=old_sha,
                             sha256=entry["sha256"], byte_size=len(raw)))
        meta[role] = [page, len(html), first["sha256"], old, url, len(raw), entry["sha256"]]
    digest = sha256(json.dumps(sorted([r, *row] for r, row in meta.items()), separators=(",", ":")).encode())
    monkeypatch.setattr(api, "INPUTS", digest.hexdigest())
    return SimpleNamespace(args=(snapshot, sources, bindings), meta=meta, chunks=chunks, blobs=blobs)


@pytest.fixture
def case(api, monkeypatch):
    return inputs(api, monkeypatch)


@pytest.mark.parametrize("drift", ["binding", "discovery", "role", "first", "capture", "duplicate", "missing",
                                   "prior", "hash", "mime", "page", "scope", "later"])
def test_missing_or_unbound_prato_receipts(api, case, drift):
    snapshot, sources, bindings = case.args
    meta, entries = api._entries(*case.args)
    assert meta == case.meta and len({e["url"] for pair in entries.values() for e in pair}) == 4
    url = meta["listed"][4]
    item = snapshot["resources"][url]
    series = item["reviewed_capture_history"][0]
    if drift == "binding":
        bindings[0]["population_scope"] = "applicant"
    if drift == "discovery":
        item["capture_ids"] = []
    if drift == "role":
        series["population_scope"] = "applicant"
    if drift == "first":
        item["capture_history"][2]["captured_at"] = "2026-12-21T11:00:00+00:00"
    if drift == "capture":
        item["capture_history"][1]["capture_id"] = series["capture_id"]
    if drift == "duplicate":
        item["reviewed_capture_history"] *= 2
    if drift == "missing":
        item["reviewed_capture_history"].clear()
    if drift == "prior":
        sources[0]["sha256"] = "0"*64
    if drift == "hash":
        item["capture_history"][1]["sha256"] = "0"*64
    if drift == "mime":
        series["content_type"] = "application/pdf"
    if drift == "page":
        snapshot["document_observations"][url]["landing_page"] = meta["applicant"][0]
    if drift == "scope":
        snapshot["population_mapping_reviewed"] = False
    if drift == "later":
        snapshot["checked_at"] = "2026-12-29T11:00:00+00:00"
    with pytest.raises(ValueError):
        api._entries(*case.args)


@pytest.mark.parametrize("drift", ["hidden", "duplicate", "wrong", "filename", "attribute"])
def test_only_independent_visible_label(cells, case, drift):
    meta = case.meta["applicant"]
    html = case.chunks["applicant"][0].decode()
    assert cells._label("applicant", meta, html.encode()) == LABELS["applicant"].casefold()
    if drift == "hidden":
        html = "<div hidden>" + html + "</div>"
    if drift == "duplicate":
        html *= 2
    if drift == "wrong":
        html = html.replace(LABELS["applicant"], LABELS["listed"])
    if drift == "filename":
        html = html.replace(LABELS["applicant"], "elenco-richiedenti-21-12-2026.doc")
    if drift == "attribute":
        html = html.replace("<a ", '<a aria-label="Elenco imprese iscritte" ')
    assert cells._label("applicant", meta, html.encode()) is None


@pytest.mark.parametrize("overlap,expected", [(0, "disjoint"), (1, "review"), (10, "overlap"), (11, "review")])
def test_pair_comparison_preserves_role_and_complement(cells, api, case, monkeypatch, overlap, expected):
    a = cells._xml_book(workbook(cells))
    a.rows = {k: v for k, v in a.rows.items() if k[1] < 6}
    for i in range(20):
        a.rows[1, 6+i] = (*BASE[:3], str(12345678000 + i), *LISTING[4:])
    app = [cells.prato._APPLICANT_HEADER]
    for i in range(20):
        app.append((*BASE[:3], str(12345678020 - overlap + i), *APPLICATION[4:]))
    b = cells._word_rows(app, [LABELS["applicant"] + CUE.replace("22/", "21/")])
    monkeypatch.setattr(cells, "valid_number", lambda token: True)
    monkeypatch.setattr(cells, "_xml_book", lambda raw: a)
    monkeypatch.setattr(cells, "_open_book", lambda raw: deepcopy(a))
    monkeypatch.setattr(cells, "_word", lambda raw: (b, deepcopy(b)))
    out = api._validate(cells.compare(case.meta, case.chunks, OBSERVED))
    assert out["role_separation"] == expected and out["edition_alignment"] == "different_explicit"
    assert not any(v in json.dumps(out) for v in (*case.blobs, COMPANY, "123456780"))
    b.margins.append(LABELS["listed"])
    out = api._validate(cells.compare(case.meta, case.chunks, OBSERVED))
    assert out["applicant"]["title"] == "conflict" and out["role_separation"] == "review"
    assert out["edition_alignment"] == "review"


def sample(api):
    row = dict.fromkeys(api._STATES, "checked")
    row.update(partition="balanced", title="matching", edition="observation_only", multiplicity="distinct")
    return dict(listed=dict(row, readback="openxml_cells"), applicant=dict(row, readback="native_and_pipes"),
                edition_alignment="review", role_separation="disjoint")


@pytest.mark.parametrize("problem", [None, "receipt", "manifest", "bytes", "extra", "text", "exception", "index"])
def test_read_back_each_original_once_and_keep_diagnostics_closed(api, case, capsys, monkeypatch, problem):
    from white_list_archive.acquisition import auto_transform

    seen = []

    def read(store, entry):
        assert store is None
        url = entry["url"]
        seen.append(url)
        print(COMPANY)
        logging.error(COMPANY)
        data = case.blobs[url]
        manifest = dict(entry["state"], resolved_url=url, resource_url=url)
        receipt = dict(entry["state"])
        if problem == "receipt":
            receipt["source_key"] = "unbound"
        if problem == "manifest":
            manifest["resolved_url"] = "wrong"
        if problem == "bytes":
            data = b"x"*len(data)
        return manifest, receipt, data

    def compare(meta, chunks):
        assert chunks == case.chunks
        output = sample(api)
        if problem == "extra":
            output["listed"]["extra"] = COMPANY
        if problem == "text":
            output["applicant"]["dates"] = ID
        if problem == "exception":
            raise ValueError(COMPANY)
        return output

    if problem == "index":
        case.args[0]["errors"] = [COMPANY]
    monkeypatch.setattr(api, "frozen_inputs", lambda: api._entries(*case.args))
    monkeypatch.setattr(auto_transform, "_verified_capture", read)
    monkeypatch.setattr(api, "_compare", compare)
    result = api.run(None)
    assert api._complete(result) is (problem is None)
    if problem == "index":
        assert not seen and result["results"] == "index_hold"
    elif problem in {"receipt", "manifest", "bytes"}:
        assert len(seen) == 1 and result["results"] == "receipt_hold"
    else:
        assert len(seen) == 4 and set(seen) == set(case.blobs)
    assert capsys.readouterr() == ("", "")
    assert not any(s in json.dumps(result) for s in (*case.blobs, ID, COMPANY))


def test_child_receives_no_provider_environment_and_drift_stops_it(api, case, monkeypatch):
    calls = []

    def execute(command, **kw):
        assert command[1:3] == ["-I", "-B"] and command[-1] == "--read"
        assert kw["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kw["stderr"] == subprocess.DEVNULL and kw["check"]
        assert kw["timeout"] <= 150
        calls.append(True)
        return SimpleNamespace(stdout=json.dumps(sample(api)).encode())

    monkeypatch.setattr(subprocess, "run", execute)
    assert api._compare(case.meta, case.chunks) == sample(api)
    case.chunks["listed"] = case.chunks["applicant"]
    with pytest.raises(ValueError):
        api._compare(case.meta, case.chunks)
    assert len(calls) == 1


def test_output_refuses_unsafe_extras_and_marks_partial_reader(api, case, cells, monkeypatch):
    monkeypatch.setattr(cells, "_word", lambda raw: (_ for _ in ()).throw(ValueError(COMPANY)))
    raw = workbook(cells)
    case.chunks["listed"] = case.chunks["listed"][0], raw
    out = cells.compare(case.meta, case.chunks, OBSERVED)
    result = dict(api.CLOSED, results=out)
    assert out["applicant"] == "reader_hold" and out["listed"]["identity"] == "checked"
    assert not api._complete(result)
    for extra in (dict(approvals=1), dict(dates_assigned=False), dict(archive_writes=1), dict(payload=COMPANY)):
        with pytest.raises(ValueError):
            api._complete(dict(result, **extra))


@pytest.mark.parametrize("failure", ["branch", "job", "event", "repository", "checkout", "marker", "extra"])
def test_protected_entry_refuses_untargeted_events(api, monkeypatch, tmp_path, failure):
    from white_list_archive.storage import evidence

    revision = "a"*40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=api.REPOSITORY, GITHUB_REF="refs/heads/main", GITHUB_JOB="review-914",
                  GITHUB_EVENT_NAME="push", GITHUB_SHA=revision, GITHUB_EVENT_PATH=str(path))
    head = dict(id=revision, message="Review " + api.MARKER)
    event = dict(head_commit=head, after=revision, ref=values["GITHUB_REF"], repository=dict(full_name=api.REPOSITORY))
    if failure == "branch":
        values["GITHUB_REF"] = "refs/heads/other"
    if failure == "job":
        values["GITHUB_JOB"] = "other"
    if failure == "event":
        values["GITHUB_EVENT_NAME"] = "pull_request"
    if failure == "repository":
        event["repository"]["full_name"] = "another/repository"
    if failure == "marker":
        head["message"] += "suffix"
    if failure == "extra":
        head["message"] += " " + api.MARKER
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    monkeypatch.setattr(subprocess, "check_output",
                        lambda *a, **k: b"0"*40 if failure == "checkout" else revision.encode())
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("No archive access"))
    assert api.main() == 1
