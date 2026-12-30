"""Private history checks with synthetic DOCX cells and an in-memory archive."""
import gzip
from hashlib import sha256
import json
from pathlib import Path

import pytest

from test_recover_five_cells import StorageError, Store
from test_review_five_candidates import job
from test_word_candidates import APPLICANT, APPLICANT_HEADER, docx


@pytest.fixture
def history(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_campobasso_applicants as h
    monkeypatch.setattr(h.queue, "_implementation", lambda code: "synthetic")
    return h


def _case(h, monkeypatch):
    store = Store()
    header = APPLICANT_HEADER.copy()
    header[3] = "Codice fiscale"
    vat = APPLICANT[:3] + ["P. IVA " + APPLICANT[3]] + APPLICANT[4:]
    split = APPLICANT[:3] + ["12345\t678903"] + APPLICANT[4:]
    docs = [docx(([APPLICANT_HEADER] + [APPLICANT] * 9) * 4),
            docx([APPLICANT_HEADER] + [APPLICANT] * 11 + [vat, split]),
            docx([APPLICANT_HEADER, APPLICANT], merge=True),
            docx([header] + [APPLICANT] * 12 + [vat])]
    jobs, originals = [], {}
    for i, raw in enumerate(docs):
        current = job(h.SOURCE, i)
        current["url"] = f"synthetic-{i}.docx"
        current["capture"].update(byte_size=len(raw), sha256=sha256(raw).hexdigest())
        originals[current["url"]] = (current["capture"].copy(), {"catalogue_record_sha256": "a" * 64}, raw)
        jobs.append(current)
    monkeypatch.setattr(h.queue, "_verified_capture", lambda store, entry: originals[entry["url"]])
    prior = jobs[0]
    monkeypatch.setattr(h, "PREVIOUS", prior["capture"]["sha256"])
    identity = h.queue._identity(prior, h.word.CODE)
    proof = dict(identity=identity, code_revision=h.word.CODE, capture_id=prior["capture"]["capture_id"],
                 capture_manifest_sha256=h.queue._digest(prior["capture"]), records=[], qa_flags=[],
                 diagnostics={"stage": "registered_reader"}, error_type="RuntimeError",
                 review_status="quarantined_candidate_extraction", publication_approved=False)
    proof["payload_sha256"] = h.queue._digest(proof)
    store.bodies[h.queue._key(identity)] = json.dumps(proof).encode()
    snapshot = h.word._snapshot(h.SOURCE, docs[0], proof, h.word.extract(h.SOURCE, docs[0]),
                                h.word.CAMP_PROOF_REVISION)
    digest, _ = h._retain(store, snapshot)
    monkeypatch.setattr(h.word, "CAMP_SNAPSHOT", digest)
    return store, (prior, jobs[1:])


def test_confirm_preserve_and_reuse_distinct_versions(history, monkeypatch):
    h = history
    store, cases = _case(h, monkeypatch)
    dry = h.audit(store, cases)
    assert dry["eligible_pairs"] == 24 and not dry["retained_pairs"] and len(store.creations) == 1
    result = h.audit(store, cases, retain=True)
    assert result["prior_pairs"] == 36 and result["verified"] == 3 and result["layout_holds"] == 1
    assert result["layout_reasons"] == {"docx_geometry": 1}
    assert all(v is None for v in result["held_reasons"].values())
    assert result["new_pairs"] == result["retained_pairs"] == 24
    assert result["snapshots"] == result["new_versions"] == 2
    assert result["held_rows"] is result["vat"] is result["untyped"] is result["cf"] is None
    assert all(v not in json.dumps(result) for v in (APPLICANT[0], APPLICANT[3], "synthetic-"))
    prior, first, last, index = store.creations
    saved = [json.loads(gzip.decompress(store.bodies[k])) for k in (first, last)]
    assert [row["cells"][-1]["scheme"] for row in saved] == ["vat", "cf"]
    assert [row["held"][0][1] for row in saved] == ["fiscal", "conflict"]
    assert saved[0]["cells"][0]["scheme"] == "untyped" and saved[0]["cells"][0]["position"] == [1, 2]
    for row in saved:
        assert row["source_reference_date"] is None and row["population_scope"] == "applicant"
        assert not row["publication_approved"] and not row["edition_verified"] and not row["binding_approved"]
    manifest = json.loads(gzip.decompress(store.bodies[index]))
    assert manifest["prior"]["snapshot"] in prior
    assert [entry.get("snapshot") for entry in manifest["versions"]] == [h.queue._digest(saved[0]), None,
                                                                       h.queue._digest(saved[1])]
    reused = h.audit(store, cases, retain=True)
    assert reused["index"] == result["index"] and reused["reused_pairs"] == 24 and not reused["new_pairs"]
    assert reused["reused_versions"] == 2 and len(store.creations) == 4


def test_bad_provenance_or_readback_is_never_counted(history, monkeypatch):
    h = history
    store, cases = _case(h, monkeypatch)
    cases[1][0]["capture"]["captured_at"] = "2026-12-27T13:14:58+00:00"
    result = h.audit(store, cases, retain=True)
    assert result["failures"] == {"capture": 1} and result["new_pairs"] == 12 and not result["index"]
    prior, retained = store.creations
    store.bodies[retained] = gzip.compress(b"not the saved cells")
    result = h.audit(store, cases, retain=True)
    assert result["failures"] == {"capture": 1, "readback": 1} and not result["retained_pairs"]
    del store.bodies[prior]
    with pytest.raises(StorageError):
        h.audit(store, cases, retain=True)
    assert len(store.creations) == 2


def test_concurrent_create_is_read_back_as_reuse(history, monkeypatch):
    store = Store()
    create = store.put_object

    def concurrent(**kwargs):
        create(**kwargs)
        raise StorageError("412")

    monkeypatch.setattr(store, "put_object", concurrent)
    payload = {"test": 1}
    assert history._keep(store, payload) == (history.queue._digest(payload), False)
    assert store.reads.count(store.creations[0]) == 2


def test_gate_requires_exact_main_push_before_storage(history, monkeypatch, tmp_path, capsys):
    h = history
    path = tmp_path / "event.json"
    sha = "b" * 40
    ref = "refs/heads/main"
    event = dict(ref=ref, after=sha, repository=dict(full_name=h.REPOSITORY),
                 head_commit=dict(id=sha, message=h.MARKER))
    path.write_text(json.dumps(event))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="push", REF=ref, REPOSITORY=h.REPOSITORY,
                     SHA=sha, JOB="review-914").items():
        monkeypatch.setenv("GITHUB_" + k, v)
    monkeypatch.setattr(h.subprocess, "check_output", lambda *a, **kw: ((sha + "\n") * 2).encode())
    assert h._revision() == sha
    monkeypatch.setattr(h, "cohort", lambda: pytest.fail("opened cohort before passing gate"))
    for message in (h.MARKER * 2, h.MARKER + " [word-52393971951]", "x" + h.MARKER):
        event["head_commit"]["message"] = message
        path.write_text(json.dumps(event))
        assert h.main() == 1
    assert capsys.readouterr().out == "campobasso_applicant_history unavailable authorization\n" * 3
