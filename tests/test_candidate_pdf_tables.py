"""Synthetic predecessor layouts. No real identifiers, capture bytes or source rows."""
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_candidate_extract import _store, SHA_CODE
from white_list_archive.acquisition import candidate_extract as pipeline
from white_list_archive.parsers import candidate_pdf_tables as pdf
from white_list_archive.publishing import public_national_registry as registry


def source(key):
    cfg, = [s for s in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
            if s["source_key"] == key]
    return dict(cfg, reference_date="")


def example(shape):
    width, name, ident, main, expiry = shape
    header, row = [""]*width, [""]*width
    header[name], header[ident] = "Ragione sociale", "Codice Fiscale / Partita IVA"
    header[main] = "Data iscrizione" if expiry is not None else "Data presentazione istanza"
    row[name], row[ident], row[main] = "Fictional example", "00000000000", "12/12/2026"
    if expiry is not None:
        row[expiry], header[expiry] = "12/12/2027", "Data scadenza"
    return header, row


def page(*tables):
    return SimpleNamespace(width=650, height=800, extract_tables=lambda:list(tables), close=lambda:None)


@pytest.mark.parametrize("key,shape", [(k,s) for k,v in pdf.LAYOUTS.items() for s in v])
def test_closed_layout_and_literal_positions(key, shape):
    cfg = source(key)
    assert pdf.matches(cfg)
    head, row = example(shape)
    result = pdf._read([page([head, row, row])], cfg)
    assert len(result.records) == 2  # No collapsing across sections.
    assert result.diagnostics["physical_rows"] == 3
    assert not result.diagnostics["publication_approved"] and not result.diagnostics["edition_verified"]
    for i, record in enumerate(result.records, 2):
        assert record["source_fields"]["physical_position"] == [1, 1, i]
        assert record["source_status"] == "other_or_unknown"
        assert not record["identifiers"] and not record["reference_date"]
        assert not record["application_date"] and not record["observed_listing_date"]
    assert pipeline._parser_revision(result, pdf.NAME) == pdf.NAME+"@2"
    for field in ("population_scope", "authority_key", "parser", "source_key", "register_key"):
        assert not pdf.matches(dict(cfg, **{field:"different"}))


def test_incomplete_rows_are_held_without_losing_positions_or_repairing_other_rows():
    cfg = source("catanzaro-listed")
    head, row = example(pdf.LAYOUTS[cfg["source_key"]][0])
    row[3] = "* 00000000000"
    bad = [row[:3] + [v] + row[4:] for v in ("", "123", "FICTITIOUS000000", "00000000000 11111111111")]
    bad += [row[:4]+[v]+row[5:] for v in ("31/02/2026", "01/01/2029")]
    batch = pdf._read([page([head, *bad, row, [], ["drift"], row], [row]), page()], cfg)
    assert batch.records[0]["identifier_field_raw"] == "* 00000000000"
    assert batch.records[0]["source_fields"]["physical_position"] == [1,1,8]
    d = batch.diagnostics
    assert len(batch.records) == d["tableless_pages"] == d["blank"] == 1
    assert len(d["held_positions"]) == 9
    assert d["physical_rows"] == d["headers"]+d["blank"]+len(batch.records)+len(d["held_positions"])
    assert "incomplete_physical_coverage" in d["candidate_quality_flags"]


@pytest.mark.parametrize("case", ["missing", "ambiguous", "other_role", "shifted", "outside", "empty", "limit"])
def test_no_guessing_from_shape_alone(case):
    cfg = source("laquila-listed")
    head, row = example(pdf.LAYOUTS[cfg["source_key"]][0])
    if case == "missing":
        head = []
    elif case == "ambiguous":
        head[3] = "column 4"
    elif case == "other_role":
        head[5] = "Presentazione istanza"
    elif case == "shifted":
        head[0],head[1] = head[1],head[0]
    elif case == "outside":
        row.append("outside")
    elif case == "empty":
        row = [""]*8
    pages = [page([head,row])]*(151 if case == "limit" else 1)
    with pytest.raises(ValueError):
        pdf._read(pages,cfg)


