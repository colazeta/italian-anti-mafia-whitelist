"""Synthetic fields, in-memory PDFs and stub receipts. No private originals."""
from dataclasses import replace
from hashlib import sha256
import json
import logging
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_seven_positions
    return fiscal_seven_positions


@pytest.fixture
def reader(api):
    import fiscal_seven_rows
    return fiscal_seven_rows


LABELS = {
    "listed": "Elenco imprese iscritte",
    "applicant": "Elenco imprese richiedenti",
}
HEAD = {
    "name": "Ragione Sociale", "office": "Sede legale", "secondary": "Sede secondaria",
    "identifier": "Codice fiscale / Partita IVA", "listing": "Data iscrizione",
    "expiry": "Data scadenza", "status": "Note", "activity": "Attivita Sezioni",
    "application": "Presentazione istanza",
}
BODY = {
    "name": "Impresa fittizia", "office": "Citta prova", "secondary": "",
    "identifier": "01234567897", "listing": "01/12/2026",
    "expiry": "01/12/2027", "status": "", "activity": "I - X",
    "application": "02/12/2026",
}
IDENTITY = "name office secondary identifier "
FIELDS = {
    "messina": (IDENTITY + "listing expiry status activity", IDENTITY + "activity"),
    "genova": (IDENTITY + "activity listing expiry status", IDENTITY + "activity application status"),
    "siracusa": (IDENTITY + "activity expiry status", IDENTITY + "activity application"),
    "catanzaro": (IDENTITY + "listing expiry status", "name office identifier activity application"),
    "foggia": (IDENTITY + "listing expiry status", IDENTITY + "activity application status"),
}


def cells(owner, role):
    keys = FIELDS[owner][int(role == "applicant")].split()
    header, body = dict(HEAD), dict(BODY)
    if owner == "catanzaro":
        body["identifier"] = "*" + body["identifier"]
    if owner == "messina":
        header["status"] = "Aggiornamento in corso"
    if owner == "foggia" and role == "listed":
        keys.extend(["pad", "pad"])
    if owner == "genova":
        keys.insert(0, "pad")
    return [tuple(d.get(k, "") for k in keys) for d in (header, body)]


def pdf(owner, role):
    """Simple ruled two-row page using only built-in PDF operators."""
    header, body = cells(owner, role)
    content = []
    def label(x, y, value):
        if value:
            content.append(f"BT /F1 6 Tf {x} {400-y} Td ({value}) Tj ET")
    label(10, 20, LABELS[role])
    label(10, 30, "Ultimo aggiornamento al 18/12/2026")
    if owner in {"catanzaro", "foggia"} and role == "listed":
        label(10, 40, "Sezione III")
    right = 10 + 110 * len(header)
    for x in range(10, right + 1, 110):
        content.append(f"{x} 300 m {x} 260 l S")
    for y in (300, 280, 260):
        content.append(f"10 {y} m {right} {y} l S")
    for i, row in enumerate((header, body)):
        for j, value in enumerate(row):
            label(15 + j * 110, 113 + 20 * i, value)
    if owner == "messina" and role == "applicant":
        label(right + 10, 113, "Data presentazione istanza")
        label(right + 10, 133, BODY["application"])
    stream = "\n".join(content).encode()
    records = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1100 400] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    ]
    content = b"%PDF-1.4\n"
    offsets = []
    for i, record in enumerate(records, 1):
        offsets.append(len(content))
        content += b"%d 0 obj\n%s\nendobj\n" % (i, record)
    start = len(content)
    content += b"xref\n0 6\n0000000000 65535 f \n"
    content += b"".join(b"%010d 00000 n \n" % n for n in offsets)
    return content + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler available on the protected reader")
