"""Synthetic borderless listings, explicit visibility failures and archive-free checks."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from types import SimpleNamespace as Obj

import pdfplumber
import pytest


@pytest.fixture
def terms(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_udine_terms
    return fiscal_udine_terms


def _pdf(*, name_size=7, name_y=464.34, extra="", second="DEMO TWO"):
    """Different font metrics put a word 0.547 pt above one anchor and 0.622 above the other."""
    stream = []
    def write(x, y, text, size=8):
        stream.append(f"BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET")
    for y, name, code in ((488, "DEMO ONE", "12345678903"), (463, second, "01234567897")):
        write(60, 488 if y == 488 else name_y, name, 8 if y == 488 else name_size)
        write(260, y, "SEDE")
        write(520, y, code)
        write(620, y, "01/01/2026")
        write(720, y, "01/01/2027")
    content = "\n".join(stream) + "\n" + extra + "\n"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 840 580] /Contents 5 0 R "
               "/Resources << /Font << /F1 3 0 R >> >> >>",
               f"<< /Length {len(content)} >>\nstream\n{content}endstream"]
    data = "%PDF-1.4\n"
    offsets = ["0000000000 65535 f "]
    for i, body in enumerate(objects, 1):
        offsets.append(f"{len(data):010d} 00000 n ")
        data += f"{i} 0 obj\n{body}\nendobj\n"
    trailer = len(data)
    data += "xref\n0 6\n" + "\n".join(offsets)
    data += f"\ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{trailer}\n%%EOF\n"
    return data.encode("ascii")


def _streams(terms, body):
    with pdfplumber.open(BytesIO(body)) as pdf:
        page = pdf.pages[0]
        words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False,
                                   use_text_flow=False, return_chars=True)
        primary = terms.prior.Page(page.width, page.height, words)
    return primary, terms.prior._poppler(body, 1)[0], terms._raw_poppler(body, 1)[0]


def _actual(terms, body):
    primary, secondary, raw = _streams(terms, body)
    pairs = {(1, n): dict(name_cell=row.name, fiscal_cell=row.code)
             for n, row in enumerate(terms.grid._rows(primary), 1)}
    with closing(terms.pdfium.PdfDocument(body)) as doc, closing(doc[0]) as p, closing(p.get_textpage()) as layer:
        [row] = terms.grid._page(1, primary, secondary, pairs, {}, [(1, 1)], layer, 580)
    return row


def _pin(terms, body, monkeypatch):
    key = (2, 4)
    previous = terms.prior.PINS[key]
    pin = terms.grid.PINS[key]
    monkeypatch.setitem(terms.prior.PINS, key, previous._replace(sha=sha256(body).hexdigest(), size=len(body)))
    monkeypatch.setitem(terms.grid.PINS, key, pin._replace(pages=1))
    return key


poppler = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler available in protected review")


@poppler
def test_actual_borderless_overlap_confirmed_on_all_complete_cells(terms, monkeypatch):
    pytest.importorskip("pymupdf")
    body = _pdf()
    key = _pin(terms, body, monkeypatch)
    row = _actual(terms, body)
    assert row[:3] == ((1, 1), *terms.STRATUM)
    [result] = terms._document(body, key, {row[0]: row[3:]})
    assert result[:3] == ((1, 1), "next_row_overlap", "exact")
    assert len(result[3]) == 5 and all(a[2] == b[0] for a, b in zip(result[3], result[3][1:]))


@poppler
@pytest.mark.parametrize("defect", ["primary_glyph", "second_glyph", "wrong_mu_text", "wrong_pdfium_text",
                                    "replacement", "secret", "extra", "too_far", "another_neighbour",
                                    "raw_conflict", "same_coordinate", "no_neighbour", "different_code",
                                    "different_name", "changed_boxes", "malformed_bytes", "document_size",
                                    "repaired", "xref", "page_count", "version"])
def test_any_unconfirmed_component_protects_the_whole_row(terms, monkeypatch, defect):
    fitz = pytest.importorskip("pymupdf")
    body = _pdf()
    key = _pin(terms, body, monkeypatch)
    measured = _actual(terms, body)
    targets = {measured[0]: measured[3:]}
    if defect in ("primary_glyph", "second_glyph", "extra", "same_coordinate", "too_far"):
        name = "_pdfium_trace" if defect == "second_glyph" else "_mu_trace"
        original = getattr(terms, name)
        def altered(*args):
            trace = original(*args)
            y = min(trace)
            code, x, top = trace[y][0]
            if defect == "extra":
                trace[y].append((code, 15, top))
            elif defect == "same_coordinate":
                trace[y].append(trace[y][0])
            elif defect == "too_far":
                trace[y][0] = (code, x + .101, top)
            else:
                trace[y][0] = (None, x, top)
            return trace
        monkeypatch.setattr(terms, name, altered)
    elif defect == "wrong_mu_text":
        monkeypatch.setattr(fitz.TextPage, "extractTextbox", lambda *args: "CONFLICT")
    elif defect in ("wrong_pdfium_text", "replacement", "secret"):
        text = {"wrong_pdfium_text": "OTHER", "replacement": "\ufffd", "secret": "fi\ufb02"}[defect]
        monkeypatch.setattr(terms.grid, "_bounded", lambda *args: text)
    elif defect in ("raw_conflict", "no_neighbour", "another_neighbour", "different_name", "different_code"):
        raw = terms._raw_poppler(body, 1)
        if defect == "no_neighbour":
            raw[0].words[:] = [w for w in raw[0].words if w["top"] < 100]
        else:
            token = {"raw_conflict": "ONE", "another_neighbour": "TWO", "different_name": "DEMO",
                     "different_code": "12345678903"}[defect]
            next(w for w in raw[0].words if w["text"] == token)["text"] = "COMPETING"
        monkeypatch.setattr(terms, "_raw_poppler", lambda *_: raw)
    elif defect == "changed_boxes":
        targets[measured[0]][0][0][0] += 1
    elif defect == "malformed_bytes":
        body = body + b"x"
    elif defect == "document_size":
        old = terms.prior.PINS[key]
        monkeypatch.setitem(terms.prior.PINS, key, old._replace(size=1))
    elif defect == "repaired":
        monkeypatch.setattr(fitz.Document, "is_repaired", property(lambda _: True))
    elif defect == "xref":
        monkeypatch.setattr(terms.pdfium.raw, "FPDF_DocumentHasValidCrossReferenceTable", lambda _: 0)
    elif defect == "page_count":
        monkeypatch.setitem(terms.grid.PINS, key, terms.grid.PINS[key]._replace(pages=2))
    elif defect == "version":
        monkeypatch.setattr(fitz, "VersionBind", "unknown")
    if defect in ("changed_boxes", "malformed_bytes", "document_size", "repaired", "xref", "page_count", "version"):
        with pytest.raises(ValueError):
            terms._document(body, key, targets)
    else:
        [row] = terms._document(body, key, targets)
        assert row[2] in terms.DECISIONS - {"exact"}
        if defect == "replacement":
            assert row[2] == "unmapped_character"
        elif defect == "secret":
            assert row[2] == "ligature"


@poppler
@pytest.mark.parametrize("defect", ["none", "spill_remains", "different_word", "same_word_elsewhere",
                                    "different_neighbour", "missing_ownership", "ambiguous_rectangle",
                                    "native_conflict", "last", "unshared", "primary_spill"])
def test_each_displaced_word_requires_one_complete_neighbour(terms, defect):
    primary, secondary, raw = [terms._bands(v) for v in _streams(terms, _pdf())]
    assert len(secondary[0].spill) == 2
    if defect == "spill_remains":
        secondary[0].spill += (secondary[0].groups[0][0],)
    elif defect == "primary_spill":
        primary[1].spill = (primary[1].groups[0][0],)
    elif defect == "different_word":
        primary[1].groups[0][0]["text"] = "NEW"
    elif defect == "same_word_elsewhere":
        primary[1].groups[0][0]["x0"] += 4
    elif defect == "different_neighbour":
        raw[1].values = ("OTHER", *raw[1].values[1:])
    elif defect == "missing_ownership":
        secondary[1].groups[0].pop()
    elif defect == "ambiguous_rectangle":
        primary[1].groups[0].append(dict(primary[1].groups[0][0]))
    elif defect == "last":
        secondary.pop()
    elif defect == "unshared":
        secondary[0].high = secondary[0].original_high
    check = lambda *a: "native" if defect == "native_conflict" else None
    assert terms._neighbour(0, primary, secondary, raw, check) == (defect == "none")


@poppler
@pytest.mark.parametrize("defect", ["none", "seat", "start", "end", "column", "shared", "marker",
                                    "heading", "duplicate", "boundary", "identity"])
def test_disjoint_intervals_shrink_but_cannot_expand_or_mix_original_fields(terms, defect):
    primary, *_ = _streams(terms, _pdf())
    row = [w for w in primary.words if w["top"] < 100]
    if defect == "seat":
        primary.words.remove(next(w for w in row if w["text"] == "SEDE"))
    elif defect == "start":
        next(w for w in row if w["text"] == "01/01/2026")["text"] = "31/02/2026"
    elif defect == "end":
        next(w for w in row if w["text"] == "01/01/2027")["text"] = "01/01/2025"
    elif defect == "column":
        first = next(w for w in row if w["text"] == "ONE")
        first["x1"] = 263
    elif defect == "shared":
        primary.words.append(next(w for w in row if w["text"] == "ONE"))
    elif defect == "marker":
        primary.words.append(dict(row[0], text="OTHER", x0=470, x1=480))
    elif defect == "heading":
        primary.words.extend([dict(row[0], text="SEZIONE", x0=50, x1=100),
                              dict(row[0], text="II", x0=105, x1=120)])
    elif defect == "duplicate":
        primary.words.append(dict(next(w for w in row if w["text"] == "12345678903")))
    elif defect == "boundary":
        row[0]["bottom"] = 120
    elif defect == "identity":
        next(w for w in primary.words if w["text"] == "TWO")["text"] = "ONE"
        next(w for w in primary.words if w["text"] == "01234567897")["text"] = "12345678903"
    a, b = terms._bands(primary)
    assert a.high == b.low and a.high < a.original_high
    assert a.valid == (defect == "none")


@pytest.mark.parametrize("defect", ["none", "missing", "extra", "different", "invisible", "duplicate",
                                    "swapped", "x", "y", "outside"])
def test_glyph_mapping_is_a_bijection_of_visible_origins(terms, defect):
    expected = [(65, 10, 20), (66, 14, 20)]
    actual = expected.copy()
    if defect == "missing":
        actual.pop()
    elif defect == "extra":
        actual.append((67, 8, 20))
    elif defect == "different":
        actual[0] = (70, 10, 20)
    elif defect == "invisible":
        actual[0] = (None, 10, 20)
    elif defect == "duplicate":
        actual[0] = actual[1]
    elif defect == "swapped":
        actual = [(66, 10, 20), (65, 14, 20)]
    elif defect == "x":
        actual[1] = (66, 14.11, 20)
    elif defect == "y":
        actual[1] = (66, 14, 20.11)
    elif defect == "outside":
        actual.append((67, 21, 20))
    assert terms._agrees(expected, {20: actual}, [0, 0, 20000, 30000]) == (defect in {"none", "outside"})


@pytest.mark.parametrize("a,b,reason", [
    ("A", "A B", "appended_text"), ("A B", "A", "shorter_text"),
    ("A C", "A B C", "extra_word"), ("A B C", "A C", "missing_word"),
    ("A B", "A C", "different_text"), ("A B", "A \ufb01", "ligature"),
    ("A B", "A \ufffd", "unmapped_character"), ("A B", "A (cid:987)", "unmapped_character"),
])
def test_text_clues_never_edit_the_source(terms, a, b, reason):
    original = Obj(name=a)
    secondary = Obj(name=b)
    state = Obj(values=[b], spill=(), groups=[[]])
    assert terms._cause(original, secondary, state, state) == reason
    assert (original.name, secondary.name) == (a, b)


def _published(terms):
    return dict(method=terms.grid.METHOD, prior_revision=terms.grid.REVIEW, prior_job=terms.grid.JOB,
                revision=terms.REVIEW, previous_verified=2520, original_holds=17, documents=2,
                inspected=363, exact=0, pending=363, majority_cause="other_name_text",
                breakdown=dict(exact={}, pending={"other_name_text/ambiguous": 252, "pooled": 111}),
                measurement_sha256=terms.MEASURED, promotions=0, bindings=0, approvals=0, writes=0)


def test_published_profile_commits_all_363_positions_and_the_two_old_receipts(terms):
    assert terms._digest(_published(terms)) == terms.PROFILE
    assert sum(p.disputed for p in terms.grid.PINS.values()) == 363
    assert sum(p.confirmed for p in terms.grid.PINS.values()) == 2520
    assert sum(terms.prior.PINS[k].held for k in terms.grid.PINS) == 17


def _old_rows(terms):
    result = {}
    for key, pin in terms.grid.PINS.items():
        result[key] = [((1, i+1), *(terms.STRATUM if i < 126 else ("placeholder", "not_examined")),
                        ([1, 2, 3, 4],), ([4, 5, 6, 7],)) for i in range(pin.disputed)]
    return result


@pytest.mark.parametrize("drift", ["none", "digest", "holds", "pool", "count", "position", "approvals"])
def test_previous_exact_profile_is_required_and_only_the_disclosed_class_selected(terms, monkeypatch, drift):
    old = _old_rows(terms)
    summary = _published(terms)
    summary.pop("revision")
    if drift == "digest":
        summary["measurement_sha256"] = "0"*64
    elif drift == "holds":
        summary["original_holds"] -= 1
    elif drift == "pool":
        summary["breakdown"]["pending"] = {"other_name_text/ambiguous": 251, "pooled": 112}
    elif drift == "count":
        old[2, 4].pop(0)
    elif drift == "position":
        old[2, 5][0] = old[2, 5][1]
    elif drift == "approvals":
        summary["approvals"] = 1
    monkeypatch.setattr(terms.grid, "_report", lambda value: summary)
    if drift != "none":
        with pytest.raises(ValueError):
            terms._targets(old)
    else:
        selected = terms._targets(old)
        assert [len(v) for v in selected.values()] == [126, 126]
        assert sum(len(v) for v in old.values()) == 363
        assert all(set(r) == {(1, n) for n in range(1, 127)} for r in selected.values())
        assert "placeholder" not in repr(selected)


@pytest.mark.parametrize("drift", ["none", "extra", "body", "size", "no_read"])
def test_one_verified_original_is_reused_without_archival_writes(terms, monkeypatch, drift):
    raw = _pdf()
    key = _pin(terms, raw, monkeypatch)
    if drift == "size":
        p = terms.prior.PINS[key]
        monkeypatch.setitem(terms.prior.PINS, key, p._replace(size=len(raw)+1))
    seen = []
    def fetch(expected):
        seen.append(expected)
        return raw if drift != "body" else raw[:-1]+b"x"
    store = Obj(client=Obj(get_object=lambda: None, head_object=lambda: None, put_object=lambda: pytest.fail()),
                config=Obj(bucket="demo"), read_verified=fetch)
    def document(view, case):
        assert not hasattr(view.client, "put_object")
        if drift != "no_read":
            view.read_verified("verified")
        if drift == "extra":
            view.read_verified("verified")
        return ["example"]
    monkeypatch.setattr(terms.grid, "_document", document)
    if drift == "none":
        assert terms._replay(store, key) == (["example"], raw)
        assert seen == ["verified"]
    else:
        with pytest.raises(ValueError):
            terms._replay(store, key)


def _rows(n):
    rows = [((1, i+1), "next_row_overlap", "exact" if i < n else "unverified_neighbour",
             ((123456789, 0, 0, 0),), ((12, 0, 0, 0),)) for i in range(252)]
    return {(2, 4): rows[:126], (2, 5): rows[126:]}


@pytest.mark.parametrize("n", [0, 1, 9, 10, 123, 241, 242, 243, 251, 252])
def test_one_grouped_breakdown_with_complement_protection_and_no_coordinates(terms, n):
    results = _rows(n)
    report = terms._report(results)
    assert report["previous_verified"] + report["disputed"] + report["original_holds"] == 2900
    assert report["carried_pooled"] == 111 and report["inspected"] == 252
    assert sum(sum(group.values()) for group in report["breakdown"].values()) == 252
    assert all(v >= 10 for g in report["breakdown"].values() for v in g.values())
    if 0 < min(n, 252-n) < 10:
        assert report["exact"] is report["pending"] is None
        assert set(report["breakdown"]) == {"combined"}
    else:
        assert (report["exact"], report["pending"]) == (n, 252-n)
    assert all(report[k] == 0 for k in ("approvals", "writes", "promotions", "bindings"))
    assert not any(token in json.dumps(report) for token in ("123456789", "position", "name_cell", "fiscal_cell"))
    assert terms._report(dict(reversed(results.items()))) == report
    row = results[2, 4][0]
    results[2, 4][0] = (*row[:3], (), row[-1])
    assert terms._report(results)["measurement_sha256"] != report["measurement_sha256"]


@pytest.mark.parametrize("defect", ["message", "code", "impossible", "duplicate", "missing", "extra"])
def test_a_free_form_or_incomplete_report_is_rejected(terms, defect):
    results = _rows(10)
    rows = results[2, 5]
    pos, cause, decision, left, right = rows[0]
    if defect == "message":
        rows[0] = (pos, "private", decision, left, right)
    elif defect == "code":
        rows[0] = (pos, cause, "private", left, right)
    elif defect == "impossible":
        rows[0] = (pos, "ligature", "exact", left, right)
    elif defect == "duplicate":
        rows[0] = rows[1]
    elif defect == "missing":
        rows.pop()
    elif defect == "extra":
        results[1, 2] = []
    with pytest.raises(ValueError):
        terms._report(results)


@pytest.mark.parametrize("defect", ["none", "repo", "job", "branch", "event", "head", "duplicate",
                                    "substring", "after", "fork", "checkout", "stale"])
def test_protected_entry_requires_its_own_marker_before_access(terms, tmp_path, monkeypatch, defect):
    sha, alt = "a"*40, "b"*40
    marker = {"duplicate": terms.MARKER+" "+terms.MARKER, "substring": "skip"+terms.MARKER}.get(defect, terms.MARKER)
    repo = terms.prior.REPOSITORY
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
        assert kwargs["env"] == terms.prior.SAFE_ENV
        head, main = alt if defect == "checkout" else sha, alt if defect == "stale" else sha
        return f"{head}\n{main}\n".encode()
    monkeypatch.setattr(terms.subprocess, "check_output", checkout)
    if defect == "none":
        assert terms._revision() == sha
    else:
        with pytest.raises(ValueError):
            terms._revision()


@pytest.mark.parametrize("failure", ["none", "gate", "replay", "profile", "reader"])
def test_silent_command_and_frozen_scope_before_any_new_read(terms, monkeypatch, capsys, failure):
    from white_list_archive.storage import evidence as storage
    called = []
    old = _old_rows(terms)
    summary = _published(terms)
    summary.pop("revision")
    if failure == "profile":
        summary["inspected"] = 362
    monkeypatch.setattr(terms.grid, "_report", lambda _: summary)
    def revision():
        print("private")
        if failure == "gate":
            raise ValueError("private")
        return "a"*40
    def replay(_, case):
        print("private")
        if failure == "replay":
            raise RuntimeError("private")
        return old[case], b"private"
    def document(_, key, targets):
        called.append(key)
        assert len(targets) == 126
        if failure == "reader":
            raise RuntimeError("private")
        return _rows(30)[key]
    monkeypatch.setattr(terms, "_revision", revision)
    monkeypatch.setattr(terms.grid, "_cohort", lambda: list(terms.grid.PINS))
    monkeypatch.setattr(terms, "_replay", replay)
    monkeypatch.setattr(terms, "_document", document)
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(storage, "client_for", lambda _: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *a: None)
    assert terms.main() == int(failure != "none")
    text, err = capsys.readouterr()
    assert not err and "private" not in text
    label, result = text.split(" ", 1)
    assert label == "udine_terms_52421045221"
    if failure == "none":
        assert called == list(terms.grid.PINS) and json.loads(result)["exact"] == 30
    else:
        assert result == "unavailable\n"
        if failure in ("replay", "gate", "profile"):
            assert not called
