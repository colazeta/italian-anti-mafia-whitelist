"""Network-free v1 receipt, geometry, non-promotion and masking regressions."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_quarantine_balance
    return fiscal_quarantine_balance


def test_frozen_lookups_and_only_two_reads(check, monkeypatch):
    for revision in (check.prior.CODE, check.prior.STATE):
        if subprocess.run(["git", "cat-file", "-e", revision], capture_output=True).returncode:
            pytest.skip("Full robot history needed to reconstruct the lookup keys")
    all_cases = check.prior.cohort()
    monkeypatch.setattr(check.prior, "cohort", lambda: all_cases)
    targets = check._cases()
    assert len(targets) == 2 and sum(c[2]["document_bytes"] for c in targets.values()) == 2383923
    assert {c[0] for c in targets.values()} == {1}
    assert [c[2]["source_series_hypothesis"] for c in targets.values()] == [check.PERUGIA, check.ROMA]
    for altered in (all_cases[:-1], list(reversed(all_cases)), all_cases[:-1]+[all_cases[0]]):
        monkeypatch.setattr(check.prior, "cohort", lambda: altered)
        with pytest.raises(ValueError):
            check.run(None)
    monkeypatch.setattr(check.prior, "cohort", lambda: all_cases)
    targets[check.ROMA][1]["config"]["population_scope"] = "applicant"
    with pytest.raises(ValueError):
        check._cases()


def test_only_read_primitives_no_cumulative_claim(check, monkeypatch):
    calls = []
    monkeypatch.setattr(check, "_cases", lambda: {k: (k,) for k in check.PINS})

    def read(reader, key, case):
        assert case == (key,) and set(vars(reader.client)) == {"get_object", "head_object"}
        assert set(vars(reader)) == {"client", "config", "read_verified"}
        calls.append(key)
        return b"private", "private"

    def inspect(key, *_):
        p = check.PINS[key]
        return check._summarize(p, dict(retained=dict(corroborated=p.retained), held=dict(short_digits=p.held)))

    monkeypatch.setattr(check, "_input", read)
    monkeypatch.setattr(check, "_inspect", inspect)
    report = check.run(Mock())
    assert calls == list(check.PINS)
    assert (report["verified_originals"], report["verified_snapshots"]) == (2, 2)
    assert (report["retained"], report["held"], report["positions"]) == (2879, 599, 3478)
    assert sum(v["v1_retained"] for v in report["series"].values()) == 2879
    assert sum(v["v1_held"] for v in report["series"].values()) == 599
    assert all(report[k] == 0 for k in ("approvals", "writes", "promotions", "bindings", "publications"))
    assert report["review_required"] and "private" not in json.dumps(report)


@pytest.mark.parametrize("drift", [
    None, "revision", "prior_revision", "job", "refusal", "capture_id", "capture_manifest_sha256",
    "hypothesis", "method", "schema_version", "publication_approved", "edition_verified", "binding_approved",
    "document_sha256", "snapshot", "extra", "body", "count", "bytes", "corrupt", "missing",
])
def test_read_back_full_immutable_chain(check, monkeypatch, drift):
    doc = b"%PDF-1.4\nsynthetic"
    digest = sha256(doc).hexdigest()
    receipt = dict(capture_id="private", payload_sha256="b"*64, capture_manifest_sha256="c"*64)
    proof = dict(schema_version=1, method="physical_cell_review_52385071265_v1",
                 revision=check.V1, prior_revision=check.prior.CODE, job=162035580594,
                 hypothesis=check.ROMA, refusal=receipt["payload_sha256"],
                 capture_manifest_sha256=receipt["capture_manifest_sha256"],
                 capture_id=receipt["capture_id"], document_sha256=digest, publication_approved=False,
                 edition_verified=False, binding_approved=False)
    body = dict(counts={"pages": 170}, cells=[{"position": [1, 1]}], held=[[[2, 1], "fiscal"]])
    if drift in proof:
        proof[drift] = 0 if proof[drift] is False else "other"
    if drift == "extra":
        proof["unexpected"] = True
    if drift == "body":
        body["cells"] = {"x": 1}
    raw = json.dumps(dict(proof, **body), sort_keys=True, separators=(",", ":")).encode()
    snapshot = sha256(raw).hexdigest() if drift != "snapshot" else "0"*64
    pin = replace(check.PINS[check.ROMA], original=digest, size=len(doc), snapshot=snapshot,
                  retained=1, held=2 if drift == "count" else 1)
    monkeypatch.setitem(check.PINS, check.ROMA, pin)
    monkeypatch.setattr(check.prior, "verified_input", lambda *args: (doc if drift != "bytes" else doc+b"1", receipt))
    stream = BytesIO(gzip.compress(raw) if drift != "corrupt" else b"invalid")
    get = Mock(return_value={"Body": stream})
    store = SimpleNamespace(client=SimpleNamespace(get_object=get), config=SimpleNamespace(bucket="test"))
    if drift == "missing":
        get.side_effect = OSError("private")
    if drift:
        with pytest.raises((OSError, ValueError)):
            check._input(store, check.ROMA, ())
    else:
        assert check._input(store, check.ROMA, ()) == (doc, check.prior.queue._digest(body))
    if drift == "bytes":
        get.assert_not_called()
    else:
        get.assert_called_once_with(Bucket="test", Key=f"history/v1/observations/{snapshot}.json.gz")
        assert drift == "missing" or stream.closed


def fixture_pdf(rome, pages, *, heading=True):
    fitz = pytest.importorskip("pymupdf")
    rows = [("Alfa Srl", "Place", "12345678903", "01/12/2026"),
            ("Beta", "Place", "1234567890", "01/12/2026"),
            ("Gamma", "Place", "P.IVA 12345678903", "01/12/2026"),
            ("Delta", "Place", "12345678904", "01/12/2026"),
            ("Epsilon", "Place", "12345678903", "31/02/2026")]
    with fitz.open() as doc:
        for i in range(pages):
            page = doc.new_page(width=850, height=595)
            if i:
                continue
            if rome:
                if heading:
                    page.insert_text((10, 64), "Ragione Sociale", fontsize=8)
                    page.insert_text((330, 64), "C.F./P.I.", fontsize=8)
                for j, values in enumerate(rows):
                    for x, value in zip((10, 170, 330, 430), values, strict=True):
                        page.insert_text((x, 80+j*30), value, fontsize=8)
            else:
                head = ["Ragione Sociale", "Sede legale", "Sede secondaria",
                        "C.F. / P.IVA", "Sezione", "Data istanza", "Esito"]
                grid = [head, *([a, b, "", c, "", d, ""] for a, b, c, d in rows), [""]*7]
                for j, values in enumerate(grid):
                    for k, value in enumerate(values):
                        x, y = 10+118*k, 80+j*20
                        page.draw_rect((x, y, x+118, y+20))
                        if value:
                            page.insert_text((x+4, y+13), value, fontsize=8)
        return doc.tobytes(no_new_id=True)


@pytest.mark.parametrize("rome", [True, False])
def test_real_pdf_two_engines_replay_every_v1_position(check, monkeypatch, rome):
    key = check.ROMA if rome else check.PERUGIA
    pages = 151 if rome else 183
    raw = fixture_pdf(rome, pages)
    pin = replace(check.PINS[key], original=sha256(raw).hexdigest(), size=len(raw), retained=1, held=4)
    monkeypatch.setitem(check.PINS, key, pin)

    def position(i):
        return [1, i] if rome else [1, 1, i+1]

    counts = dict(pages=pages)
    if not rome:
        counts.update(tableless=pages-1, physical=7, cells=49, headers=1, blank=1)
    expected = dict(counts=counts, cells=[dict(position=position(1), name_cell="Alfa Srl", fiscal_cell="12345678903")],
                    held=[[position(i), "anchor" if i == 5 else "fiscal"] for i in range(2, 6)])
    result = check._scan(key, raw, check.prior.queue._digest(expected))
    assert result == dict(retained=dict(corroborated=1), held=dict(short_digits=1, failed_check=1,
                          additional_literal=1, pair_only_anchor_review=1))
    for override in ("name", "fiscal", "cause", "position", "counts"):
        bad = deepcopy(expected)
        if override == "cause":
            bad["held"][0][1] = "name"
        elif override == "position":
            bad["held"][0][0] = bad["cells"][0]["position"]
        elif override == "counts":
            bad["counts"]["extra"] = 1
        else:
            bad["cells"][0][override+"_cell"] += " "
        with pytest.raises(ValueError):
            check._scan(key, raw, check.prior.queue._digest(bad))


@pytest.mark.parametrize("rome,pages", [(True, 150), (False, 182), (False, 184), (True, 401)])
def test_page_bounds_never_change(check, monkeypatch, rome, pages):
    key = check.ROMA if rome else check.PERUGIA
    raw = fixture_pdf(rome, pages)
    monkeypatch.setitem(check.PINS, key, replace(check.PINS[key], size=len(raw), original=sha256(raw).hexdigest()))
    with pytest.raises(ValueError):
        check._scan(key, raw, "0"*64)


def physical_row(check, value="12345678903", *, day="01/12/2026", name="Alfa", seat="Place"):
    glyphs, words, blanks = [], [], []
    fields = name, seat, value, day
    boxes = tuple((110*i, 10, 110*(i+1), 27) for i in range(4))
    for i, field in enumerate(fields):
        x = boxes[i][0]+2
        for word in field.split():
            words.append((x, 12, x+4*len(word), 19, word))
            glyphs.extend((c, (x+4*k, 12, x+4*k+4, 19), True) for k, c in enumerate(word))
            x += 4*len(word)+2
    return check.Row((1, 1), fields, boxes), check.Readings((glyphs, deepcopy(glyphs)), words, blanks)


def measured(check, row, readings):
    return check._evidence(row, check._reason(check.ROMA, row), readings)


@pytest.mark.parametrize("value,expected", [
    ("12345678903", "valid"), ("P.IVA 12345678903", "additional_literal"), ("C.F. 12345678903", "additional_literal"),
    ("P.IVA 12345678904", "multiple_or_split"), ("12345678904", "failed_check"), ("00000000000", "failed_check"),
    ("", "missing_field"), ("1234567890", "short_digits"), ("123456789012", "other_literal"),
    ("IT12345678903", "other_literal"), ("12345678903 12345678903", "multiple_or_split"),
    ("1234 5678903", "multiple_or_split"), ("1234\n5678903", "multiple_or_split"),
    ("C.F. 12345678903 4", "multiple_or_split"), ("C.F.\n12345678903", "multiple_or_split"),
    ("C.F. 1234567890", "multiple_or_split"), ("P.IVA 0123456789", "multiple_or_split"),
])
def test_no_padding_no_join_no_automatic_correction(check, value, expected):
    row, readings = physical_row(check, value)
    assert measured(check, row, readings) == expected
    assert row.fields[2] == value


def test_no_join_or_omission_of_printed_blank(check):
    row, readings = physical_row(check)
    a, b, _, d = row.fields
    laid_out = replace(row, fields=(a, b, "1234 5678903", d))
    assert measured(check, laid_out, readings) == "additional_literal"
    readings.blanks.append((238, 12, 240, 19))
    assert measured(check, laid_out, readings) != "additional_literal"
    assert measured(check, replace(laid_out, fields=(a, b, "1234\n5678903", d)), readings) != "additional_literal"


@pytest.mark.parametrize("name", [
    "Ragione Sociale Alfa", "Partita IVA Alfa", "Alfa 12345678903", "Domanda", "Alfa PEC", "Impresa", "Via Alfa",
])
def test_additional_evidence_rejects_mixed_name_or_administrative_text(check, name):
    row, readings = physical_row(check, "P.IVA 12345678903", name=name)
    assert measured(check, row, readings) == "name_review"


@pytest.mark.parametrize("drift", [
    "name", "date", "seat", "shift", "boundary", "duplicate", "omission", "substitution",
    "hidden", "different_words", "extra_line", "name_spacing", "misaligned", "layout", "label_only",
])
def test_complete_cell_and_geometry_required(check, drift):
    row, readings = physical_row(check, "P.IVA 12345678903")
    chars = readings.glyphs[1]
    index = next(i for i, (_, box, _) in enumerate(chars) if box[0] >= 220)
    letter, box, _ = chars[index]
    if drift in ("name", "seat", "date"):
        chars.pop({"name": 0, "seat": 5, "date": -1}[drift])
    elif drift in ("boundary", "shift", "extra_line"):
        x = 219 if drift == "boundary" else box[0]+2 if drift == "shift" else box[0]
        y = 18 if drift == "extra_line" else box[1]
        chars[index] = (letter, (x, y, x+4, y+7), True)
    elif drift == "duplicate":
        chars.append(chars[index])
    elif drift == "omission":
        chars.pop(index)
    elif drift == "hidden":
        chars[index] = (letter, box, False)
    elif drift == "substitution":
        chars[index] = ("X", box, True)
    elif drift == "different_words":
        readings.words[3] = (*readings.words[3][:4], "12345678904")
    elif drift == "name_spacing":
        readings.words[0] = (*readings.words[0][:4], "Al fa")
    elif drift == "misaligned":
        row = replace(row, aligned=False)
    elif drift == "layout":
        row = replace(row, boxes=())
    else:
        row = replace(row, fields=("impresa", *row.fields[1:]))
    assert measured(check, row, readings) not in {"valid", "additional_literal"}


@pytest.mark.parametrize("seat,day,expected", [
    ("Place", "", "pair_only_anchor_review"), ("Place", "31/02/2026", "pair_only_anchor_review"),
    ("", "01/12/2026", "anchor_review"), ("", "", "anchor_review"),
])
def test_pair_evidence_does_not_invent_missing_calendar_or_seat(check, seat, day, expected):
    row, readings = physical_row(check, day=day, seat=seat)
    assert measured(check, row, readings) == expected
    row, readings = physical_row(check, "P.IVA 12345678903", day=day, seat=seat)
    assert measured(check, row, readings) == "anchor_review"


def test_header_not_reused_after_missing_page_or_different_frame(check):
    cells = [(x, 10, x+10, 20) for x in range(0, 70, 10)]
    rows = [["Alfa", "Place", "", "12345678903", "", "01/12/2026", ""]]
    grid = SimpleNamespace(rows=[SimpleNamespace(cells=cells)], extract=lambda: rows)
    tab = SimpleNamespace(width=100, height=40, find_tables=lambda: [grid])
    counts, frame = Counter(headers=1), list(range(0, 71, 10))
    row, = check._grid(tab, 2, counts, frame, None)
    assert row.boxes and row.layout
    frame[0] -= 2
    row, = check._grid(tab, 3, counts, frame, None)
    assert not row.boxes and row.layout and not frame
    frame[:] = list(range(0, 71, 10))
    assert list(check._grid(SimpleNamespace(find_tables=lambda: []), 4, counts, frame, None)) == []
    assert not frame and counts["tableless"] == 1
    row, = check._grid(tab, 5, counts, frame, None)
    assert not row.boxes and row.layout
    rows[0] = ["Ragione Sociale", "Sede", "", "P.IVA", "", "Data istanza", ""]
    with pytest.raises(ValueError):
        list(check._grid(tab, 6, counts, frame, None))


def test_roma_cross_checks_both_row_edges_not_just_page_and_ordinal(check):
    import pdfplumber
    fitz = pytest.importorskip("pymupdf")
    raw = fixture_pdf(True, 1)
    with pdfplumber.open(BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        page, other = pdf.pages[0], doc[0]
        readings = check.Readings(check.physical._glyphs(page, other), other.get_text("words"), [])
        header = []
        rows = list(check._bands(page, 1, readings, header))
        assert header and all(row.boxes for row in rows)
        # Remove the second start in only one engine. The lower edge of
        # the previous band becomes uncertain as well.
        readings.words[:] = [w for w in readings.words if w[4] != "Beta"]
        rows = list(check._bands(page, 1, readings, []))
        assert len(rows) == 5 and not rows[0].boxes and not rows[1].boxes and rows[2].boxes
        assert check._reason(check.ROMA, rows[0]) is None
        assert measured(check, rows[0], readings) == "layout_review"
        readings.words[:] = [w for w in readings.words if w[4] != "C.F./P.I."]
        header.clear()
        list(check._bands(page, 1, readings, header))
        assert not header


def test_repeated_position_or_untrusted_repair_vetoes_entire_proof(check, monkeypatch):
    fitz = pytest.importorskip("pymupdf")
    raw = fixture_pdf(True, 151)
    monkeypatch.setitem(check.PINS, check.ROMA, replace(check.PINS[check.ROMA], size=len(raw),
                                                        original=sha256(raw).hexdigest()))
    first = check._bands

    def duplicate(*args):
        row = next(first(*args))
        yield row
        yield row

    monkeypatch.setattr(check, "_bands", duplicate)
    with pytest.raises(ValueError):
        check._scan(check.ROMA, raw, "0"*64)
    monkeypatch.setattr(check, "_bands", lambda *args: pytest.fail("repair used"))
    monkeypatch.setattr(fitz.Document, "is_repaired", True)
    with pytest.raises(ValueError):
        check._scan(check.ROMA, raw, "0"*64)


def test_disjoint_partition_never_leaks_small_margins_or_a_subtractable_singleton(check):
    pin = check.PINS[check.ROMA]
    result = dict(retained=dict(corroborated=1841, review=3),
                  held=dict(additional_literal=1, short_digits=200, failed_check=162))
    out = check._summarize(pin, result)
    assert out["retained"] == {"corroborated": None, "review": None}
    assert check._checked(pin, out) == out
    assert out["held"]["additional_literal"] is None
    assert out["held"]["short_digits"] == 200 and out["held"]["failed_check"] is None
    assert out["held"]["other_literal"] == 0
    assert check._safe([20, 40], 110, {0, 110})
    assert not check._safe([20, 25], 110, set())
    assert not check._safe([20, 40], 110, {63})
    assert not check._safe([20, 40], 110, {48})
    assert not check._safe([10, 30], 41, set())
    assert not check._safe([30], 69, set())
    result["retained"] = dict(corroborated=1644, review=200)
    result["held"] = dict(additional_literal=13, failed_check=197, short_digits=153)
    out = check._summarize(pin, result)
    assert out["retained"]["review"] == 200
    assert out["held"]["failed_check"] is None
    assert out["held"]["additional_literal"] == 13
    assert out["held"]["short_digits"] is None
    assert check._checked(pin, out) == out


@pytest.mark.parametrize("bad", [
    dict(short_digits=360, failed_check=3), dict(short_digits=365), dict(short_digits=0),
    dict(short_digits=None), dict(short_digits=355, failed_check=None, name_review=None),
    dict(short_digits=None, failed_check=None, private=27), dict(short_digits=363.0),
    dict(short_digits=181, failed_check=182), dict(short_digits=363, other_literal=True),
])
def test_parent_checks_even_a_malformed_masked_aggregate(check, bad):
    pin = check.PINS[check.ROMA]
    out = check._summarize(pin, dict(retained=dict(review=1844), held=dict(short_digits=363)))
    out["held"].update(bad)
    with pytest.raises(ValueError):
        check._checked(pin, out)


@pytest.mark.parametrize("counts", [
    {"additional_literal": 364}, {"additional_literal": 362}, {"private": 363},
    {"failed_check": 364, "short_digits": -1}, {"additional_literal": True, "short_digits": 362},
    {"failed_check": 363.0}, {"short_digits": "private"}, {"private": 0, "short_digits": 363},
])
def test_unexpected_or_unbalanced_child_result_cannot_escape(check, counts):
    with pytest.raises(ValueError):
        check._summarize(check.PINS[check.ROMA], dict(retained=dict(corroborated=1844), held=counts))


def test_child_process_gets_no_credentials_or_read_paths(check, monkeypatch):
    child = Mock(return_value=SimpleNamespace(stdout=b"{}"))
    monkeypatch.setattr(check.subprocess, "run", child)
    monkeypatch.setenv("CREDENTIAL", "private")
    assert check._inspect(check.ROMA, b"synthetic", "b"*64) == {}
    args, kwargs = child.call_args
    assert args[0][1] == "-I" and args[0][-2:] == ["--compare", check.ROMA]
    assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
    assert kwargs["input"] == b"synthetic"+bytes.fromhex("b"*64)
    assert kwargs["timeout"] == 180 and kwargs["check"] and kwargs["stderr"] == subprocess.DEVNULL
    child.return_value.stdout = b" "*2049
    with pytest.raises(ValueError):
        check._inspect(check.ROMA, b"synthetic", "b"*64)


def test_worker_applies_suppression_before_returning_any_counts(check, monkeypatch, capsys):
    resource = pytest.importorskip("resource")
    key = check.ROMA
    pin = replace(check.PINS[key], size=3)
    monkeypatch.setitem(check.PINS, key, pin)
    monkeypatch.setattr(resource, "setrlimit", Mock())
    monkeypatch.setattr(check.sys, "stdin", SimpleNamespace(buffer=BytesIO(b"pdf"+b"x"*32)))

    def scan(name, raw, expected):
        assert name == key and raw == b"pdf" and expected == (b"x"*32).hex()
        print("private")
        return dict(retained=dict(corroborated=1843, review=1), held=dict(short_digits=358, name_review=5))

    monkeypatch.setattr(check, "_scan", scan)
    check._child(key)
    output = capsys.readouterr().out
    assert "private" not in output
    report = check._checked(pin, json.loads(output))
    assert all(n is None for n in report["retained"].values())
    assert report["held"]["name_review"] is None and report["held"]["short_digits"] is None


def event(check, monkeypatch, tmp_path):
    path = tmp_path / "event.json"
    revision = "a"*40
    path.write_text(json.dumps(dict(ref="refs/heads/main", after=revision,
                                    repository=dict(full_name=check.REPOSITORY),
                                    head_commit=dict(id=revision, message="test "+check.MARKER))))
    for k, v in dict(GITHUB_JOB="review-914", GITHUB_REF="refs/heads/main", GITHUB_SHA=revision,
                     GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY=check.REPOSITORY,
                     GITHUB_EVENT_PATH=str(path)).items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(check.subprocess, "check_output", lambda *a, **k: ((revision+"\n")*2).encode())
    return path


@pytest.mark.parametrize("drift", [
    "GITHUB_JOB", "GITHUB_REF", "GITHUB_SHA", "GITHUB_EVENT_NAME", "GITHUB_REPOSITORY",
    "after", "ref", "repository", "head", "wrong", "embedded", "double", "different_checkout",
])
def test_trust_gate_rejects_before_store(check, tmp_path, monkeypatch, capsys, drift):
    path = event(check, monkeypatch, tmp_path)
    payload = json.loads(path.read_bytes())
    if drift.startswith("GITHUB_"):
        monkeypatch.setenv(drift, "other")
    elif drift in ("after", "ref"):
        payload[drift] = "other"
    elif drift == "repository":
        payload["repository"]["full_name"] = "other"
    elif drift == "head":
        payload["head_commit"]["id"] = "b"*40
    elif drift == "different_checkout":
        monkeypatch.setattr(check.subprocess, "check_output", lambda *a, **k: b"a"*40+b"\n"+b"b"*40)
    else:
        payload["head_commit"]["message"] = {"wrong": "[other]", "embedded": "prefix"+check.MARKER,
                                             "double": check.MARKER+" "+check.MARKER}[drift]
    path.write_text(json.dumps(payload))
    monkeypatch.setattr(check.prior.StoreConfig, "from_env", lambda: pytest.fail("store access"))
    assert check.main() == 1
    assert capsys.readouterr().out == "quarantine_balance_52385071265 unavailable\n"


@pytest.mark.parametrize("fault", [None, "private_error", "private_key", "partial_result"])
def test_no_partial_output_or_content_after_worker_failure(check, tmp_path, monkeypatch, capsys, fault):
    event(check, monkeypatch, tmp_path)
    monkeypatch.setattr(check.prior.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(check.prior, "client_for", lambda cfg: None)
    monkeypatch.setattr(check.prior, "EvidenceStore", lambda *args: Mock())
    monkeypatch.setattr(check, "_cases", lambda: dict.fromkeys(check.PINS))
    monkeypatch.setattr(check, "_input", lambda *args: (b"private", "private"))

    def inspect(key, *_):
        print("private")
        pin = check.PINS[key]
        if key == check.PERUGIA:
            if fault == "private_error":
                raise ValueError("private")
            if fault == "partial_result":
                return dict(retained={}, held={})
            if fault == "private_key":
                return dict(retained=dict(review=pin.retained), held=dict(private=pin.held))
        return check._summarize(pin, dict(retained=dict(corroborated=pin.retained), held=dict(short_digits=pin.held)))

    monkeypatch.setattr(check, "_inspect", inspect)
    assert check.main() == int(bool(fault))
    captured = capsys.readouterr()
    assert not captured.err and "private" not in captured.out
    if fault:
        assert captured.out == "quarantine_balance_52385071265 unavailable\n"
    else:
        result = json.loads(captured.out.split(" ", 1)[1])
        assert result["revision"] == "a"*40 and result["promotions"] == 0