@pytest.mark.parametrize("owner", FIELDS)
@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_two_pdf_readers_extract_every_ruled_schema(reader, owner, role):
    doc = reader.extract(owner, role, pdf(owner, role))
    assert doc.close() == [[2], {str(len(cells(owner, role)[0])): 2}]
    assert not doc.concerns
    p, = doc.positions
    assert p.original_sha256 == sha256(pdf(owner, role)).hexdigest()
    assert p.identity and p.formal and p.identifiers == (BODY["identifier"],)
    assert p.row.locator == (1, 1, 2) and p.header.locator == (1, 1, 1)
    assert p.row.cells == cells(owner, role)[1]
    result = reader.summary(doc, LABELS[role], "2026-12-18")
    assert result["partition"] == "balanced"
    assert result["title"] == "matching" and result["edition"] == "margin"
    assert result["dates"] == result["activities"] == result["formal"] == "checked"
    assert result["identifiers"] == result["cells"] == result["identity"] == "checked"
    assert not any(v in json.dumps(result) for v in (BODY["name"], BODY["identifier"], BODY["office"]))


def row(reader, n, values, page=1, table=1):
    bounds = (10, 100 + 20*(n-1), 10 + 110*len(values), 100 + 20*n)
    boxes = tuple((10 + 110*j, bounds[1], 120 + 110*j, bounds[3]) for j in range(len(values)))
    return reader.Row((page, table, n), values, boxes, values, bounds, (10, 100, bounds[2], 160))


def word(text, y, x=570):
    return dict(text=text, top=y-2, bottom=y+2, x0=x, x1=x+40)


def applicants(reader):
    title, body = cells("messina", "applicant")
    return [row(reader, 1, title), row(reader, 2, body), row(reader, 3, body)]


def side_words():
    return [word("Data presentazione istanza", 110),
            word("17/12/2026", 150), word("16/12/2026", 130)]


def test_side_dates_assigned_by_location_not_order(reader):
    doc = reader.Document("messina", "applicant")
    headers, ps = reader._positions(doc, applicants(reader), None)
    a, b = side_words(), list(reversed(side_words()))
    reader._attach_dates(doc, a, b, headers, ps)
    assert not doc.concerns
    assert [p.dates["application"][0] for p in ps] == ["16/12/2026", "17/12/2026"]
    assert ps[0].side[1] == ps[0].side[2] == (590, 130)
    assert reader._unique(doc) == "review"
    assert len(doc.positions) == 2


@pytest.mark.parametrize("kind", ["crossed", "duplicate", "missing", "ambiguous", "invalid", "boundary", "offset"])
def test_side_dates_never_resolve_an_ambiguous_occurrence(reader, kind):
    doc = reader.Document("messina", "applicant")
    rows = applicants(reader)
    a, b = side_words(), side_words()
    if kind == "crossed":
        b[1], b[2] = word("17/12/2026", 130), word("16/12/2026", 150)
    elif kind == "duplicate":
        b.append(b[2])
    elif kind == "missing":
        a.pop()
    elif kind == "ambiguous":
        boxes = list(rows[2].boxes)
        boxes[1] = rows[1].boxes[1]
        rows[2] = replace(rows[2], boxes=tuple(boxes))
    elif kind == "invalid":
        a[2] = word("31/02/2026", 130)
    elif kind == "boundary":
        a[2] = word("16/12/2026", 140)
    else:
        a[2] = word("16/12/2026", 135)
    headers, ps = reader._positions(doc, rows, None)
    reader._attach_dates(doc, a, b, headers, ps)
    assert doc.concerns and not ps[0].side and not ps[0].dates
    result = reader.summary(doc, None, "2026-12-18")
    assert result["application_column"] != "checked" and result["dates"] == "review"


def test_side_title_is_distinct_from_row_calendar(reader):
    doc = reader.Document("messina", "applicant")
    headers, ps = reader._positions(doc, applicants(reader), None)
    raw = side_words()[1:]
    reader._attach_dates(doc, raw, raw, headers, ps)
    assert doc.concerns == {"side_title"} and all(not p.side for p in ps)
    assert reader.summary(doc, None, "2026-12-18")["application_column"] == "side_title"


