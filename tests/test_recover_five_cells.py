"""Synthetic documents and an in-memory create-only archive. No live credentials."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from test_review_five_candidates import job, pdf_bytes, workbook


@pytest.fixture
def recovery(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_five_cells as module
    monkeypatch.setattr(module.review.queue, "_implementation", lambda code: "synthetic")
    return module


def _catania(change=lambda b: None, *, name="Synthetic Srl", field="12345678903"):
    from white_list_archive.parsers.catania_candidate import HEADERS
    labels = [HEADERS["listed"].get(i, "ATTIVITA") for i in range(8)]
    row = [name, "Place", None, 1, field, None, "=1+1"]
    return workbook(labels, [row[:4], row, row], change)


def _sassari():
    from white_list_archive.parsers.sassari_openxml import _ACTIVITY_HEADER_TOKENS
    labels = ["Impresa", "Sede legale", "Codice fiscale / partita IVA",
              *_ACTIVITY_HEADER_TOKENS, "Data presentazione istanza",
              "Data inizio iscrizione o permanenza", "Data scadenza iscrizione o permanenza",
              "Note", "Scadenza iscrizione precedente"]
    return workbook(labels, [["Synthetic Srl", "Place", "12345678903"],
                             ["Synthetic in corso", "Place", "12345678903"]])


def _viterbo(x=130, date="01/01/2027", name="Synthetic Srl"):
    lines = [(20, 700, r"Ditta/Societ\340 1 di 1"), (20, 650, "RagioneSociale"), (x, 650, name),
             (20, 620, "Indirizzo"), (20, 550, "Codice Fiscale o P.I: 12345678903"),
             (20, 490, "Data Prima Iscrizione 01/01/2026"), (20, 460, "Scadenza " + date)]
    return pdf_bytes("".join(f"BT /F1 8 Tf {x} {y} Td ({v}) Tj ET\n" for x, y, v in lines))


def _ancona(seat="Place", field="12345678903"):
    from white_list_archive.parsers.ancona_combined import _HEADER
    row = ["Synthetic Srl", seat, "", field, "03/01/2026", "", "", "", ""]
    lines = []
    for i, cells in enumerate([_HEADER, row, [""] * 9, row[:4] + [""] * 4 + ["12/11/2026"]]):
        for j, value in enumerate(cells):
            x, y = 10 + j * 190, 680 - i * 25
            lines.append(f"{x} {y} 190 25 re S\n")
            if value:
                lines.append(f"BT /F1 6 Tf {x+4} {y+8} Td ({value}) Tj ET\n")
    return pdf_bytes("".join(lines))


def _edit_sheet(raw, change):
    result = BytesIO()
    with ZipFile(BytesIO(raw)) as archive, ZipFile(result, "w") as out:
        for name in archive.namelist():
            contents = archive.read(name)
            out.writestr(name, change(contents) if name == "xl/worksheets/sheet1.xml" else contents)
    return result.getvalue()


def _candidates(out, recovery):
    return {r["position"]: r for r in out.rows if recovery.review.literal_name(r["name_cell"])}


def test_xml_requires_exact_text_seat_sector_header_and_visibility(recovery):
    r = recovery
    key = "catania-listed"
    out = r.review.catania(_catania())
    pairs = _candidates(out, r)

    def confirm(raw):
        return r._confirm(key, raw, pairs, out.counts)

    cells = confirm(_catania())
    assert [v["position"] for v in cells] == [(1, 4), (1, 5)]
    assert all(v["columns"] == [1, 5] and v["header"] == [1, 2] for v in cells)
    for other in (_catania(field=12345678903), _catania(field="=1+1"), _catania(name="Other"),
                  _catania(field="12345678900"), _catania(name=" Synthetic Srl")):
        assert not confirm(other)
    for modify in (lambda b: b.active.merge_cells("E4:F4"),
                   lambda b: setattr(b.active.row_dimensions[4], "hidden", True),
                   lambda b: b.active.__setitem__("D4", "=1+1"),
                   lambda b: b.active.__setitem__("D4", "other"),
                   lambda b: b.active.__setitem__("B4", None)):
        assert [x["position"] for x in confirm(_catania(modify))] == [(1, 5)]
    with pytest.raises(ValueError):
        confirm(_catania(lambda b: setattr(b.active.column_dimensions["A"], "hidden", True)))
    with pytest.raises(ValueError):
        confirm(_catania(lambda b: b.active.__setitem__("E2", "Other")))
    with pytest.raises(ValueError):
        confirm(_catania(lambda b: b.create_sheet()))
    with pytest.raises(ValueError):
        confirm(_edit_sheet(_catania(), lambda v: v.replace(b'r="E4"', b'r="D4"')))
    with pytest.raises(ValueError):
        confirm(_edit_sheet(_catania(), lambda v: b'<!DOCTYPE test>' + v))


def test_shared_strings_include_all_runs_and_exclude_formula_caches(recovery):
    r = recovery
    parse = r.ET.fromstring
    shared = [parse("<si><r><t>Syn</t></r><r><t>thetic</t></r></si>")]
    assert r._literal(parse('<c t="s"><v>0</v></c>'), shared) == "Synthetic"
    assert r._literal(parse('<c t="s"><f>0</f><v>0</v></c>'), shared) is None
    with pytest.raises(ValueError):
        r._literal(parse('<c t="s"><v>-1</v></c>'), shared)
    with pytest.raises(ValueError):
        r._literal(parse('<c t="s"><v>1</v></c>'), shared)
    assert r._literal(parse('<c t="inlineStr"><is><rPh><t>Other</t></rPh></is></c>'), shared) is None
    out = r.review.sassari(_sassari())
    assert len(out.rows) == 2
    item, = r._confirm("sassari-combined", _sassari(), _candidates(out, r), out.counts)
    assert item["columns"] == [1, 3] and item["position"] == (1, 3)


def test_viterbo_requires_one_page_consistent_dates_and_overlapping_bands(recovery):
    r = recovery
    raw = _viterbo()
    out = r.review.inspect_pdf("viterbo-listed", raw)
    pair, = out.rows
    with r.review.pdfplumber.open(BytesIO(raw)) as doc:
        page = doc.pages[0]
        text = page.extract_text(layout=True, x_tolerance=1, y_tolerance=2)
        words = [(w["x0"], w["top"], w["x1"], w["bottom"], w["text"])
                 for w in r.review.viterbo_pages._words(page)]

        def verify(body, tokens):
            other = SimpleNamespace(rect=SimpleNamespace(width=page.width, height=page.height),
                                    get_text=lambda k, **kw: tokens if k == "words" else body)
            return list(r._viterbo(page, other, pair, 1))

        assert len(verify(text, words)) == 1
        assert not verify(text.replace("2027", "2028"), words)
        assert not verify(text, [(l+4, t, u+4, b, v) for l, t, u, b, v in words])
        assert not verify(text, words + [next(w for w in words if w[-1] == "12345678903")])
        assert not verify(text, [w for w in words if w[-1] != "Indirizzo"])


def test_ancona_rechecks_all_labels_and_same_row_without_assigning_state(recovery):
    r = recovery
    raw = _ancona()
    out = r.review.inspect_pdf("ancona-combined", raw)
    with r.review.pdfplumber.open(BytesIO(raw)) as doc:
        page = doc.pages[0]
        table, = page.find_tables()
        texts = {tuple(b): text for row, values in zip(table.rows, table.extract(), strict=True)
                 for b, text in zip(row.cells, values, strict=True)}

        def verify():
            text = SimpleNamespace(extractTextbox=lambda b: texts[tuple(b)])
            return list(r._ancona(page, text, out.rows))

        cells = verify()
        assert [v["position"] for v in cells] == [(1, 2), (1, 4)]
        assert all("status" not in v and v["header"] == [1, 1, 1] and v["columns"] == [1, 4] for v in cells)
        texts[tuple(table.rows[1].cells[1])] = "Different"
        assert [v["position"] for v in verify()] == [(1, 4)]
        texts[tuple(table.rows[3].cells[3])] = "12345678903 12345678903"
        assert not verify()
        texts[tuple(table.rows[0].cells[3])] = "Other"
        assert not verify()


@pytest.mark.parametrize("key,make,n", [("viterbo-listed", _viterbo, 1), ("ancona-combined", _ancona, 2)])
def test_pdf_third_reader_on_synthetic_pdfs(recovery, key, make, n):
    pytest.importorskip("pymupdf")
    raw = make()
    out = recovery.review.inspect_pdf(key, raw)
    cells = recovery._confirm(key, raw, _candidates(out, recovery), out.counts)
    assert len(cells) == n
    assert all(len(c["name_box"]) == len(c["fiscal_box"]) == 4 for c in cells)


class StorageError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class Store:
    config = SimpleNamespace(bucket="test")
    read_verified = None

    def __init__(self):
        self.bodies, self.reads, self.creations = {}, [], []
        self.client = self

    def head_object(self, *, Bucket, Key):
        return {"LastModified": datetime(2026, 12, 28, 22, 7, 9, tzinfo=timezone.utc)}

    def get_object(self, *, Bucket, Key):
        self.reads.append(Key)
        if Key not in self.bodies:
            raise StorageError("NoSuchKey")
        return {"Body": BytesIO(self.bodies[Key])}

    def put_object(self, *, Bucket, Key, Body, IfNoneMatch, Metadata, ContentType):
        assert Bucket == "test" and IfNoneMatch == "*" and Key not in self.bodies
        assert Key == f"history/v1/observations/{Metadata['sha256']}.json.gz"
        assert ContentType == "application/gzip" and Metadata["sha256"] == sha256(gzip.decompress(Body)).hexdigest()
        self.creations.append(Key)
        self.bodies[Key] = Body


def _case(r, monkeypatch):
    raw = _catania()
    s, i = 0, 15
    j = job("catania-listed")
    j["capture"].update(byte_size=len(raw), sha256=sha256(raw).hexdigest())
    queue = r.review.queue
    identity = queue._identity(j, r.review.CODE)
    target = r.review.TARGETS[s, i]
    outcome = dict(job=r.review.WINDOWS[s][0], lookup=i, hypothesis=target[0], stage=target[1],
                   diagnosis=r.review.reproduce(j, raw, target), **r.review.measure(target[0], raw))
    pin = r.Pin(len(raw), identity["document_sha256"], queue._digest(outcome))
    monkeypatch.setitem(r.PINS, (s, i), pin)
    manifest = j["capture"].copy()
    proof = dict(identity=identity, code_revision=r.review.CODE, capture_manifest_sha256=queue._digest(manifest),
                 capture_id=manifest["capture_id"], review_status="quarantined_candidate_extraction",
                 records=[], qa_flags=[], diagnostics={"stage": target[1]},
                 error_type=r.review.error_type(target[1]), publication_approved=False)
    proof["payload_sha256"] = queue._digest(proof)
    store = Store()
    store.bodies[queue._key(identity)] = json.dumps(proof).encode()
    monkeypatch.setattr(queue, "_verified_capture", lambda *args: (manifest, {}, raw))
    return store, (s, i, j, identity), pin


def _copies(r, monkeypatch):
    store, case, pin = _case(r, monkeypatch)
    row = {}
    r._process(store, case, row, True)
    assert row["confirmed"] == row["retained"] == 2 and row["disputed"] == 0
    assert row["prior"] == 2 and row["held"] == 1 and row["examined"] == 3
    assert len(store.creations) == 1 and store.reads.count(r.review.queue._key(case[3])) == 1
    key, = store.creations
    payload = json.loads(gzip.decompress(store.bodies[key]))
    assert all(payload[k] is False for k in ("edition_verified", "publication_approved", "binding_approved"))
    assert "Place" not in json.dumps(payload) and "status" not in json.dumps(payload)
    return store, case, pin, key, row["snapshot"]


def test_read_only_then_exact_conditional_copy_and_cached_reuse(recovery, monkeypatch):
    r = recovery
    store, case, _ = _case(r, monkeypatch)
    row = {}
    r._process(store, case, row, False)
    assert row["confirmed"] == 2 and not store.creations
    store, case, pin, key, digest = _copies(r, monkeypatch)
    before = deepcopy(store.bodies)
    row = {}
    r._process(store, case, row, True)
    assert row["reused"] and not row.get("preverified") and row["snapshot"] == digest
    monkeypatch.setitem(r.RETAINED, pin.sha, digest)
    monkeypatch.setattr(r.review, "reproduce", lambda *a: pytest.fail("pinned snapshot must be read first"))
    monkeypatch.setattr(r, "_confirm", lambda *a: pytest.fail("already confirmed"))
    row = {}
    r._process(store, case, row, True)
    assert row["reused"] == row["preverified"] == 1 and row["retained"] == 2
    assert store.bodies == before and store.creations == [key] and store.reads.count(key) == 4


@pytest.mark.parametrize("drift", ["lost", "corrupt", "different_document", "manifest", "unbound_refusal",
                                    "approved", "different_method", "baseline", "duplicate_position",
                                    "bogus_columns", "bad_fiscal", "missing_cells", "extra_field", "bad_key"])
def test_pinned_copy_is_never_rebuilt_after_readback_failure(recovery, monkeypatch, drift):
    r = recovery
    store, case, pin, key, digest = _copies(r, monkeypatch)
    payload = json.loads(gzip.decompress(store.bodies[key]))
    if drift == "lost":
        del store.bodies[key]
    elif drift == "corrupt":
        store.bodies[key] = gzip.compress(b"{}")
    elif drift == "bad_key":
        digest = "../other"
    else:
        if drift == "different_document":
            payload["document_sha256"] = "0"*64
        if drift == "manifest":
            payload["capture_manifest_sha256"] = "0"*64
        if drift == "unbound_refusal":
            payload["refusal"] = "0"*64
        if drift == "approved":
            payload["binding_approved"] = True
        if drift == "different_method":
            payload["method"] = "other"
        if drift == "baseline":
            payload["baseline"]["diagnosis"]["line"] += 1
        if drift == "duplicate_position":
            payload["cells"][0]["position"] = payload["cells"][1]["position"]
        if drift == "bogus_columns":
            payload["cells"][0]["columns"] = [1, 3]
        if drift == "bad_fiscal":
            payload["cells"][0]["fiscal_cell"] = "12345678900"
        if drift == "missing_cells":
            payload["cells"] = []
        if drift == "extra_field":
            payload["cells"][0]["seat"] = "Other"
        digest = r.review.queue._digest(payload)
        store.bodies[f"history/v1/observations/{digest}.json.gz"] = gzip.compress(
            json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())
    monkeypatch.setitem(r.RETAINED, pin.sha, digest)
    with pytest.raises((ValueError, StorageError)):
        r._process(store, case, {}, True)
    assert store.creations == [key] and all(".." not in k for k in store.reads)


@pytest.mark.parametrize("drift", ["profile", "digest", "size", "capture"])
def test_profile_or_source_drift_blocks_creation(recovery, monkeypatch, drift):
    r = recovery
    store, case, pin = _case(r, monkeypatch)
    if drift == "capture":
        case[2]["capture"]["capture_id"] = "other"
    else:
        patch = {"profile": {"profile": "0"*64}, "digest": {"sha": "0"*64}, "size": {"size": pin.size + 1}}
        monkeypatch.setitem(r.PINS, case[:2], pin._replace(**patch[drift]))
    with pytest.raises(ValueError):
        r._process(store, case, {}, True)
    assert not store.creations


@pytest.mark.parametrize("drift", ["path", "bucket", "condition", "digest", "body", "metadata"])
def test_writer_has_only_the_exact_observation_key_and_bytes(recovery, monkeypatch, drift):
    store = Store()
    payload = {"test": 1}

    def foreign(view, data):
        digest = recovery.review.queue._digest(data)
        kwargs = dict(Bucket="test", Key=f"history/v1/observations/{digest}.json.gz",
                      IfNoneMatch="*", Body=gzip.compress(b'{"test":1}'),
                      ContentType="application/gzip", Metadata={"sha256": digest})
        kwargs.update({"path": {"Key": "operations/v1/candidate-extract/other.json"},
                       "bucket": {"Bucket": "other"}, "condition": {"IfNoneMatch": ""},
                       "digest": {"Key": f"history/v1/observations/{'0'*64}.json.gz"},
                       "body": {"Body": gzip.compress(b"{}")}, "metadata": {"Metadata": {}}}[drift])
        view.client.put_object(**kwargs)
        return digest

    monkeypatch.setattr(recovery, "save_snapshot", foreign)
    with pytest.raises(ValueError):
        recovery._retain(store, payload)
    assert not store.creations


def test_read_failure_and_post_create_corruption_are_fatal_even_on_race(recovery, monkeypatch):
    r = recovery
    store = Store()

    def deny(**kw):
        raise StorageError("AccessDenied")

    with monkeypatch.context() as patch:
        patch.setattr(store, "get_object", deny)
        with pytest.raises(StorageError):
            r._retain(store, {"test": 1})
        assert not store.creations
    create = store.put_object

    def race(**kw):
        create(**kw)
        if corrupt:
            store.bodies[kw["Key"]] = gzip.compress(b"{}")
        raise StorageError("412")

    monkeypatch.setattr(store, "put_object", race)
    corrupt = False
    assert r._retain(store, {"test": 1}) == (r.review.queue._digest({"test": 1}), False)
    corrupt = True
    with pytest.raises(ValueError):
        r._retain(store, {"test": 2})
    with pytest.raises(ValueError):
        r._retain(store, {"test": 2})
    assert len(store.creations) == 2


def _cases(r):
    cases = []
    for (s, i), (key, _, _) in r.review.TARGETS.items():
        j = job(key, i)
        if (s, i) in r.PINS:
            pin = r.PINS[s, i]
            j["capture"].update(byte_size=pin.size, sha256=pin.sha)
        cases.append((s, i, j, r.review.queue._identity(j, r.review.CODE)))
    return cases


def test_end_to_end_partial_retry_reads_only_the_pending_document_again(recovery, monkeypatch):
    pytest.importorskip("pymupdf")
    r = recovery
    inputs = {(0, 14): _sassari(), (0, 15): _catania(), (0, 17): _viterbo(), (1, 13): _ancona()}
    cases = _cases(r)
    examined = prior = 0
    for s, i, j, identity in cases[1:]:
        target = r.review.TARGETS[s, i]
        raw = inputs[s, i]
        outcome = dict(job=r.review.WINDOWS[s][0], lookup=i, hypothesis=target[0], stage=target[1],
                       diagnosis=r.review.reproduce(j, raw, target), **r.review.measure(target[0], raw))
        pin = r.Pin(len(raw), sha256(raw).hexdigest(), r.review.queue._digest(outcome))
        identity.update(document_bytes=pin.size, document_sha256=pin.sha)
        monkeypatch.setitem(r.PINS, (s, i), pin)
        examined += outcome["examined"]
        prior += outcome["pairs"]
    monkeypatch.setattr(r, "PRIOR", prior)
    monkeypatch.setattr(r, "EXAMINED", examined)
    store = Store()
    failed = {(0, 15)}

    def read(client, case, pin):
        if case[:2] in failed:
            raise StorageError("NoSuchKey")
        return inputs[case[:2]], dict(refusal="a"*64, capture_manifest_sha256="b"*64)

    monkeypatch.setattr(r, "_input", read)
    report = r.audit(store, cases)
    assert report["completed"] == 3 and not store.creations
    report = r._run(store, r._targets(cases), retain=True)
    assert report["failures"] == {"0.15": "receipt_or_original"} and len(store.creations) == 3
    for key in store.creations:
        body = gzip.decompress(store.bodies[key])
        monkeypatch.setitem(r.RETAINED, json.loads(body)["document_sha256"], sha256(body).hexdigest())
    failed.clear()
    report = r._run(store, r._targets(cases), retain=True)
    assert r._complete(report) and report["preverified"] == 3 and report["measured"] == 1
    assert report["confirmed"] is None and not report["references"] and "Synthetic" not in json.dumps(report)
    assert len(store.creations) == 4 and sum(len(json.loads(gzip.decompress(store.bodies[key]))["cells"])
                                              for key in store.creations) == prior == 6


def test_frozen_selection_never_reads_fifth_file_or_reassigns_positions(recovery, monkeypatch):
    r = recovery
    cases = _cases(r)
    calls = []

    def fail(store, case, row, retain):
        assert not retain
        calls.append(case[:2])
        row["phase"] = "independent_read"
        raise ValueError("Synthetic Srl")

    monkeypatch.setattr(r, "_process", fail)
    report = r.audit(None, cases)
    assert calls == list(r.PINS) and (0, 12) not in calls
    assert len(report["failures"]) == 4 and "Synthetic" not in json.dumps(report)
    for wrong in (cases[:-1], cases[1:], cases[:-1] + cases[:1], list(reversed(cases))):
        with pytest.raises(ValueError):
            r.audit(None, wrong)
    cases[-1][3]["document_sha256"] = cases[1][3]["document_sha256"]
    with pytest.raises(ValueError):
        r.audit(None, cases)
    assert len(calls) == 4


def test_summary_distinguishes_retention_from_agreement_and_masks_complements(recovery):
    r = recovery
    rows = {slot: dict(phase="complete", verified=1, reproduced=1, measured=1,
                       examined=prior + held, prior=prior, held=held, retained=prior, confirmed=prior,
                       disputed=0, snapshot=str(i)*64)
            for i, (slot, (prior, held)) in enumerate(zip(r.PINS, [(800, 70), (800, 70), (800, 70),
                                                                  (643, 88)], strict=True))}
    row = rows[0, 14]
    row.update(preverified=1, reused=1, measured=0, reproduced=0)
    output = r._summary(rows, True)
    assert r._complete(output) and not r._complete(dict(output, bindings=1))
    assert not r._complete(dict(output, retained=1)) and not r._complete(dict(output, verified=3))
    assert output["prior"] == output["confirmed"] == output["retained"] == 3043
    assert output["verified"] == output["preverified"] + output["reproduced"] == output["snapshots"] == 4
    assert output["measured"] == 3 and output["preverified"] == output["reused"] == 1
    assert output["bindings"] == output["promotions"] == 0 and "outcomes" not in output
    row.update(confirmed=799, disputed=1, retained=799)
    output = r._summary(rows, True)
    assert r._complete(output)
    assert all(output[k] is None for k in ("confirmed", "disputed", "retained"))
    row.update(confirmed=789, disputed=11, retained=789)
    assert r._summary(rows, True)["disputed"] == 11
    row["retained"] -= 1
    with pytest.raises(ValueError):
        r._summary(rows, True)
    assert r._summary(rows, False)["retained"] is None
    row.update(phase="private_readback")
    output = r._summary(rows, True)
    assert output["failures"] == {"0.14": "private_readback"} and output["snapshots"] == 3
    assert "confirmed" not in output and "retained" not in output and "prior" not in output


def test_protected_entry_requires_exact_push_before_archive_and_redacts_errors(recovery, tmp_path, monkeypatch, capsys):
    from white_list_archive.storage import evidence

    r = recovery
    sha, env = "a"*40, tmp_path / "event.json"
    event = dict(head_commit=dict(id=sha, message=r.MARKER), after=sha, repository=dict(full_name=r.REPOSITORY),
                 ref="refs/heads/main")
    for k, v in dict(GITHUB_EVENT_PATH=str(env), GITHUB_REF=event["ref"], GITHUB_REPOSITORY=r.REPOSITORY,
                     GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push", GITHUB_SHA=sha).items():
        monkeypatch.setenv(k, v)
    calls = []
    monkeypatch.setattr(evidence, "StoreConfig", SimpleNamespace(from_env=lambda: calls.append("credential")))
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(r.review, "cohort", lambda: _cases(r))
    monkeypatch.setattr(r.review, "check_readers", lambda: calls.append("readers"))
    monkeypatch.setattr(r.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(r.subprocess, "check_output", lambda *a, **k: (sha + "\n" + origin).encode())
    origin = "b"*40
    env.write_text(json.dumps(event))
    assert r.main() == 1 and not calls
    origin = sha
    for k, v in (("GITHUB_REF", "refs/heads/other"), ("GITHUB_EVENT_NAME", "pull_request"),
                 ("GITHUB_REPOSITORY", "other"), ("GITHUB_SHA", "e"*40), ("GITHUB_JOB", "replay-916")):
        with monkeypatch.context() as patch:
            patch.setenv(k, v)
            assert r.main() == 1 and not calls
    for k, v in (("after", "0"*40), ("ref", "refs/heads/other"), ("repository", {"full_name": "other"}),
                 ("head_commit", dict(id="b"*40, message=r.MARKER)),
                 ("head_commit", dict(id=sha, message=r.MARKER + " " + r.MARKER)),
                 ("head_commit", dict(id=sha, message="prefix" + r.MARKER))):
        env.write_text(json.dumps(dict(event, **{k: v})))
        assert r.main() == 1 and not calls
    env.write_text(json.dumps(event))

    def simulate(store, targets, retain):
        assert [c[:2] for c in targets] == list(r.PINS) and retain
        print("Synthetic Srl")
        return dict(completed=4, failures={}, bindings=0, promotions=0, verified=4, measured=4, reproduced=4,
                    preverified=0, snapshots=4, reused=0, without_agreement=0, examined=3341, held=298, prior=3043,
                    confirmed=3000, disputed=43, retained=3000)

    monkeypatch.setattr(r, "_run", simulate)
    assert r.main() == 0 and calls == ["readers", "credential"]
    monkeypatch.setattr(r, "_run", lambda *args, **kw: 1/0)
    assert r.main() == 1 and "Synthetic" not in capsys.readouterr().out


def test_private_writer_has_separate_step_and_remains_independent():
    from pathlib import Path
    flow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    review = flow.split("\n  review-914:", 1)[1].split("\n  replay-916:", 1)[0]
    when = "contains(github.event.head_commit.message, '[retain-five-52393971951]')"
    assert when in review.split("runs-on:", 1)[0]
    assert "github.event_name == 'push'" in review and "github.ref == 'refs/heads/main'" in review
    steps = review.split("\n      - name: ")
    step, = [s for s in steps if "python scripts/recover_five_cells.py" in s]
    assert f"\n        if: {when}\n" in step
    assert "AWS_ACCESS_KEY_ID" in step
    assert "brindisi" not in step.lower()
    assert "scripts/review_five_candidates" not in step
    assert review.index("PyMuPDF==1.26.6") < review.index("AWS_ACCESS_KEY_ID")
    assert when in next(s for s in steps if "PyMuPDF==1.26.6" in s)
    assert flow.count("- 'scripts/recover_five_cells.py'") == 2
    for target in (".github/workflows/reviewed-successors.yml", "scripts/operational_queues.py"):
        assert "scripts/recover_five_cells.py" in Path(target).read_text()
