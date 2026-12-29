"""Synthetic #1043 tables and feeds. No archive, identifiers or originals needed."""
from copy import deepcopy
from dataclasses import replace
import json
import logging
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from test_fiscal_seven_positions import BODY, api, case, cells, pdf, row, word


@pytest.fixture
def witness(api):
    import fiscal_seven_cells
    return fiscal_seven_cells


def _swap(seq, index, value):
    values = list(seq)
    values[index] = value
    return tuple(values)


def _words(rows):
    return [word(v, (r.bounds[1] + r.bounds[3]) / 2, 15 + i*110)
            for r in rows for i, v in enumerate(r.cells) if v]


def _observe(module, rows, *, first=None, second=None, third=None, owner="messina", role="applicant"):
    rd = module.prior
    doc = rd.Document(owner, role)
    first, second, third = (items if items is not None else _words(rows) for items in (first, second, third))
    rd._page(doc, rows, first, second)
    baseline = deepcopy(doc)
    recorder = module._Findings()
    recorder.observe(doc, rows, SimpleNamespace(page_number=1, bbox=(0, 0, 1100, 400)), first, second, third)
    assert doc == baseline and doc.close() == baseline.close()
    old = rd.summary(doc, None, "")
    details = recorder.result()
    assert not any(v in json.dumps(details) for v in (BODY["name"], BODY["identifier"], BODY["office"]))
    return old, details


def _grid(module, owner="messina", role="applicant"):
    header, body = cells(owner, role)
    return [row(module.prior, 1, header), row(module.prior, 2, body)]


requires_poppler = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler on protected runners")


@requires_poppler
@pytest.mark.parametrize("owner", ["messina", "foggia", "catanzaro"])
def test_real_three_way_reading_once_per_page(api, witness, owner, monkeypatch):
    mupdf = pytest.importorskip("pymupdf")
    reader = witness.prior
    chunks = {role: (b"", pdf(owner, role)) for role in api.ROLES}
    monkeypatch.setattr(reader, "_label", lambda *args: None)
    plain = reader.compare(owner, "", dict.fromkeys(api.ROLES), chunks)
    calls = []
    for obj, name in ((reader, "_poppler"), (reader, "_rows"), (mupdf, "open")):
        original = getattr(obj, name)
        def counted(*args, original=original, name=name, **kwargs):
            calls.append(name)
            return original(*args, **kwargs)
        monkeypatch.setattr(obj, name, counted)
    with witness.Observer(owner, chunks) as monitor:
        replay = reader.compare(owner, "", dict.fromkeys(api.ROLES), chunks, observer=monitor)
        assert monitor.report(*replay) is None
    assert plain == replay
    assert calls.count("_poppler") == calls.count("_rows") == 2
    assert calls.count("open") == len(witness.TARGETS[owner])
    assert all(d.is_closed for d in monitor.docs.values())
    result = monitor.report(*replay)
    assert result.keys() == witness.TARGETS[owner]
    for fields in result.values():
        assert fields["basis"] == "positions" and fields["coverage"] == "enumerated"
        assert fields["geometry"] == "bounded" and fields["transcripts"] == "literal"
        assert all(fields[k] == "literal" for k in ("third_name", "third_office", "third_identifier", "third_other"))
        assert fields["miner_census"] == fields["poppler_census"] == fields["third_census"] == "checked"
    layouts = deepcopy(replay[0])
    layouts["applicant"][0].append(3)
    assert monitor.report(layouts, replay[1]) is None


@pytest.mark.parametrize("heading,body,expected", [
    ("", "", "neither"), ("Esame", "", "heading"), ("", "A", "body"), ("Esame", "A", "both"),
])
def test_untyped_foggia_columns_are_not_reader_disagreements(witness, heading, body, expected):
    rows = _grid(witness, "foggia", "listed")
    for n, value in enumerate((heading, body)):
        fields = _swap(rows[n].cells, 6, value)
        rows[n] = replace(rows[n], cells=fields, second=fields)
    old, info = _observe(witness, rows, owner="foggia", role="listed")
    assert old["header"] == "header_status" and old["identity"] == "checked"
    assert (old["cells"] == "checked") == (expected == "neither")
    assert info["untyped"] == expected and info["readback"] == "checked"
    assert info["third_other"] == "literal"