@pytest.mark.parametrize("bad", [
    "01234567897 01234567897", "01234567897/98765432109", "01234567890",
    "1234567897", "012345678 97", "CF 01234567897", "00000000000",
])
def test_bad_or_mixed_fiscal_cells_remain_literal(reader, bad):
    doc = reader.Document("messina", "applicant")
    rows = applicants(reader)[:2]
    values = list(rows[1].cells)
    values[3] = bad
    rows[1] = row(reader, 2, tuple(values))
    _, positions = reader._positions(doc, rows, None)
    p, = positions
    assert not p.formal and p.cell("identifier") == bad
    assert len(p.identifiers) == len(reader.TOKEN.findall(bad))


def test_per_locator_census_rejects_offset_or_outside_token_even_if_page_totals_match(reader):
    doc = reader.Document("messina", "applicant")
    rows = applicants(reader)
    values = list(rows[2].cells)
    values[3] = "98765432109"
    rows[2] = row(reader, 3, tuple(values))
    _, ps = reader._positions(doc, rows, None)
    a, b = word(BODY["identifier"], 130, 355), word("98765432109", 150, 355)
    assert reader._page_tokens([a, b], ps)
    assert not reader._page_tokens([dict(a, text=b["text"]), dict(b, text=a["text"])], ps)
    assert not reader._page_tokens([a, b, word("98765432109", 170, 355)], ps)
    assert not reader._page_tokens([a, dict(b, x0=20, x1=50)], ps)
    assert not reader._page_tokens([a], ps)


def test_second_reader_mismatch_and_nonconcordant_header_are_visible(reader):
    doc = reader.Document("messina", "applicant")
    rows = applicants(reader)[:2]
    cells2 = list(rows[1].cells)
    cells2[0] = "Altro testo"
    rows[1] = replace(rows[1], second=tuple(cells2))
    _, ps = reader._positions(doc, rows, None)
    assert "readback" in doc.concerns and not ps[0].identity
    doc = reader.Document("messina", "applicant")
    rows[0] = replace(rows[0], second=tuple(reversed(rows[0].cells)))
    assert not reader._positions(doc, rows, None)[1] and "header" in doc.concerns
    assert set(doc.ledger.values()) == {"unresolved"}


def test_no_header_inheritance_across_tables_or_pages(reader):
    doc = reader.Document("messina", "applicant")
    header, body, _ = applicants(reader)
    _, ps = reader._positions(doc, [header, replace(body, locator=(1, 2, 1))], None)
    assert not ps
    _, ps = reader._positions(doc, [replace(body, locator=(2, 1, 1))], None)
    assert not ps
    doc.pages = [2, 1]
    doc.close()
    with pytest.raises(ValueError):
        doc.mark(header, "blank")
    doc.pages.append(1)
    with pytest.raises(ValueError):
        doc.close()


def test_single_ancillary_overlay_requires_same_location_unique_token_and_both_readers(reader):
    header, item, duplicate = applicants(reader)
    overlay = row(reader, 2, (BODY["identifier"], ""), table=2)
    overlay = replace(overlay, boxes=(item.boxes[3], item.boxes[4]))
    for rows, expected in (([header, item, overlay], "overlay"),
                           ([header, item, duplicate, overlay], "unresolved"),
                           ([header, item, replace(overlay, second=("", ""))], "unresolved"),
                           ([header, item, replace(overlay, boxes=item.boxes[:2])], "unresolved")):
        doc = reader.Document("messina", "applicant")
        reader._positions(doc, rows, None)
        assert doc.ledger[overlay.locator] == expected


def test_section_repetition_preserves_physical_locators_and_nonidentity_fields(reader):
    doc = reader.Document("catanzaro", "listed")
    header, body = cells("catanzaro", "listed")
    for page, section in enumerate(("I", "II"), 1):
        reader._positions(doc, [row(reader, 1, header, page), row(reader, 2, body, page)], section)
    assert reader._unique(doc) == "review" and len(doc.positions) == 2  # small group suppressed
    doc.positions[1].section = "I"
    assert reader._unique(doc) == "review"
    doc.positions[1].section = "II"
    doc.positions[1].row = row(reader, 2, (*body[:-1], "Istruttoria"), 2)
    assert reader._unique(doc) == "review"


