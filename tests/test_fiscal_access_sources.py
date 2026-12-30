"""No original, remote query, credentials or identity. Reuse the synthetic reader fixtures."""
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from test_depth_latina import documents, reader
from test_depth_mantova import check, example
from test_depth_sondrio import tables, _html
from test_depth_varese import _entry
from test_depth_vicenza import _book
from test_fiscal_minimal_review import number, population
from test_check_la_spezia_observation import page

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import fiscal_access_sources as proof


def test_catalogue_plan_has_only_the_exact_expected_reads():
    inputs = proof.Inputs(None)
    assert not inputs._held and not inputs._copies
    assert len(inputs._plan) == 38
    assert Counter(area for area, _ in inputs._plan.values()) == {
        "la-spezia": 2, "mantova": 1, "vicenza": 2, proof.MONZA: 1,
        "varese": 24, "sondrio": 6, "latina": 2}
    assert {area for k, (area, _) in inputs._plan.items() if isinstance(k, str)} == {"latina"}


@pytest.fixture
def observed(monkeypatch):
    raw = b"private synthetic"
    digest = sha256(raw).hexdigest()
    pin = dict(url="origin", sha256=digest, byte_size=len(raw))
    src = ("sheet", "capture")
    data = dict(source_key=src[0], capture_id=src[1], resource_url=pin["url"], resolved_url=pin["url"],
                captured_at="2026-12-26T01:00:00Z", sha256=digest, byte_size=len(raw))
    plan = {"mantova": [(src, pin)], "latina": [(digest, pin)]}
    monkeypatch.setattr(proof, "_plans", lambda area: plan.get(area, []))
    delegate = Mock()
    delegate.read_verified.return_value = raw
    delegate.read_digest_verified.return_value = raw
    return proof.Inputs(delegate), delegate, data, raw


def test_inputs_are_bounded_and_never_serve_a_reader_from_memory(observed):
    inputs, store, data, raw = observed
    assert store.client is inputs.client and store.config is inputs.config
    assert inputs.read_verified(dict(data, capture_id="other")) == raw
    assert inputs.read_digest_verified("outside") == raw
    assert not inputs._copies
    for _ in range(2):
        assert inputs.read_verified(data) is raw
        assert inputs.read_digest_verified(data["sha256"]) is raw
    assert store.read_verified.call_count == store.read_digest_verified.call_count == 3
    assert len(inputs._copies) == 2 and inputs._bytes == 2 * len(raw)
    item = dict(digest_basis="raw", sha256=data["sha256"], source_url="origin")
    assert inputs._documents("mantova", {"listed": item, "applicant": item}) == [raw]
    with pytest.raises(ValueError):
        inputs._documents("mantova", {"listed": dict(item, sha256="x")})
    inputs.close()
    assert not inputs._copies and not inputs._plan and not inputs._bytes


@pytest.mark.parametrize("drift", ["size", "digest", "bytes", "redirect", "date", "overflow",
                                   "wrong_pin", "different_duplicate", "failure"])
def test_inputs_reject_changed_bytes_and_do_not_change_store_semantics(observed, monkeypatch, drift):
    inputs, store, data, raw = observed
    if drift == "size":
        data["byte_size"] += 1
    if drift == "digest":
        data["sha256"] = "0" * 64
    if drift == "bytes":
        store.read_verified.return_value = raw[::-1]
    if drift == "redirect":
        data["resolved_url"] = "different"
    if drift == "date":
        data["captured_at"] = "2026-12-27T00:00:00Z"
    if drift == "overflow":
        monkeypatch.setattr(proof, "MAX_BYTES", len(raw))
        inputs.read_digest_verified(data["sha256"])
    if drift == "wrong_pin":
        data.update(resource_url="updated", resolved_url="updated")
    if drift == "different_duplicate":
        inputs.read_verified(data)
        store.read_verified.return_value = raw[:-1]
    if drift == "failure":
        store.read_verified.side_effect = RuntimeError
        with pytest.raises(RuntimeError):
            inputs.read_verified(data)
        assert not inputs._copies
        return
    assert inputs.read_verified(data) == store.read_verified.return_value
    assert inputs._held == {"mantova"} and inputs._bytes <= proof.MAX_BYTES
    with pytest.raises(ValueError):
        inputs._documents("mantova", {})