@pytest.mark.parametrize("caption,expected", [
    ("Data di richiesta", "date_caption"), ("Data d'inoltro generica", "four_columns"),
    ("Data dell'istanza", "date_caption"), ("Data di invio della domanda", "date_caption"),
    ("Data rilascio", "four_columns"), ("", "four_columns"), ("Data di richiesta extra", "four_columns"),
])
def test_unread_application_probe_has_its_own_scope_and_no_dates(witness, caption, expected):
    rows = _grid(witness, "catanzaro")
    title = _swap(rows[0].cells, 4, caption)
    rows[0] = replace(rows[0], cells=title, second=title)
    old, data = _observe(witness, rows, owner="catanzaro")
    assert old["header"] == "header_application" and old["partition"] == "unread"
    assert old["identity"] == old["dates"] == old["cells"] == "review"
    assert data["basis"] == expected and data["coverage"] == "enumerated"
    assert data["name"] == data["identifier"] == data["readback"] == "unread"
    assert data["third_name"] == data["third_identifier"] == "literal"
    assert "dates" not in data and BODY["application"] not in json.dumps(data)


@pytest.mark.parametrize("failure", ["identifier", "same_heading", "disagree", "table", "invalidated", "marker",
                                      "geometry", "date_value", "identifier_value"])
def test_probe_never_carries_or_invents_a_title(witness, failure):
    rows = _grid(witness, "catanzaro")
    title = _swap(rows[0].cells, 4, "Data di richiesta")
    if failure == "identifier":
        title = _swap(title, 2, "Dato")
    elif failure == "same_heading":
        title = _swap(title, 4, title[2])
    elif failure == "date_value":
        title = _swap(title, 4, BODY["application"])
    elif failure == "identifier_value":
        title = _swap(title, 4, BODY["identifier"])
    rows[0] = replace(rows[0], cells=title, second=title)
    if failure == "disagree":
        rows[0] = replace(rows[0], second=_swap(title, 4, "Altro"))
    if failure == "geometry":
        rows[0] = replace(rows[0], boxes=_swap(rows[0].boxes, 1, None))
    if failure == "table":
        rows[1] = replace(rows[1], locator=(1, 2, 2))
    if failure == "marker":
        rows[1] = row(witness.prior, 2, ("", "", "*", "", ""))
    if failure == "invalidated":
        rows = [rows[0], row(witness.prior, 2, _swap(title, 2, "Altro")), row(witness.prior, 3, rows[1].cells)]
    _, fields = _observe(witness, rows, owner="catanzaro")
    assert fields["basis"] == fields["third_name"] == fields["third_census"] == "unread"


@pytest.mark.parametrize("field,i", [("name", 0), ("office", 1), ("identifier", 3)])
@pytest.mark.parametrize("mode,expected", [
    ("first", "first_only"), ("second", "second_only"), ("third", "third_differs"),
    ("distinct", "all_differ"), ("spaces", "spacing"), ("blank", "blank"),
])
def test_transcripts_distinguish_direction_without_a_vote(witness, field, i, mode, expected):
    rows = _grid(witness)
    original = rows[1].cells[i]
    second = original if mode in {"third", "spaces", "blank"} else "TEST"
    rows[1] = replace(rows[1], second=_swap(rows[1].second, i, second))
    third = {"first": original, "second": second, "third": "TEST", "distinct": "ALT",
             "spaces": "  " + original, "blank": ""}[mode]
    words = _words(rows)
    next(w for w in words if w["text"] == original)["text"] = third
    old, info = _observe(witness, rows, third=words)
    assert info["third_" + field] == expected
    assert info[field] == ("checked" if original == second else "text")
    assert (old["identity"] == "checked") == (original == second)
    assert info["readback"] == ("checked" if original == second else "text")