def test_bad_dates_activity_or_marker_do_not_normalise_from_prior_editions(reader):
    doc = reader.Document("messina", "listed")
    h, b = cells("messina", "listed")
    bad = (*b[:4], "31/02/2026", "Un dato", "SI?", "II - XII")
    reader._positions(doc, [row(reader, 1, h), row(reader, 2, bad)], None)
    p, = doc.positions
    assert p.dates["listing"] == ("31/02/2026", None)
    result = reader.summary(doc, None, "2026-12-18")
    assert result["activities"] == result["dates"] == result["literal_status"] == "review"
    assert result["edition"] == "observation_only"


def test_date_evidence_and_conflicts_are_distinct_from_observation(reader):
    doc = reader.Document("messina", "listed")
    day = "2026-12-18"
    title = "iscritte white list - tutte le sezioni al 18.12.2026"
    assert reader._edition(doc, day, title) == "label"
    assert reader._edition(doc, day, "elenco-18.12.2026.pdf") == "observation_only"
    doc.margins.add(day)
    assert reader._edition(doc, day, title) == "label_and_margin"
    assert reader._edition(doc, day, None) == "margin"
    assert reader._edition(doc, "2026-12-19", None) == "different_day"
    assert reader._edition(doc, day, title + " e 17.12.2026") == "review"
    doc.margins.add("2026-12-17")
    assert reader._edition(doc, day, None) == "review"


@pytest.fixture
def case(api, monkeypatch):
    from uuid import UUID

    owner = "messina"
    host = "https://prefettura.interno.gov.it"
    page = host + "/it/prefetture/messina/evidenza/white-list"
    base = host + "/sites/default/files/0/2026-12/"
    links = {k: base + k + ".pdf" for k in api.ROLES}
    html = "".join(f'<a href="{u}">{LABELS[r]}</a>' for r, u in links.items()).encode()
    chunks = {role: (html, pdf(owner, role)) for role in api.ROLES}
    checked = "2026-12-28T21:55:00+00:00"
    observed = "2026-12-18T21:55:00+00:00"
    snapshot = dict(authority_key=owner, status="changed", mode="capture", errors=[], pending_urls=[],
                    pending_queue=[], population_mapping_reviewed=True, last_successful_check_at=checked,
                    checked_at=checked, document_observations={}, resources={}, captured_urls=[page, *links.values()],
                    discovered_documents=list(links.values()))
    meta, originals, pins, blobs = {}, [], [], {}

    def add(url, raw, role, number):
        kind = "text/html" if role == "landing" else "application/pdf"
        uid = str(UUID(int=number))
        blobs[url] = raw
        sha = sha256(raw).hexdigest()
        entry = dict(source_key=owner + "-robot-discovery", captured_at=checked, http_status=200,
                     content_type=kind, capture_id=uid, sha256=sha, byte_size=len(raw), reference_date=None)
        resource = dict(role=role, last_checked_at=checked, resolved_url=url, sha256=sha, archived_sha256=sha,
                        source_keys=[], capture_history=[entry], capture_ids=[uid], byte_size=len(raw), content_type=kind)
        snapshot["resources"][url] = resource
        return entry, resource

    add(page, html, "landing", 1)
    for i, role in enumerate(api.ROLES, 1):
        url, old = links[role], base + role + "-old.pdf"
        data = chunks[role][1]
        entry, item = add(url, data, "candidate", 10*i)
        source = owner + ("-listed" if role == "listed" else "-applicants")
        info = dict(authority_key=owner, source_key=source, population_scope=role)
        snapshot["document_observations"][url] = dict(landing_page=page, last_seen_at=checked)
        item["capture_history"].append(dict(entry, captured_at=observed, capture_id=str(UUID(int=10*i+1))))
        item["reviewed_capture_history"] = [dict(entry, source_key=source, checked_at=checked,
                                                population_scope=role, capture_id=str(UUID(int=10*i+2)))]
        old_sha = sha256(old.encode()).hexdigest()
        originals.append(dict(info, sha256=old_sha, source_page_url=page, resource_url=old,
                              register_key="messina-ordinary", reference_date="2026-09-11"))
        pins.append(dict(info, landing_url=page, url=url, replaces_sha256=old_sha,
                         sha256=entry["sha256"], byte_size=len(data)))
        meta[role] = [page, len(html), sha256(html).hexdigest(), old, url, len(data), entry["sha256"]]
    inputs = api.digest(sorted([r, *row] for r, row in meta.items()))
    grids = api.digest({r: [[2], {str(len(cells(owner, r)[0])): 2}] for r in api.ROLES})
    monkeypatch.setattr(api, "PAIRS", {owner: api.Pair("2026-12-18", inputs, grids)})
    return SimpleNamespace(owner=owner, chunks=chunks, meta=meta, blobs=blobs, state=snapshot, previous=originals,
                           pins=pins, args=(owner, snapshot, originals, pins))