def test_no_public_parser_or_edition_and_exact_reuse(monkeypatch, tmp_path):
    cfg = source("lucca-listed")
    head,row = example(pdf.LAYOUTS[cfg["source_key"]][0])
    raw = b"%PDF-1.6 test"
    digest = sha256(raw).hexdigest()
    data = {"source_key":"lucca-robot-discovery","capture_id":"fake", "sha256":digest,"byte_size":len(raw)}
    job = dict(config=cfg,authority_key="lucca",url="https://example.test/one.pdf",capture=data)
    calls = []
    def verify(*args):
        calls.append(True)
        return data, {}, raw
    monkeypatch.setattr(pipeline, "_verified_capture", verify)
    monkeypatch.setattr(pdf.pdfplumber, "open", lambda p:nullcontext(SimpleNamespace(pages=[page([head,row,row[:-1]])])))
    store = _store()
    first = pipeline.extract_one(job, store=store, code_revision=SHA_CODE)
    other = pipeline.extract_one(job, store=store, code_revision=SHA_CODE)
    assert len(calls) == 1 and store.client.writes == 1
    assert first["held_grid_rows"] == first["records"] == 1
    assert first["private_readback"] and not first["publication_approved"]
    assert other["status"] == "reused_candidate_extraction" and "held_grid_rows" not in other
    assert "Fictional" not in json.dumps([first,other])
    payload = json.loads(next(iter(store.client.objects.values())))
    assert payload["identity"]["parser_hypothesis"] == pdf.NAME
    assert payload["records"][0]["source_key"] == data["source_key"]
    assert payload["identity"]["source_reference_date"] is None
    path = tmp_path/"doc.pdf"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        pdf.parse(path, dict(cfg,sha256="0"*64))
    with pytest.raises(ValueError):
        pdf.parse(path, dict(cfg,sha256=digest,reference_date="2026-01-01"))
    with pytest.raises(KeyError):
        registry._parse_source(path,dict(cfg,parser=pdf.NAME))


@pytest.mark.parametrize("role", ["listed", "applicants"])
def test_crotone_months_do_not_inherit_historical_date_repairs(role):
    key = "crotone-" + role
    cfg = source(key)
    layout, = pdf.LAYOUTS[key]
    header, row = example(layout)
    primary, expiry = layout[3:]
    row[primary] = "1° Agosto 2025"
    if expiry is not None:
        row[expiry] = "23 settembre 2026"
    body = [header, row]
    for bad in ("31 febbraio 2026", "23 giungo 2025", "23 settembre 2026 Richiesta rinnovo"):
        other = row.copy()
        other[primary] = bad
        body.append(other)
    batch = pdf._read([page(body)], cfg)
    assert len(batch.records) == 1 and len(batch.diagnostics["held_positions"]) == 3
    assert batch.records[0]["source_fields"]["primary_date_raw"] == row[primary]
    assert pdf._calendar("1° agosto 2025", "foggia") is None


def test_valid_alphanumeric_is_literal_private_evidence_only():
    cfg = source("torino-listed")
    head, row = example(pdf.LAYOUTS["torino-listed"][0])
    row[3] = "RSSMRA85T10A562S"
    invalid = row.copy()
    invalid[3] = "RSSMRA85T10A562Z"
    result = pdf._read([page([head, invalid, row])], cfg)
    record, = result.records
    assert record["identifier_field_raw"] == row[3] and not record["identifiers"]
    assert record["source_status"] == "other_or_unknown"
    assert result.diagnostics["held_positions"] == [([1, 1, 2], "identity")]
    assert not pdf.matches(dict(source("pisa-listed"), register_key="pisa-ordinary"))


def test_explicit_header_recovery_is_local_and_role_bound():
    cfg = source("bari-listed")
    assert pdf.eligible_header_review(cfg)
    assert not pdf.eligible_header_review(dict(cfg, register_key="bari-special"))
    assert not pdf.eligible_header_review(dict(cfg, population_scope="listed_and_applicant"))
    assert not pdf.eligible_header_review(source("lucca-listed"))
    head, row = example((6, 2, 1, 0, 4))
    assert pdf.explicit_header(head, "applicant") is None
    assert pdf.explicit_header(head + ["Partita IVA"], "listed") is None
    assert pdf.explicit_header(head + ["Denominazione"], "listed") is None
    result = pdf._read([page([head, row], [row]), page([row])], cfg, by_header=True)
    record, = result.records
    assert record["source_fields"]["physical_position"] == [1, 1, 2]
    assert record["source_status"] == "other_or_unknown"
    assert len(result.diagnostics["held_positions"]) == 2
    assert "explicit_header_review" in result.diagnostics["candidate_quality_flags"]


def test_recovery_after_predecessor_refusal_keeps_private_provenance(monkeypatch):
    cfg = source("bari-applicants")
    head, row = example((5, 0, 3, 4, None))
    raw = b"%PDF-1.6 test"
    data = dict(source_key="bari-robot-discovery", capture_id="fake",
                sha256=sha256(raw).hexdigest(), byte_size=len(raw))
    job = dict(config=cfg, authority_key="bari", url="https://example.test/one.pdf", capture=data)
    monkeypatch.setattr(pipeline, "_verified_capture", lambda *_: (data, {}, raw))
    def refuse(*args):
        raise ValueError("unapproved successor")
    monkeypatch.setattr(registry, "_parse_source", refuse)
    monkeypatch.setattr(pdf.pdfplumber, "open", lambda p: nullcontext(SimpleNamespace(pages=[page([head,row])])))
    store = _store()
    outcome = pipeline.extract_one(job, store=store, code_revision=SHA_CODE)
    assert outcome["records"] == 1 and not outcome["publication_approved"]
    assert "explicit_header_review" in outcome["qa_flags"]
    packet = json.loads(next(iter(store.client.objects.values())))
    assert packet["identity"]["parser_hypothesis"] == cfg["parser"]
    assert packet["parser_revision"] == pdf.NAME + "@3"
    assert packet["records"][0]["source_key"] == data["source_key"]


