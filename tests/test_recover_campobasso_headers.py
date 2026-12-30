"""Synthetic DOCX history. The tests never access external sources or storage."""
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from docx import Document
import pytest

from test_recover_campobasso_applicants import _case
from test_review_five_candidates import job
from test_word_candidates import APPLICANT as ROW, APPLICANT_HEADER as HEADER, docx


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_campobasso_headers as module
    monkeypatch.setattr(module.prior.queue, "_implementation", lambda code: "synthetic")
    return module


def _field(code):
    return [*ROW[:3], code, *ROW[4:]]


BAD = HEADER[:5] + ["Data iscrizione"]
JOINT = _field("Codice fiscale / P. IVA: " + ROW[3])


def _frozen(check, monkeypatch):
    h = check.prior
    store, (first, _) = _case(h, monkeypatch)
    read_first = h.queue._verified_capture
    originals, docs, opened, jobs = {}, {}, [], []
    for i in range(1, 48):
        size = 26 if i <= 27 else 25
        if i not in (1, 2, 47) and size in docs:
            original = docs[size]
        else:
            rows = [HEADER] + [ROW] * size
            if i == 1:
                rows.extend([JOINT, _field("1234 5678903")])
            elif i == 2:
                rows.extend([["", *ROW[1:]]] * 15)
            elif i == 47:
                rows = [HEADER] + [ROW] * 10 + [BAD, ROW, HEADER, ROW, ROW]
            original = docx(rows)
            if i not in (1, 2, 47):
                docs[size] = original
        stream = BytesIO(original)
        with ZipFile(stream, "a") as archive:
            archive.comment = str(i).encode()
        raw = stream.getvalue()
        case = job(h.SOURCE, i)
        case["url"] = f"synthetic-{i}.docx"
        case["capture"].update(byte_size=len(raw), sha256=sha256(raw).hexdigest())
        originals[case["url"]] = (case["capture"].copy(), {"catalogue_record_sha256": "a" * 64}, raw)
        jobs.append(case)

    def verify(client, query):
        opened.append(query["url"])
        if query["url"] == first["url"]:
            return read_first(client, query)
        return originals[query["url"]]

    monkeypatch.setattr(h.queue, "_verified_capture", verify)
    monkeypatch.setattr(h, "cohort", lambda: (first, jobs))
    baseline = h.audit(store, (first, jobs), retain=True)
    assert baseline["retained_pairs"] == 1177 and baseline["snapshots"] == 46
    assert baseline["held_rows"] == 17 and baseline["layout_reasons"] == {"header": 1}
    monkeypatch.setattr(check, "INDEX", baseline["index"])
    opened.clear()
    store.reads.clear()
    return store, originals, opened


def test_exact_history_and_delta_only(check, monkeypatch):
    store, originals, opened = _frozen(check, monkeypatch)
    before = store.bodies.copy()
    dry = check.audit(store)
    assert len(set(store.reads)) == len(store.reads) == 48
    assert dry["prior_pairs"] == 1213 and dry["prior_snapshots"] == 47 and dry["prior_held"] == 17
    assert dry["eligible_pairs"] == 13 and not dry["retained_pairs"] and not dry["delta"]
    assert store.bodies == before
    for save in (True, False):
        assert opened == ["synthetic-47.docx", "synthetic-1.docx"]
        opened.clear()
        report = check.audit(store, retain=True)
        assert report["retained_pairs"] == report["eligible_pairs"] == report["untyped"] == 13
        assert report["previous_increments"] is report["previous_unresolved"] is report["layout_pairs"] is None
        assert report["new_pairs"] == (13 if save else 0) and report["reused_pairs"] == (0 if save else 13)
        assert report["bindings"] == report["promotions"] == 0 and not report["publication_approved"]
        assert not any(token in json.dumps(report) for token in [ROW[0], ROW[3], "synthetic-", "private-"])
        assert len(store.creations) == 49 and all(store.bodies[k] == v for k, v in before.items())
    delta_key = store.creations[-1]
    proof = json.loads(gzip.decompress(store.bodies[delta_key]))
    assert check.prior.queue._digest(proof) == report["delta"] and proof["index_sha256"] == check.INDEX
    assert proof["source_reference_date"] is None and proof["population_scope"] == "applicant"
    assert not proof["binding_approved"] and not proof["edition_verified"] and not proof["publication_approved"]
    layout, extra = proof["versions"]
    assert layout["previous"] is None and len(layout["cells"]) == 12
    assert [row["header_row"] for row in layout["cells"]] == [1] * 10 + [14] * 2
    assert [n for n, _ in layout["headers"]] == [1, 14]
    assert len(extra["cells"]) == 1 and extra["cells"][0]["position"] == [1, 28]
    assert extra["cells"][0]["fiscal_cell"] == JOINT[3] and extra["previous"] in store.creations[1]

    # Neither a damaged previous object nor an altered original can be replaced.
    for key in (store.creations[0], store.creations[4], store.creations[47], delta_key):
        saved = store.bodies[key]
        store.bodies[key] = gzip.compress(b"altered")
        opened.clear()
        with pytest.raises(ValueError):
            check.audit(store, retain=True)
        if key != delta_key:
            assert not opened
        store.bodies[key] = saved
    originals["synthetic-47.docx"][1]["catalogue_record_sha256"] = "b" * 64
    with pytest.raises(ValueError):
        check.audit(store, retain=True)
    assert len(store.creations) == 49