def test_reviewed_receipts_verifiable_and_separate_from_discovery(api, case):
    meta, entries = api._entries(*case.args)
    assert meta == case.meta
    assert {v[1]["state"]["source_key"] for v in entries.values()} == {"messina-listed", "messina-applicants"}
    assert len({v[0]["state"]["capture_id"] for v in entries.values()}) == 1


@pytest.mark.parametrize("drift", ["missing", "ambiguous", "url", "prior", "day", "binding", "role", "discovery"])
def test_drift_fails_before_reads(api, case, drift):
    item = case.state["resources"][case.meta["listed"][4]]
    if drift == "missing":
        item["reviewed_capture_history"].clear()
    if drift == "ambiguous":
        item["reviewed_capture_history"] *= 2
    if drift == "url":
        case.meta["applicant"][0] += "/second"
        api.PAIRS[case.owner] = api.PAIRS[case.owner]._replace(
            inputs=api.digest(sorted([r, *row] for r, row in case.meta.items())))
    if drift == "prior":
        case.previous[0]["sha256"] = "0"*64
    if drift == "day":
        item["capture_history"].pop()
    if drift == "binding":
        case.pins[1]["population_scope"] = "listed"
    if drift == "role":
        case.state["population_mapping_reviewed"] = False
    if drift == "discovery":
        item["capture_ids"] = []
    with pytest.raises(ValueError):
        api._entries(*case.args)


@pytest.mark.parametrize("problem", ["duplicate", "hidden", "conflict", "wrong"])
def test_visible_anchor_checks(reader, case, problem):
    page = case.meta["listed"]
    html = case.chunks["listed"][0].decode()
    assert reader._label(case.owner, "listed", page, html.encode()) == LABELS["listed"].casefold()
    if problem == "duplicate":
        html *= 2
    if problem == "hidden":
        html = "<div hidden>" + html + "</div>"
    if problem == "conflict":
        html = html.replace("<a ", '<a title="Elenco imprese richiedenti" ', 1)
    if problem == "wrong":
        html = html.replace(LABELS["listed"], LABELS["applicant"])
    assert reader._label(case.owner, "listed", page, html.encode()) is None


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler available on the protected reader")
def test_document_comparison_suppresses_small_cross_role_occurrence_and_detects_layout_drift(api, reader, case):
    output = api._measure(case.owner, case.meta, case.chunks)
    assert output["role_separation"] == "review"
    assert output["listed"]["edition"] == "margin" and output["applicant"]["application_column"] == "checked"
    assert all(v not in json.dumps(output) for v in (*case.blobs, BODY["identifier"], BODY["name"]))
    api.PAIRS[case.owner] = api.PAIRS[case.owner]._replace(grids="0"*64)
    assert api._measure(case.owner, case.meta, case.chunks) == "grid_drift"


def test_invalid_pdf_rejected_before_child(api, case, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("No unbound input may reach child"))
    html, pdf_data = case.chunks["listed"]
    case.chunks["listed"] = html, pdf_data + b"!"
    with pytest.raises(ValueError):
        api._compare(case.owner, case.meta, case.chunks)