def test_continuation_needs_a_prior_header_and_three_distinct_checked_rows():
    cfg = source("crotone-listed")
    head, row = example(pdf.LAYOUTS["crotone-listed"][0])
    rows = []
    for value in ("12345678903", "12345678911", "12345678929"):
        item = row.copy()
        item[1] = value
        rows.append(item)
    first = page([head, row])
    result = pdf._read([first, page(rows)], cfg)
    assert len(result.records) == 4
    assert result.records[-1]["source_fields"]["physical_position"] == [2, 1, 3]
    assert len(pdf._read([first, page([rows[0]] * 3)], cfg).records) == 1
    assert len(pdf._read([first, page(), page(rows)], cfg).records) == 1
    with pytest.raises(ValueError):
        pdf._read([page(rows)], cfg)


def test_literal_cell_requires_one_complete_checked_token():
    from white_list_archive.parsers.successor_candidates import checked_cell
    assert checked_cell("P. IVA: 12345 678903") == "12345678903"
    for other in ("12345 678904", "1234567890", "12345678903 / 12345678911", "prefix 12345678903"):
        assert not checked_cell(other)


def test_missing_expiry_needs_checksum_and_does_not_assign_dates():
    cfg = source("brindisi-listed")
    head, row = example(pdf.LAYOUTS["brindisi-listed"][0])
    row[3], row[5] = "12345678903", ""
    other = row.copy()
    other[3] = "12345678904"
    batch = pdf._read([page([head, row, other])], cfg)
    record, = batch.records
    assert record["source_fields"]["partial_calendar"]
    assert not record["observed_listing_date"] and not record["observed_expiry_date"]
    assert len(batch.diagnostics["held_positions"]) == 1


def test_belluno_checks_header_before_using_full_row():
    from white_list_archive.parsers import belluno_combined as belluno
    from white_list_archive.parsers.successor_candidates import page_rows
    row = ["Example", "Office", "", "01/01/2026", "01/01/2027", "I", "", ""]
    head = list(belluno._HEADER)
    assert len(list(page_rows(page([head, row]), "belluno"))[-1][2]) == 8
    head[0] = "Unknown"
    assert list(page_rows(page([head, row]), "belluno"))[-1][2] == [""]


def test_annotated_expiry_is_literal_and_never_a_status():
    cfg = source("crotone-listed")
    head, row = example(pdf.LAYOUTS["crotone-listed"][0])
    row[1] = "12345678903"
    row[4] = "23 settembre 2027 Richiesta rinnovo"
    malformed = row.copy()
    malformed[4] = "23 giungo 2027 Richiesta rinnovo"
    second = row.copy()
    second[4] += " 12/12/2028"
    batch = pdf._read([page([head, row, malformed, second])], cfg)
    record, = batch.records
    assert record["source_fields"]["expiry_raw"] == row[4]
    assert record["source_status"] == "other_or_unknown"
    assert not record["observed_expiry_date"]
    assert len(batch.diagnostics["held_positions"]) == 2


def test_sector_table_needs_its_own_three_checked_rows():
    cfg = source("crotone-listed")
    head, row = example(pdf.LAYOUTS["crotone-listed"][0])
    rows = [[r[0], code, *r[2:]] for r, code in zip([row]*3, ("12345678903", "12345678911", "12345678929"))]
    batch = pdf._read([page([head, row], rows, rows[:2])], cfg)
    assert len(batch.records) == 4
    assert len(batch.diagnostics["held_positions"]) == 2


def test_reconcile_equal_totals_with_multiplicity_and_moves():
    def sample(names, digest):
        return pipeline._comparison_sample(dict(
            identity=dict(source_series_hypothesis="bari-listed", document_sha256=digest * 64),
            diagnostics={"held_positions": []},
            records=[dict(name=n, identifier_field_raw="fixture", source_fields={"physical_position": [1, i]})
                     for i, n in enumerate(names)]))
    report = pipeline._comparison_totals(sample("AAB", "a"), sample("ABA", "b"))
    assert report["common"] == 3 and report["same_position"] == 1
    assert not report["same_bytes"] and "fixture" not in json.dumps(report)
    delta = pipeline._comparison_totals(sample("AAB", "a"), sample("ABB", "b"))
    assert delta["common"] == 2 and delta["first_only"] == delta["second_only"] == 1