def test_laspezia_uses_actual_table_and_row_and_keeps_all_repetitions(monkeypatch):
    import depth_la_spezia as sp

    apps = page()
    header = "<tr>" + "".join(f"<th>{c}</th>" for c in sp._HEADER_CONTRACTS["listed"]) + "</tr>"
    body = "".join(f"<tr><td>Example {i} Srl</td><td>Test</td><td>{number(i)}</td>"
                   "<td>01/01/2026</td><td>01/01/2027</td><td></td></tr>" for i in range(30))
    listed = ("<!doctype html><html><body><h1>Elenco ditte iscritte</h1>"
              + "".join(f"<h2>Sezione {i}</h2><table>{header}{body}</table>" for i in range(1, 11))
              + "<table>" + "<tr><td>Other</td></tr>" * 49
              + "</table><p>Ultimo aggiornamento 21 dicembre 2026</p></body></html>").encode()
    monkeypatch.setattr(sp, "PIN", dict(sha256=sha256(listed).hexdigest(), byte_size=len(listed)))
    monkeypatch.setattr(sp.baseline, "DIGEST", sha256(apps).hexdigest())
    monkeypatch.setattr(sp.baseline, "SIZE", len(apps))
    out = list(proof._spezia([listed, apps], {}))
    assert len(out) == 30
    assert out[0].positions == tuple((0, t, 2) for t in range(1, 11))
    assert out[0].columns == ((1, 3, "partita iva"),) * 10
    assert all(t.role == "listed" and t.fiscal_heading and t.event_date and not t.literal_status for t in out)
    with pytest.raises(ValueError):
        list(proof._spezia([apps, listed], {}))


def test_latina_keeps_two_docs_and_unmodified_physical_ordinals(documents):
    traces = list(proof._latina(documents, {}))
    assert Counter((r.role, len(r.positions)) for r in traces) == {("listed", 10): 10, ("applicant", 1): 10}
    assert traces[0].positions[0] == (0, 1) and traces[10].positions == ((1, 1),)
    assert traces[0].columns == tuple((i*11+1, 4, "Codice fiscale") for i in range(10))
    assert traces[10].columns == ((1, 2, "Codice fiscale"),)
    assert all(r.event_date and r.fiscal_heading and not r.literal_status for r in traces)
    with pytest.raises(ValueError):
        list(proof._latina(list(reversed(documents)), {}))


def test_mantova_does_not_promote_a_review_date_or_formula(example):
    traces = list(proof._mantova([example()], {}))
    assert Counter((r.role, r.event_date) for r in traces) == {("listed", True): 13, ("applicant", False): 13}
    assert {p for t in traces for p in t.positions} == {(0, i) for i in range(17, 43)}
    assert all(t.columns[0][:2] == (16, 15) and "partita iva" in t.columns[0][2].lower() for t in traces)
    with pytest.raises(ValueError):
        list(proof._mantova([example(lambda s: setattr(s["O30"], "value", None))], {}))


def test_sondrio_request_or_renewal_is_not_a_listing_date(tables):
    apps, listed = tables
    extra = listed[1].copy()
    extra[6] = "Sez. III"
    listed.append(extra)
    parts = [b"", _html(apps), _html(listed)] * 2
    traces = list(proof._sondrio(parts, {}))
    assert traces[0].positions == ((2, 2), (2, 15))
    assert traces[0].columns == ((1, 4, listed[0][3]),) * 2
    assert traces[-1].columns == ((1, 5, apps[0][4]),)
    assert Counter((r.role, r.event_date) for r in traces) == {("listed", False): 13, ("applicant", True): 13}
    parts[5] += b" "
    with pytest.raises(ValueError):
        list(proof._sondrio(parts, {}))


