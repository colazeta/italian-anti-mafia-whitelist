"""Synthetic Udine PDFs only. No archived documents, credentials or network."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest

from test_fiscal_udine_terms import _actual, _pdf, _pin, _streams, poppler


@pytest.fixture
def overlap(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_udine_overlap
    return fiscal_udine_overlap


def _case(module, raw, monkeypatch):
    old = module.old
    key = _pin(old, raw, monkeypatch)
    row = _actual(old, raw)
    assert row[:3] == ((1, 1), *old.STRATUM)
    return key, {row[0]: row[3:]}


@poppler
@pytest.mark.parametrize("baseline, extra, prior, confirmed", [
    (474, "", "primary_vertical_edge", True),
    (473, "", "primary_vertical_edge", True),
    (472, "", "primary_vertical_edge", True),
    (471, "", "primary_vertical_edge", False),
    (475, "", "unverified_neighbour", True),
    (488, "BT /F1 8 Tf 60 500 Td (PRECEDENTE) Tj ET", "mupdf_cell", True),
    (488, "", "exact", True),
])
def test_borderless_two_row_proof_preserves_the_original_result(overlap, monkeypatch, baseline, extra, prior, confirmed):
    pytest.importorskip("pymupdf")
    raw = _pdf(extra=extra).replace(b"488 Td", f"{baseline} Td".encode())
    key, targets = _case(overlap, raw, monkeypatch)
    snapshot = deepcopy(targets)
    [before] = overlap.old._document(raw, key, targets)
    assert before[:3] == ((1, 1), "next_row_overlap", prior)
    [(pos, rows)] = overlap._document(raw, key, targets)
    assert pos == before[0] and bool(rows) == confirmed
    if confirmed:
        assert len(rows) == 2 and all(len(line) == 3 for line in rows)
        for a, b in zip(*rows, strict=True):
            assert len(a) == len(b) == 5 and a[0][3] == b[0][1]
            for group in (a, b):
                assert all(x[2] == y[0] for x, y in zip(group, group[1:]))
        if baseline == 474:
            assert rows[0][0][0][3] > 107156  # Old nominal limit, unchanged in #1048.
    assert snapshot == targets
    assert overlap.old._document(raw, key, targets) == [before]


@poppler
@pytest.mark.parametrize("extra", [
    "0 G 0.1 w 0 471 m 800 471 l S",                 # Between the two rows.
    "0 G 0.1 w 182 460 m 182 480 l S",               # Between columns.
    "0 g 420 476 0.25 0.25 re f",                   # Tiny foreign mark.
    "0 g 310 466 0.25 0.25 re f",                   # On the second row.
    "1 g 61 476 0.1 0.1 re f",                     # Partial overlay.
    "1 g 59 473 19 9 re f",                         # Erasure.
    "BT /F1 6 Tf 3 Tr 9 475 Td (HIDDEN) Tj ET",     # Invisible text.
    "BT /F1 6 Tf 0 Tr 12 463 Td (EXTRA) Tj ET",     # Unassigned text.
    "BT /F1 6 Tf 762 475 Td (CLOSE) Tj ET",       # Too close to the rightmost date.
])
def test_actual_extra_ink_and_foreign_text_block_both_rows(overlap, monkeypatch, extra):
    pytest.importorskip("pymupdf")
    raw = _pdf(extra=extra).replace(b"488 Td", b"474 Td")
    key, targets = _case(overlap, raw, monkeypatch)
    assert overlap._document(raw, key, targets) == [((1, 1), ())]


@poppler
@pytest.mark.parametrize("defect", [
    "duplicate", "moved", "unknown", "competing_contour", "neighbour", "swapped", "missing",
    "ink_left", "ink_right", "mupdf_text", "pdfium_text", "generation", "invisible", "bad_date",
])
def test_each_independent_check_can_veto_the_pair(overlap, monkeypatch, defect):
    fitz = pytest.importorskip("pymupdf")
    raw = _pdf().replace(b"488 Td", b"474 Td")
    if defect == "bad_date":
        raw = raw.replace(b"01/01/2027", b"31/02/2027")
    key, targets = _case(overlap, raw, monkeypatch)
    if defect in ("duplicate", "moved", "unknown", "competing_contour"):
        real = overlap._contours
        def damaged(*args):
            left, right = real(*args)
            chars = right[min(right)]
            c, x, y, b = chars[0]
            if defect == "duplicate":
                chars.append(chars[0])
            elif defect == "moved":
                chars[0] = c, x+.101, y, b
            elif defect == "unknown":
                chars[0] = None, x, y, b
            else:
                left[95].append((65, 12, 95, (12, 94, 15, 103)))
            return left, right
        monkeypatch.setattr(overlap, "_contours", damaged)
    elif defect in ("neighbour", "swapped", "missing"):
        [page] = overlap.old._raw_poppler(raw, 1)
        if defect == "neighbour":
            next(w for w in page.words if w["text"] == "TWO")["text"] = "ALTERED"
        elif defect == "swapped":
            next(w for w in page.words if w["text"] == "12345678903")["text"] = "01234567897"
        else:
            page.words[:] = [w for w in page.words if w["top"] < 109]
        monkeypatch.setattr(overlap.old, "_raw_poppler", lambda *_: [page])
    elif defect in ("ink_left", "ink_right"):
        real = overlap._renders
        def altered(*args):
            images = real(*args)
            images[int(defect == "ink_right")].putpixel((3, 50), 254)
            return images
        monkeypatch.setattr(overlap, "_renders", altered)
    elif defect == "mupdf_text":
        monkeypatch.setattr(fitz.TextPage, "extractTextbox", lambda *_: "CONFLICT")
    elif defect == "pdfium_text":
        monkeypatch.setattr(overlap.grid, "_bounded", lambda *_: "CONFLICT")
    elif defect == "generation":
        monkeypatch.setattr(overlap.pdfium.raw, "FPDFText_IsGenerated", lambda *_: 1)
    elif defect == "invisible":
        monkeypatch.setattr(overlap.old, "_mu_trace", lambda *_: {})
    assert overlap._document(raw, key, targets) == [((1, 1), ())]


@poppler
@pytest.mark.parametrize("defect", ["targets", "hash", "size", "xref", "repaired", "version", "pages", "timeout"])
def test_failed_measurement_cannot_be_recorded_as_a_negative_result(overlap, monkeypatch, defect):
    fitz = pytest.importorskip("pymupdf")
    raw = _pdf().replace(b"488 Td", b"474 Td")
    key, targets = _case(overlap, raw, monkeypatch)
    if defect == "targets":
        targets[1, 1][0][0][0] += 1
    elif defect == "hash":
        raw = raw[:-1]+b"x"
    elif defect == "size":
        raw += b"x"
    elif defect == "xref":
        monkeypatch.setattr(overlap.pdfium.raw, "FPDF_DocumentHasValidCrossReferenceTable", lambda *_: 0)
    elif defect == "repaired":
        monkeypatch.setattr(fitz.Document, "is_repaired", property(lambda _: True))
    elif defect == "version":
        monkeypatch.setattr(fitz, "VersionBind", "other")
    elif defect == "pages":
        monkeypatch.setitem(overlap.grid.PINS, key, overlap.grid.PINS[key]._replace(pages=2))
    else:
        clock = iter((0, 0, overlap.DOCUMENT_SECONDS))
        monkeypatch.setattr(overlap, "monotonic", lambda: next(clock))
    with pytest.raises(ValueError):
        overlap._document(raw, key, targets)


def _published():
    return dict(method="udine_whole_cells_52421045221_v1", previous_job=162251667501,
                previous_measurement="dbcd56de09e55f5c0020084115db25ac6b69e973790871064487c3c5c5ed05d2",
                previous_revision="b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230",
                revision="237951c047428ea4a8c0e305ef1388351d5664cf",
                previous_verified=2520, original_holds=17, disputed=363, carried_pooled=111, inspected=252,
                exact=0, pending=252, measurement_sha256="81c69ab1e0bdd09c4b7eed710bb76b239f1dd66b71d70e43ba9531acbf489d19",
                breakdown=dict(exact={}, pending={"next_row_overlap/mupdf_cell": 60,
                     "next_row_overlap/native_only_poppler": 37, "next_row_overlap/primary_vertical_edge": 138,
                     "pooled": 17}), writes=0, promotions=0, bindings=0, approvals=0)


def test_published_job_including_its_frozen_measurement(overlap):
    assert overlap._digest(_published()) == overlap.PROFILE
    assert overlap.JOB == 162297685826 and overlap.MEASURED == _published()["measurement_sha256"]


def _sample(count):
    area = tuple((i*1000, 1234567, (i+1)*1000, 1235567) for i in range(5))
    cells = ((area,)*3, (tuple((x, v, r, v+1000) for x, _, r, v in area),)*3)
    targets = {key: {(1, n+1): ("private",) for n in range(126)} for key in ((2, 4), (2, 5))}
    results = {key: [(pos, cells if i*126 + n < count else ()) for n, pos in enumerate(group)]
               for i, (key, group) in enumerate(targets.items())}
    return targets, results


@pytest.mark.parametrize("n", [0, 1, 9, 10, 112, 225, 226, 234, 235, 236, 242, 243, 244, 245, 251, 252])
def test_only_global_balance_with_two_complements_and_no_disaggregation(overlap, n):
    targets, results = _sample(n)
    report = overlap._report(_published(), targets, results)
    assert report["previous"] == _published()
    assert report["inspected"] == 252
    assert all(report[k] == 0 for k in ("writes", "bindings", "promotions", "approvals"))
    if 0 < n < 10 or (225 < n <= 252 and n != 235):
        assert report["exact"] is report["pending"] is None
    else:
        assert (report["exact"], report["pending"]) == (n, 252-n)
    assert "breakdown" not in report and "1234567" not in json.dumps(report)
    assert "private" not in json.dumps(report)
    assert overlap._report(_published(), targets, dict(reversed(results.items()))) == report


@pytest.mark.parametrize("defect", ["missing", "extra", "duplicated", "coordinate", "unpaired", "one_engine", "gap", "seam", "free"])
def test_no_extraneous_incomplete_or_unexpected_results(overlap, defect):
    targets, results = _sample(10)
    rows = results[2, 4]
    pos, cells = rows[0]
    if defect == "missing":
        rows.pop()
    elif defect == "extra":
        results[1, 3] = []
    elif defect == "duplicated":
        rows[0] = rows[1]
    elif defect == "coordinate":
        rows[0] = (1, 900), cells
    elif defect == "unpaired":
        rows[0] = pos, cells[:1]
    elif defect == "one_engine":
        rows[0] = pos, (cells[0][:1], cells[1])
    elif defect == "seam":
        rows[0] = pos, (cells[0], cells[0])
    elif defect == "gap":
        group = cells[0][0]
        rows[0] = pos, ((((1, *group[0][1:]), *group[1:]), *cells[0][1:]), cells[1])
    else:
        rows[0] = pos, "private"
    with pytest.raises(ValueError):
        overlap._report(_published(), targets, results)


@pytest.mark.parametrize("defect", ["none", "repo", "job", "branch", "event", "head", "duplicate", "old",
                                    "grid", "substring", "after", "fork", "checkout", "stale"])
def test_protected_entry_before_any_read(overlap, tmp_path, monkeypatch, defect):
    sha, alt = "a"*40, "b"*40
    marker = overlap.MARKER
    marker = {"duplicate": marker+" "+marker, "substring": "skip"+marker,
              "old": marker+" "+overlap.old.MARKER, "grid": marker+" "+overlap.grid.MARKER}.get(defect, marker)
    repo = overlap.prior.REPOSITORY
    path = tmp_path / "event"
    path.write_text(json.dumps(dict(head_commit=dict(id=alt if defect == "head" else sha, message="Review "+marker),
                                    after=alt if defect == "after" else sha, ref="refs/heads/main",
                                    repository=dict(full_name="other/repo" if defect == "fork" else repo))))
    env = dict(SHA=sha, REF="refs/heads/other" if defect == "branch" else "refs/heads/main",
               EVENT_NAME="pull_request" if defect == "event" else "push", EVENT_PATH=str(path),
               JOB="other" if defect == "job" else "review-914",
               REPOSITORY="other/repo" if defect == "repo" else repo)
    for k, v in env.items():
        monkeypatch.setenv("GITHUB_"+k, v)

    def checkout(*args, **kwargs):
        assert kwargs["env"] == overlap.prior.SAFE_ENV
        head, main = alt if defect == "checkout" else sha, alt if defect == "stale" else sha
        return f"{head}\n{main}\n".encode()

    monkeypatch.setattr(overlap.subprocess, "check_output", checkout)
    if defect == "none":
        assert overlap._revision() == sha
    else:
        with pytest.raises(ValueError):
            overlap._revision()


@pytest.mark.parametrize("failure", ["none", "gate", "original", "body", "count", "prior", "measurement",
                                     "masked", "action", "injected", "timeout", "reader", "incomplete"])
def test_one_get_per_object_and_no_partial_or_private_output(overlap, monkeypatch, capsys, failure):
    from white_list_archive.storage import evidence as storage

    targets, results = _sample(20)
    keys = list(overlap.grid.PINS)
    calls = []
    raw = {k: ("private"+str(k)).encode() for k in keys}
    before = _published()
    before.pop("revision")
    if failure == "count":
        before["inspected"] -= 1
    elif failure == "prior":
        before["previous_job"] -= 1
    elif failure == "measurement":
        before["measurement_sha256"] = "0"*64
    elif failure == "masked":
        before["breakdown"]["pending"]["pooled"] -= 1
    elif failure == "action":
        before["writes"] += 1
    elif failure == "injected":
        before["note"] = "private"

    def revision():
        print("private")
        if failure == "gate":
            raise ValueError("private")
        return "a"*40

    def get(key):
        calls.append(("get", key))
        if failure == "original" and key == keys[-1]:
            raise OSError("private")
        return raw[key]+(b"x" if failure == "body" else b"")

    def original(view, key):
        assert not hasattr(view.client, "put_object")
        view.read_verified(key)
        return []

    def terms(data, key, selected):
        assert data is raw[key] and selected is targets[key]
        calls.append(("before", key))
        return []

    def document(data, key, selected):
        assert data is raw[key] and selected is targets[key]
        assert [k for op, k in calls if op == "before"] == keys
        calls.append(("after", key))
        print("private")
        if key == keys[-1] and failure == "reader":
            raise RuntimeError("private")
        if key == keys[-1] and failure == "incomplete":
            return []
        return results[key]

    for key in keys:
        pin = overlap.prior.PINS[key]
        monkeypatch.setitem(overlap.prior.PINS, key, pin._replace(sha=sha256(raw[key]).hexdigest(), size=len(raw[key])))
    if failure == "timeout":
        clock = iter((0, overlap.TOTAL_SECONDS))
        monkeypatch.setattr(overlap, "monotonic", lambda: next(clock))
    client = Obj(get_object=None, head_object=None, put_object=lambda *_: pytest.fail("write"))
    store = Obj(client=client, config=Obj(bucket="demo"), read_verified=get)
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(storage, "client_for", lambda _: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *a: store)
    monkeypatch.setattr(overlap, "_revision", revision)
    monkeypatch.setattr(overlap.grid, "_cohort", lambda: keys)
    monkeypatch.setattr(overlap.grid, "_document", original)
    monkeypatch.setattr(overlap.old, "_targets", lambda _: targets)
    monkeypatch.setattr(overlap.old, "_document", terms)
    monkeypatch.setattr(overlap.old, "_report", lambda _: before)
    monkeypatch.setattr(overlap, "_document", document)
    assert overlap.main() == int(failure != "none")
    text, err = capsys.readouterr()
    assert not err and "private" not in text and len(text.splitlines()) == 1
    label, result = text.split(" ", 1)
    assert label == "udine_overlap_52421045221"
    if failure == "none":
        assert calls == [(op, key) for op in ("get", "before", "after") for key in keys]
        report = json.loads(result)
        assert report["previous"] == _published()
        assert report["exact"] == 20 and report["pending"] == 232
    else:
        assert result == "unavailable\n"
        if failure not in ("reader", "incomplete"):
            assert not any(op == "after" for op, _ in calls)
        if failure == "gate":
            assert not calls


def _dense_page():
    import pymupdf as mu

    stream = []

    def write(x, y, text, size=8):
        stream.append(f"BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET")

    for i in range(11):
        y0 = 540-46*i
        for y, name, code in ((y0, "PRIMO", "12345678903"), (y0-11, "SECONDO", "01234567897")):
            write(60, y if y == y0 else y+1.34, f"IMPRESA DEMO {name} S.R.L. {i}", 8 if y == y0 else 7)
            write(260, y, f"VIA ESEMPIO {i} - COMUNE DIMOSTRATIVO")
            write(520, y, code)
            write(620, y, "01/01/2026")
            write(720, y, "01/01/2027")
    with mu.open(stream=_pdf(), filetype="pdf") as src:
        src.update_stream(5, ("\n".join(stream)+"\n").encode())
        return src.tobytes()


def _load(module, key, pages):
    import pymupdf as mu
    from time import monotonic

    sample = _dense_page()
    left, right, _ = _streams(module.old, sample)
    a, b = map(module.grid._rows, (left, right))
    assert len(a) == len(b) == 22
    with mu.open() as out, mu.open(stream=sample, filetype="pdf") as src:
        for _ in range(pages):
            out.insert_pdf(src)
        body = out.tobytes()
    with pytest.MonkeyPatch.context() as patch:
        pin = module.prior.PINS[key]
        patch.setitem(module.prior.PINS, key, pin._replace(size=len(body), sha=sha256(body).hexdigest()))
        patch.setitem(module.grid.PINS, key, module.grid.PINS[key]._replace(pages=pages))
        positions = [(p, i+1) for i in (0, 10) for p in range(1, pages+1)]
        targets = {(p, i): (a[i-1].boxes, b[i-1].boxes) for p, i in positions[:126]}
        start = monotonic()
        before = module.old._document(body, key, targets)
        middle = monotonic()
        after = module._document(body, key, targets)
        stop = monotonic()
    assert len(before) == len(after) == min(pages*2, 126)
    assert all(r[2] == "primary_vertical_edge" for r in before)
    assert all(cells for _, cells in after)
    return dict(pages=pages, inspected=len(after), previous_seconds=round(middle-start, 2),
                additional_seconds=round(stop-middle, 2))


@poppler
def test_two_disjoint_targets_on_a_dense_synthetic_page(overlap):
    pytest.importorskip("pymupdf")
    assert _load(overlap, (2, 4), 1)["inspected"] == 2


def synthetic_load():
    """Optional offline timing, outside ordinary pytest collection."""
    import fiscal_udine_overlap as module
    for key, pin in module.grid.PINS.items():
        print(json.dumps(_load(module, key, pin.pages)), flush=True)


@poppler
@pytest.mark.parametrize("difference, confirmed", [(1.5, True), (3.001, False)])
def test_metric_only_poppler_veto_preserves_three_point_limit(overlap, monkeypatch, difference, confirmed):
    """Simulate a different Poppler descent only, without modifying a source glyph."""
    pytest.importorskip("pymupdf")
    raw = _pdf().replace(b"488 Td", b"475 Td")
    poppler_reader = overlap.prior._poppler

    def different_metrics(*args):
        [page] = poppler_reader(*args)
        next(w for w in page.words if w["text"] == "SEDE")["bottom"] += difference
        return [page]

    monkeypatch.setattr(overlap.prior, "_poppler", different_metrics)
    key, targets = _case(overlap, raw, monkeypatch)
    [before] = overlap.old._document(raw, key, targets)
    assert before[1:3] == ("next_row_overlap", "native_only_poppler")
    [(_, cells)] = overlap._document(raw, key, targets)
    assert bool(cells) == confirmed


@poppler
def test_independent_column_outside_the_measured_strip_is_preserved(overlap, monkeypatch):
    pytest.importorskip("pymupdf")
    raw = _pdf(extra="BT /F1 6 Tf 790 475 Td (OUTSIDE) Tj ET").replace(b"488 Td", b"474 Td")
    key, targets = _case(overlap, raw, monkeypatch)
    [(_, rows)] = overlap._document(raw, key, targets)
    assert rows and all(760032 < group[-1][2] < 790000 for group in rows[0])
