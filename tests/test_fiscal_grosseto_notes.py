"""Synthetic grids only. Reuse the fixtures that enforce the original veto."""
from copy import deepcopy
from functools import lru_cache
import json

import pytest

from test_fiscal_grosseto_grid import _assert_once, _book, archive, audit  # noqa: F401


@pytest.fixture
def notes(audit):
    import fiscal_grosseto_notes

    return fiscal_grosseto_notes


@lru_cache
def _listed(grid, version):
    def edit(ws):
        ws["A2"] = "Documento sintetico"
        if version == "candidate":
            for k in range(7, 14):
                ws.cell(k, 7).value = "NOTA INTERNA " + str(k)
            for k in range(14, 29):
                ws.cell(k, 2).value += "  "
            for k in range(801, 807):
                for i in range(1, 8):
                    ws.cell(k, i).value = ws.cell(k - 780, i).value
    return _book(grid, "listed", edit)


@pytest.fixture
def originals(notes, archive, monkeypatch):
    grid = notes.grid
    archive.install({("listed", v): _listed(grid, v) for v in ("selected", "candidate")})
    monkeypatch.setattr(grid, "_index", lambda: 5)
    prior = grid.run(archive.store)
    prior["indexed_captures"] = 5
    _assert_once(archive, prior)
    archive.calls.clear()
    pair = prior["series"]["listed"]
    assert not grid._complete(prior)
    assert pair["prior_parser_matches"] and not pair["complete_comparison"]
    assert pair["candidate"]["held_note"] == 7
    assert prior["series"]["applicant"]["complete_comparison"]
    monkeypatch.setattr(notes, "PRIOR", notes._digest(prior))
    return archive, prior


def test_same_veto_typed_occurrences_and_no_identifying_aggregates(notes, originals, capsys):
    archive, prior = originals
    result = notes.run(archive.store)
    _assert_once(archive, result)
    assert notes.complete(result) and not notes.grid._complete(prior)
    assert result["typed_sector_rows"] == {"shared": 740, "selected_only": 22, "candidate_only": 28}
    assert result["candidate_physical"] == 768 and result["status_held"] == 7
    assert not result["status_comparison_complete"]
    assert "NOTA" not in repr(result)
    assert not any(capsys.readouterr())


@pytest.mark.parametrize("shared", [0, 9, 10, 751, 752, 760, 761])
def test_rare_and_complementary_counts_are_held_together(notes, shared):
    overlap = dict(shared=shared, selected_only=762-shared, candidate_only=768-shared)
    report = notes._evidence(overlap)
    assert notes.complete(report)
    assert report["typed_sector_rows"] == (overlap if 10 <= shared <= 751 else None)
    if shared < 10 or shared > 751:
        assert not notes.complete(dict(report, typed_sector_rows=overlap))


@pytest.mark.parametrize("key,alternative", [
    ("previous_sha256", "9" * 64), ("indexed_captures", 4), ("compared_role", "applicant"),
    ("selected_physical", 762.0), ("candidate_physical", 761), ("candidate_prior_accepted", 768),
    ("status_held", 0), ("status_comparison_complete", 0), ("status_comparison_complete", True),
    ("approvals", True), ("bindings", 1), ("publications", 1), ("writes", 1), ("reference_day", "2026-12-05"),
    ("private", "NOTA"), ("typed_sector_rows", {"private": "NOTA"}), ("typed_sector_rows", {}),
])
def test_closed_output(notes, key, alternative):
    report = notes._evidence(dict(shared=400, selected_only=362, candidate_only=368))
    assert notes.complete(report)
    assert not notes.complete({**report, key: alternative})
    report.pop(key, None)
    if key != "private":
        assert not notes.complete(report)


@pytest.mark.parametrize("key,bad", [
    ("shared", True), ("shared", -1), ("shared", 762), ("candidate_only", 370),
    ("selected_only", 372), ("unclassified", 7), ("candidate_only", 368.0),
])
def test_impossible_or_leaking_overlap(notes, key, bad):
    candidate = dict(shared=400, selected_only=362, candidate_only=368)
    report = notes._evidence(candidate)
    candidate[key] = bad
    assert not notes.complete({**report, "typed_sector_rows": candidate})


@pytest.mark.parametrize("scope", ["listed", "applicant", "links", "bindings", "approvals", "writes", "hidden"])
def test_digest_precedes_followup_and_includes_both_roles(notes, originals, monkeypatch, scope):
    archive, prior = originals
    changed = deepcopy(prior)
    if scope in ("listed", "applicant"):
        changed["series"][scope]["candidate"]["headers"] = 10.0
    elif scope == "links":
        changed["links"]["listed"]["explicit_role"] = False
    else:
        changed[scope] = 1
    monkeypatch.setattr(notes.grid, "run", lambda _: changed)
    monkeypatch.setattr(notes._Inputs, "listed", lambda *_: pytest.fail("unverified prior"))
    with pytest.raises(ValueError):
        notes.run(archive.store)
    assert not archive.calls


@pytest.mark.parametrize("case", ["missing", "extra", "again", "digest", "size", "empty", "wrong_type", "closed"])
def test_no_extra_requests_or_unverified_copies(notes, originals, case):
    archive, prior = originals
    source = notes._Inputs(archive.store)
    key = archive.keys["listed", "selected"]
    if case == "missing":
        source.read_digest_verified(key)
        with pytest.raises(ValueError):
            source.listed()
    else:
        if case == "extra":
            key = "0" * 64
        elif case == "again":
            source.read_digest_verified(key)
        elif case == "closed":
            source.close()
        else:
            body = archive.bodies[key]
            archive.bodies[key] = {"digest": bytes(len(body)), "size": body[:-1],
                                   "empty": b"", "wrong_type": bytearray(body)}[case]
        with pytest.raises(ValueError):
            source.read_digest_verified(key)
    assert len(archive.calls) <= 1
    source.close()
    assert not source._bodies and source._store is None