@pytest.mark.parametrize("cut", [BAD, [""] * 6, HEADER[:4] + ["", ""], HEADER[:3] + ["", *HEADER[4:]]])
@pytest.mark.parametrize("width", [6, 7])
def test_no_heading_transfer(check, cut, width):
    suffix = ["Esito"] if width == 7 else []
    body = ROW + ([""] if suffix else [])
    raw = docx([BAD + suffix, body, HEADER + suffix, body, cut + suffix, body, HEADER + suffix, body])
    with pytest.raises(check.word.LayoutError, match="header"):
        check.prior._confirm(raw)
    result = check._increment(raw, None)
    assert result["physical_rows"] == sum(result["counts"].values()) == 8
    assert [(c["position"][1], c["header_row"]) for c in result["cells"]] == [(4, 3), (8, 7)]


def test_two_complete_readings_and_safe_grid_required(check, monkeypatch):
    raw = docx([HEADER, ROW, BAD, ROW])
    with pytest.raises(check.word.LayoutError):
        check._increment(docx([HEADER, ROW, BAD], merge=True), None)
    for index in (0, 1):
        changed = [HEADER.copy(), ROW.copy(), BAD.copy(), ROW.copy()]
        changed[index][2] = "Other"
        monkeypatch.setattr(check, "Document", lambda _: Document(BytesIO(docx(changed))))
        assert not check._increment(raw, None)["cells"]


def test_no_untargeted_correction_or_reconstruction(check):
    cases = [ROW, JOINT, _field("12345678900"), _field(ROW[3] + " " + ROW[3]), _field("1234 5678903"),
             _field("CF:\t" + ROW[3]), _field("C.F. / P.IVA: " + ROW[3] + "x"),
             ["", *JOINT[1:]], [*JOINT[:5], "31/02/2026"]]
    raw = docx([HEADER, *cases])
    assert not check._increment(raw, {2})["cells"]
    assert [c["position"] for c in check._increment(raw, set(range(2, 11)))["cells"]] == [(1, 3)]
    document = Document(BytesIO(raw))
    fiscal = document.tables[0].cell(2, 3).paragraphs[0]
    fiscal.clear()
    fiscal.add_run(JOINT[3][:-5])
    fiscal.add_run(JOINT[3][-5:])
    out = BytesIO()
    document.save(out)
    assert not check._increment(out.getvalue(), {3})["cells"]


def test_only_exact_review_914_request(check, monkeypatch, tmp_path, capsys):
    path = tmp_path / "event.json"
    sha = "a" * 40
    ref = "refs/heads/main"
    repo = check.prior.REPOSITORY
    event = dict(ref=ref, after=sha, repository=dict(full_name=repo),
                 head_commit=dict(id=sha, message=check.MARKER + " [word-continuations]"))
    path.write_text(json.dumps(event))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="push", REF=ref, REPOSITORY=repo,
                     SHA=sha, JOB="review-914").items():
        monkeypatch.setenv("GITHUB_" + k, v)
    monkeypatch.setattr(check.subprocess, "check_output", lambda *a, **kw: ((sha + "\n") * 2).encode())
    assert check._revision() == sha
    monkeypatch.setattr(check, "audit", lambda *a, **kw: pytest.fail("untrusted request"))
    for message in (check.MARKER * 2, "skip" + check.MARKER, check.MARKER + " " + check.prior.MARKER):
        event["head_commit"]["message"] = message
        path.write_text(json.dumps(event))
        assert check.main() == 1
    assert capsys.readouterr().out == "campobasso_headers unavailable authorization\n" * 3
