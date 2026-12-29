"""Synthetic archives only. No external storage, binary documents or personal records."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from test_recover_five_cells import Store
from test_review_five_candidates import job
from test_word_candidates import docbook
from test_word_continuations import HEADER, MIXED, ROW, _fixture, _sprm, _story


FORM = ("Ragione Sociale", "Sede legale", "Sede secondaria con rappresentanza stabile in Italia",
        "Codice fiscale Partita IVA", "Attività per cui è richiesta l’iscrizione",
        "Data di presentazione dell’istanza", "Esito")
APPLICATION = ("Synthetic", "Office", "", "12345678903", "Activity", "01.02.2026", "")


@pytest.fixture
def history(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_chieti_history as h
    return h


def _bel(rows):
    return ("<book><para>Outside</para><para>" + _story(rows) + "</para></book>").encode()


def test_bel_native_paragraph_and_absolute_cells(history):
    h = history
    invalid_date = (*APPLICATION[:5], "31.02.2026", "")
    split = (*APPLICATION[:3], "12345 678903", *APPLICATION[4:])
    rows = [FORM, APPLICATION, split, invalid_date, APPLICATION]
    positions = h._positions(_bel(rows), True)
    first = ("Sociale", *FORM[1:])
    native_story = _story([("Ragione\rSociale", *FORM[1:]), *rows[1:]])
    _, native = h.doc._first_cells([first, *rows[1:]], [(100, 1, native_story)],
                                   [(100, 120, b"\0\0" + _sprm(0x2416))], width=7)
    result = h._screen(positions, native, applicant=True)
    assert [r["position"] for r in result.rows] == [(2, 9), (2, 33)]
    assert result.rows[0]["docbook_header"] == (2, 1)
    assert result.rows[0]["native_header_and_row"] == (1, 2)
    assert result.rows[0]["scheme"] == "untyped" and "prior_hold" not in result.rows[0]
    assert result.held == [((2, 17), "non_exact"), ((2, 25), "structure")]
    with pytest.raises(h.word.LayoutError):
        h._positions(_bel(rows) + b"\x07", True)
    with pytest.raises(h.word.LayoutError):
        h._positions(_bel(rows), False)
    with pytest.raises(h.word.LayoutError):
        h._positions(docbook([HEADER, ROW]), True)


def test_same_grid_and_uninterrupted_native_heading_required(history):
    h = history
    positions = h._positions(docbook([HEADER, MIXED], [ROW], [ROW], [HEADER, ROW]), False)
    native = [(False, r) for _, r in positions]
    native[3] = (True, ROW)
    native[-1] = (False, (*ROW[:-1], "Different"))
    result = h._screen(positions, native, applicant=False)
    assert [r["position"] for r in result.rows] == [(1, 2), (2, 1)]
    assert result.rows[0]["scheme"] == "untyped" and result.rows[1]["scheme"] == "vat"
    assert result.held == [((3, 1), "paragraph_boundary"), ((4, 2), "reader_disagreement")]
    native[0] = (False, ("Wrong", *HEADER[1:]))
    native[-1] = (False, ROW)
    resumed = h._screen(positions, native, applicant=False)
    assert [r["position"] for r in resumed.rows] == [(4, 2)]
    with pytest.raises(h.word.LayoutError, match="heading"):
        h._screen(positions[:2], native[:2], applicant=False)


def test_prior_snapshots_bound_to_same_refusal_without_reopening_processed_doc(history, monkeypatch):
    h = history
    store, objects, writes, _, _ = _fixture(h.doc, monkeypatch)
    old = json.loads(gzip.decompress(objects[writes[0]]))
    targets = [(p, why) for p, why in old["held"] if why in h.doc.TARGETS]
    delta = {k: old[k] for k in ("hypothesis", "document_sha256", "columns", "capture_id",
                                 "capture_manifest_sha256", "refusal")}
    delta.update(method="word_continuations_52393971951_v1", revision=h.DELTA_REVISION,
                 prior_snapshot=h.doc.V3_DIGEST, prior_revision=h.doc.V3_REVISION,
                 cells=[dict(position=p) for p, _ in targets[:33]], held=targets[33:], **h.doc.FLAGS)
    monkeypatch.setattr(h, "DELTA", h.word.save_snapshot(store, delta))
    proof = dict(payload_sha256=old["refusal"], capture_id=old["capture_id"],
                 capture_manifest_sha256=old["capture_manifest_sha256"])
    monkeypatch.setattr(h.word, "_verified_receipt", lambda *_: (dict(document_sha256=h.word.CHIETI_DOCUMENT), proof))
    monkeypatch.setattr(h.queue, "_verified_capture", lambda *a: pytest.fail("original must be skipped"))
    previous = {"capture": {"capture_id": proof["capture_id"]}}
    assert h._prior(store, previous)["pairs"] == 518
    objects[writes[-1]] = gzip.compress(b"{}")
    with pytest.raises(ValueError):
        h._prior(store, previous)
    assert len(writes) == 2


def _copies(h, monkeypatch):
    store = Store()
    jobs = {k: [] for k in h.PINS}
    captures = {}
    for key, size in ((h.LISTED, 22), (h.APPLICANTS, 17)):
        for i in range(size):
            j = job(key, i)
            j["url"] = f"{key}-{i}.doc"
            raw = j["url"].encode()
            j["capture"].update(byte_size=len(raw), sha256=sha256(raw).hexdigest())
            captures[j["url"]] = (j["capture"].copy(), {"catalogue_record_sha256": "a" * 64}, raw)
            jobs[key].append(j)
    monkeypatch.setattr(h.queue, "_verified_capture", lambda s, entry: captures[entry["url"]])
    monkeypatch.setattr(h, "_prior", lambda *_: dict(pairs=518))
    monkeypatch.setattr(h.word, "_chieti_xml", lambda raw: _bel([FORM, APPLICATION]) if b"applicants" in raw
                        else docbook([HEADER, ROW]))
    monkeypatch.setattr(h.doc, "_native_positions", lambda raw, n, w: (None, [(False, x) for x in
                        ([FORM, APPLICATION] if w == 7 else [HEADER, ROW])]))
    return store, (object(), jobs)


def test_39_distinct_versions_are_reused_without_recounting_or_publication(history, monkeypatch):
    h = history
    store, cases = _copies(h, monkeypatch)
    dry = h.audit(store, cases)
    assert not store.creations and dry[h.LISTED]["eligible_pairs"] == 22
    first = h.audit(store, cases, retain=True)
    after = h.audit(store, cases, retain=True)
    assert len(store.creations) == 41
    assert all(value not in json.dumps(first) for value in (APPLICATION[0], APPLICATION[3], "Office"))
    for key, size in ((h.LISTED, 22), (h.APPLICANTS, 17)):
        assert first[key]["verified"] == first[key]["new_versions"] == first[key]["new_pairs"] == size
        assert first[key]["index"] == after[key]["index"] and not after[key]["failures"]
        assert after[key]["reused_pairs"] == size and not after[key]["new_pairs"]
        assert not after[key]["promotions"] and not after[key]["bindings"]
    for raw in store.bodies.values():
        saved = json.loads(gzip.decompress(raw))
        assert saved["source_reference_date"] is None and all(saved[k] is False for k in h.doc.FLAGS)
        assert "Office" not in json.dumps(saved)


def test_failure_cannot_credit_a_document_or_abort_other_role(history, monkeypatch):
    h = history
    store, cases = _copies(h, monkeypatch)
    cases[1][h.LISTED][0]["capture"]["captured_at"] = "2026-12-27T12:00:00+00:00"
    first = h.audit(store, cases, retain=True)
    assert first[h.LISTED]["failures"] == {"capture": 1} and not first[h.LISTED]["index"]
    assert first[h.LISTED]["new_pairs"] == 21 and first[h.APPLICANTS]["new_pairs"] == 17
    store.bodies[store.creations[0]] = gzip.compress(b"{}")
    after = h.audit(store, cases, retain=True)
    assert after[h.LISTED]["failures"] == {"capture": 1, "readback": 1}
    assert after[h.LISTED]["reused_pairs"] == 20 and after[h.APPLICANTS]["index"] == first[h.APPLICANTS]["index"]


def test_only_isolated_replay_marker_may_open_storage(history, tmp_path, monkeypatch, capsys):
    h = history
    sha, ref = "b" * 40, "refs/heads/main"
    path = tmp_path / "event.json"
    event = dict(ref=ref, repository=dict(full_name=h.REPOSITORY), after=sha,
                 head_commit=dict(id=sha, message=h.MARKER))
    path.write_text(json.dumps(event))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="push", REF=ref, REPOSITORY=h.REPOSITORY,
                     SHA=sha, JOB="replay-916").items():
        monkeypatch.setenv("GITHUB_" + k, v)
    monkeypatch.setattr(h.subprocess, "check_output", lambda *a, **kw: ((sha + "\n") * 2).encode())
    monkeypatch.setattr(h.shutil, "which", lambda binary: binary == "antiword")
    assert h._revision() == sha
    check = Mock(side_effect=AssertionError)
    monkeypatch.setattr(h, "cohort", check)
    for message in (h.MARKER * 2, h.MARKER + " [word-continuations]", "x" + h.MARKER):
        event["head_commit"]["message"] = message
        path.write_text(json.dumps(event))
        assert h.main() == 1
    check.assert_not_called()
    assert capsys.readouterr().out == "chieti_word_history unavailable authorization\n" * 3