def test_blank_monza_heading_and_renewal_never_supply_fiscal_or_status_evidence(monkeypatch):
    import depth_monza as mb

    raw = b"fake"
    monkeypatch.setattr(mb.grid, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(mb.grid, "SIZE", len(raw))
    doc = [SimpleNamespace(number=i) for i in range(2)]
    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda **k: nullcontext(doc)))
    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(open=lambda *a: nullcontext(None)))
    monkeypatch.setattr(mb.grid, "_blank", lambda page, box: page.number == 1 or box[0] == 4)

    def read(doc, other, inspect_row):
        rows = []
        for i in range(2):
            dates = ["", "25/10/2026", "24/10/2026"] if not i else ["01/10/2026", "", ""]
            left = [f"Test {i} Srl", "Seat", number(i), "Work", *dates]
            right = [left[0] + (" " if i else ""), *left[1:]]
            boxes = [(k, 170) for k in range(7)]
            inspect_row(doc[i], boxes, left, right, True)
            rows.append((mb.grid._name(left[0]), left[2], i, boxes[5:] if i else None))
        return rows

    monkeypatch.setattr(mb.grid, "_read", read)
    review = Mock()
    monkeypatch.setattr(mb, "review_metrics", review)
    listed, app = proof._monza([raw], {})
    review.assert_called_once_with(dict(listed=1, legacy_retained=0, applicant=1, held_rows=0))
    assert listed.positions == ((0, 0, 170),) and app.positions == ((0, 1, 170),)
    assert listed.same_text and not app.same_text
    assert not listed.columns and not app.columns
    assert all(r.event_date and not r.fiscal_heading and not r.literal_status for r in (listed, app))


def test_varese_keeps_exact_pdf_page_section_and_row_for_both_occurrences(monkeypatch):
    import depth_varese as v

    grids = [[_entry(1), _entry(2)], [_entry(2)], *[[] for _ in range(8)]]
    monkeypatch.setattr(v.base, "check_index", lambda raw: None)
    monkeypatch.setattr(v, "_SIZES", [(1, 1), (1,), *[() for _ in range(8)]])
    monkeypatch.setattr(v, "_read", lambda raw, i: (None, grids[i]))
    digest = v._digest([v._TITLES, v.base._HEADER, grids])
    traces = list(proof._varese([b"x"] * 24, {"listed": {"sha256": digest}}))
    assert len(traces) == 2 and all(r.literal_status for r in traces)
    assert traces[-1].positions == ((2, 2, 2), (3, 1, 2))
    assert traces[-1].columns == ((1, 5, "Cod. fisc"),) * 2
    grids[1].append((_entry(3)[0],) * 3 + (False,))
    with pytest.raises(ValueError):
        list(proof._varese([b"x"] * 24, {"listed": {"sha256": digest}}))


def test_vicenza_reports_real_sheet_rows_not_selected_order_and_preserves_blank_status(monkeypatch):
    import depth_vicenza as v

    parts = [_book(True), _book(False, extra=4)]
    pins = {k: (sha256(raw).hexdigest(), len(raw)) for k, raw in zip(("listed", "applicant"), parts)}
    monkeypatch.setattr(v, "PINS_28", pins)
    monkeypatch.setattr(v.intake, "_DEC28", pins)
    traces = list(proof._vicenza(parts, {"applicant": {"presences": 95}}))
    assert traces and all(not r.literal_status for r in traces)
    assert traces[0].positions == ((0, 1, 8), (0, 2, 132))
    assert traces[0].columns == ((6, 4, "Codice fiscale"), (131, 4, "Codice fiscale"))
    with pytest.raises(ValueError):
        list(proof._vicenza(parts[::-1], {"applicant": {"presences": 95}}))


def _trace(name="Example Srl", *, role="listed", pos=(1, 10)):
    return proof._Trace(role, (name, number(0)), (pos,), True, True, True)


@pytest.mark.parametrize("name,marker,corporate", [
    ("Example S.R.L.", True, True), ("Example SNC", True, False), ("Example", False, False),
    ("Example Srl in liquidazione", True, False), ("Example SNC SpA", False, False),
    ("Example Srl CODICE FISCALE", False, False), ("Example Srl via Centro", False, False),
    ("Example Srl SOSPESA", False, False), ("Example SpA in sigla Example", True, False),
])
def test_forms_are_indicators_only_and_never_edited(name, marker, corporate):
    trace = _trace(name)
    result = proof._fields(trace)
    assert result["explicit_form"] is marker
    assert result["corporate_form"] is result["joint_documentary"] is corporate
    assert proof._fields(replace(trace, same_text=False))["explicit_form"] is False
    assert proof._fields(replace(trace, literal_status=False))["joint_with_status"] is False
    assert proof._fields(replace(trace, fiscal_heading=False))["joint_documentary"] is False
    assert proof._fields(replace(trace, event_date=False))["joint_documentary"] is False