def sample(api):
    result = {r: {k: "checked" for k in api._STATES} for r in api.ROLES}
    for r in api.ROLES:
        result[r].update(title="absent", edition="observation_only", multiplicity="distinct", partition="balanced")
    result["listed"]["application_column"] = "inside"
    result["role_separation"] = "disjoint"
    return result


@pytest.mark.parametrize("failure", ["wrong_value", "new_field", "bad_manifest", "exception", "missing", None])
def test_sanitized_readback(api, case, monkeypatch, capsys, failure):
    from white_list_archive.acquisition import auto_transform
    calls = []

    def read(store, entry):
        assert store is None
        url = entry["url"]
        calls.append(url)
        print(BODY["name"])
        logging.error(BODY["name"])
        if failure == "exception":
            raise RuntimeError(BODY["identifier"])
        item = entry["state"]
        manifest = dict(item, resource_url=url, resolved_url=url)
        if failure == "bad_manifest":
            manifest["source_key"] = "another"
        return manifest, item, case.blobs[url]

    def process(args, **kwargs):
        assert str(args[1]) == "-I" and args[-1] == "messina"
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kwargs["stderr"] == subprocess.DEVNULL
        assert BODY["identifier"] not in str(args) and BODY["name"] not in str(args)
        result = sample(api)
        if failure == "wrong_value":
            result["listed"]["dates"] = BODY["name"]
        if failure == "new_field":
            result["applicant"]["secret"] = BODY["identifier"]
        return SimpleNamespace(stdout=json.dumps(result).encode())

    inputs = {case.owner: api._entries(*case.args)}
    monkeypatch.setattr(api, "frozen_inputs", lambda: {} if failure == "missing" else inputs)
    monkeypatch.setattr(auto_transform, "_verified_capture", read)
    monkeypatch.setattr(subprocess, "run", process)
    result = api.run(None)
    assert api._complete(result) is (failure is None)
    if failure is None:
        assert set(calls) == set(case.blobs) and len(calls) == 3
    if failure == "missing":
        assert not calls
    assert not any(result[k] for k in ("publications", "archive_writes", "approvals", "dates_assigned"))
    assert not any(s in json.dumps(result) for s in (*case.blobs, BODY["identifier"], BODY["name"]))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("bad", ["event", "repository", "job", "marker", "after", "duplicate", "head"])
def test_untrusted_event_cannot_open_store(api, monkeypatch, tmp_path, bad):
    from white_list_archive.storage import evidence
    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=api.REPOSITORY, GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push",
                  GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    event = dict(head_commit=dict(id=head, message="test " + api.MARKER),
                 repository=dict(full_name=api.REPOSITORY), ref="refs/heads/main", after=head)
    if bad == "event":
        values["GITHUB_EVENT_NAME"] = "workflow_run"
    if bad == "repository":
        values["GITHUB_REPOSITORY"] = "other/repository"
    if bad == "job":
        values["GITHUB_JOB"] = "different"
    if bad == "marker":
        event["head_commit"]["message"] += "suffix"
    if bad == "after":
        event["after"] = "c"*40
    if bad == "duplicate":
        event["head_commit"]["message"] += " " + api.MARKER
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: b"0"*40)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("No store here"))
    assert api.main() == 1


def test_unrecognised_header_is_never_filled_from_column_order(reader):
    h, b = cells("messina", "listed")
    for index, field in ((2, "secondary"), (3, "identifier"), (5, "expiry"), (6, "status")):
        doc = reader.Document("messina", "listed")
        changed = (*h[:index], "Colonna nuova", *h[index+1:])
        reader._positions(doc, [row(reader, 1, changed), row(reader, 2, b)], None)
        report = reader.summary(doc, None, "2026-12-18")
        assert report["header"] == "header_" + field and report["partition"] != "balanced"
        if field in {"status", "secondary"}:
            assert len(doc.positions) == 1 and field not in doc.positions[0].columns
            assert report["cells"] == "review"
        else:
            assert not doc.positions


