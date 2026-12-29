"""Synthetic Word stories and an in-memory archive. No live retrieval."""
from collections import Counter
import gzip
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
from struct import pack
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


HEADER = ("Ragione sociale", "Sede legale", "C.F. / P.IVA", "Data iscrizione", "Scadenza", "Note")
ROW = ("Synthetic", "Office", "P. IVA 12345678903", "01/02/2026", "01/02/2027", "")
MIXED = (*ROW[:2], "C.F./P.IVA 12345678903", *ROW[3:])
REVISION = "1" * 40


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import review_word_continuations
    return review_word_continuations


def _story(rows):
    return "".join("\x07".join(row) + "\x07\x07" for row in rows) + "\r"


def _sprm(opcode, value=1):
    return pack("<HB", opcode, value)


def test_native_first_cell_preserves_attested_paragraphs_and_excludes_caption(review):
    # Distinct text pieces and strides. Only the second CR is inside the table.
    prefix = "Outside heading\rRagione\r"
    rows = [("sociale", *HEADER[1:]), ROW]
    legacy, now = review._first_cells(rows, [(100, 2, prefix), (500, 1, _story(rows))],
                                     [(100, 132, b"\0\0"), (132, 148, b"\0\0" + _sprm(0x2416))])
    assert legacy[0] == (True, rows[0])
    assert now[0][0] and now[0][1][0] == "Ragione\rsociale"
    assert review._heading(HEADER, now[0][1], Counter())
    assert now[1] == (False, ROW)
    _, blocked = review._first_cells(rows, [(100, 1, prefix + _story(rows))], [])
    assert not review._heading(HEADER, blocked[0][1], Counter())
    with pytest.raises(ValueError):
        review._first_cells(rows, [(100, 1, _story(rows) + "\x07")], [])


def test_paragraph_membership_needs_a_direct_unambiguous_flag(review):
    yes = _sprm(0x2416)
    assert review._in_table(b"\0\0" + yes + pack("<HI", 0x6649, 1))
    for bad in (b"", yes + yes, yes + _sprm(0x2416, 0), yes + _sprm(0x2417),
                yes + pack("<HI", 0x6649, 2), yes + pack("<HI", 0x6645, 0),
                _sprm(0xC601, 3) + yes, pack("<HH", 0xD608, 4) + yes):
        assert not review._in_table(b"\0\0" + bad)
    with pytest.raises(ValueError):
        review._in_table(b"\0\0" + _sprm(0xC601, 50))


@pytest.mark.parametrize("first", ["RAGIONE SOCIALE", "Ragione\rsociale", "Ragione\vsociale",
                                   "Ragio\x1fne sociale", "Ragio\u00adne sociale"])
def test_complete_displayed_heading_only(review, first):
    native = (first, *HEADER[1:])
    assert review._heading(HEADER, native, Counter())
    assert review._heading((HEADER[0], "Sede-legale", *HEADER[2:]),
                           (first, "Sede\x1elegale", *HEADER[2:]), Counter())


@pytest.mark.parametrize("native", [
    ("sociale", *HEADER[1:]), ("Ragione\u200b sociale", *HEADER[1:]),
    ("Ragione\x13 sociale", *HEADER[1:]), (*HEADER[:2], "Partita IVA", *HEADER[3:]),
    (*HEADER[:3], HEADER[4], HEADER[3], "Note"), (*HEADER[:5], "Other"),
])
def test_missing_or_different_label_blocks_whole_heading(review, native):
    assert not review._heading(HEADER, native, Counter())


@pytest.mark.parametrize("cell", ["C.F./P.IVA 12345678903", "P.IVA e C.F. 12345678903",
                                  "CODICE FISCALE / PARTITA IVA: 12345678903", "P. IVA\u00a012345678903"])
def test_combined_labels_require_one_contiguous_literal(review, cell):
    assert review._fiscal(cell) == ("12345678903", "single_literal")