@pytest.mark.parametrize("drift", ["none", "wrong_role", "date_side", "new_name", "new_code",
                                   "missing", "duplicate_position", "absent_position", "extra"])
def test_match_every_pair_including_the_nonisolated_sibling(drift):
    a, b = list(proof.prior.TARGETS)[1:3]
    selected = {"listed": {"source_key": a}, "applicant": {"source_key": b}}
    listed = _trace()
    app = _trace("Other", role="applicant", pos=(2, 20))
    expected = {a: Counter([listed.pair]), b: Counter([app.pair])}
    singles = {a: {listed.pair}, b: set()}
    if drift == "none":
        measures, n = proof._measure([app, listed], selected, expected, singles)
        assert n == 2 and measures == [(a, proof._fields(listed))]
        return
    other = {
        "wrong_role": [replace(app, role="listed")],
        "date_side": [replace(app, pair=listed.pair)],
        "new_name": [replace(app, pair=("OTHER", app.pair[1]))],
        "new_code": [replace(app, pair=("Other", number(10)))],
        "missing": [], "duplicate_position": [replace(app, positions=listed.positions)],
        "absent_position": [replace(app, positions=())],
        "extra": [app, replace(app, positions=((2, 30),))],
    }
    with pytest.raises(ValueError):
        proof._measure([listed, *other[drift]], selected, expected, singles)


def test_differencing_is_blocked_even_if_each_total_would_be_large():
    measures = [("a", dict(fixed=True, a=i < 200, b=i < 205, c=i < 400, d=i < 1175, e=i < 7))
                for i in range(1178)]
    assert proof._coverage(measures, set()) == dict(fixed=1178, a=200, b=None, c=400, d=None, e=None)
    a, b = list(proof.prior.TARGETS)[:2]
    masked = [(a if i < 50 else b, dict(x=True, y=i < 50)) for i in range(80)]
    public = [("elsewhere", dict(x=True, y=False))] * 1098
    assert proof._coverage(masked + public, {a, b}) == dict(x=1178, y=None)
    with pytest.raises(ValueError):
        proof._coverage(measures[:-1], set())


@pytest.fixture
def national(population, monkeypatch):
    current, outside, supplement = population
    # Match the already published coarse baseline. The synthetic vetoes and
    # unsupported cells here say nothing about the actual small cells.
    rows = next(g for g in outside.values() if len(g) >= 134)
    for i, row in enumerate(supplement):
        if i < 50:
            row["name"] += " LEGALE RAPPRESENTANTE"
        elif i < 184:
            rows[i - 50] = dict(rows[i - 50], identifier_field_raw=row["identifier_field_raw"])
    seen = []
    inputs = proof.Inputs(None)
    inputs._copies = dict.fromkeys(inputs._plan, (b"synthetic",))
    monkeypatch.setattr(inputs, "_documents", lambda area, selected: [b"synthetic"])

    def read(raw, selected):
        area = selected["listed"]["authority_key"]
        seen.append(area)
        for i, row in enumerate(supplement):
            if row["authority_key"] == area:
                yield proof._Trace(row["population_scope"], (row["name"], row["identifier_field_raw"]),
                                   ((0, i),), True, True)

    for area in proof.READERS:
        monkeypatch.setitem(proof.READERS, area, read)
    return inputs, current, supplement, seen


def test_private_replay_reproduces_scope_without_disclosing_a_value_or_changing_a_row(national, capsys):
    inputs, current, supplement, seen = national
    before = deepcopy(supplement)
    out = proof.run(inputs, "synthetic", current, list(reversed(supplement)))
    assert out == dict(status="compared", rows=1362, isolated=1178, inputs=38, verified_series=11,
                       coverage=dict(position_and_role=1178, same_pair=1178, explicit_form=1178,
                                     corporate_form=1178, fiscal_heading=1178, event_date=1178,
                                     literal_status=0, joint_documentary=1178, joint_with_status=0),
                       publication_approved=False, recoverable_cards=None)
    assert len(seen) == 7 and not inputs._copies and before == supplement
    assert all(t not in json.dumps(out) for t in ("Fixture", number(184), *proof.READERS))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("drift", ["different_baseline", "changed_metadata", "reader", "positions", "inputs"])
