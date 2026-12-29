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
    with pytest.raises(ValueError):
        h._revision(direct=True)
    event["head_commit"]["message"] = h.BEL_MARKER
    path.write_text(json.dumps(event))
    assert h._revision(direct=True) == sha
    event["head_commit"]["message"] += " " + h.MARKER
    path.write_text(json.dumps(event))
    for mode in (False, True):
        with pytest.raises(ValueError):
            h._revision(direct=mode)
    check = Mock(side_effect=AssertionError)
    monkeypatch.setattr(h, "cohort", check)
    for message in (h.MARKER * 2, h.MARKER + " [word-continuations]", "x" + h.MARKER):
        event["head_commit"]["message"] = message
        path.write_text(json.dumps(event))
        assert h.main() == 1
    check.assert_not_called()
    assert capsys.readouterr().out == "chieti_word_history unavailable authorization\n" * 3


def test_direct_row_needs_two_unique_readings_and_its_own_unmerged_grid(history):
    from test_fiscal_word_cells import _grid

    h = history
    rows = [FORM, APPLICATION, *((f"Synthetic {n}", *APPLICATION[1:]) for n in range(7))]
    rows[5] = rows[4]
    positions = h._positions(_bel(rows), True)
    native = [(False, r) for r in rows]
    native[1] = (False, (*APPLICATION[:-1], "Different"))
    native[6] = (False, (*rows[6][:3], "12345 678903", *rows[6][4:]))
    native[7] = (True, rows[7])
    original = h._screen(positions, native, applicant=True)
    assert not original.rows and len(original.held) == 8
    # Mixed compressed/uncompressed pieces, deliberately different FC order.
    pieces, runs = [], []
    for i, row in enumerate(rows):
        offset, stride = 10000 - 1000 * i, i % 2 + 1
        pieces.append((offset, stride, _story([row])[:-1]))
        runs.append((offset, offset + 1000, _grid(7, flags=int(i == 3))))
    grids = h._grids(pieces, sorted(runs), b"", 7)
    assert grids[3] is None and not h._registered(grids[0], tuple(range(1, 9)))
    checked = h._screen(positions, native, applicant=True, targets=dict(original.held), grids=grids)
    assert [r["position"] for r in checked.rows] == [(2, 17)]
    assert checked.rows[0]["prior_hold"] == "reader_disagreement"
    assert checked.rows[0]["scheme"] == "untyped" and checked.rows[0]["native_header_and_row"] == (1, 3)
    assert [why for _, why in checked.held] == ["reader_disagreement", "row_grid", "repeated_anchor",
                                               "repeated_anchor", "reader_disagreement",
                                               "paragraph_boundary", "paragraph_boundary"]
    assert checked.counts["column_7"] == checked.counts["column_4"] == 1
    grids[0] = None
    assert not h._screen(positions, native, applicant=True, targets=dict(original.held), grids=grids).rows


def _direct_copies(h, monkeypatch, *, listed):
    from test_fiscal_word_cells import _grid

    store, cases = _copies(h, monkeypatch)
    app = [FORM, APPLICATION, ("Synthetic B", *APPLICATION[1:])]
    kept = [HEADER, ROW, ("Synthetic C", *ROW[1:]), ("Synthetic D", *ROW[1:])]

    def rows(raw, native=False):
        if b"applicants" in raw:
            result = app.copy()
        elif listed and raw.endswith(b"-0.doc"):
            result = kept.copy()
        else:
            return kept[:2]
        if native:
            result[-2] = (*result[-2][:-1], "Different")
        return result

    def streams(raw, n, width):
        data = rows(raw, True)
        assert len(data) == n
        text = _story(data)
        return data, [(100, 1, text)], [(100, 100 + len(text), _grid(width))], b""

    monkeypatch.setattr(h.word, "_chieti_xml", lambda raw: _bel(rows(raw)) if b"applicants" in raw
                        else docbook(rows(raw)))
    monkeypatch.setattr(h.doc, "_native_positions", lambda raw, n, w: (None, [(False, x) for x in rows(raw, True)]))
    monkeypatch.setattr(h.doc, "_native_streams", streams)
    monkeypatch.setattr(h, "_prior", lambda *_: dict(document_sha256=h.word.CHIETI_DOCUMENT,
                                                    snapshots=[h.doc.V3_DIGEST, h.DELTA], pairs=518))
    prior = h._population(store, h.LISTED, cases[1][h.LISTED], retain=True, previous=cases[0])
    monkeypatch.setattr(h, "LISTED_INDEX", prior["index"])
    monkeypatch.setattr(h, "LISTED_TOTALS", (22, 2 if listed else 0, 0))
    monkeypatch.setattr(h, "BEL_ROWS", 34)
    reader = Mock(wraps=h._original)
    monkeypatch.setattr(h, "_original", reader)
    return store, cases, reader