def test_missing_identity_value_and_token_boundaries_despite_agreeing_cells(witness):
    rows = _grid(witness, "catanzaro", "listed")
    first = _swap(rows[1].cells, 1, "")
    second = _swap(first, 3, first[3][:6] + " " + first[3][6:])
    rows[1] = replace(rows[1], cells=first, second=second)
    old, data = _observe(witness, rows, owner="catanzaro", role="listed")
    assert old["cells"] == "checked" and old["identity"] == "review"
    assert data["readback"] == "checked" and data["office"] == data["third_office"] == "blank"
    assert data["identifier"] == data["third_identifier"] == "tokens"


@pytest.mark.parametrize("cause", ["bounds", "overlap", "crossing", "heading", "shift", "shared"])
def test_ambiguous_coordinates_do_not_help_text_consensus(witness, cause):
    rows = _grid(witness)
    words = _words(rows)
    if cause in {"bounds", "shift", "shared"}:
        box = {"bounds": None, "shift": (15, 120, 120, 140), "shared": (10, 120, 120, 160)}[cause]
        rows[1] = replace(rows[1], boxes=_swap(rows[1].boxes, 0, box))
    if cause == "overlap":
        rows.append(row(witness.prior, 2, ("", ""), table=2))
    if cause == "crossing":
        next(w for w in words if w["text"] == BODY["name"])["x1"] = 121
    if cause == "heading":
        words[0]["text"] = "Dicitura"
    old, info = _observe(witness, rows, third=words)
    assert info["third_name"] == ("bounds" if cause in {"shift", "shared"} else cause)
    assert (old["cells"] == "review") == (cause == "bounds")
    assert info["third_identifier"] == "literal"
    if cause == "bounds":
        assert info["name"] == info["readback"] == "bounds"


@pytest.mark.parametrize("scenario,expected", [
    ("same", "checked"), ("omocodia", "checked"), ("duplicate", "multiplicity"),
    ("outside", "outside"), ("overlap", "overlap"), ("swapped", "locator"),
])
def test_token_census_keeps_all_occurrences_at_their_locator(witness, scenario, expected):
    rd = witness.prior
    rows = _grid(witness)
    first = "XXXXXXLLALLXLLLJ" if scenario == "omocodia" else BODY["identifier"]
    second = "12345678901"
    rows[1] = row(rd, 2, _swap(rows[1].cells, 3, first))
    rows.append(row(rd, 3, _swap(rows[1].cells, 3, second)))
    words = [word(first, 130, 350), word(second, 150, 350)]
    if scenario == "duplicate":
        words.append(words[0])
    if scenario == "outside":
        words[0]["x0"] = words[0]["x1"] = 50
    if scenario == "overlap":
        rows[1] = replace(rows[1], boxes=_swap(rows[1].boxes, 3, (340, 120, 450, 160)))
    if scenario == "swapped":
        words[0]["text"], words[1]["text"] = second, first
    _, subjects = rd._positions(rd.Document("messina", "applicant"), rows, None)
    assert witness._census(words, subjects) == expected
    assert rd._page_tokens(words, subjects) is (expected == "checked")


@requires_poppler
def test_catanzaro_unread_real_pdf_three_readers_without_promotion(api, witness):
    pytest.importorskip("pymupdf")
    owner = "catanzaro"
    reader = witness.prior
    original = b"Presentazione istanza"
    title = b"Data di richiesta".ljust(len(original))
    chunks = {r: (b"", pdf(owner, r).replace(original, title)) for r in api.ROLES}
    with witness.Observer(owner, chunks) as monitor:
        docs = {r: reader.extract(owner, r, chunk[1], observer=monitor) for r, chunk in chunks.items()}
        old = {r: reader.summary(doc, None, "") for r, doc in docs.items()}
    new = monitor.report({r: doc.close() for r, doc in docs.items()}, old)
    assert not docs["applicant"].positions and old["applicant"]["partition"] == "unread"
    assert new["applicant"]["basis"] == "date_caption" and new["applicant"]["third_identifier"] == "literal"
    assert new["applicant"]["third_census"] == "checked"
    assert old["applicant"]["identity"] == old["applicant"]["dates"] == "review"