def test_failures_are_private_and_independent_readers_continue(national, drift, capsys, caplog, monkeypatch):
    inputs, current, supplement, seen = national

    def fail(*args):
        print("PRIVATE")
        print("PRIVATE", file=sys.stderr)
        logging.error("PRIVATE")
        raise ValueError("PRIVATE")

    if drift == "different_baseline":
        supplement[0]["name"] = "Example SRL"
    elif drift == "changed_metadata":
        current[0]["sha256"] = "0" * 64
    elif drift == "inputs":
        original = inputs._documents
        monkeypatch.setattr(inputs, "_documents", lambda a, s: fail() if a == "la-spezia" else original(a, s))
    else:
        monkeypatch.setitem(proof.READERS, "la-spezia", fail if drift == "reader" else lambda *args: [])
    previous = logging.root.manager.disable
    result = proof.run(inputs, "synthetic", current, supplement)
    assert result["publication_approved"] is False and result["recoverable_cards"] is None
    if drift in {"different_baseline", "changed_metadata"}:
        assert result["status"] == "held_baseline" and not seen
    else:
        assert result["status"] == "held_sources" and result["verified_series"] == 10
        assert result["stages"] == [drift] and len(seen) == 6
    assert "coverage" not in result and not inputs._copies
    assert "PRIVATE" not in json.dumps(result) + caplog.text
    assert capsys.readouterr() == ("", "") and previous == logging.root.manager.disable


def test_field_audit_uses_only_exact_markers_and_trusted_push(monkeypatch, tmp_path):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    store = object()
    request = tmp_path / "request.json"
    head = "0" * 40
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(request))
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert runner._field_source(store) == (store, [])
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/another")
    assert runner._field_source(store) == (store, [])
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_JOB", "protected-pairs")
    monkeypatch.setenv("GITHUB_REPOSITORY", "colazeta/italian-anti-mafia-whitelist")
    monkeypatch.setenv("GITHUB_SHA", head)

    def send(message):
        request.write_text(json.dumps({"head_commit": {"id": head, "message": message}}))
        return runner._field_source(store)

    assert send("test[access-sources] [name-boundaries]-skip") == (store, [])
    assert send("[name-boundaries]") == (store, ["[name-boundaries]"])
    source, markers = send("[name-boundaries]\n[access-sources]")
    assert isinstance(source, proof.Inputs) and source._store is store
    assert len(source._plan) == 38 and set(markers) == {"[access-sources]", "[name-boundaries]"}
    for var in ("GITHUB_JOB", "GITHUB_REPOSITORY", "GITHUB_SHA"):
        with monkeypatch.context() as context:
            context.setenv(var, "wrong")
            with pytest.raises(SystemExit, match="Unverified"):
                send("[access-sources]")


@pytest.mark.parametrize("drift", ["none", "count", "public", "partial", "qualified", "both"])
def test_field_measurements_independent(monkeypatch, capsys, drift):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_name_boundaries as second
    source, store = object(), object()
    access = dict(status="compared", rows=1362, isolated=1178, verified_series=11, inputs=38,
                  recoverable_cards=None, publication_approved=False)
    names = dict(expected=16, reviewed=16, unverified=0, approvals=0, publications=0,
                 boundary_cards=dict(a=9), boundary_occurrences=dict(c=14),
                 anchors=dict(b=7), disagreements=dict(x=2), blocked={})
    if drift in {"count", "both"}:
        access["inputs"] = 37
    if drift == "public":
        access["publication_approved"] = True
    if drift in {"partial", "both"}:
        names["boundary_occurrences"]["c"] = 13
    if drift == "qualified":
        names["approvals"] = 1
    a, b = Mock(return_value=access), Mock(return_value=names)
    monkeypatch.setattr(proof, "run", a)
    monkeypatch.setattr(second, "run", b)
    args = (source, store, Path("mock"), [], [])
    assert runner._field_checks([], *args) == []
    a.assert_not_called()
    b.assert_not_called()
    errors = runner._field_checks(["[access-sources]", "[name-boundaries]"], *args)
    assert ("access-sources" in errors) == (drift in {"count", "both", "public"})
    assert ("name-boundaries" in errors) == (drift in {"partial", "both", "qualified"})
    a.assert_called_once_with(source, *args[2:])
    b.assert_called_once_with(store, *args[2:])
    out = capsys.readouterr().out
    assert "Access sources" in out and "Name boundaries" in out