@pytest.mark.parametrize("key", ["landing", ("listed", "selected"), ("listed", "candidate"),
                                 ("applicant", "selected"), ("applicant", "candidate")])
def test_one_missing_input_preserves_other_reads_and_veto(notes, originals, key):
    archive, _ = originals
    archive.omit.add(archive.keys[key])
    with pytest.raises(ValueError):
        notes.run(archive.store)
    assert len(archive.calls) == len(set(archive.calls)) == 5


@pytest.mark.parametrize("bad", [True, 5.0, None, 4, 6])
def test_exact_index_before_archive(notes, originals, monkeypatch, bad):
    archive, _ = originals
    monkeypatch.setattr(notes.grid, "_index", lambda: bad)
    with pytest.raises(ValueError):
        notes.run(archive.store)
    assert not archive.calls


@lru_cache
def _candidate(grid):
    raw = _listed(grid, "candidate")
    readings = grid._sheet(raw)
    return readings, grid._scan("listed", *readings).summary()


@pytest.mark.parametrize("why", [
    "duplicate", "wrong_section", "swapped", "missing_header", "marker", "preamble",
    "more_notes", "blank_note", "number", "extra", "name", "date", "hidden",
    "short", "unread", "empty", "no_second_marker", "moved_column", "xml",
])
def test_every_occurrence_needs_its_own_section_and_fields(notes, monkeypatch, why):
    grid = notes.grid
    (rows, disagreement, hidden), prior = deepcopy(_candidate(grid))
    if why in {"duplicate", "wrong_section", "swapped"}:
        real = list(notes._boundaries(rows))
        if why == "duplicate":
            real[1] = real[0]
        if why == "wrong_section":
            real[48] = (2, real[48][1])
        if why == "swapped":
            real.pop(1)
            real.insert(1, (1, 21))
        monkeypatch.setattr(notes, "_boundaries", lambda _: real)
    elif why == "short":
        rows[7] = rows[7][:6]
    elif why == "hidden":
        hidden.add(7)
    elif why == "xml":
        disagreement[7] += 1
    elif why == "unread":
        del rows[7]
    else:
        n, col, value = {
            "missing_header": (6, 0, "testo"), "marker": (4, 0, "Sezione V"),
            "preamble": (1, 1, "Altro"), "more_notes": (19, 6, "NOTA INTERNA"),
            "blank_note": (8, 6, " "), "number": (8, 6, 123), "extra": (7, 7, "Extra"),
            "name": (8, 0, ""), "date": (8, 4, "31/02/2026"), "empty": (7, 6, None),
            "no_second_marker": (4, 0, None), "moved_column": (7, 1, True),
        }[why]
        line = list(rows[n])
        line[col] = value
        rows[n] = tuple(line)
    monkeypatch.setattr(grid, "_sheet", lambda _: (rows, disagreement, hidden))
    with pytest.raises((ValueError, KeyError)):
        notes._occurrences(b"", "candidate", prior)


@pytest.mark.parametrize("case", ["event", "repository", "head", "ref", "job", "after", "duplicate",
                                  "different_case", "also_old", "trailing", "empty", "ok", "closed", "failure"])
def test_trusted_push_only_and_no_log_leakage(notes, tmp_path, monkeypatch, capsys, case):
    from white_list_archive.storage import evidence

    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=notes.REPO, GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push",
                  GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    if case == "event":
        values["GITHUB_EVENT_NAME"] = "pull_request"
    if case == "job":
        values["GITHUB_JOB"] = "replay-916"
    message = {"duplicate": notes.MARKER * 2, "different_case": notes.MARKER + " " + notes.MARKER.upper(),
               "also_old": "[grosseto-grid] " + notes.MARKER,
               "trailing": notes.MARKER + "a", "empty": ""}.get(case, notes.MARKER)
    event = dict(head_commit=dict(id="a"*40 if case == "head" else head, message=message),
                 ref="refs/heads/other" if case == "ref" else "refs/heads/main",
                 after="a"*40 if case == "after" else head,
                 repository=dict(full_name="another/source" if case == "repository" else notes.REPO))
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    opened = []

    def probe(_):
        print("PRIVATE PROBE")
        if case == "failure":
            raise RuntimeError("PRIVATE ERROR")
        output = notes._evidence(dict(shared=740, selected_only=22, candidate_only=28))
        if case == "closed":
            output["extra"] = "PRIVATE RECORD"
        return output

    monkeypatch.setattr(notes, "run", probe)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: opened.append(1))
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(evidence, "client_for", lambda *_: None)
    if case == "also_old":
        assert notes.grid.main() == 1 and not opened
    assert notes.main() == int(case != "ok")
    output, err = capsys.readouterr()
    assert not err and "PRIVATE" not in output
    if case not in {"ok", "closed", "failure"}:
        assert not opened and not output
    elif case != "ok":
        assert opened == [1] and output == "grosseto_notes unavailable\n"
    else:
        assert opened == [1] and output.startswith("grosseto_notes {")
        assert notes.complete(json.loads(output.split(" ", 1)[1]))
