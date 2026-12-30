"""Synthetic anchors, literal workbooks and a read-only Matera review fixture."""
from copy import deepcopy
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import openpyxl
import pytest

from white_list_archive.publishing import companies


@pytest.fixture
def scope(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_matera_scope
    return fiscal_matera_scope


def _anchor(url, label="Elenco imprese iscritte"):
    return f'<a href="{url}">{label}</a>'


def _landing(scope, previous=False):
    pins = scope.PREVIOUS if previous else scope.mt.PINS
    return (_anchor(pins["listed"][0]) + _anchor(pins["applicant"][0], "Elenco richieste iscrizione")).encode()


def test_visible_link_and_its_own_sibling_distinguish_publication_and_edition(scope):
    link = _anchor(scope.mt.PINS["listed"][0], "Elenco imprese iscritte aggiornato al 30 settembre 2026")
    page = f"<main><p>{link} Pubblicato il 16/10/2026</p>Ultimo aggiornamento 20/11/2026</main>"
    results = scope._page(page.encode(), scope.FIRST)
    assert results["listed"] == dict(anchor="unique", wording="listed", local_context=True,
                                      update_wording=False, publication_clue="2026-10-16",
                                      publication_locations=["context"], edition_locations=["anchor"],
                                      edition_clue="2026-09-30")
    assert results["applicant"] == {"anchor": "absent"}
    assert "imprese" not in json.dumps(results) and "http" not in json.dumps(results)


@pytest.mark.parametrize("text,expected", [
    ("aggiornato al 16/10/2026", "2026-10-16"),
    ("aggiornamento al 16 ottobre 2026", "2026-10-16"),
    ("aggiornato al 17 ottobre 2026", "after_capture"),
    ("aggiornato al 31 settembre 2026", "ambiguous"),
    ("aggiornato al 1/10/2026 e 2/10/2026", "ambiguous"),
    ("aggiornato al 1/10/2026 e aggiornato al 2/10/2026", "ambiguous"),
    ("Ultimo aggiornamento al 16/10/2026", None),
    ("Pagina aggiornata al 15/10/2026", None),
    ("Aggiornato al 15/10/2026.xlsx", None),
    ("In aggiornamento 15/10/2026", None),
    ("settembre 2026", None),
    ("20261005", None),
])
def test_dates_need_adjacent_writing_and_no_conflict(scope, text, expected):
    value = scope._clue([text.casefold()], scope._EDITION, scope.FIRST)
    assert value == expected


@pytest.mark.parametrize("wrapper", [
    "<p hidden>{}</p>", '<div aria-hidden="true">{}</div>', '<span style="display:none">{}</span>',
    "<template>{}</template>", "{}{}", "<div>{}<a href='/other'>other</a> Pubblicato il 16/10/2026</div>",
    "<div>{}<div>Ultimo aggiornamento della pagina 16/10/2026</div></div>",
])
def test_hidden_duplicated_or_shared_context_never_certifies_label(scope, wrapper):
    link = _anchor(scope.mt.PINS["applicant"][0], "Elenco imprese in aggiornamento")
    item = scope._page(wrapper.format(link, link).encode(), scope.FIRST)["applicant"]
    assert item.get("publication_clue") is None
    if item["anchor"] == "unique":
        assert item["update_wording"] and item["wording"] == "undetermined"


def test_reject_ambiguous_destinations_and_oversize_html(scope):
    url = scope.mt.PINS["listed"][0]
    for page in [f"<base href='/here'>{_anchor(url)}", f"<a href='{url}' href='/other'>Text</a>",
                 "x" * (scope.landing.MAX_HTML + 1), f"<a href='{url}'>"]:
        with pytest.raises(ValueError):
            scope._page(page.encode(), scope.FIRST)


@pytest.mark.parametrize("bad_day", [None, "2026-10-15", "2026-10-16", "2026-10-17", "2026-12-29"])
def test_before_and_after_calendar_retains_independent_results(scope, monkeypatch, bad_day):
    pages = {day: day for day in scope.PAGES}
    seen = []
    def verify(_, day):
        seen.append(day)
        if day == bad_day:
            raise OSError("private")
        return _landing(scope, day < scope.FIRST), {}
    monkeypatch.setattr(scope.paired_discovery, "_verify", verify)
    result = scope._links(None, pages)
    assert seen == list(scope.PAGES)
    assert result["verified_pages"] == (3 if bad_day else 4)
    assert result["previous_pair_only"] == (bad_day != "2026-10-15")
    assert result["current_pair_only"] == (not bad_day or bad_day < scope.FIRST)
    assert "private" not in json.dumps(result)


def _number(i):
    stem = f"0123{i:06d}"
    return next(stem+c for c in "0123456789" if companies.valid_number(stem+c))


def _book(scope, role):
    book = openpyxl.Workbook()
    tab = book.active
    tab.title = "Prova-20261005" if role == "listed" else "Prova-20261015"
    if role == "listed":
        tab.append([*scope.july._LISTED_HEADER, "", "", ""])
        for i in range(287):
            status = "ISCRITTA" if i < 254 else "RICHIEDENTE_ISCRIZIONE"
            start = datetime(2026, 8, 1) if i == 0 else '="01/08/2026"'
            dates = [start, '="01/08/2027"'] if i < 254 else [None, None]
            tab.append(["MT", f'="{_number(i)}"', f"DEMO {i}", status, *dates, "", "", "", ""])
    else:
        tab.append(scope.july._APPLICANT_HEADER[:6])
        for i in [*range(254, 287), *range(21), *range(287, 333)]:
            status = "RICHIEDENTE_ISCRIZIONE" if 254 <= i < 287 else "IN_AGGIORNAMENTO"
            day = datetime(2026, 9, 3) if i == 254 else '="03/09/2026"'
            tab.append(["MT", day, f'="{_number(i)}"', f"DEMO {i}", "SEZ_I, SEZ_X", status])
    return _save(book)


def _save(book):
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


@pytest.fixture(scope="module")
def workbooks():
    import sys
    sys.path.insert(0, str(Path("scripts").resolve()))
    try:
        import fiscal_matera_scope as scope
        config = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
        raws, rows = {}, {}
        for role in scope.SHAPES:
            cfg, = [s for s in config if s["sha256"] == scope.mt.BASE[role]]
            raws[role] = _book(scope, role)
            source, profile = scope.mt.inspect(raws[role], role, cfg)
            assert profile["held"] == 0
            rows[role] = {(1, r["source_fields"]["confirmed"]["row"]): r for r in source}
        return raws, rows
    finally:
        sys.path.pop(0)


def test_one_complete_387_row_replay_never_promotes_33_duplicate_requests(scope, workbooks, monkeypatch):
    raw, journal = workbooks
    monkeypatch.setattr(scope, "_journal", lambda *_: journal)
    monkeypatch.setattr(scope.paired_discovery, "_verify", lambda _, role: (raw[role], {}))
    report = scope._procedures(None, {k: k for k in raw}, {})
    first, second = [report["files"][r] for r in scope.SHAPES]
    assert first["fields"] == ["expiry", "start"] and second["fields"] == ["application", "sectors"]
    assert first["by_status"]["listed"]["listing_pair"] == 254
    assert first["by_status"]["request"]["application"] == 0
    assert second["by_status"]["request"]["application"] == 33
    assert second["by_status"]["update"]["application"] == 67
    requests = report["overlap"]["requests"]
    assert requests["rows"] == requests["literal_fields"] == 33
    assert requests["all_fields"] == requests["protocol_comparable"] == requests["application_comparable"] == 0
    assert report["overlap"]["distinct_statuses"] == dict(rows=21, both_dated=21)
    assert all(x not in json.dumps(report) for x in ("DEMO", _number(2), "2026-", "01/08", "SEZ_I"))


@pytest.mark.parametrize("drift", ["hidden_sheet", "hidden_row", "hidden_column", "merged", "row", "authority",
                                   "status", "name", "fiscal", "duplicate", "extra_row", "formula", "header"])
def test_same_sheet_and_address_are_mandatory(scope, workbooks, drift):
    raw, journal = workbooks
    rows = deepcopy(journal["listed"])
    book = openpyxl.load_workbook(BytesIO(raw["listed"]))
    sheet = book.active
    if drift == "hidden_sheet":
        book.create_sheet("Other")
        sheet.sheet_state = "hidden"
    elif drift == "hidden_row":
        sheet.row_dimensions[3].hidden = True
    elif drift == "hidden_column":
        sheet.column_dimensions["C"].hidden = True
    elif drift == "merged":
        sheet.merge_cells("C2:C3")
    elif drift == "row":
        del rows[1, 3]
    elif drift == "duplicate":
        sheet["B3"] = sheet["B2"].value
        rows[1, 3]["source_fields"]["confirmed"]["fiscal"] = _number(0)
    elif drift == "extra_row":
        sheet.append(["MT"])
    else:
        addr, value = {"authority": ("A2", "MI"), "status": ("D2", "ISCRITTA 2"), "name": ("C2", "Other"),
                       "fiscal": ("B2", _number(3)), "formula": ("B2", "=B3"), "header": ("B1", "Other")}[drift]
        sheet[addr] = value
    with pytest.raises((ValueError, TypeError)):
        scope._workbook(_save(book), "listed", rows)


def test_protocol_and_dates_must_be_explicit_unique_and_corroborated(scope, workbooks):
    raw, journal = workbooks
    groups = {r: scope._workbook(raw[r], r, journal[r])[0] for r in scope.SHAPES}
    first, second = [groups[k] for k in ("listed", "applicant")]
    requests = [k for k in second if second[k]["status"] == "request"]
    for i, key in enumerate(requests, 1):
        for group in (first, second):
            group[key].update(application="2026-09-10", sectors=("SEZ_I",), protocol=f"PRIVATE{i}")
    def measure():
        return scope._overlap(first, second)["requests"]
    assert measure()["all_fields"] == 33
    for key in requests:
        second[key]["protocol"] = "PRIVATE0"
    assert measure()["protocol_confirmed"] == 0 and measure()["all_fields"] == 0
    assert measure()["protocol_comparable"] == 33
    for key in requests:
        first[key]["protocol"] = "PRIVATE0"
    assert measure()["protocol_conflicting"] == measure()["protocol_confirmed"] == 0
    for key in requests:
        first[key]["application"] = "2026-09-11"
    assert measure()["application_conflicting"] == 33
    first.pop(requests[0])
    with pytest.raises(ValueError):
        measure()


@pytest.mark.parametrize("value", ['=TODAY()', 45989, '31/09/2026', '30/09/26', '=B4', '="01/12/2026"'])
def test_never_use_an_untyped_serial_later_date_or_computed_formula(scope, workbooks, value):
    raw, journal = workbooks
    book = openpyxl.load_workbook(BytesIO(raw["applicant"]))
    book.active["B2"] = value
    book.active["B2"].number_format = "General"
    confirmed, _ = scope._workbook(_save(book), "applicant", journal["applicant"])
    assert not confirmed[scope.history.identity(journal["applicant"][1, 2])]["application"]
    stats = scope._coverage(confirmed)
    assert stats["request"]["application"] == "partial"  # protects the one-row difference


def test_separate_fields_have_independent_cell_and_header_checks(scope, workbooks, monkeypatch):
    raw, journal = workbooks
    book = openpyxl.load_workbook(BytesIO(raw["applicant"]))
    book.active["E1"] = "Data presentazione istanza"
    group, fields = scope._workbook(_save(book), "applicant", journal["applicant"])
    assert "application" not in fields and "sectors" not in fields
    assert not any(v.get("application") for v in group.values())
    (n, xml), = scope.mt.xml_sheets(raw["applicant"])
    monkeypatch.setattr(scope.mt, "xml_sheets", lambda _: [(n, dict(xml, B2="12345"))])
    with pytest.raises(ValueError):
        scope._workbook(raw["applicant"], "applicant", journal["applicant"])


def test_partial_results_never_certify_the_whole_population(scope, workbooks, monkeypatch):
    raw, journal = workbooks
    monkeypatch.setattr(scope, "_journal", lambda *_: journal)
    def verify(store, role):
        if role == "listed":
            raise ValueError("private")
        return raw[role], {}
    monkeypatch.setattr(scope.paired_discovery, "_verify", verify)
    result = scope._procedures(None, {k: k for k in raw}, {})
    assert result["overlap"] is None and result["files"]["applicant"]["state"] == "measured"
    assert result["files"]["listed"]["state"] == "original_unverified"
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("drift", ["none", "revision", "edition", "profile", "capture", "position",
                                   "repeated", "scheme", "name", "fiscal", "status"])
def test_digest_bound_private_journal_is_checked_by_original_position(scope, workbooks, monkeypatch, drift):
    _, by_role = workbooks
    entries = [dict(role=role, row=deepcopy(row)) for role, values in by_role.items() for row in values.values()]
    data = dict(revision=scope.REVIEW, edition_verified=False, counts={}, originals={"page": "demo"}, journal=entries)
    first = entries[0]["row"]
    fields = first["source_fields"]
    facts = fields["confirmed"]
    monkeypatch.setattr(scope, "PROFILE", scope._digest(data["counts"]))
    monkeypatch.setattr(scope.history, "review", lambda _: data)
    if drift == "revision":
        data["revision"] = "b"*40
    elif drift == "edition":
        data["edition_verified"] = True
    elif drift == "profile":
        data["counts"]["count"] = 1
    elif drift == "capture":
        data["originals"]["page"] = "changed"
    elif drift == "position":
        facts["row"] += 1
    elif drift == "repeated":
        entries[1] = entries[0]
    elif drift == "scheme":
        facts["scheme"] = "mixed"
    elif drift == "name":
        facts["name"] = "Changed"
    elif drift == "fiscal":
        fields["fiscal_cells"] = ["0"]
    elif drift == "status":
        facts["status"] = "update"
    if drift == "none":
        result = scope._journal(None, {"page": "demo"})
        assert [len(result[k]) for k in scope.SHAPES] == [287, 100]
    else:
        with pytest.raises(ValueError):
            scope._journal(None, {"page": "demo"})


def _fake_index(scope):
    def row(day, offset, uid, length, sha):
        return dict(capture_id=uid, sha256=sha, byte_size=length, source_key="matera-robot-discovery",
                    captured_at=f"{day}T08:00:{offset:02d}+00:00", content_type="text/html; charset=UTF-8",
                    http_status=200, reference_date=None)
    page, uid, size, digest = scope.mt.PINS["page"]
    pages = [row("2026-10-01", 0, f"html{i}", 100000, "a"*64) for i in range(105)]
    pages[103] = row("2026-12-28", 0, uid, size, digest)
    for day, slot in scope.PAGES.items():
        pages[slot] = row(day, 0, f"page{slot}", 100000, "a"*64)
    resources = {page: dict(capture_history=pages)}
    for role in scope.SHAPES:
        url, uid, length, sha = scope.mt.PINS[role]
        entries = [row(scope.FIRST, 10, str(i), length, sha) for i in range(100)]
        entries[98] = row("2026-12-28", 10, uid, length, sha)
        entries[-1] = row("2026-12-29", 10, "last", length, sha)
        resources[url] = dict(capture_history=entries)
        old, uid, length, sha = scope.PREVIOUS[role]
        resources[old] = dict(capture_history=[row("2026-10-15", 10, uid, length, sha)])
    return dict(authority_key="matera", errors=[], pending_urls=[], pending_queue=[], resources=resources)


@pytest.mark.parametrize("drift", ["none", "hash", "clock", "previous", "history", "reference", "http", "role"])
def test_first_captures_are_separate_from_private_receipts(scope, monkeypatch, drift):
    import review_quarantines_914 as review
    source = _fake_index(scope)
    current = source["resources"][scope.mt.PINS["listed"][0]]["capture_history"]
    previous = source["resources"][scope.PREVIOUS["listed"][0]]["capture_history"]
    if drift == "clock":
        current[0]["captured_at"] = scope.FIRST + "T07:59:59+00:00"
    elif drift == "previous":
        previous[0]["capture_id"] = "changed"
    elif drift == "history":
        current[80]["sha256"] = "a"*64
    elif drift == "reference":
        current[0]["reference_date"] = scope.FIRST
    elif drift == "http":
        current[0]["http_status"] = 403
    elif drift == "role":
        current[0]["source_key"] = "matera-listed"
    monkeypatch.setattr(scope, "INDEX", scope._digest(source) if drift != "hash" else "0"*64)
    monkeypatch.setattr(review, "read", lambda *_: {"robots": {"matera": source}})
    if drift == "none":
        pages, originals, receipts = scope._index()
        assert len(pages) == 4 and len(originals) == 2 and len(receipts) == 3
        assert originals["listed"]["state"]["capture_id"] != receipts["listed"]["capture_id"]
        assert originals["listed"]["state"]["sha256"] == receipts["listed"]["sha256"]
    else:
        with pytest.raises(ValueError):
            scope._index()


@pytest.mark.parametrize("drift", ["none", "job", "event", "duplicate", "substring", "checkout", "stale"])
def test_protected_review_job_and_unambiguous_marker_required(scope, monkeypatch, tmp_path, drift):
    sha, alt = "a"*40, "b"*40
    path = tmp_path / "event.json"
    marker = {"duplicate": scope.MARKER+" "+scope.MARKER, "substring": "skip"+scope.MARKER}.get(drift, scope.MARKER)
    event = dict(head_commit=dict(id=sha, message="Review "+marker), after=sha, ref="refs/heads/main",
                 repository=dict(full_name=scope.REPO))
    path.write_text(json.dumps(event))
    env = dict(SHA=sha, REF="refs/heads/main", EVENT_NAME="pull_request" if drift == "event" else "push",
               EVENT_PATH=str(path), JOB="other" if drift == "job" else "review-914", REPOSITORY=scope.REPO)
    for k, value in env.items():
        monkeypatch.setenv("GITHUB_" + k, value)
    head = alt if drift == "checkout" else sha
    main = alt if drift == "stale" else sha
    monkeypatch.setattr(scope.subprocess, "check_output", lambda *a, **k: f"{head}\n{main}\n".encode())
    if drift == "none":
        assert scope._revision() == sha
    else:
        with pytest.raises(ValueError):
            scope._revision()


def test_public_command_hides_credential_errors_and_retains_independent_links(scope, monkeypatch, capsys):
    from white_list_archive.storage import evidence as storage
    def fail(_):
        print("private")
        raise ValueError("private")
    monkeypatch.setattr(scope, "_revision", lambda: "a"*40)
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(storage, "client_for", lambda _: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(scope, "_index", lambda: ({k: k for k in scope.PAGES}, {}, {}))
    monkeypatch.setattr(scope.paired_discovery, "_verify", lambda _, day: (_landing(scope, day < scope.FIRST), {}))
    monkeypatch.setattr(scope.history, "review", fail)
    assert scope.main() == 1
    text, err = capsys.readouterr()
    assert not err and "private" not in text
    label, result = text.split(" ", 1)
    report = json.loads(result)
    assert label == "matera_scope_161914527451" and not report["complete"]
    assert report["links"]["previous_pair_only"] and report["links"]["current_pair_only"]
    assert not report["procedures"]["previous_verified"]
    assert not any(report[k] for k in ("edition_verified", "publication_approved", "writes", "bindings", "promotions"))


def test_suppress_differences_across_the_same_33_request_denominator(scope):
    reports = {"listed": {"by_status": {"request": scope._counts(33, application=19, protocol=0)}},
               "applicant": {"by_status": {"request": scope._counts(33, application=20, protocol=33)}}}
    overlap = {"requests": scope._counts(33, application_confirmed=18, all_fields=0)}
    for result in reports.values():
        assert result["by_status"]["request"]["application"] == "partial"
    assert reports["applicant"]["by_status"]["request"]["protocol"] == 33
    assert overlap["requests"] == {"rows": 33, "application_confirmed": "partial", "all_fields": 0}


@pytest.mark.parametrize("total", [21, 33, 67, 254])
def test_suppress_every_partial_coverage_even_for_well_separated_counts(scope, total):
    for n in range(1, total):
        assert scope._counts(total, value=n, complete=total, empty=0) == dict(
            rows=total, value="partial", complete=total, empty=0)


@pytest.mark.parametrize("total,n", [(20, 1), (33, -1), (67, 68), (254, True)])
def test_unknown_denominator_or_invalid_measurement_must_fail(scope, total, n):
    with pytest.raises(ValueError):
        scope._counts(total, value=n)


@pytest.mark.parametrize("drift,check", [
    ("hidden", "row_visibility"), ("status", "status_literal"), ("modified", "journal_literals"),
    ("full", "xml_addresses"), ("legacy", "previous_reader"), ("duplicates", "previous_reader"),
    ("failure", "previous_reader"), ("date", "calendar")])
def test_failure_phase_does_not_disclose_a_position_or_relax_a_gate(scope, workbooks, monkeypatch, drift, check):
    raw, journal = deepcopy(workbooks)
    original = scope.mt.inspect
    count = []

    def inspect(data, role, cfg):
        count.append(role)
        rows, proof = original(data, role, cfg)
        if role == "listed":
            if drift == "legacy":
                proof["held"] = 1
            if drift == "duplicates":
                rows[-1] = rows[0]
            if drift == "failure":
                raise ValueError("sensitive")
        return rows, proof

    if drift in {"hidden", "status", "modified"}:
        book = openpyxl.load_workbook(BytesIO(raw["listed"]))
        if drift == "hidden":
            book.active.row_dimensions[5].hidden = True
        elif drift == "status":
            book.active["D2"] = "ISCRITTA 2"
        else:
            book.active["C3"] = "sensitive"
        raw["listed"] = _save(book)
    if drift == "full":
        original_xml = scope.mt.xml_sheets
        def xml(data):
            if data == raw["listed"]:
                raise ValueError("sensitive")
            return original_xml(data)
        monkeypatch.setattr(scope.mt, "xml_sheets", xml)
    if drift == "date":
        previous_calendar = scope._calendar
        def calendar(cell, grid, epoch):
            if cell.coordinate == "E2":
                raise ValueError("sensitive")
            return previous_calendar(cell, grid, epoch)
        monkeypatch.setattr(scope, "_calendar", calendar)

    monkeypatch.setattr(scope.mt, "inspect", inspect)
    monkeypatch.setattr(scope, "_journal", lambda *_: journal)
    monkeypatch.setattr(scope.paired_discovery, "_verify", lambda store, role: (raw[role], {}))
    report = scope._procedures(None, {k: k for k in raw}, {})
    assert count == ["listed", "applicant"]
    assert report["files"]["applicant"]["state"] == "measured"
    assert report["files"]["listed"] == {
        "state": "fields_unverified", "check": check,
        "previous_reader": "confirmed" if drift in {"hidden", "status", "date"} else "unverified",
    }
    assert report["overlap"] is None
    assert "sensitive" not in json.dumps(report)


def test_declared_empty_tail_does_not_trim_the_actual_observations(scope, workbooks):
    raw, journal = workbooks
    original = raw["listed"]
    data = _save(openpyxl.load_workbook(BytesIO(original)))
    book = openpyxl.load_workbook(BytesIO(data))
    assert book.active.max_column == 7
    expected = scope._workbook(original, "listed", journal["listed"])
    assert scope._workbook(data, "listed", journal["listed"]) == expected
    # A second serialization changes the declared extent too.
    with pytest.raises(ValueError):
        scope._workbook(_save(book), "listed", journal["listed"])


@pytest.mark.parametrize("role,wrong", [("listed", "K1"), ("applicant", "G1"), ("listed", "A289"),
                                        ("applicant", "B102"), ("listed", "XFD3")])
def test_xml_and_full_reader_must_agree_within_the_declared_bound(scope, workbooks, role, wrong):
    raw, _ = workbooks
    book = openpyxl.load_workbook(BytesIO(raw[role]))
    (index, grid), = scope.mt.xml_sheets(raw[role])
    assert index == 1
    try:
        scope._extent(raw[role], role, book.active, grid)
        with pytest.raises(ValueError):
            scope._extent(raw[role], role, book.active, {**grid, wrong: ""})
    finally:
        book.close()


def _date_xml(raw, edits=None, *, style=None):
    """Alter only synthetic OOXML, preserving the sheet dimensions and row addresses."""
    out = BytesIO()
    with ZipFile(BytesIO(raw)) as archive, ZipFile(out, "w", compression=ZIP_DEFLATED) as result:
        for name in archive.namelist():
            content = archive.read(name)
            if name == "xl/worksheets/sheet1.xml" and edits:
                sheet = ET.fromstring(content)
                for address, (mode, value) in edits.items():
                    cell = sheet.find(f".//{{*}}c[@r='{address}']")
                    assert cell is not None
                    ns = cell.tag[:-1]
                    for child in list(cell):
                        cell.remove(child)
                    cell.set("t", "d" if mode == "iso" else "n")
                    if mode in {"formula", "computed", "shared"}:
                        formula = ET.SubElement(cell, ns+"f")
                        formula.text = value if not isinstance(value, tuple) else value[0]
                        if mode == "shared":
                            formula.attrib.update(t="shared", si="0")
                            if isinstance(value, tuple):
                                formula.attrib.update(value[1])
                        ET.SubElement(cell, ns+"v").text = "45991"
                    else:
                        ET.SubElement(cell, ns+"v").text = value
                content = ET.tostring(sheet)
            if name == "xl/styles.xml" and style is not None:
                obj = ET.fromstring(content)
                xf = obj.find("{*}cellXfs")[1]
                if style == "disabled":
                    xf.set("applyNumberFormat", "0")
                else:
                    obj.find("{*}numFmts/{*}numFmt").set("formatCode", style)
                content = ET.tostring(obj)
            result.writestr(name, content)
    return out.getvalue()


def _proof(scope, workbooks, monkeypatch, **edits):
    raw, journal = workbooks
    raw = {**raw, **edits}
    calls = []
    def verify(_, key):
        calls.append(key)
        return raw[key], {}
    monkeypatch.setattr(scope, "_journal", lambda *_: journal)
    monkeypatch.setattr(scope.paired_discovery, "_verify", verify)
    result = scope._procedures(None, {k: k for k in raw}, {})
    assert calls == list(scope.SHAPES)
    assert not any(v in json.dumps(result) for v in (
        "DEMO", _number(2), "2026-", "01/08", "SEZ_I", "PRIVATE", "B2", "E2", "45991", "A1:"))
    return result


@pytest.mark.parametrize("role,field,address,expected", [
    ("listed", "start", "E2", "2026-08-01"), ("applicant", "application", "B2", "2026-09-03")])
@pytest.mark.parametrize("style", ["exponent", "iso", "millis", "mac_epoch"])
def test_explicit_equivalent_storage_reproduces_the_entire_sheet(scope, workbooks, role, field, address, expected, style):
    raw, journal = workbooks
    plain, _ = scope._workbook(raw[role], role, journal[role])
    day = datetime.fromisoformat(expected)
    if style == "mac_epoch":
        book = openpyxl.load_workbook(BytesIO(raw[role]))
        book.epoch = openpyxl.utils.datetime.MAC_EPOCH
        data = _save(book)
        source = "serial"
    elif style == "exponent":
        value = f"{openpyxl.utils.datetime.to_excel(day):.8e}"
        data = _date_xml(raw[role], {address: ("number", value)})
        source = "exponential_serial"
    else:
        data = _date_xml(raw[role], {address: ("iso", expected + ("T00:00:00.000" if style == "millis" else ""))})
        source = "iso"
    assert scope._replay(data, role, journal[role]) == "confirmed"
    phase = {}
    again, _ = scope._workbook(data, role, journal[role], phase=phase)
    assert again == plain and len(again) == scope.SHAPES[role][0] - 1
    proof = phase["diagnostic"]["calendar"][field]
    assert source in proof["source"]
    # Requests in the mixed first file do not inherit dates of listing.
    assert proof["validation"] == (["explicit", "missing"] if role == "listed" else ["explicit"])
    assert proof["timing"] == ["before"]


@pytest.mark.parametrize("case,issue", [
    ("fraction", "fractional_serial"), ("invalid_day", "unsupported_serial"),
    ("timezone", "unsupported_iso"), ("disabled", "unsupported_format"),
    ("month", "unsupported_format"), ("time", "unsupported_format"), ("indirect", "formula_disagreement"),
])
def test_ambiguous_storage_holds_the_sheet_but_finishes_the_other_cells(scope, workbooks, case, issue):
    raw, journal = workbooks
    content = raw["applicant"]
    if case in {"disabled", "month", "time"}:
        data = _date_xml(content, style={"disabled": "disabled", "month": "mmm-yyyy", "time": "h:mm:ss"}[case])
    else:
        mode = {"fraction": ("number", "45991.00000000001"), "invalid_day": ("number", "60"),
                "timezone": ("iso", "2026-09-03T00:00:00Z"), "indirect": ("shared", '"03/09/2026"')}[case]
        data = _date_xml(content, {"B2": mode})
    phase = {}
    with pytest.raises(ValueError):
        scope._workbook(data, "applicant", journal["applicant"], phase=phase)
    assert phase["check"] == "calendar" and phase["diagnostic"]["scan"] == "review"
    proof = phase["diagnostic"]["calendar"]["application"]
    assert issue in proof["validation"] and "explicit" in proof["validation"]
    assert "literal_formula" in proof["source"]


def test_computed_results_numbers_and_dates_never_share_evidence(scope, workbooks, monkeypatch):
    raw, _ = workbooks
    book = openpyxl.load_workbook(BytesIO(raw["applicant"]))
    sheet = book.active
    for n, value in enumerate([45991, None, "03/09/2026", "31/02/2026", "15/11/2026", "16/10/2026",
                               datetime(2026, 9, 3, 10, 15)], 3):
        sheet[f"B{n}"] = value
    data = _date_xml(_save(book), {"B10": ("computed", "TODAY()"), "B11": ("formula", '"03/09/2026"')})
    report = _proof(scope, workbooks, monkeypatch, applicant=data)
    group = report["files"]["applicant"]
    assert group["state"] == "measured" and group["by_status"]["request"]["application"] == "partial"
    assert group["by_status"]["update"]["application"] == 67
    details = report["diagnostics"]["files"]["applicant"]["calendar"]["application"]
    assert set(details["source"]) == {"absent", "raw_number", "text", "computed_formula", "serial", "literal_formula"}
    assert set(details["validation"]) == {
        "explicit", "missing", "excluded", "invalid", "after_capture", "time_component"
    }
    assert set(details["timing"]) == {"before", "after", "same_day"}
    assert report["overlap"]["requests"]["all_fields"] == 0


@pytest.mark.parametrize("failure", ["xml", "formula", "engine", "mixed"])
def test_disagreement_does_not_stop_later_calendar_checks_or_authorize_overlap(
        scope, workbooks, monkeypatch, failure):
    raw, _ = workbooks
    visits = []
    prior = scope._calendar
    def calendar(cell, grid, epoch):
        visits.append(cell.coordinate)
        if failure in {"engine", "mixed"} and cell.coordinate in {"E2", "B2"}:
            raise RuntimeError("PRIVATE")
        return prior(cell, grid, epoch)
    monkeypatch.setattr(scope, "_calendar", calendar)
    monkeypatch.setattr(scope, "_overlap", lambda *a, **k: pytest.fail("No incomplete overlap"))
    previous = scope.mt.xml_sheets
    def xml(data):
        (n, grid), = previous(data)
        if failure in {"xml", "formula", "mixed"}:
            address = ("F3" if data == raw["listed"] else "B3") if failure != "xml" else (
                "E2" if data == raw["listed"] else "B2")
            grid[address] = "PRIVATE"
        return [(n, grid)]
    monkeypatch.setattr(scope.mt, "xml_sheets", xml)
    report = _proof(scope, workbooks, monkeypatch)
    assert "E288" in visits and "F288" in visits and "B101" in visits
    assert report["overlap"] is None and report["diagnostics"]["overlap"]["check"] == "blocked"
    for role, files in report["files"].items():
        assert files == {"check": "calendar", "previous_reader": "confirmed", "state": "fields_unverified"}
        detail = report["diagnostics"]["files"][role]
        assert detail["scan"] == "review"
        found = {value for fact in detail["calendar"].values() for value in fact["validation"]}
        assert "explicit" in found
        assert {"xml": "xml_disagreement", "formula": "formula_disagreement",
                "engine": "reader_failure", "mixed": "reader_failure"}[failure] in found
        if failure == "mixed":
            assert "formula_disagreement" in found


def test_date_system_round_trip_and_serial_precision_are_independent(scope):
    excel = openpyxl.utils.datetime
    book = openpyxl.Workbook()
    cell = book.active["B2"]
    for number, day in [(59, "1900-02-28"), (61, "1900-03-01")]:
        cell.value = datetime.fromisoformat(day)
        assert scope._calendar(cell, {"B2": str(number)}, excel.WINDOWS_EPOCH) == day
    cell.value = datetime(2026, 9, 3)
    serial = str(int(excel.to_excel(cell.value)))
    for raw, reason in [(serial + ".00000000000000000001", "fractional_serial"),
                        ("60", "unsupported_serial"), ("-1", "unsupported_serial"),
                        (str(int(serial)+1), "serial_disagreement"), ("2026-09-04", "iso_disagreement")]:
        with pytest.raises(scope._CalendarError) as err:
            scope._calendar(cell, {"B2": raw}, excel.WINDOWS_EPOCH)
        assert err.value.code == reason and raw not in str(err.value)
    book.close()


def test_tracking_order_does_not_confuse_expiry_with_an_observed_event(scope, workbooks, monkeypatch):
    raw, _ = workbooks
    book = openpyxl.load_workbook(BytesIO(raw["listed"]))
    sheet = book.active
    sheet["E2"], sheet["F2"] = "18/10/2026", "18/10/2027"
    sheet["E3"], sheet["F3"] = "01/05/2026", "01/04/2026"
    sheet["E4"], sheet["F4"] = "01/10/2026", "01/10/2027"
    sheet["E5"], sheet["F5"] = "01/01/2026", "02/02/2026"
    report = _proof(scope, workbooks, monkeypatch, listed=_save(book))
    first = report["diagnostics"]["files"]["listed"]
    assert set(first["order"]) == {"ordered", "after_capture", "incomplete", "reversed"}
    assert "after_capture" in first["calendar"]["start"]["validation"]
    assert "after_capture" not in first["calendar"]["expiry"]["validation"]
    assert set(report["diagnostics"]["overlap"]["timing"]) == {
        "unavailable", "within_interval", "after_expiry", "before_start"
    }
    assert report["files"]["listed"]["by_status"]["listed"]["listing_pair"] == "partial"
    assert report["overlap"]["distinct_statuses"] == dict(rows=21, both_dated="partial")


def test_duplicate_procedure_label_cannot_release_an_overlap(scope, workbooks, monkeypatch):
    raw, _ = workbooks
    book = openpyxl.load_workbook(BytesIO(raw["applicant"]))
    book.active["E1"] = "Data presentazione istanza"
    result = _proof(scope, workbooks, monkeypatch, applicant=_save(book))
    assert result["files"]["applicant"]["check"] == "heading_scope"
    detail = result["diagnostics"]["files"]["applicant"]
    assert detail["headings"]["application"] == "ambiguous"
    assert not any(detail["calendar"]["application"].values())
    assert result["overlap"] is None


@pytest.mark.parametrize("stage", ["identity_intersection", "status_pairs"])
def test_failed_intersection_keeps_sheet_proofs_without_a_partial_comparison(
        scope, workbooks, monkeypatch, stage):
    original = scope._overlap
    def changed(first, second, *, diagnostic):
        key = next(k for k in first if first[k]["status"] == "request" and k in second)
        if stage == "identity_intersection":
            second.pop(key)
        else:
            second[key]["status"] = "update"
        return original(first, second, diagnostic=diagnostic)
    monkeypatch.setattr(scope, "_overlap", changed)
    report = _proof(scope, workbooks, monkeypatch)
    assert report["overlap"] is None and report["diagnostics"]["overlap"] == {"check": stage}
    assert all(v["state"] == "measured" for v in report["files"].values())


@pytest.mark.parametrize("fault", ["calendar", "timing", "field", "order", "phase", "phantom", "missing", "extra"])
def test_diagnostic_vocabulary_is_closed_and_never_accepts_values(scope, fault):
    shape = {k: "absent" for k in scope.FIELDS}
    shape["application"] = "unique"
    proof = scope._Dates(shape)
    proof.visits["application"] = 1
    proof.signals["application"]["validation"].add("explicit")
    proof.signals["application"]["timing"].add("before")
    proof.signals["application"]["source"].add("serial")
    proof.signals["application"]["format"].add("calendar")
    detail = dict(proof.report(1), previous_reader="confirmed", check="measured")
    files = {k: deepcopy(detail) for k in scope.SHAPES}
    intersection = dict(check="measured", timing=["within_interval"])
    assert scope._diagnostics(files, intersection)
    info = files["listed"]
    if fault == "calendar":
        info["calendar"]["application"]["validation"].append("PRIVATE")
    elif fault == "timing":
        intersection["timing"].append("PRIVATE")
    elif fault == "field":
        info["headings"]["PRIVATE"] = "absent"
    elif fault == "order":
        info["order"] = ["ordered"]
    elif fault == "phase":
        info["check"] = "PRIVATE"
    elif fault == "phantom":
        info["calendar"]["start"]["source"].append("iso")
    elif fault == "missing":
        del files["applicant"]
    elif fault == "extra":
        info["raw"] = "PRIVATE"
    with pytest.raises(ValueError):
        scope._diagnostics(files, intersection)


@pytest.mark.parametrize("bad", [True, False])
def test_command_replays_all_pages_and_originals_once_and_never_prints_a_cell(
        scope, workbooks, monkeypatch, capsys, bad):
    from white_list_archive.storage import evidence as storage

    raw, journal = deepcopy(workbooks)
    pages = {k: k for k in scope.PAGES}
    inputs = {k: k for k in scope.SHAPES}
    if bad:
        for role, pos in (("applicant", "B2"), ("listed", "E2")):
            raw[role] = _date_xml(raw[role], {pos: ("number", "45991.00000000001")})
    calls = []
    def verify(store, key):
        calls.append(key)
        return (raw[key] if key in raw else _landing(scope, key < scope.FIRST)), {}
    monkeypatch.setattr(scope, "_revision", lambda: "a"*40)
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(storage, "client_for", lambda *_: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(scope, "_index", lambda: (pages, inputs, {}))
    monkeypatch.setattr(scope, "_journal", lambda *_: journal)
    monkeypatch.setattr(scope.paired_discovery, "_verify", verify)
    assert scope.main() == int(bad)
    text, err = capsys.readouterr()
    assert not err and text.startswith("matera_scope_161914527451 {")
    assert len(calls) == len(set(calls)) == 6 and len(text) < 16000
    assert not any(v in text for v in ("45991", "DEMO", _number(2), "B2", "E2", "01/08/", "SEZ_I"))
    result = json.loads(text.split(" ", 1)[1])
    assert result["complete"] is not bad
    assert result["links"]["verified_pages"] == 4 and result["procedures"]["previous_verified"]
    assert all(result[key] is False for key in ("edition_verified", "publication_approved"))
    assert not any(result[key] for key in ("bindings", "promotions", "writes"))
    for v in result["procedures"]["diagnostics"]["files"].values():
        assert v["previous_reader"] == "confirmed"
        assert v["check"] == ("calendar" if bad else "measured")
    assert (result["procedures"]["overlap"] is None) is bad


@pytest.mark.parametrize("kind,attrs,text,shape", [
    ("shared", {"si": "1", "ref": "B2:B4"}, '"PRIVATE"', "shared_literal"),
    ("shared", {"si": "1", "ref": "B2:B4"}, "TODAY()", "shared_expression"),
    ("shared", {"si": "1"}, None, "shared_member"),
    ("shared", {"si": "1"}, '"PRIVATE"', "shared_malformed"),
    ("shared", {"si": "PRIVATE"}, None, "shared_malformed"),
    ("shared", {"si": "1", "ref": "B2:B4"}, None, "shared_malformed"),
    ("array", {}, '"PRIVATE"', "array_literal"),
    ("array", {}, "TODAY()", "array_expression"),
    ("dataTable", {}, None, "data_table"),
    ("PRIVATE", {}, "PRIVATE", "other_indirect"),
])
def test_indirect_storage_never_supplies_a_date(scope, kind, attrs, text, shape):
    node = ET.Element("c", r="B2")
    ET.SubElement(node, "f", t=kind, **attrs).text = text
    ET.SubElement(node, "v").text = "45991"
    book = openpyxl.Workbook()
    cell = book.active["B2"]
    cell.value = '="03/09/2026"'
    proof = scope._Dates({k: "unique" if k == "application" else "absent" for k in scope.CALENDAR})
    assert proof.inspect("application", cell, {"B2": "03/09/2026"}, book.epoch, ({"B2": node}, [], [])) == ""
    report = proof.report(1)
    detail = report["calendar"]["application"]
    assert report["scan"] == "review"
    assert set(detail["source"]) == {"indirect_formula", shape}
    assert detail["validation"] == ["formula_disagreement"]
    assert detail["timing"] == []
    assert not any(token in json.dumps(report) for token in ("PRIVATE", "45991", "B2", "2026", "TODAY"))


def test_shared_formula_review_still_blocks_procedures(scope, workbooks, monkeypatch):
    body = _date_xml(workbooks[0]["applicant"], {"B2": ("shared", '"03/09/2026"')})
    result = _proof(scope, workbooks, monkeypatch, applicant=body)
    proof = result["diagnostics"]["files"]["applicant"]["calendar"]["application"]
    assert {"indirect_formula", "shared_malformed"} <= set(proof["source"])
    assert "formula_disagreement" in proof["validation"]
    assert result["diagnostics"]["overlap"]["check"] == "blocked"


@pytest.mark.parametrize("role,key,col,text", [
    ("applicant", "application", "B", '"03/09/2026"'),
    ("listed", "start", "E", '"01/08/2026"'),
    ("listed", "expiry", "F", '"01/08/2027"'),
])
def test_complete_vertical_literal_group_matches_original(scope, workbooks, role, key, col, text):
    raw, journal = workbooks
    expected, _ = scope._workbook(raw[role], role, journal[role])
    edits = {col+"3": ("shared", (text, {"ref": f"{col}3:{col}5"})),
             col+"4": ("shared", None), col+"5": ("shared", None)}
    data = _date_xml(raw[role], edits)
    phase = {}
    result, _ = scope._workbook(data, role, journal[role], phase=phase)
    assert result == expected
    assert "verified_shared_literal" in phase["diagnostic"]["calendar"][key]["source"]
    assert scope._replay(data, role, journal[role]) == "confirmed"


@pytest.mark.parametrize("change", [
    "hole", "orphan", "foreign", "cross", "short", "header", "reused", "second",
    "computed", "invalid", "cached", "reader", "overlap", "extra", "alias",
])
def test_incomplete_or_disagreeing_group_never_supplies_a_day(scope, change):
    sheet = openpyxl.Workbook().active
    nodes, grid = {}, {}
    for row in (3, 4, 5):
        address = f"B{row}"
        sheet[address] = '="03/09/2026"'
        node = nodes[address] = ET.Element("c", r=address)
        formula = ET.SubElement(node, "f", t="shared", si="0")
        if row == 3:
            formula.set("ref", "B3:B5")
            formula.text = '"03/09/2026"'
        ET.SubElement(node, "v").text = "45991"
        grid[address] = "03/09/2026" if row == 3 else ""
    master = nodes["B3"].find("f")
    if change == "hole":
        del nodes["B4"]
    elif change == "orphan":
        del nodes["B3"]
    elif change in {"foreign", "alias"}:
        nodes["B4"].find("f").set("si", "1" if change == "foreign" else "00")
    elif change in {"cross", "short", "header"}:
        master.set("ref", {"cross": "B3:C5", "short": "B3:B4", "header": "B1:B5"}[change])
    elif change in {"reused", "overlap"}:
        node = nodes["B6"] = ET.Element("c", r="B6")
        ET.SubElement(node, "f", t="shared", si="0" if change == "reused" else "1",
                      ref="B4:B6").text = master.text
    elif change == "second":
        nodes["B4"].find("f").text = master.text
    elif change in {"computed", "invalid"}:
        master.text = "TODAY()" if change == "computed" else '"31/02/2026"'
    elif change == "cached":
        grid["B4"] = "45991"
    elif change == "reader":
        sheet["B4"] = '="02/09/2026"'
    elif change == "extra":
        ET.SubElement(nodes["B4"], "f")
    with pytest.raises(ValueError):
        scope._shared_day(sheet["B5"], grid, nodes)