@requires_poppler
@pytest.mark.parametrize("issue", ["reader", "geometry", "extra_page", "failed_close", "duplicate", "omitted"])
def test_witness_failure_never_changes_previous_report(api, case, witness, monkeypatch, issue, capsys):
    pytest.importorskip("pymupdf")
    primary = api._measure(case.owner, case.meta, case.chunks)
    def invalid(*_):
        raise ValueError(BODY["identifier"])
    if issue in {"reader", "geometry", "extra_page", "failed_close"}:
        import pymupdf
        if issue == "reader":
            monkeypatch.setattr(witness, "_third", invalid)
        if issue == "geometry":
            monkeypatch.setattr(pymupdf.Page, "rotation", property(lambda _: 90))
        if issue == "extra_page":
            monkeypatch.setattr(pymupdf.Document, "__len__", lambda _: 2)
        if issue == "failed_close":
            close = pymupdf.Document.close
            def fail_close(doc):
                close(doc)
                raise ValueError(BODY["name"])
            monkeypatch.setattr(pymupdf.Document, "close", fail_close)
    else:
        original = witness.Observer.__call__
        def observed(self, *args):
            if issue == "duplicate":
                original(self, *args)
                original(self, *args)
        monkeypatch.setattr(witness.Observer, "__call__", observed)
    again, extra = api._measure(case.owner, case.meta, case.chunks, cells=True)
    assert again == primary and extra is None
    assert BODY["identifier"] not in json.dumps(again)
    assert capsys.readouterr() == ("", "")


