"""Synthetic confirmation and retention for the frozen December 29 refusals."""
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest

from test_current_holds import book, proof_case
from test_venezia_intake import _pdf


@pytest.fixture
def replay(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_current_holds
    return recover_current_holds


HEADER = ("Ragione Sociale", "Sede legale", "Sede secondaria", "Codice fiscale",
          "Data iscrizione", "Data scadenza", "Note")
ROW = ("ESEMPIO", "CITTA", "", "12345678903", "01/01/2026", "01/01/2027", "")


def _cases(replay):
    for (shard, index), pin in replay.PINS.items():
        key, stage = replay.review.HOLDS[shard][index]
        job = dict(config=dict(source_key=key), capture=dict(capture_id="private"))
        identity = dict(document_sha256=pin.sha, document_bytes=pin.size, source_series_hypothesis=key)
        yield shard, index, job, identity, stage


def test_exact_disjoint_cohort(replay):
    cases = list(_cases(replay))
    replay._check_cohort(cases)
    assert sum(p.pairs for p in replay.PINS.values()) == 7959
    assert sum(p.held for p in replay.PINS.values()) == 5933
    assert len({c[3]["source_series_hypothesis"] for c in cases}) == 12
    assert len(replay.PINS) == len({p.sha for p in replay.PINS.values()}) == 13
    for invalid in [cases[:-1], cases[:-1] + [cases[0]]]:
        with pytest.raises(ValueError):
            replay._check_cohort(invalid)
    # The two Udine hypotheses are identical. Their frozen byte identities are not interchangeable.
    a, b = cases[9][3], cases[10][3]
    a["document_sha256"], b["document_sha256"] = b["document_sha256"], a["document_sha256"]
    with pytest.raises(ValueError):
        replay._check_cohort(cases)


@pytest.mark.parametrize("drift", ["none", "revision", "before", "after", "manifest", "bytes", "stage",
                                    "receipt", "status", "time", "flags", "length", "fingerprint"])
def test_complete_receipt_read_once_before_use(replay, monkeypatch, drift):
    store, case = proof_case(replay.review, monkeypatch, drift)
    store.read_verified = lambda manifest: pytest.fail("No real archive in fixture")
    size, digest = case[3]["document_bytes"], case[3]["document_sha256"]
    pin = replay.PINS[case[:2]]._replace(size=size, sha="0"*64 if drift == "fingerprint" else digest)
    monkeypatch.setitem(replay.PINS, case[:2], pin)
    seen = []
    original = store.client.get_object
    def read(**kw):
        seen.append(kw["Key"])
        return original(**kw)
    store.client.get_object = read
    if drift == "none":
        body, receipt = replay._input(store, case)
        assert len(body) == size and len(seen) == 1
        assert set(receipt) == {"refusal", "capture_manifest_sha256"}
        assert all(len(value) == 64 for value in receipt.values())
    else:
        with pytest.raises(ValueError):
            replay._input(store, case)


@pytest.mark.parametrize("key,slot", [("sassari-combined", 3), ("firenze-listed", 6), ("fermo-applicants", 10)])
def test_independent_sheet_check(replay, key, slot):
    raw = book(key)
    out = replay.review.workbook(key, raw)
    pairs = {item["position"]: item for item in out.rows}
    held = dict(out.held)
    result, checks = replay._measure(key, raw, pairs, held, out.counts)
    assert checks == {}
    assert len(held) == 3 and len(result) == 1
    assert result[0]["position"] == (1, slot)
    assert result[0]["proof"] == "literal_sheet_xml"
    assert result[0]["columns"] == list(replay.SHEETS[key][::2])


@pytest.mark.parametrize("drift", ["hidden", "column", "merge", "formula", "name", "fiscal", "number"])
def test_worksheet_disagreement_remains_held(replay, drift):
    key = "firenze-listed"
    out = replay.review.workbook(key, book(key))
    pairs = {item["position"]: item for item in out.rows}
    def change(sheet):
        if drift == "hidden":
            sheet.row_dimensions[6].hidden = True
        elif drift == "column":
            sheet.column_dimensions["D"].hidden = True
        elif drift == "merge":
            sheet.merge_cells("A6:B6")
        elif drift == "formula":
            sheet["E6"] = "=1+1"
        elif drift == "name":
            sheet["A6"] = "DIVERSA"
        elif drift == "fiscal":
            sheet["D6"] = "12345678900"
        elif drift == "number":
            sheet["D6"] = 12345678903
    assert not list(replay._workbook(key, book(key, change), pairs))


def test_prior_evidence_must_balance_every_hold_class(replay):
    key = "sassari-combined"
    job = dict(config=dict(source_key=key))
    raw = book(key)
    out = replay.review.workbook(key, raw)
    expected = dict(profile=dict(out.counts), reasons=dict(Counter(reason for _, reason in out.held)))
    pin = replay.Pin(len(raw), 1, 3, sha256(raw).hexdigest(), replay.review.queue._digest(expected))
    pairs, held, _ = replay._baseline(job, raw, pin)
    assert len(pairs) == 1 and len(held) == 3
    for changed in [pin._replace(held=4), pin._replace(pairs=2), pin._replace(profile="0"*64)]:
        with pytest.raises(ValueError):
            replay._baseline(job, raw, changed)


def _word(text, x, y):
    return dict(text=text, x0=x, top=y, x1=x + 15, bottom=y + 8)


def _layout(replay, *rows):
    return replay.Page(840, 580, [_word(text, x * 100 + 12, 60 + y * 25)
                                  for y, row in enumerate(rows) for x, text in enumerate(row) if text])


def _listed(replay, key="trento-listed", row=ROW, next_offset=0):
    raw = _pdf(rows=[ROW], per_page={2: [row]}, header=HEADER, repeat_header=False, title="Imprese iscritte",
               dates=("01/01/2026",) * 2, page_offsets={2: next_offset})
    cfg = dict(source_key=key, authority_key=key.split("-")[0], population_scope="listed")
    out = replay.review.pdf_evidence(cfg, raw)
    pages = [_layout(replay, HEADER, ROW), _layout(replay, row)]
    pairs = {item["position"]: item for item in out.rows}
    return raw, pages, pairs, dict(out.held), out.counts


@pytest.mark.parametrize("key", ["perugia-listed", "trento-listed"])
def test_recover_headerless_row_only_after_independent_grid_agreement(replay, monkeypatch, key):
    raw, pages, pairs, held, profile = _listed(replay, key)
    monkeypatch.setattr(replay, "_poppler", lambda *_: pages)
    result, checks = replay._measure(key, raw, pairs, held, profile)
    assert set(pairs) == {(1, 1, 2)} and held == {(2, 1, 1): "layout"}
    assert [r["position"] for r in result] == [(1, 1, 2), (2, 1, 1)]
    assert all(r["columns"] == [1, 4] and r["header"] == (1, 1, 1) for r in result)
    assert checks["aligned_rows"] == 2 and checks["confirmed_headers"] == 1


@pytest.mark.parametrize("case", ["offset", "label", "order", "calendar", "seat", "missing", "extra_code",
                                  "fiscal", "fiscal_split", "counterpart", "dimensions", "opposite",
                                  "disagreement", "header_drift", "prior_fiscal"])
def test_drift_or_ambiguous_grid_never_credits_an_extra_pair(replay, case):
    row = list(ROW)
    if case == "order":
        row[4], row[5] = row[5], row[4]
    elif case == "calendar":
        row[4] = "30/02/2026"
    elif case == "seat":
        row[1] = ""
    elif case == "fiscal":
        row[3] = "12345678900"
    elif case == "fiscal_split":
        row[3] = "1234 5678903"
    raw, pages, pairs, held, _ = _listed(replay, row=row, next_offset=6 if case == "offset" else 0)
    if case == "label":
        pages[0].words[0]["text"] = "Indirizzo"
    elif case == "missing":
        pages[1].words.clear()
    elif case == "extra_code":
        pages[1].words.append(_word(ROW[3], 350, 60))
    elif case == "counterpart":
        pages[1].words[0]["text"] = "ALTRA"
    elif case == "dimensions":
        pages[1] = pages[1]._replace(width=810)
    elif case == "opposite":
        pages[1].words.insert(0, _word("richiedenti", 12, 10))
    elif case == "disagreement":
        pages[1].words[1]["text"] = "ALTRA"
    elif case == "header_drift":
        pages[0].words[4]["text"] = "DATA DIVERSA"
    elif case == "prior_fiscal":
        held[2, 1, 1] = "fiscal"
    result = list(replay._grid("trento-listed", raw, pages, pairs, held, Counter()))
    assert not any(r["position"][0] == 2 for r in result)


def test_applicant_grid_cannot_recover_held_rows(replay):
    header = HEADER[:4] + ("Attivita", "Data domanda", "Note")
    row = ROW[:4] + ("I", "01/01/2026", "")
    raw = _pdf(rows=[row, row], header=header, title="Richiedenti")
    pages = [_layout(replay, header, row, row)]
    first = (1, 1, 2)
    result = list(replay._grid("perugia-applicants", raw, pages, {first: {}}, {(1, 1, 3): "layout"}, Counter()))
    assert [r["position"] for r in result] == [first]


def test_poppler_has_clean_environment_and_checks_every_page(replay, monkeypatch):
    def run(command, **kw):
        assert command == ["pdftotext", "-bbox", "-enc", "UTF-8", "-", "-"]
        assert kw["env"] == replay.SAFE_ENV and kw["check"] and kw["input"] == b"%PDF-"
        assert set(kw["env"]) == {"PATH", "LC_ALL"}
        kw["stdout"].write(b'<html><page width="900" height="600"><word xMin="3" xMax="10" '
                           b'yMin="5" yMax="12">PROVA</word></page></html>')
    monkeypatch.setattr(replay.subprocess, "run", run)
    assert replay._poppler(b"%PDF-", 1)[0].words[0]["text"] == "PROVA"
    with pytest.raises(ValueError):
        replay._poppler(b"%PDF-", 2)


@pytest.mark.parametrize("key,words", [
    ("udine-listed", [(70, 72, "PROVA"), (280, 72, "SEDE"), (520, 72, ROW[3]),
                      (640, 72, ROW[4]), (730, 72, ROW[5])]),
    ("roma-applicants", [(20, 72, "PROVA"), (180, 72, "SEDE"), (335, 72, ROW[3]), (450, 72, ROW[4])]),
    ("avellino-listed", [(150, 72, "PROVA"), (270, 72, ROW[3]), (350, 72, "SEDE"),
                         (460, 72, "III"), (630, 72, ROW[5])]),
    ("viterbo-applicants", [(10, 78, "RagioneSociale"), (90, 78, "PROVA"),
                            (10, 108, "Indirizzo"), (510, 78, ROW[3])]),
])
def test_glyph_match_by_content_on_same_page_only(replay, key, words):
    page = replay.Page(842, 590, [_word(text, x, y) for x, y, text in words])
    previous = {(1, 17): dict(name_cell="PROVA", fiscal_cell=ROW[3])}
    [match] = replay._geometry(key, [page], [page], previous, Counter())
    assert match["position"] == (1, 17) and len(match["boxes"]) == 2
    assert match["proof"] == "page_and_poppler_glyphs"
    assert not list(replay._geometry(key, [page], [page], {(2, 1): previous[1, 17]}, Counter()))
    assert not list(replay._geometry(key, [page], [page], {(1, 1): previous[1, 17], **previous}, Counter()))
    moved = page._replace(words=[_word(text, x, y + 20) for x, y, text in words])
    assert not list(replay._geometry(key, [page], [moved], previous, Counter()))
    page.words.extend([_word(text, x, y + 100) for x, y, text in words])
    assert not list(replay._geometry(key, [page], [page], previous, Counter()))


@pytest.mark.parametrize("key", ["cosenza-combined", "parma-operational"])
def test_unconfirmed_documents_have_aggregate_diagnostics_only(replay, key, monkeypatch):
    labels = "Prefettura di Parma telefoni 0521 000000 0521 111111 0521 222222"
    raw = _pdf(rows=[("FITTIZIO", "X", "Y", "Z")], title=labels, header=("Ufficio", "A", "B", "C"))
    monkeypatch.setattr(replay, "_poppler", lambda *_: [replay.Page(840, 580, [_word(labels, 12, 20)])])
    result, checks = replay._measure(key, raw, {}, {}, {"pages": 1})
    assert result == [] and checks["width_4"] == 2 and "FITTIZIO" not in json.dumps(checks)
    if key == "parma-operational":
        assert checks["directory_agreement"] == 1
    with pytest.raises(ValueError):
        replay._measure(key, raw, {(1, 1): {}}, {}, {"pages": 1})


def test_cosenza_probe_does_not_inherit_secrets(replay, monkeypatch):
    calls = []
    def run(command, **kw):
        assert "private" not in str(command)
        assert set(kw["env"]) == {"PATH", "LC_ALL", "PYTHONPATH"}
        assert kw["stdout"] == kw["stderr"] == replay.subprocess.DEVNULL
        assert kw["check"] and kw["timeout"] <= 60
        calls.append(True)
    monkeypatch.setattr(replay.subprocess, "run", run)
    replay._reproduce({"config": {"source_key": "cosenza-combined"}}, b"private", "record_contract")
    assert calls == [True]


class NoSuchKey(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


def _archive():
    objects, writes = {}, []
    def get(**kw):
        if kw["Key"] not in objects:
            raise NoSuchKey()
        return dict(Body=BytesIO(objects[kw["Key"]]))
    def put(**kw):
        assert kw["IfNoneMatch"] == "*" and kw["Key"].startswith("history/v1/observations/")
        assert kw["Key"] not in objects
        objects[kw["Key"]] = kw["Body"]
        writes.append(kw["Key"])
    store = Obj(client=Obj(get_object=get, put_object=put), config=Obj(bucket="synthetic"))
    return store, objects, writes


def test_idempotent_evidence_with_complete_readback_across_revisions(replay, monkeypatch):
    store, objects, writes = _archive()
    case = next(_cases(replay))
    key = case[3]["source_series_hypothesis"]
    monkeypatch.setattr(replay, "_input", lambda *_: (book(key), dict(refusal="a"*64, capture_manifest_sha256="b"*64)))
    monkeypatch.setattr(replay, "_reproduce", lambda *_: None)
    pairs = {(1, 3): dict(name_cell="Synthetic", fiscal_cell=ROW[3])}
    monkeypatch.setattr(replay, "_baseline", lambda *a: (pairs, {}, {}))
    monkeypatch.setitem(replay.PINS, case[:2], replay.PINS[case[:2]]._replace(pairs=1, held=0))
    before = {}
    replay._process(store, case, False, before)
    assert before["confirmed"] == 1 and not objects and not writes
    for i, revision in enumerate(("a"*40, "b"*40)):
        monkeypatch.setenv("GITHUB_SHA", revision)
        row = {}
        replay._process(store, case, True, row)
        assert row["phase"] == "complete" and row["reused"] == bool(i)
        assert row["retained"] == 1 and "Synthetic" not in json.dumps(row)
        assert ROW[3] not in json.dumps(row)
    assert len(writes) == len(objects) == 1
    content = gzip.decompress(objects[writes[0]])
    assert sha256(content).hexdigest() == row["snapshot"]
    obj = json.loads(content)
    assert obj["publication_approved"] is obj["binding_approved"] is obj["edition_verified"] is False
    assert obj["refusal"] == "a"*64 and obj["capture_manifest_sha256"] == "b"*64
    assert obj["cells"][0]["position"] == [1, 3] and ROW[3] == obj["cells"][0]["fiscal_cell"]
    objects[writes[0]] = gzip.compress(content + b"x")
    with pytest.raises(ValueError):
        replay._process(store, case, True, {})
    assert len(writes) == 1 and gzip.decompress(objects[writes[0]]) == content + b"x"


def test_failed_original_does_not_sink_other_documents_or_return_private_messages(replay, monkeypatch):
    def process(store, case, retain, row):
        assert retain is False
        row["phase"] = "receipt_or_original"
        if case[:2] == (0, 4):
            raise ValueError("private message")
        row["phase"] = "complete"
    monkeypatch.setattr(replay, "_process", process)
    result = replay.audit(None, list(_cases(replay)))
    assert result["failures"] == 1 and result["attempted"] == 13
    assert result["outcomes"][1]["phase"] == "receipt_or_original"
    assert result["outcomes"][-1]["phase"] == "complete"
    assert "private" not in json.dumps(result) and result["promotions"] == result["bindings"] == 0


@pytest.mark.parametrize("drift", ["none", "sha", "branch", "event", "job", "marker", "substring",
                                    "checkout", "stale", "after", "fork", "repository"])
def test_trusted_push_and_exact_checkout(replay, tmp_path, monkeypatch, drift):
    sha, alt = "a"*40, "b"*40
    path = tmp_path / "event.json"
    marker = {"marker": "[review-52421045221]", "substring": "skip"+replay.MARKER}.get(drift, replay.MARKER)
    event = dict(head_commit=dict(id=alt if drift == "sha" else sha, message="Review " + marker),
                 after=alt if drift == "after" else sha, ref="refs/heads/main",
                 repository=dict(full_name="other/repo" if drift == "fork" else replay.REPOSITORY))
    path.write_text(json.dumps(event))
    env = dict(SHA=sha, REF="refs/heads/other" if drift == "branch" else "refs/heads/main",
               EVENT_NAME="pull_request" if drift == "event" else "push", EVENT_PATH=str(path),
               JOB="other" if drift == "job" else "review-914",
               REPOSITORY="other/repo" if drift == "repository" else replay.REPOSITORY)
    for k, value in env.items():
        monkeypatch.setenv("GITHUB_" + k, value)
    head = alt if drift == "checkout" else sha
    main = alt if drift == "stale" else sha
    monkeypatch.setattr(replay.subprocess, "check_output", lambda *a, **k: f"{head}\n{main}\n".encode())
    if drift == "none":
        assert replay._revision() == sha
    else:
        with pytest.raises(ValueError):
            replay._revision()


def test_refuse_before_archive_and_suppress_exceptions(replay, monkeypatch, capsys):
    def invalid():
        print("private")
        raise ValueError("private failure")
    monkeypatch.setattr(replay, "_revision", invalid)
    monkeypatch.setattr(replay.review, "cohort", lambda: pytest.fail("untrusted request"))
    assert replay.main() == 1
    assert capsys.readouterr() == ("candidate_recovery_52421045221 unavailable\n", "")


@pytest.mark.parametrize("drift", ["none", "totals", "retained", "readback", "phase", "bindings"])
def test_aggregate_requires_reconciled_private_outcomes(replay, monkeypatch, capsys, drift):
    from white_list_archive.storage import evidence as storage
    revision = "f"*40
    monkeypatch.setattr(replay, "_revision", lambda: revision)
    monkeypatch.setattr(replay.review, "cohort", lambda: list(_cases(replay)))
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(storage, "client_for", lambda _: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *a: None)
    observed = {}
    def run(store, cases, *, retain):
        assert retain is True
        print("private")
        observed.update(attempted=len(cases), failures=0, verified=13, reproduced=13, measured=13,
                        snapshots=11, without_agreement=0, prior=7959, confirmed=7900, disputed=59,
                        prior_held=5933, additional=2000, unresolved=3933, retained=9900,
                        promotions=0, bindings=0)
        if drift != "none":
            key = dict(totals="disputed", retained="retained", readback="snapshots", phase="measured",
                       bindings="bindings")[drift]
            observed[key] += 1
        return observed
    monkeypatch.setattr(replay, "audit", run)
    assert replay.main() == int(drift != "none")
    output = capsys.readouterr()
    assert not output.err and "private" not in output.out
    label, message = output.out.split(" ", 1)
    assert label == "candidate_recovery_52421045221"
    assert json.loads(message)["revision"] == revision