@pytest.mark.parametrize(("cell", "why"), [
    ("1234567890", "short_digits"), ("", "blank"), ("P.IVA 12345678900", "invalid"),
    ("12345678903 12345678903", "multiple_runs"), ("12345\u00a0678903", "non_exact"),
    ("12345-678903", "non_exact"), ("12345\x1f678903", "non_exact"),
    ("12345678903 extra", "non_exact"), ("P.IVA ABCDEF12A12B123A", "label_conflict"),
    ("1234567\u200b8903", "non_ascii"), ("P.IVA 0012345678903", "non_exact"),
])
def test_no_repairs_or_choice_between_literals(review, cell, why):
    assert review._fiscal(cell) == (None, why)


def _fixture(review, monkeypatch):
    """Reproduce all v3 margins, including sector repeats, entirely synthetically."""
    prior = review.previous
    raw = b"synthetic"
    monkeypatch.setattr(review, "DOC_SIZE", len(raw))
    monkeypatch.setattr(prior, "CHIETI_DOCUMENT", sha256(raw).hexdigest())
    proof = dict(records=[], payload_sha256="7" * 64, capture_id="sealed", capture_manifest_sha256="4" * 64)
    monkeypatch.setattr(prior, "cohort", lambda: ({}, {review.SOURCE: object()}))
    monkeypatch.setattr(prior, "verified_input", lambda *_: (raw, proof))
    missing = ("", *ROW[1:])
    undated = (*ROW[:3], "31/02/2025", *ROW[4:])
    tables = [[HEADER, ROW] for _ in range(10)]
    tables[0].append(("",) * 6)
    tables[-1].extend([ROW] * 475 + [MIXED] * 195 + [missing] * 2 + [undated] * 9)
    tables.extend([[ROW] * 56 for _ in range(12)])
    tables[-1].extend([undated] * 13)
    native = [(n == 0 and t < 10, tuple(cell.upper() for cell in row) if row == HEADER else row)
              for t, table in enumerate(tables) for n, row in enumerate(table)]
    monkeypatch.setattr(prior, "chieti_tables", lambda value: tables)
    monkeypatch.setattr(prior, "_native_cells", lambda value: native)
    monkeypatch.setattr(review, "_native", lambda value: (native, native))

    objects = {}
    writes = []

    def put(Bucket, Key, Body, IfNoneMatch, **kwargs):
        assert Bucket == "bucket" and IfNoneMatch == "*"
        assert Key not in objects
        objects[Key] = Body
        writes.append(Key)

    def get(Bucket, Key):
        assert Bucket == "bucket"
        return {"Body": io.BytesIO(objects[Key])}

    store = SimpleNamespace(client=SimpleNamespace(get_object=get, put_object=put),
                            config=SimpleNamespace(bucket="bucket"))
    baseline = prior.run(store, review.V3_REVISION, partition=True, cells=True)
    assert baseline["retained_pairs"] == 485 and not baseline["failed"]
    monkeypatch.setattr(review, "V3_DIGEST", baseline["outcomes"][0]["snapshot"])
    return store, objects, writes, tables, native


def test_disjoint_increment_with_old_proof_verified_and_no_new_credit_on_read_only(review, monkeypatch):
    store, objects, writes, _, _ = _fixture(review, monkeypatch)
    old = objects[writes[0]]
    readonly = review.run(store)
    assert readonly["previous_pairs"] == 485 and readonly["eligible_pairs"] == 867
    assert len(writes) == 1 and not readonly["retained_pairs"]
    report = review.run(store, REVISION)
    assert "failed" not in report and not report["promotions"] and len(writes) == 2
    assert report["groups"]["no_local_header"] == dict(eligible=672, structure=13)
    assert report["groups"]["fiscal"] == dict(eligible=195)
    assert report["headers"]["confirmed"] == 10 and report["alignment"]["unheaded_table_starts"] == 12
    assert report["untouched_holds"] == 11 and report["held_targets"] == 13
    assert report["previous_pairs"] + report["retained_pairs"] + 11 + 13 == 1376
    assert objects[writes[0]] == old
    delta = json.loads(gzip.decompress(objects[writes[-1]]))
    assert report["snapshot"] == review.previous.queue._digest(delta)
    assert delta["prior_snapshot"] == review.V3_DIGEST and not any(delta[k] for k in review.FLAGS)
    assert delta["cells"][0]["native_fiscal_cell"] == delta["cells"][0]["fiscal_cell"] == MIXED[2]
    assert delta["cells"][-1]["docbook_header"] == [10, 1]
    locations = {tuple(c["position"]) for c in delta["cells"]}
    assert len(locations) == 867
    assert not locations.intersection(tuple(c["position"]) for c in json.loads(gzip.decompress(old))["cells"])
    assert all(v not in json.dumps(report) for v in ("Synthetic", "12345678903", "sealed", "bucket"))