def test_foggia_prior_margin_failure_remains_explicit(reader):
    doc = reader.Document("foggia", "applicant")
    assert reader._edition(doc, "2026-12-22", None) == "margin_not_reconfirmed"


@pytest.mark.parametrize("repeated,other,outcome", [(9, 10, "review"), (10, 9, "review"),
                                                  (10, 10, "sector_repetitions")])
def test_sectoral_group_and_complement_suppressed_together(reader, monkeypatch, repeated, other, outcome):
    # Isolate the disclosure threshold from the separately tested check digit.
    monkeypatch.setattr(reader, "valid_number", lambda token: True)
    doc = reader.Document("catanzaro", "listed")
    header, body = cells("catanzaro", "listed")
    for i in range(repeated + other):
        example = (*body[:3], "*%011d" % i, *body[4:])
        for page, section in enumerate(("I", "II") if i < repeated else ("I",), 1):
            n = page + i*2
            reader._positions(doc, [row(reader, 1, header, n), row(reader, 2, example, n)], section)
    assert reader._unique(doc) == outcome


def test_final_envelope_rejects_artifacts_and_unexpected_actions(api, monkeypatch):
    monkeypatch.setattr(api, "frozen_inputs", lambda: {})
    output = api.run(None)
    assert not api._complete(output)
    for extra in ({"artifact": "untrusted"}, {"archive_writes": 1}, {"dates_assigned": True}):
        with pytest.raises(ValueError):
            api._complete(dict(output, **extra))
    output["results"]["messina"] = BODY["name"]
    with pytest.raises(ValueError):
        api._complete(output)


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler available on the protected reader")
def test_real_isolated_child_only_returns_allowed_states(api, case, monkeypatch):
    # Replace the whole-document pins in the test child with these two synthetic PDFs.
    original = subprocess.run
    scripts = str(Path(api.__file__).resolve().parent)

    def launch(args, **kwargs):
        pin = api.PAIRS[case.owner]
        bootstrap = (
            f"import sys; sys.path[:0] = [{scripts!r}, {str(Path(scripts).parent / 'src')!r}]; "
            f"import fiscal_seven_positions as m; m.PAIRS = {{'messina': m.Pair(*{tuple(pin)!r})}}; "
            "m._child('messina')"
        )
        return original([args[0], args[1], "-c", bootstrap], **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    result = api._compare(case.owner, case.meta, case.chunks)
    assert result["listed"]["partition"] == "balanced"
    assert result["applicant"]["application_column"] == "checked"
    assert not any(v in json.dumps(result) for v in (BODY["name"], BODY["identifier"], *case.blobs))


def test_title_and_calendar_disagreement_have_independent_outcomes(reader):
    doc = reader.Document("messina", "listed")
    header, body = cells("messina", "listed")
    rows = [row(reader, 1, header), row(reader, 2, body)]
    margin = word("Ultimo aggiornamento al 18/12/2026", 30, 25)
    title = word(LABELS["listed"], 15, 25)
    reader._page(doc, rows, [margin, title], [margin])
    result = reader.summary(doc, None, "2026-12-18")
    assert result["title"] == "conflict" and result["edition"] == "margin"


def test_full_omocodia_is_present_in_cell_and_independent_census(reader):
    valid, bad = "XXXXXXLLALLXLLLJ", "XXXXXXLLALLXLLLA"
    assert reader.valid_cf(valid) and not reader.valid_cf(bad)
    assert reader._tokens("DOCUMENTAZIONEXX") == ()
    assert reader._tokens(valid + " " + bad) == (valid, bad)
    doc = reader.Document("messina", "applicant")
    header, body = cells("messina", "applicant")
    _, ps = reader._positions(doc, [row(reader, 1, header), row(reader, 2, (*body[:3], valid, body[4]))], None)
    assert ps[0].formal and ps[0].identifiers == (valid,)
    assert reader._page_tokens([word(valid, 130, 355)], ps)
    assert not reader._page_tokens([word(bad, 130, 355)], ps)
