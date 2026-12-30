"""Parma tests use synthetic documents and in-memory evidence doubles only."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import logging
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_fiscal_parma_columns import A, L, LIST, APPLY, _pdf


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_parma_headings
    return fiscal_parma_headings


POPPLER = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler on the protected reader")


def _row(m, y, cells, edges=None):
    if edges is None:
        edges = tuple(i*120 for i in range(len(cells)+1))
    return m.Row(tuple((a, y, b, y+20) for a, b in zip(edges, edges[1:])), tuple(cells))


def _readers(rows, extra=None):
    mapping = {b: v for r in rows for b, v in zip(r.boxes, r.cells, strict=True) if b}
    mapping.update(extra or {})
    poppler = dict(mapping)
    return mapping, poppler, lambda box: mapping.get(box, ""), SimpleNamespace(read=lambda box: poppler.get(box, ""))


def _summary(m, rows, prior=None, extra=None):
    _, _, second, words = _readers(rows, extra)
    probe = m.Probe()
    probe.table(rows, 0, second, words)
    if prior is None:
        prior = dict(header_like=sum(r.heading for r in rows), examined=sum(r.body for r in rows),
                     label_6=sum(m.old.profile(r.cells)[1][5] for r in rows if r.heading))
    result = probe.summary(prior)
    assert set(result) == m.VOCABULARY.keys() | set(m.LABELS + m.BODY)
    return result


def _discreet(obj):
    text = json.dumps(obj)
    for token in (*LIST, *APPLY, "private", "https://", "Segreto", "Note"):
        assert token not in text


@pytest.mark.parametrize("heading,body,kind,form", [
    (L, LIST, "registration", "date_date"), (A, APPLY, "application", "date_text"),
    (A, LIST, "application", "date_date"), (L, APPLY, "registration", "date_text"),
])
def test_identifier_values_and_roles_cannot_define_labels(api, heading, body, kind, form):
    rows = [_row(api, 60, heading), _row(api, 80, body)]
    result = _summary(api, rows)
    assert result["body_form"] == form and result["labels_profile"] == kind
    assert result["block_source"] == "single"
    assert result["document_axes"] == result["local_labels"] == result["physical_rows"] == "checked"
    assert result["compatible_rows"] == ("checked" if (heading == L) == (body == LIST) else "review")
    _discreet(result)


@pytest.mark.parametrize("value,term,form", [
    ("", "empty", "empty"), ("Data scadenza *", "expiry", "marked"),
    ("Data di scadenza (1)", "expiry", "numbered"), ("Esito - Note", "compound", "plain"),
    ("Data di scadenza e note", "compound", "plain"), ("Provvedimento", "procedure", "plain"),
    ("Stato istruttoria non definitivo", "outcome", "plain"), ("Note", "annotation", "plain"),
    ("Segreto", "unknown", "plain"), ("(cid:9) Esito", "damaged", "damaged"),
    ("Esito 13/11/2026", "outcome", "numbered"),
])
def test_unresolved_sixth_is_described_without_stripping_qualifiers(api, value, term, form):
    header = _row(api, 60, A[:5]+(value,))
    data = _row(api, 80, APPLY)
    result = _summary(api, [header, data])
    assert result["sixth_term"] == term and result["sixth_form"] == form
    assert result["sixth_type"] == result["labels_profile"] == "unverified"
    assert result["label_6"] == result["local_labels"] == result["compatible_rows"] == "review"
    assert result["fifth_type"] == "application"
    _discreet(result)


@pytest.mark.parametrize("text,header,body,kind", [
    ("Data di scadenza dell'iscrizione nella white list", L, LIST, "registration"),
    ("Data scadenza iscrizione in white list", L, LIST, "registration"),
    ("Esito del procedimento di iscrizione", A, APPLY, "application"),
    ("Stato dell’istruttoria relativa all’istanza", A, APPLY, "application"),
])
def test_explicit_entire_qualified_label_must_be_verified(api, text, header, body, kind):
    row = _row(api, 60, header[:5]+(text,))
    result = _summary(api, [row, _row(api, 80, body)])
    assert result["label_6"] == result["compatible_rows"] == "checked"
    assert result["labels_profile"] == kind
    for extra in (" (1)", " data", " *", " / Note", " Segreto"):
        assert api._type(text+extra, 1) == "unverified"


@pytest.mark.parametrize("column", range(6))
@pytest.mark.parametrize("fault", ("first", "native", "third", "crossing"))
def test_any_unconfirmed_label_vetoes_a_local_claim(api, column, fault):
    header, body = _row(api, 60, A), _row(api, 80, APPLY)
    native, third, second, words = _readers([header, body])
    if fault == "first":
        cells = list(A)
        cells[column] = "Segreto"
        header = replace(header, cells=tuple(cells))
    if fault == "native":
        native[header.boxes[column]] = "Segreto"
    if fault in {"third", "crossing"}:
        third[header.boxes[column]] = "Segreto" if fault == "third" else None
    face = api._face(header, body, second, words)
    assert face.profile == "unverified" and sum(face.flags) == 5
    assert not face.flags[column] and not face.verified
    assert api._block([header], body, second, words).profile == "unverified"


@pytest.mark.parametrize("problem", ("none", "shift", "gap", "suffix", "piece", "empty", "calendar", "native"))
def test_stacked_caption_needs_whole_words_same_axes_and_contiguous_borders(api, problem):
    upper = _row(api, 40, L[:5]+("Data",))
    lower = _row(api, 60, ("",)*5+("scadenza",))
    if problem == "shift":
        lower = _row(api, 60, lower.cells, tuple(1+i*120 for i in range(7)))
    if problem == "gap":
        upper = _row(api, 39, upper.cells)
    if problem == "suffix":
        lower = _row(api, 60, ("",)*5+("scadenza*",))
    if problem == "piece":
        upper = _row(api, 40, L[:5]+("Data scad",))
        lower = _row(api, 60, ("",)*5+("enza",))
    if problem == "empty":
        lower = _row(api, 60, ("",)*6)
    if problem == "calendar":
        lower = _row(api, 60, ("",)*5+("01/01/2027",))
    rows = [upper, lower, _row(api, 80, LIST)]
    native, _, second, words = _readers(rows)
    if problem == "native":
        native[lower.boxes[5]] = "scadenza Segreto"
    block = api._block(rows[:2], rows[2], second, words)
    if problem == "none":
        assert block.source == "stacked" and block.profile == "registration"
        result = _summary(api, rows)
        assert result["label_6"] == "review" and result["labels_profile"] == "unverified"
        assert result["local_labels"] == result["compatible_rows"] == "checked"
    else:
        assert block.profile == "unverified"


@pytest.mark.parametrize("shape", ("spanning", "subdivided", "shifted"))
def test_merged_and_split_rectangles_do_not_identify_a_column(api, shape):
    header = _row(api, 60, L[:5]+("Scadenza e Note",))
    data = _row(api, 80, LIST)
    if shape == "spanning":
        header = api.Row(header.boxes[:5]+((600, 60, 840, 80), None), header.cells+("",))
        data = _row(api, 80, LIST+("Segreto",))
    elif shape == "subdivided":
        header = _row(api, 60, L[:5]+("Data", "scadenza"), (0, 120, 240, 360, 480, 600, 660, 720))
    else:
        data = _row(api, 80, LIST, (0, 120, 240, 360, 480, 602, 720))
    result = _summary(api, [header, data])
    assert result["sixth_edges"] == shape
    assert result["local_labels"] == result["compatible_rows"] == result["document_axes"] == "review"
    if shape == "spanning":
        assert result["extension"] == "open" and result["sixth_term"] == "compound"
    if shape == "subdivided":
        assert result["extension"] == "other_label"
    _discreet(result)


@pytest.mark.parametrize("extra,expected", [((), "empty"), (("Segreto",), "unrelated"),
                                              (L[:5], "partial_labels"), (L, "six_labels")])
def test_unruled_band_can_never_substitute_for_a_local_header(api, extra, expected):
    lead = _row(api, 60, LIST)
    values = {(x, 0, z, 60): value for (x, _, z, _), value in zip(lead.boxes, extra)}
    out = _summary(api, [lead], extra=values)
    assert out["outside_band"] == expected
    assert out["local_labels"] == out["compatible_rows"] == "review"
    _discreet(out)


@pytest.mark.parametrize("change", ("off_band", "overlap", "mismatch", "width", "ordinary", "wrap"))
def test_word_position_independence(api, change):
    first = dict(x0=8, x1=32, top=5, bottom=12, text="Data")
    second = dict(x0=38, x1=98, top=5, bottom=12, text="di scadenza")
    if change == "off_band":
        first["x0"] = -1
    if change == "overlap":
        second["x0"] = 30
    if change == "wrap":
        second.update(x0=8, top=15, bottom=23)
    page = SimpleNamespace(width=120, height=60, words=[first, second])
    rect = SimpleNamespace(width=120, height=60)
    if change == "width":
        rect.width = 121
    if change == "mismatch":
        first["x0"] = float("nan")
    if change in {"width", "mismatch"}:
        with pytest.raises(ValueError):
            api.Words(page, rect)
        return
    read = api.Words(page, rect).read((0, 0, 120, 30))
    if change == "wrap":
        assert read == "Data\ndi scadenza"
    else:
        assert read == ("Data di scadenza" if change == "ordinary" else None)


@POPPLER
@pytest.mark.parametrize("heading,body", [(L, LIST), (A, APPLY)])
def test_two_physical_tables_never_transfer_one_profile(api, heading, body):
    raw = _pdf(heading, body)
    grid = api.original._inspect(raw, "applicant", "2026-03-01")
    snap = deepcopy(grid.physical)
    prior, _ = api.old.analyse(raw, grid, (2, 2, 21, 20))
    out = api._document(raw, grid, prior)
    assert grid.physical == snap
    assert prior["without_header"] == 10 and out["outside_band"] == "empty"
    assert out["physical_rows"] == out["document_axes"] == "checked"
    assert out["compatible_rows"] == out["local_labels"] == out["local_axes"] == "partial"
    _discreet(out)
    with pytest.raises(ValueError):
        api._document(raw, grid, dict(prior, row_different_text=1))


@pytest.mark.parametrize("fault", ("shift", "gap", "annotation", "third", "last", "wrong_day", "blank"))
def test_local_match_does_not_skip_a_break_or_bad_body_row(api, fault):
    rows = [_row(api, 60, L)] + [_row(api, 80+n*20, LIST) for n in range(24)]
    if fault == "shift":
        rows[13] = _row(api, 320, LIST, tuple(i*120+2 for i in range(7)))
    if fault == "gap":
        rows[13] = _row(api, 321, LIST)
    if fault == "annotation":
        rows[13] = _row(api, 320, ("Segreto",)*6)
    if fault == "last":
        rows[-1] = _row(api, 540, LIST[:-1]+("testo",))
    if fault == "wrong_day":
        rows[-1] = _row(api, 540, LIST[:-1]+("31/02/2026",))
    if fault == "blank":
        rows[-1] = _row(api, 540, ("Sezione I", "", *LIST[2:]))
    _, other, second, words = _readers(rows)
    if fault == "third":
        other[rows[-1].boxes[5]] = None
    probe = api.Probe()
    probe.table(rows, 0, second, words)
    summary = probe.summary(dict(examined=23 if fault == "annotation" else 24, header_like=1, label_6=1))
    if fault in {"shift", "gap", "annotation"}:
        assert summary["local_axes"] == summary["local_labels"] == summary["compatible_rows"] == "partial"
    else:
        assert summary["local_labels"] == "checked" and summary["compatible_rows"] == "review"
    if fault == "third":
        assert summary["physical_rows"] == "review"
    _discreet(summary)


@pytest.mark.parametrize("n,m,flag", [(0, 0, "review"), (1, 0, "checked"), (0, 1, "review"),
                                        (9, 10, "review"), (10, 9, "review"), (10, 10, "partial")])
def test_both_small_margins_and_absence_of_observations_are_protected(api, n, m, flag):
    assert api._coverage([True]*n+[False]*m) == flag


def _report(api):
    row = {k: "review" for k in (*api.LABELS, *api.BODY, *api.VOCABULARY)}
    return dict(api.FIXED, documents={"_".join(key): dict(row) for key in api.old.PINS})


def test_pins_include_original_receipts_and_prior_report(api):
    assert len(api._pins()) == 6 and sum(n for n, _ in api._pins().values()) == 5582754
    assert api.old.BASELINE == "ace5a294da31a51a7c1e5976c98d925de1f554c9df569ed27529b6771660758e"
    assert api.PROFILE == api.FIXED["previous_digest"] == (
        "837fe254df0f565163d0c6efa67001811c89b4a31fb8df51dd1b2806f8ba70fb")
    assert api.FIXED["previous_job"] == 162312285455
    assert api.FIXED["previous_revision"] == "4a87231c871f8f7a1d6b9767b3d7a2109727c343"
    assert api._validate(_report(api))


@pytest.mark.parametrize("problem", ("roles", "reordered", "receipt", "size"))
def test_input_configuration_drift_never_touches_store(api, monkeypatch, problem):
    a, b = api.original._PAIRS
    label, revision, digest, size, pins = a
    if problem == "roles":
        pins = tuple(reversed(pins))
    if problem == "receipt":
        revision = "e"*40
    if problem == "size":
        size -= 1
    old = (label, revision, digest, size, pins)
    monkeypatch.setattr(api.original, "_PAIRS", (b, a) if problem == "reordered" else (old, b))
    store = Mock()
    with pytest.raises(ValueError):
        api.run(store)
    assert not store.mock_calls


@pytest.mark.parametrize("key,value", [
    ("method", "Segreto"), ("archive_writes", 1), ("population_complete", True),
    ("source_edition_approved", 0), ("publications", True), ("official_date", "2026-11-13"),
    ("bindings", 1), ("previous_digest", "e"*64), ("previous_job", 162312285455.0),
    ("previous_revision", "e"*40), ("extra", True), ("documents", {}),
])
def test_only_the_frozen_envelope_can_be_reported(api, key, value):
    out = _report(api)
    out[key] = value
    with pytest.raises(ValueError):
        api._validate(out)


@pytest.mark.parametrize("key,value", [
    ("sixth_edges", "Segreto"), ("label_1", "partial"), ("label_2", False), ("debug", "Segreto"),
    ("label_5", 1), ("labels_profile", "registration"), ("sixth_type", "registration"),
    ("compatible_rows", "checked"), ("local_labels", "checked"), ("block_source", "other"),
    ("date", "2026-11-13"), ("new_rows", 1), ("body_form", "outcome"),
])
def test_schema_refuses_a_personal_value_a_count_or_incoherent_status(api, key, value):
    out = _report(api)
    out["documents"]["selected_listed"][key] = value
    with pytest.raises(ValueError):
        api._validate(out)


@pytest.mark.parametrize("fault", ("digest", "prior", "missing", "extra", "duplicated", "capture", "partial"))
def test_all_four_previous_results_are_required_before_comparing_cells(api, monkeypatch, fault):
    previous = {"failed": 0, "inspected": 4, "documents": {k: {} for k in _report(api)["documents"]}}
    monkeypatch.setattr(api, "PROFILE", api.original._digest(previous))
    calls = []

    def prior(store, observer):
        for key in api.old.PINS:
            if key == ("candidate", "applicant") and fault == "missing":
                continue
            if fault == "duplicated":
                observer(*key, b"", None)
            if fault != "capture":
                observer(*key, b"", None)
        if fault == "prior":
            previous["documents"]["selected_listed"]["label_5"] = 1
        if fault == "partial":
            previous["failed"] = 1
        if fault == "digest":
            previous["archive_writes"] = 1
        return previous

    monkeypatch.setattr(api.old, "run", prior)
    monkeypatch.setattr(api, "_document", lambda *a: calls.append("unexpected"))
    with pytest.raises(ValueError):
        api._measure({"unexpected": b""} if fault == "extra" else {})
    assert not calls


def _frozen(api, monkeypatch):
    docs = {}

    def add(blob):
        key = sha256(blob).hexdigest()
        docs[key] = blob
        return key, len(blob)

    def inputs(version):
        anchors, pins = [], []
        for role, name in (("applicant", "richiedenti"), ("listed", "iscritte")):
            path = "/" + version + role + ".pdf"
            anchors.append(f'<a href="{path}">Imprese {name}</a>')
            h, values = (L, LIST) if (version, role) == ("candidate", "listed") else (A, APPLY)
            raw = _pdf(h[:5]+("Note",), values, n=2)
            pins.append((role, api.original.HOST+path, *add(raw), "2026-11-13"))
        return version, "b"*40, *add("".join(anchors).encode()), tuple(pins)

    monkeypatch.setattr(api.original, "_PAIRS", (inputs("selected"), inputs("candidate")))
    monkeypatch.setattr(api, "INPUTS", api.original._digest(api.original._PAIRS))
    monkeypatch.setattr(api.old, "PINS", {key: (2, 2, 5, 4) for key in api.old.PINS})
    prior = api.original.run(api._Memory(docs))
    monkeypatch.setattr(api.old, "BASELINE", api.original._digest(prior))
    expected = api.old.run(api._Memory(docs))
    assert expected["inspected"] == 4 and not expected["failed"]
    monkeypatch.setattr(api, "PROFILE", api.original._digest(expected))
    monkeypatch.setattr(api, "FIXED", dict(api.FIXED, previous_digest=api.PROFILE))
    return docs, expected


@POPPLER
def test_observer_preserves_the_prior_and_yields_one_grid_per_document(api, monkeypatch):
    docs, expected = _frozen(api, monkeypatch)
    calls = []

    def observe(label, role, raw, grid):
        calls.append((label, role))
        assert raw in docs.values() and len(grid.physical) == 5

    assert api.old.run(api._Memory(docs), observer=observe) == expected
    assert sorted(calls) == sorted(api.old.PINS)
    result = api._measure(docs)
    assert all(r["sixth_term"] == "annotation" and r["local_labels"] == "review"
               for r in result["documents"].values())
    _discreet(result)

    def fail(*args):
        raise SystemExit("Segreto")

    rejected = api.old.run(api._Memory(docs), observer=fail)
    assert rejected["failed"] == 4 and rejected != expected
    _discreet(rejected)


@POPPLER
def test_isolated_process_no_credentials_no_duplicate_retrieval(api, monkeypatch):
    docs, _ = _frozen(api, monkeypatch)
    store = api._Memory(docs)
    real = subprocess.run
    folder = Path(api.__file__).resolve().parent

    def launch(argv, **kwargs):
        assert argv[1] == "-I" and argv[-1] == "--read"
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kwargs["input"] == b"".join(docs[key] for key in api._pins())
        assert kwargs["stderr"] == subprocess.DEVNULL and kwargs["check"] is True and kwargs["timeout"] <= 360
        setup = (f"import sys; sys.path[:0] = [{str(folder)!r}, {str(folder.parent / 'src')!r}]; "
                 f"import fiscal_parma_headings as m; m.original._PAIRS={api.original._PAIRS!r}; "
                 f"m.INPUTS={api.INPUTS!r}; m.PROFILE={api.PROFILE!r}; m.FIXED={api.FIXED!r}; "
                 f"m.old.BASELINE={api.old.BASELINE!r}; m.old.PINS={api.old.PINS!r}; m._child()")
        return real([argv[0], argv[1], "-c", setup], **kwargs)

    monkeypatch.setenv("ARCHIVE_SECRET", "Segreto")
    monkeypatch.setattr(subprocess, "run", launch)
    result = api.run(store)
    assert store.remaining == {} and result["inspected"] == 4
    assert result["documents"]["candidate_listed"]["body_form"] == "date_date"
    assert result["documents"]["candidate_applicant"]["body_form"] == "date_text"
    _discreet(result)


def test_contiguous_competing_labels_are_ambiguous(api):
    first = _row(api, 40, A)
    second = _row(api, 60, L)
    result = _summary(api, [first, second, _row(api, 80, LIST)])
    assert result["block_source"] == "ambiguous"
    assert result["labels_profile"] == result["local_labels"] == "review"
    first = _row(api, 40, L[:5]+("",))
    second = _row(api, 60, ("",)*5+("Scadenza",))
    result = _summary(api, [first, second, _row(api, 80, LIST)])
    assert result["block_source"] == "disjoint_fragments" and result["local_labels"] == "review"


@pytest.mark.parametrize("value,kind,form", [
    ("Data annua", "different", "plain"), (None, "boundary", "plain"),
    ("Datadiscadenza", "spacing", "plain"), ("Data\ndi scadenza", "match", "wrapped"),
])
def test_glyph_or_space_disagreement_is_not_silently_removed(api, value, kind, form):
    header = _row(api, 60, L[:5]+("Data di scadenza",))
    data = _row(api, 80, LIST)
    native, third, second, words = _readers([header, data])
    native[header.boxes[5]] = "\n\nData di scadenza\n"
    third[header.boxes[5]] = value
    face = api._face(header, data, second, words)
    assert face.readback == kind and face.form == form and face.term == "expiry"
    assert face.flags[5] == (kind == "match")


@pytest.mark.parametrize("problem", ("provider", "length", "changed", "report", "duplicate", "oversize", "timeout"))
def test_read_once_no_retry_and_no_partial_output(api, monkeypatch, capsys, problem):
    inputs = [b"%PDF-" + bytes([i]) for i in range(6)]
    blobs = {sha256(raw).hexdigest(): raw for raw in inputs}
    monkeypatch.setattr(api, "_pins", lambda: {k: (len(v), 10) for k, v in blobs.items()})
    calls = []

    class Store:
        def read_digest_verified(self, key):
            calls.append(key)
            print("Segreto")
            if problem == "provider":
                raise OSError("Segreto")
            if problem == "length":
                return blobs[key] + b"!"
            if problem == "changed":
                return blobs[key][:-1] + b"!"
            return blobs[key]

    def child(argv, **kwargs):
        assert kwargs["input"] == b"".join(inputs)
        if problem == "timeout":
            raise subprocess.TimeoutExpired("Segreto", 360)
        if problem == "oversize":
            return SimpleNamespace(stdout=b" "*6001)
        result = _report(api)
        if problem == "report":
            result["documents"].pop("candidate_listed")
        text = json.dumps(result)
        if problem == "duplicate":
            text = '{"publications": 0, ' + text[1:]
        return SimpleNamespace(stdout=text.encode())

    monkeypatch.setattr(subprocess, "run", child)
    previous = logging.root.manager.disable
    with pytest.raises((OSError, ValueError, subprocess.TimeoutExpired)):
        api.run(Store())
    assert calls == list(blobs)[:1 if problem in {"provider", "length", "changed"} else 6]
    assert logging.root.manager.disable == previous and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("case", ("event", "repository", "job", "ref", "head", "event_head", "event_repo",
                                  "event_ref", "checkout", "none", "embedded", "duplicate", "case", "overlap",
                                  "prior", "args", "abort", "together", "ok"))
def test_exact_main_push_marker_and_selector_compatibility(api, case, monkeypatch, tmp_path, capsys):
    from white_list_archive.storage import evidence

    head, ref = "b"*40, "refs/heads/main"
    msg = dict(none="", embedded="prefix"+api.MARKER, duplicate=api.MARKER+" "+api.MARKER,
               case=api.MARKER+" "+api.MARKER.upper(), prior=api.MARKER+" "+api.old.MARKER,
               overlap=api.MARKER+" [POPULATION-LINKS]",
               together="[prato-reconciliation] "+api.MARKER+" [cuneo-continuations]").get(case, api.MARKER)
    payload = dict(repository=dict(full_name=api.old.REPOSITORY), ref=ref, after=head,
                   head_commit=dict(id="c"*40 if case == "head" else head, message=msg))
    if case == "event_head":
        payload["after"] = "d"*40
    if case == "event_repo":
        payload["repository"]["full_name"] = "other"
    if case == "event_ref":
        payload["ref"] = "other"
    path = tmp_path / "event.json"
    path.write_text(json.dumps(payload))
    for k, v in dict(EVENT_PATH=path, EVENT_NAME="push", REF=ref, REPOSITORY=api.old.REPOSITORY,
                     JOB="review-914", SHA=head).items():
        monkeypatch.setenv("GITHUB_"+k, str(v))
    if case in {"event", "repository", "job", "ref"}:
        monkeypatch.setenv("GITHUB_"+("EVENT_NAME" if case == "event" else case.upper()), "other")
    monkeypatch.setattr(subprocess, "check_output",
                        lambda *a, **k: b"0"*40 if case == "checkout" else head.encode())
    config = Mock(return_value=None)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", config)
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)

    def invoke(store):
        print("Segreto")
        if case == "abort":
            raise SystemExit("Segreto")
        return _report(api)

    monkeypatch.setattr(api, "run", invoke)
    ok = case in {"ok", "together"}
    assert api.main(["--other"] if case == "args" else []) == int(not ok)
    assert config.call_count == int(ok or case == "abort")
    out, err = capsys.readouterr()
    assert not err
    if ok:
        assert out.startswith("parma_headings ") and json.loads(out.split(" ", 1)[1]) == _report(api)
    else:
        assert out == ("parma_headings unavailable\n" if case == "abort" else "")
    _discreet(out)


@pytest.mark.parametrize("mixed", ("Segreto 01/01/2027", "2026-03-04 Segreto", "Segreto 1.1.26", "Segreto 31/02/2027"))
def test_a_mixed_date_and_text_never_establishes_a_column_type(api, mixed):
    out = _summary(api, [_row(api, 60, A), _row(api, 80, APPLY[:-1]+(mixed,))])
    assert out["local_labels"] == "checked"
    assert out["compatible_rows"] == out["body_form"] == "review"
    _discreet(out)


@pytest.mark.parametrize("break_at", ("other", "empty", "gap", "continuous"))
def test_sixth_column_edges_require_physical_continuity(api, break_at):
    header = _row(api, 40, A[:5]+("Note",))
    second = _row(api, 60, ("",)*5 + ("Segreto",))
    if break_at == "other":
        second = _row(api, 60, L)
    elif break_at == "empty":
        second = _row(api, 60, ("",)*6)
    elif break_at == "gap":
        second = _row(api, 61, second.cells)
    follower = _row(api, 80, LIST)
    result = api._following([header, second, follower], 0)
    assert result is (follower if break_at == "continuous" else None)