@requires_poppler
def test_actual_isolated_reader_unchanged_inputs_and_sanitized_envelope(api, case, witness, monkeypatch):
    pytest.importorskip("pymupdf")
    plain = api._measure(case.owner, case.meta, case.chunks)
    original = subprocess.run
    scripts = str(Path(api.__file__).resolve().parent)

    def launch(args, **kwargs):
        assert args[1] == "-I" and args[-2:] == ["--read-cells", "messina"]
        assert kwargs["env"] == api.SAFE_ENV and kwargs["stderr"] == subprocess.DEVNULL
        assert kwargs["timeout"] == 215
        assert all(v not in str(args) for v in (BODY["name"], BODY["identifier"], *case.blobs))
        pin = api.PAIRS[case.owner]
        bootstrap = (
            f"import sys; sys.path[:0] = [{scripts!r}, {str(Path(scripts).parent / 'src')!r}]; "
            f"import fiscal_seven_positions as m; m.PAIRS = {{'messina': m.Pair(*{tuple(pin)!r})}}; "
            "m._child('messina', cells=True)"
        )
        return original([args[0], args[1], "-c", bootstrap], **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    primary, extra = api._compare(case.owner, case.meta, case.chunks, cells=True)
    assert primary == plain and extra["applicant"]["third_office"] == "literal"
    assert all(v not in json.dumps(extra) for v in (BODY["name"], BODY["identifier"], *case.blobs))


@pytest.fixture
def baseline(witness, api, case, monkeypatch):
    from test_fiscal_seven_positions import sample

    prior = sample(api)
    old, info = _observe(witness, _grid(witness))
    prior["applicant"] = old
    monkeypatch.setattr(witness, "TARGETS", {"messina": {"applicant"}})
    monkeypatch.setattr(api, "frozen_inputs", lambda: {case.owner: api._entries(*case.args)})
    calls = []
    def fetch(store, entry):
        calls.append(entry["url"])
        return case.blobs[entry["url"]]
    monkeypatch.setattr(api, "_read", fetch)
    example = {"applicant": info}
    def child(*_, cells=False):
        return (prior, example) if cells else prior
    monkeypatch.setattr(api, "_compare", child)
    report = api.run(None)
    assert api._complete(report)
    monkeypatch.setattr(witness, "PIN", api.digest(report))
    calls.clear()
    return SimpleNamespace(primary=report, detail=example, prior=prior, calls=calls)


def test_archive_is_read_once_with_same_report(api, baseline, case, witness):
    prior, proof = api.run(None, cells=True)
    assert prior == baseline.primary and witness.encode(prior, proof)
    assert len(baseline.calls) == len(case.blobs) == 3 and set(baseline.calls) == set(case.blobs)
    assert proof["results"] == {case.owner: baseline.detail}
    assert all(type(proof[k]) is int and not proof[k] for k in (
        "dates_assigned", "approvals", "publications", "archive_writes", "quarantine_changes"))
    assert not any(v in json.dumps(proof) for v in (*case.blobs, BODY["identifier"], BODY["name"]))


@pytest.mark.parametrize("issue", ["control", "dates", "header", "edition", "scope", "state_revision",
                                   "role_separation", "new", "missing", "action", "type"])
def test_digest_binds_complete_previous_report_including_control(api, witness, baseline, issue):
    primary, extra = api.run(None, cells=True)
    assert witness.encode(primary, extra)
    doc = primary["results"]["messina"]
    if issue == "control":
        doc["listed"]["formal"] = "review"
    elif issue in {"dates", "header", "edition"}:
        doc["applicant"][issue] = {"edition": "different_day", "dates": "checked", "header": "review"}[issue]
    elif issue in {"scope", "state_revision"}:
        primary[issue] += "x"
    elif issue == "role_separation":
        doc["role_separation"] = "overlap"
    elif issue == "new":
        primary["new"] = "x"
    elif issue == "missing":
        del primary["quarantine_changes"]
    elif issue == "action":
        primary["publications"] = 1
    else:
        primary["archive_writes"] = False
    assert witness.supplement(primary, extra["results"]) is None
    assert witness.encode(primary, extra) is None


@pytest.mark.parametrize("issue", ["extra", "text", "raw", "missing", "wrong_role", "wrong_owner", "type",
                                   "primary", "basis", "third", "census", "action", "scope", "artifact"])
def test_supplement_whitelist_rechecked_before_emission(api, baseline, witness, issue):
    primary, extra = api.run(None, cells=True)
    doc = extra["results"]["messina"]
    data = doc["applicant"]
    if issue == "extra":
        data["coordinates"] = [5, 6]
    elif issue == "text":
        data["third_name"] = BODY["name"]
    elif issue == "raw":
        data["third_identifier"] = BODY["identifier"]
    elif issue == "missing":
        del data["third_identifier"]
    elif issue == "wrong_role":
        doc["listed"] = doc.pop("applicant")
    elif issue == "wrong_owner":
        extra["results"]["genova"] = doc
    elif issue == "type":
        data["third_identifier"] = ["literal"]
    elif issue == "primary":
        data["identifier"] = "blank"
    elif issue == "basis":
        data["basis"] = "date_caption"
    elif issue == "third":
        data["third_office"] = "unread"
    elif issue == "census":
        data["miner_census"] = "outside"
    elif issue == "action":
        extra["approvals"] = False
    elif issue == "scope":
        extra["scope"] = "other"
    else:
        extra["artifact"] = BODY["name"]
    assert witness.encode(primary, extra) is None


@pytest.mark.parametrize("failure", ["grid_drift", "no_reader", "spoof", "missing", "receipt"])
def test_hold_preserves_prior_but_blocks_supplement(api, baseline, witness, monkeypatch, failure):
    def child(*args, **kwargs):
        if failure == "grid_drift":
            return "grid_drift"
        if failure == "no_reader":
            return baseline.prior, None
        return baseline.prior, {"applicant": BODY["identifier"]}
    monkeypatch.setattr(api, "_compare", child)
    if failure == "missing":
        monkeypatch.setattr(api, "frozen_inputs", lambda: {})
    if failure == "receipt":
        monkeypatch.setattr(api, "_read", lambda *args: b"bad")
    out, new = api.run(None, cells=True)
    assert new is None
    assert api._complete(out) == (failure in {"spoof", "no_reader"})
    assert BODY["identifier"] not in json.dumps(out)


@pytest.mark.parametrize("mode", ["standard", "cells", "wrong_marker", "duplicate", "mixed", "suffix",
                                  "other_repo", "not_push", "wrong_head", "missing", "leak", "drift"])
def test_protected_entrypoint(api, baseline, witness, monkeypatch, tmp_path, capsys, mode):
    from white_list_archive.storage import evidence

    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=api.REPOSITORY, GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push",
                  GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    if mode == "not_push":
        values["GITHUB_EVENT_NAME"] = "workflow_run"
    message = api.MARKER if mode in {"standard", "wrong_marker"} else api.CELL_MARKER
    if mode == "duplicate":
        message += " " + api.CELL_MARKER
    if mode == "mixed":
        message += " " + api.MARKER
    if mode == "suffix":
        message += "x"
    event = dict(head_commit=dict(id=head, message=message), ref="refs/heads/main", after=head,
                 repository=dict(full_name="another" if mode == "other_repo" else api.REPOSITORY))
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    monkeypatch.setattr(subprocess, "check_output",
                        lambda *args, **kwargs: ("d"*40 if mode == "wrong_head" else head).encode())
    opened = []
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: opened.append(1))
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(evidence, "client_for", lambda *_: None)
    if mode == "missing":
        monkeypatch.setattr(api, "frozen_inputs", lambda: {})
    if mode == "leak":
        baseline.detail["applicant"]["third_name"] = BODY["name"]
    if mode == "drift":
        monkeypatch.setattr(witness, "PIN", "0" * 64)
    before = logging.root.manager.disable
    result = api.main(cells=mode != "standard")
    output, err = capsys.readouterr()
    assert result == int(mode not in {"standard", "cells"})
    assert logging.root.manager.disable == before and not err
    assert not any(v in output for v in (BODY["name"], BODY["office"], BODY["identifier"]))
    if mode not in {"standard", "cells", "leak", "missing", "drift"}:
        assert not opened and not output
        return
    assert opened == [1]
    lines = output.splitlines()
    assert lines[0].startswith("seven_positions_review ")
    if mode != "missing":
        assert json.loads(lines[0].split(" ", 1)[1]) == baseline.primary
    if mode == "standard":
        assert len(lines) == 1
    elif mode == "cells":
        assert len(lines) == 2 and lines[1].startswith("seven_cells_review {")
    else:
        assert lines[1] == "seven_cells_review unavailable"