@pytest.mark.parametrize(("defect", "cause"), [
    ("paragraph", "paragraph_boundary"), ("blank", "blank_boundary"),
    ("different", "reader_disagreement"), ("note", "reader_disagreement"),
    ("controls", "reader_disagreement"), ("missed", "unconfirmed_heading"),
])
def test_never_reach_back_through_unmatched_rows_or_intervening_paragraphs(review, monkeypatch, defect, cause):
    monkeypatch.setattr(review, "V3_COUNTS", dict(headers=1))
    monkeypatch.setattr(review, "V3_HOLDS", dict(no_local_header=1, fiscal=0))
    middle = ("",) * 6 if defect == "blank" else ROW
    aligned = [((1, 1), HEADER, None, (1, 1)), ((1, 2), middle, None, (1, 1)),
               ((2, 1), ROW, "no_local_header", None)]
    native = [(True, HEADER), (False, middle), (defect == "paragraph", ROW)]
    if defect == "different":
        native[1] = (False, (ROW[0].upper(), *ROW[1:]))
    if defect == "note":
        native[1] = (False, (*ROW[:-1], "Different"))
    if defect == "controls":
        native[1] = (False, ("Synthe\x1ftic", *ROW[1:]))
    if defect == "missed":
        native[0] = (True, ("sociale", *HEADER[1:]))
    result, info = review._screen(aligned, native)
    assert not result.rows and result.held == [((2, 1), cause)]
    assert info["groups"]["no_local_header"] == {cause: 1}


@pytest.mark.parametrize(("defect", "stage"), [
    ("original", "receipt"), ("previous", "prior_proof"), ("new_revision", "prior_proof"),
    ("row", "docbook"), ("geometry", "docbook"), ("native", "native"),
    ("reader", "native"), ("retention", "retention"),
])
def test_failed_input_or_storage_has_no_increment(review, monkeypatch, capsys, defect, stage):
    store, objects, writes, tables, native = _fixture(review, monkeypatch)
    if defect == "original":
        monkeypatch.setattr(review.previous, "CHIETI_DOCUMENT", "0" * 64)
    if defect == "previous":
        objects[writes[0]] = gzip.compress(b"different")
    if defect == "new_revision":
        monkeypatch.setattr(review, "V3_REVISION", "a" * 40)
    if defect == "row":
        tables[0][1] = ("Other", *ROW[1:])
    if defect == "geometry":
        tables[2].pop()
    if defect == "native":
        native.pop()
    if defect == "reader":
        native[0] = (True, HEADER)
    if defect == "retention":
        def fail(*_):
            print("private")
            raise RuntimeError("private")
        monkeypatch.setattr(review, "save_snapshot", fail)
    report = review.run(store, REVISION)
    assert report["failed"] == stage and not report["retained_pairs"] and len(writes) == 1
    assert all(value not in repr(capsys.readouterr()) + json.dumps(report)
               for value in ("private", "Synthetic", "12345678903", "sealed"))


def test_unknown_snapshot_revision_or_document_never_accepted(review):
    with pytest.raises(ValueError):
        review.run(object(), "not a revision")
    with pytest.raises(ValueError):
        review._native(review.previous.legacy.OLE + b"\0" * (review.DOC_SIZE - 8))