@pytest.mark.parametrize("listed", [False, True])
def test_direct_mode_reopens_only_relevant_holds_without_counting_previous_cells(history, monkeypatch, listed):
    h = history
    store, cases, reader = _direct_copies(h, monkeypatch, listed=listed)
    before = len(store.creations)
    assert before == 23
    result = h.audit(store, cases, direct=True, retain=True)
    assert all(not r["failures"] and r["index"] for r in result.values())
    assert result[h.APPLICANTS]["new_pairs"] == 17 and result[h.APPLICANTS]["held_rows"] == 17
    assert result[h.APPLICANTS]["differences"] == dict(column_7=17, pooled=0)
    assert result[h.LISTED]["prior_pairs"] == 22 and result[h.LISTED]["older_pairs"] == 518
    assert result[h.LISTED]["verified"] == int(listed)
    assert [call.args[1] for call in reader.call_args_list] == (
        cases[1][h.APPLICANTS] + cases[1][h.LISTED][:int(listed)])
    assert all(value not in json.dumps(result) for value in (APPLICATION[0], APPLICATION[3], "Office", "Different"))
    if listed:
        index = json.loads(h._read(store, result[h.LISTED]["index"]))
        version, = index["versions"]
        old = json.loads(h._read(store, version["prior_snapshot"]))
        new = json.loads(h._read(store, version["snapshot"]))
        assert old["cells"][0]["position"] == [1, 2] and len(old["cells"]) == 1
        assert new["cells"][0]["position"] == [1, 4] and len(new["cells"]) == 1
        assert new["prior_index"] == h.LISTED_INDEX and all(new[k] is False for k in h.doc.FLAGS)
    else:
        assert result[h.LISTED]["index"] == h.LISTED_INDEX
    after = h.audit(store, cases, direct=True, retain=True)
    assert after[h.APPLICANTS]["reused_pairs"] == 17 and after[h.APPLICANTS]["new_pairs"] == 0
    assert all(after[k]["index"] == result[k]["index"] for k in result)
    assert len(store.creations) == before + 18 + 2 * int(listed)


def test_wrong_prior_or_incomplete_census_cannot_credit_an_index(history, monkeypatch):
    h = history
    store, cases, reader = _direct_copies(h, monkeypatch, listed=True)
    monkeypatch.setattr(h, "BEL_ROWS", h.BEL_ROWS + 1)
    store.bodies[store.creations[-1]] = gzip.compress(b"{}")
    result = h.audit(store, cases, direct=True, retain=True)
    assert result[h.LISTED]["failures"] == dict(prior_index=1) and not result[h.LISTED]["index"]
    assert result[h.APPLICANTS]["failures"] == dict(census=1) and not result[h.APPLICANTS]["index"]
    assert len(reader.call_args_list) == 17


def test_unreadable_or_recoded_text_is_diagnostic_only(history, monkeypatch, capsys):
    from white_list_archive.storage import evidence

    h = history
    assert h._difference_type("È", "Ãˆ") == "encoding"
    assert h._differences(("È",), ("Ãˆ",)) == [1]
    assert h._partition(h.Counter(few=2, many=30)) == dict(pooled=32)
    store, cases, _ = _direct_copies(h, monkeypatch, listed=False)
    monkeypatch.setattr(h, "_grids", lambda *args: [None] * 3)
    monkeypatch.setattr(h, "_revision", lambda **kwargs: "a" * 40)
    monkeypatch.setattr(h, "cohort", lambda: cases)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: store)
    assert h.main(direct=True) == 1
    summary = json.loads(capsys.readouterr().out.removeprefix("chieti_bel "))["results"]
    assert summary[h.APPLICANTS]["boundaries"] == dict(reader_disagreement=17, header_grid=17, pooled=0)
    assert not summary[h.APPLICANTS]["index"] and summary[h.LISTED]["index"] == h.LISTED_INDEX
    assert len(store.creations) == 23


def test_moved_prior_cell_blocks_listed_delta_only(history, monkeypatch):
    h = history
    store, cases, _ = _direct_copies(h, monkeypatch, listed=True)
    render = h.word._chieti_xml
    monkeypatch.setattr(h.word, "_chieti_xml", lambda raw: render(raw) if b"applicants" in raw
                        else render(raw).replace(b"Synthetic", b"Changed", 1))
    result = h.audit(store, cases, direct=True, retain=True)
    assert result[h.LISTED]["failures"] == dict(reader=1) and not result[h.LISTED]["index"]
    assert result[h.APPLICANTS]["new_pairs"] == 17 and result[h.APPLICANTS]["index"]