@pytest.mark.parametrize("marker,coverage", [("*", "enumerated"), ("**", "partial"), ("test", "partial")])
def test_probe_discriminates_marker_without_relabelling_the_ledger(witness, marker, coverage):
    rows = _grid(witness, "catanzaro")
    title = _swap(rows[0].cells, 4, "Data di richiesta")
    rows[0] = replace(rows[0], cells=title, second=title)
    rows.append(row(witness.prior, 3, ("", "", marker, "", "")))
    old, info = _observe(witness, rows, owner="catanzaro")
    assert old["partition"] == "unread"
    assert info["coverage"] == coverage and info["basis"] == "date_caption"


@pytest.mark.parametrize("failure", ["text", "raw", "unknown", "malformed", "oversize", "grid"])
def test_child_boundary_refuses_untrusted_supplement(api, case, witness, monkeypatch, failure):
    from test_fiscal_seven_positions import sample

    prior = sample(api)
    old, info = _observe(witness, _grid(witness))
    prior["applicant"] = old
    if failure == "text":
        info["third_name"] = BODY["name"]
    elif failure == "raw":
        info["third_office"] = {"x": BODY["identifier"]}
    elif failure == "unknown":
        info["new"] = ["unsupported"]
    stdout = json.dumps([prior, {"applicant": info}]).encode()
    if failure == "malformed":
        stdout = json.dumps(prior).encode()
    if failure == "oversize":
        stdout += b" " * 4097
    if failure == "grid":
        stdout = b'"grid_drift"'
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: SimpleNamespace(stdout=stdout))
    if failure in {"malformed", "oversize"}:
        with pytest.raises(ValueError):
            api._compare(case.owner, case.meta, case.chunks, cells=True)
    else:
        data = api._compare(case.owner, case.meta, case.chunks, cells=True)
        assert data == ("grid_drift" if failure == "grid" else (prior, None))