@pytest.mark.parametrize("defect", [
    "none", "ref", "event", "repository", "job", "revision", "after", "head", "event_ref",
    "marker", "conflict", "empty", "wrong_receipt", "promoted", "failed", "error",
    "grids", "duplicate", "embedded", "event_repository",
])
def test_only_separate_protected_marker_can_open_the_store(review, monkeypatch, tmp_path, capsys, defect):
    import review_candidate_receipts as prior
    monkeypatch.setattr(logging, "disable", Mock())
    path = tmp_path / "event"
    values = dict(REF="refs/heads/main", EVENT_NAME="push", JOB="replay-916", SHA=REVISION,
                  REPOSITORY="colazeta/italian-anti-mafia-whitelist", EVENT_PATH=str(path))
    bad = {"ref": "REF", "event": "EVENT_NAME", "job": "JOB", "repository": "REPOSITORY", "revision": "SHA"}
    if defect in bad:
        values[bad[defect]] = "other"
    for k, v in values.items():
        monkeypatch.setenv("GITHUB_" + k, v)
    message = "" if defect == "marker" else "[word-continuations]"
    if defect == "conflict":
        message += " [word-52393971951]"
    if defect == "grids":
        message += " [recover-grids-52385071265]"
    if defect == "duplicate":
        message += " [word-continuations]"
    if defect == "embedded":
        message += "suffix"
    event = dict(ref="other" if defect == "event_ref" else "refs/heads/main",
                 repository=dict(full_name="other" if defect == "event_repository" else values["REPOSITORY"]),
                 after="a" * 40 if defect == "after" else REVISION,
                 head_commit=dict(id="a" * 40 if defect == "head" else REVISION, message=message))
    path.write_text(json.dumps(event))

    def run(store, revision):
        assert revision == REVISION
        print("private")
        if defect == "error":
            raise ValueError("private")
        return dict(previous_pairs=485, eligible_pairs=1, retained_pairs=int(defect != "empty"),
                    verified_receipts=int(defect != "wrong_receipt"), promotions=int(defect == "promoted"),
                    failed="retention" if defect == "failed" else None)

    config = Mock()
    monkeypatch.setattr(prior, "StoreConfig", config)
    monkeypatch.setattr(prior, "EvidenceStore", Mock())
    monkeypatch.setattr(prior, "client_for", Mock())
    monkeypatch.setattr(review, "run", run)
    assert review.main() == int(defect != "none")
    if defect in bad or defect in {"after", "head", "event_ref", "marker", "conflict",
                                   "grids", "duplicate", "embedded", "event_repository"}:
        config.from_env.assert_not_called()
    assert "private" not in repr(capsys.readouterr())


def test_private_replay_is_selected_alone_and_not_during_pr():
    import re
    import subprocess

    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    guard = workflow.split("\n  replay-916:", 1)[1].split("\n  balance-922:", 1)[0]
    assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in guard
    assert "[word-continuations]" in guard.split("runs-on:", 1)[0]
    assert "environment: evidence-archive" in guard
    assert workflow.count("- 'scripts/review_word_continuations.py'") == 2
    assert workflow.count("- 'tests/test_word_continuations.py'") == 2
    shell = guard.rsplit("        run: |", 1)[1]
    check = r"\$\{\{ contains\(github.event.head_commit.message, '\[([\w-]+)\]'\) \}\}"
    cmd = re.sub(check, lambda m: "true" if m[1] == "word-continuations" else "false", shell)
    out = subprocess.run(["bash", "-ec", 'python() { echo "$*"; }\n' + cmd],
                         capture_output=True, check=True, text=True)
    assert out.stdout.strip().splitlines() == ["scripts/review_word_continuations.py"]
    for file in (".github/workflows/reviewed-successors.yml", "scripts/operational_queues.py"):
        assert "scripts/review_word_continuations.py" in Path(file).read_text()
