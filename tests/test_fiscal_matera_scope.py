"""Synthetic anchors, literal workbooks and a read-only Matera review fixture."""
from copy import deepcopy
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path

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
