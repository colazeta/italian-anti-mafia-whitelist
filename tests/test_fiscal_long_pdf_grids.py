"""Reconcile synthetic long pages. Never touch the archive or public services."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace as Obj

import pytest

from test_paired_edition_alignment import document
from test_venezia_intake import _pdf


@pytest.fixture
def grids(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_long_pdf_grids
    return fiscal_long_pdf_grids


POPPLER = pytest.mark.skipif(any(not shutil.which(cmd) for cmd in ("pdftotext", "pdftoppm")),
                             reason="Poppler optional outside the protected job")
TOKEN = "00000000000"


def _blank_last(raw, content=b""):
    start = raw.rindex(b"\nstream\n") + len(b"\nstream\n")
    end = raw.index(b"endstream", start)
    assert end-start >= len(content)
    return raw[:start] + content.ljust(end-start) + raw[end:]


def _pinned(grids, monkeypatch):
    old = _blank_last(document(211, 10))
    new = _blank_last(document(220, 11).replace(b"synthetic 00000000011", b"edizione del 1/1/2026"))
    monkeypatch.setitem(grids.prior.PINS, grids.KEY, (211, len(old), len(new),
                        sha256(old).hexdigest(), sha256(new).hexdigest()))
    return old, new


def _blank():
    return dict(cause="both_empty", text=False, images=False, annotations=False, vectors=False,
                render="white", grid="none", outcome="empty_confirmed")


def _observed():
    return dict(prior=_blank(), candidate=_blank(), comparison="different_tokens")


def test_frozen_report_keeps_all_four_comparisons_and_only_bat_disagrees(grids, monkeypatch):
    before = grids._baseline()
    assert before.keys() == grids.prior.PINS.keys()
    assert sum(v["prior_pages"] + v["candidate_pages"] for v in before.values()) == 1738
    assert {k for k, v in before.items() if v["comparison"] == "unverified"} == {grids.KEY}
    assert [before[grids.KEY][s+"_held_pages"] for s in grids.SIDES] == [1, 1]
    monkeypatch.setitem(grids.CANDIDATES, "perugia-listed", 217)
    with pytest.raises(ValueError):
        grids._baseline()


@pytest.mark.parametrize("drift", ["none", "incomplete", "swapped", "paired", "unknown"])
def test_verify_whole_index_before_reading_only_bat(grids, monkeypatch, drift):
    entries = {k: (k+"-old", k+"-new") for k in grids.prior.PINS}
    monkeypatch.setattr(grids.prior, "frozen_inputs", lambda: entries)
    monkeypatch.setattr(grids, "INDEX", grids._digest(entries))
    if drift == "incomplete":
        del entries["viterbo-listed"]
    elif drift == "swapped":
        entries[grids.KEY] = entries[grids.KEY][::-1]
    elif drift == "paired":
        entries["perugia-listed"] = entries["perugia-applicants"]
    elif drift == "unknown":
        entries["unknown"] = (None, None)
    if drift == "none":
        assert grids._inputs() == entries[grids.KEY]
    else:
        with pytest.raises(ValueError):
            grids._inputs()


@pytest.mark.parametrize("a,b,cause", [
    ([], [" "], "both_empty"),
    ([], ["heading"], "pdfium_empty"),
    ([TOKEN], [], "poppler_empty"),
    ([TOKEN], ["11111111111"], "different_tokens"),
    ([TOKEN, TOKEN], [TOKEN], "different_frequency"),
    (["first", TOKEN, TOKEN], [TOKEN, "second", TOKEN], None),
    (["label " + TOKEN + "a"], ["label"], None),
    (["00000", "000000"], ["label"], None),
])
def test_original_per_page_token_multisets_and_boundaries(grids, a, b, cause):
    assert grids._failure(a, b) == cause


@POPPLER
def test_actual_431_pages_resolve_only_two_verified_empty_pages(grids, monkeypatch):
    old, new = _pinned(grids, monkeypatch)
    with pytest.raises(ValueError):
        list(grids.reader._pages(old, "pdf"))
    assert grids.prior._measure(grids.KEY, old, new) == {
        "prior_pages": 211, "candidate_pages": 220, "prior_held_pages": 1,
        "candidate_held_pages": 1, "comparison": "unverified", "margin_review": True,
    }
    out = grids._measure(old, new)
    assert out == _observed() and grids._validate(out) == 2
    assert TOKEN not in json.dumps(out) and "2026" not in json.dumps(out)
    with pytest.raises(ValueError):
        grids._measure(old, new[:-1])
    with pytest.raises(ValueError):
        list(grids.reader._pages(new, "pdf"))


@POPPLER
@pytest.mark.parametrize("content", [b"40 40 70 50 re S", b"40 40 m 90 90 l S", b"1 g 40 40 70 50 re f"])
def test_drawings_even_white_are_not_blank_pages(grids, content):
    raw = _blank_last(_pdf(), content)
    result = grids._inspect(raw, 1, 1, "both_empty", Counter())
    assert result["outcome"] == "text_unavailable" and result["vectors"]
    assert result["render"] == ("white" if content.startswith(b"1 g") else "ink")


@POPPLER
def test_real_three_way_grid_matches_repeated_tokens_without_deduplication(grids):
    row = ("DEMO", "SEDE", TOKEN, "", "", "", "")
    raw = _pdf(rows=[row, row])
    same = grids._inspect(raw, 1, 1, "different_frequency", Counter({TOKEN: 2}))
    assert same["grid"] == "single" and same["render"] == "ink" and same["outcome"] == "grid_agreement"
    for n in (1, 3):
        other = grids._inspect(raw, 1, 1, "different_frequency", Counter({TOKEN: n}))
        assert other["outcome"] == "page_total_conflict"
    out = dict(prior=same, candidate=_blank(), comparison="different_tokens")
    assert grids._validate(out) == 2


@POPPLER
def test_real_grid_corroborates_a_missing_layout_token_with_exact_cells(grids, monkeypatch):
    raw = _pdf()
    monkeypatch.setattr(grids.prior, "_poppler", lambda _: [["header"]])
    summary, a, b = grids._replay(raw, 1)
    assert summary["outcome"] == "grid_agreement" and summary["cause"] == "different_tokens"
    assert a[0] == b[0] == Counter({TOKEN: 1})


@POPPLER
@pytest.mark.parametrize("drift", ["grid", "margin", "words", "wrong_count", "invisible", "one_blank"])
def test_missing_or_unplaced_tokens_keep_the_comparison_unverified(grids, monkeypatch, drift):
    raw = _pdf(grid=drift != "grid")
    reason = "different_tokens"
    if drift == "margin":
        raw = raw.replace(b"312 488 Td (00000000000)", b"312 553 Td (00000000000)")
    elif drift == "words":
        monkeypatch.setattr(grids, "_words", lambda *_: [])
    elif drift == "invisible":
        monkeypatch.setattr(grids, "_ink", lambda *_: False)
    elif drift == "one_blank":
        reason = "poppler_empty"
    expected = Counter({TOKEN: 2 if drift == "wrong_count" else 1})
    result = grids._inspect(raw, 1, 1, reason, expected)
    assert result["outcome"] == {"grid": "no_grid", "margin": "unplaced_token",
                                 "words": "poppler_cell_conflict", "wrong_count": "page_total_conflict",
                                 "invisible": "cell_ink_conflict", "one_blank": "text_unavailable"}[drift]
    assert grids._validate(dict(prior=_blank(), candidate=result, comparison="unverified")) == 1


@pytest.mark.parametrize("number", [0, 2])
def test_exactly_one_disputed_page_per_document_required(grids, monkeypatch, number):
    monkeypatch.setattr(grids.reader, "_pages", lambda *_a, **_kw: [[TOKEN], [TOKEN]])
    monkeypatch.setattr(grids.prior, "_poppler", lambda _: [["header"] if i < number else [TOKEN]
                                                           for i in range(2)])
    monkeypatch.setattr(grids, "_inspect", lambda *_: pytest.fail("Changed prior was not rejected"))
    with pytest.raises(ValueError):
        grids._replay(b"%PDF-", 2)


def test_crossing_overlapping_and_reused_rectangles_are_refused(grids):
    words = [(TOKEN, (10, 10, 40, 20))]
    def inspect(boxes):
        table = Obj(rows=[Obj(cells=boxes)], extract=lambda: [[TOKEN for _ in boxes]])
        return grids._grid([table], words, None, (), 100, 100, Counter({TOKEN: 1}))
    assert inspect([(0, 0, 30, 50)]) == "unplaced_token"
    assert inspect([(0, 0, 60, 50), (25, 0, 80, 50)]) == "unplaced_token"
    assert inspect([(0, 0, 60, 50), (0, 0, 60, 50)]) == "irregular_grid"


def test_whole_page_reader_multiplicity_survives_without_inspection_approval(grids, monkeypatch):
    monkeypatch.setattr(grids.reader, "_pages", lambda *_a, **_kw: [[TOKEN], [TOKEN, TOKEN]])
    monkeypatch.setattr(grids.prior, "_poppler", lambda _: [[TOKEN], [TOKEN]])
    def held(raw, number, pages, cause, expected):
        assert (number, pages, cause, expected) == (2, 2, "different_frequency", Counter({TOKEN: 2}))
        return {"outcome": "poppler_cell_conflict"}
    monkeypatch.setattr(grids, "_inspect", held)
    _, left, right = grids._replay(b"%PDF-", 2)
    assert left[0] == Counter({TOKEN: 3}) and right[0] == Counter({TOKEN: 2})


def test_one_missing_page_blocks_new_comparison_and_old_margin_must_replay(grids, monkeypatch):
    old, new = _pinned(grids, monkeypatch)
    first, second = _blank(), dict(_blank(), outcome="text_unavailable")
    before = Counter(f"{n:011d}" for n in range(10))
    after = Counter(f"{n:011d}" for n in range(15))
    def replay(data, pages):
        item = (before, None, 100) if data == old else (after, "ambiguous", 100)
        return (first if data == old else second), item, item
    monkeypatch.setattr(grids, "_replay", replay)
    observed = grids._measure(old, new)
    assert observed["comparison"] == "unverified" and grids._validate(observed) == 1
    monkeypatch.setattr(grids.reader, "_compare", lambda *_: dict(comparison="different_tokens", margin=None))
    with pytest.raises(ValueError):
        grids._measure(old, new)


@pytest.mark.parametrize("bad", ["attribute", "private", "image", "annotation", "false", "white", "grid", "text",
                                 "comparison", "missing", "ambiguous", "incomplete"])
def test_worker_result_is_a_closed_aggregate(grids, bad):
    out = _observed()
    row = out["prior"]
    if bad == "attribute":
        row["extra"] = "private"
    elif bad == "private":
        row["cause"] = TOKEN
    elif bad == "image":
        row["images"] = True
    elif bad == "annotation":
        row["annotations"] = True
    elif bad == "false":
        row["text"] = 0
    elif bad == "white":
        row["render"] = "ink"
    elif bad == "grid":
        row["grid"] = "single"
    elif bad == "text":
        row["outcome"] = "grid_agreement"
    elif bad == "comparison":
        out["comparison"] = "approved"
    elif bad == "missing":
        del out["candidate"]
    elif bad == "ambiguous":
        row["outcome"] = "geometry"
    elif bad == "incomplete":
        out["comparison"] = "unverified"
    with pytest.raises(ValueError):
        grids._validate(out)


def test_wrong_bytes_refused_silently_by_isolated_child(grids):
    result = subprocess.run([sys.executable, "-I", grids.__file__, "--inspect-bat"],
                            input=b"%PDF-private", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=grids.prior.SAFE_ENV, timeout=10)
    assert result.returncode == 1 and not result.stdout and not result.stderr


@pytest.mark.parametrize("drift", ["none", "first", "second", "corrupt", "oversize", "output"])
def test_read_verified_bat_originals_once_and_never_repeat_settled_reads(grids, monkeypatch, drift):
    from white_list_archive.acquisition import paired_discovery
    old, new = _pinned(grids, monkeypatch)
    store = object()
    seen = []
    def verify(client, row):
        assert client is store
        seen.append(row)
        if drift == row:
            raise OSError("private")
        return (old if row == "first" else new + (b"x" if drift == "corrupt" else b"")), {}
    def isolated(command, **kw):
        assert command == [sys.executable, "-I", str(Path(grids.__file__).resolve()), "--inspect-bat"]
        assert kw["input"] == old+new and kw["timeout"] == 48
        assert kw["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kw["stderr"] == subprocess.DEVNULL and kw["check"]
        out = _observed()
        if drift == "output":
            out["raw"] = "private"
        return Obj(stdout=b" "*4097 if drift == "oversize" else json.dumps(out).encode())
    monkeypatch.setattr(grids, "_inputs", lambda: ("first", "second"))
    monkeypatch.setattr(paired_discovery, "_verify", verify)
    monkeypatch.setattr(grids.subprocess, "run", isolated)
    if drift == "none":
        result = grids.run(store)
        assert result["verified_originals"] == 2 and result["concordant_pages"] == 429
        assert result["rechecked_pages"] == result["resolved_pages"] == 2
        assert not any(result[k] for k in ("approvals", "writes", "bindings", "promotions", "publications"))
        assert set(result["carried"]) == set(grids.CANDIDATES) - {grids.KEY}
        assert result["before"]["comparison"] == "unverified"
        assert result["after"]["comparison"] == "different_tokens"
        assert "private" not in json.dumps(result) and "2026-" not in json.dumps(result)
    else:
        with pytest.raises((ValueError, OSError)):
            grids.run(store)
    assert seen == (["first"] if drift == "first" else ["first", "second"])


@pytest.mark.parametrize("drift", ["none", "sha", "branch", "event", "job", "marker", "substring", "repeat",
                                   "checkout", "stale", "after", "fork", "repository"])
def test_only_trusted_main_and_explicit_marker(grids, tmp_path, monkeypatch, drift):
    sha, alt = "a"*40, "b"*40
    path = tmp_path / "event.json"
    marker = {"marker": "[compare-52418353699]", "substring": "skip"+grids.MARKER,
              "repeat": grids.MARKER + " " + grids.MARKER}.get(drift, grids.MARKER)
    event = dict(head_commit=dict(id=alt if drift == "sha" else sha, message="Review " + marker),
                 after=alt if drift == "after" else sha, ref="refs/heads/main",
                 repository=dict(full_name="other/repo" if drift == "fork" else grids.REPO))
    path.write_text(json.dumps(event))
    env = dict(SHA=sha, REF="refs/heads/other" if drift == "branch" else "refs/heads/main",
               EVENT_NAME="pull_request" if drift == "event" else "push", EVENT_PATH=str(path),
               JOB="other" if drift == "job" else "review-914",
               REPOSITORY="other/repo" if drift == "repository" else grids.REPO)
    for k, value in env.items():
        monkeypatch.setenv("GITHUB_" + k, value)
    head = alt if drift == "checkout" else sha
    main = alt if drift == "stale" else sha
    def checkout(*args, **kwargs):
        assert kwargs["env"] == grids.prior.SAFE_ENV
        return f"{head}\n{main}\n".encode()
    monkeypatch.setattr(grids.subprocess, "check_output", checkout)
    if drift == "none":
        assert grids._revision() == sha
    else:
        with pytest.raises(ValueError):
            grids._revision()


def test_refuse_before_archive_and_suppress_private_exceptions(grids, monkeypatch, capsys):
    from white_list_archive.storage import evidence as storage
    def deny():
        print("private")
        raise ValueError("private")
    monkeypatch.setattr(grids, "_revision", deny)
    monkeypatch.setattr(storage.StoreConfig, "from_env", lambda: pytest.fail("untrusted request"))
    assert grids.main() == 1
    assert capsys.readouterr() == ("long_pdf_grids_52418353699 unavailable\n", "")
