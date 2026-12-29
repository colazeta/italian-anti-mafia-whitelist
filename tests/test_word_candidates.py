"""Synthetic Word candidates. No production bytes, credentials or network."""
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

CAMP = "campobasso-applicants"
LISTED = "chieti-listed"
APPLICANT_HEADER = ["Ragione Sociale", "Sede legale", "Sede secondaria", "Codice fiscale / Partita IVA",
                    "Attività per cui è richiesta l’iscrizione", "Data di presentazione dell’istanza"]
APPLICANT = ["Synthetic", "Office", "", "12345678903", "Activity", "01 gennaio 2026"]
LISTED_HEADER = ["Ragione sociale", "Sede legale", "C.F. / P.IVA", "Data iscrizione", "Scadenza", "Note"]
ROW = ["Synthetic", "Office", "P. IVA 12345678903", "01/02/2026", "01/02/2027", ""]


@pytest.fixture
def word(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import review_word_candidates
    return review_word_candidates


def docx(rows, merge=False):
    from docx import Document
    doc = Document()
    table = doc.add_table(rows=0, cols=len(rows[0]))
    for values in rows:
        for cell, value in zip(table.add_row().cells, values, strict=True):
            cell.text = value
    if merge:
        table.cell(1, 0).merge(table.cell(1, 1))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def docbook(*tables):
    xml = "<book><chapter>"
    for rows in tables:
        xml += '<para><informaltable><tgroup cols="6"><tbody>'
        for row in rows:
            xml += "<row>" + "".join(f"<entry>{x}</entry>" for x in row) + "</row>"
        xml += "</tbody></tgroup></informaltable></para>"
    return (xml + "</chapter></book>").encode()


def test_docx_preserves_anchors_and_single_literal_pairs(word):
    blank = [""] * 6
    wrong = APPLICANT[:3] + ["1234\t5678903"] + APPLICANT[4:]
    raw = docx([APPLICANT_HEADER, APPLICANT, blank, APPLICANT_HEADER, wrong, APPLICANT])
    e = word.extract(CAMP, raw)
    assert e.counts == dict(tables=1, physical_rows=6, data_rows=3, blank=1, headers=2)
    assert e.held == [((1, 5), "fiscal")]
    assert [r["position"] for r in e.rows] == [(1, 2), (1, 6)]
    assert e.rows[0]["fiscal_cell"] == e.rows[0]["identifier_literal"] == APPLICANT[3]


@pytest.mark.parametrize("drift", ["merged", "missing", "inverted", "role", "trailing_header"])
def test_docx_requires_complete_unambiguous_header(word, drift):
    header = APPLICANT_HEADER.copy()
    if drift == "inverted":
        header[2], header[3] = header[3], header[2]
    if drift == "role":
        header[5] = "Data iscrizione"
    rows = [header, APPLICANT]
    if drift == "missing":
        rows.pop(0)
    if drift == "trailing_header":
        rows.append(header[:4] + ["", ""])
    with pytest.raises(ValueError):
        word.extract(CAMP, docx(rows, merge=drift == "merged"))


def test_doc_preserves_sector_repeats_and_rejects_cross_cell_repairs(word, monkeypatch):
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    held = [ROW[:2] + [code] + ROW[3:] for code in (
        "12345678903 12345678903", "12345678900", "12345 678903", "12345678903 extra")]
    held += [ROW[:3] + ["31/02/2026"] + ROW[4:], ROW[:3] + ROW[3:5][::-1] + [""], [""] + ROW[1:]]
    e = word.extract(LISTED, docbook([LISTED_HEADER, ROW, *held], [LISTED_HEADER, ROW]))
    assert [r["position"] for r in e.rows] == [(1, 2), (2, 2)]
    assert e.rows[0]["fiscal_cell"] == ROW[2]
    assert e.rows[0]["identifier_literal"] == "12345678903"
    assert len(e.held) == 7 and e.counts["data_rows"] == 9
    assert e.counts["physical_rows"] == 11


@pytest.mark.parametrize("drift", ["width", "merge", "entity", "second_table", "wrong_role"])
def test_doc_boundaries_fail_closed(word, monkeypatch, drift):
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    raw = docbook([LISTED_HEADER, ROW])
    if drift == "width":
        raw = raw.replace(b'cols="6"', b'cols="7"')
    if drift == "merge":
        raw = raw.replace(b"<entry>", b'<entry namest="c1">', 1)
    if drift == "entity":
        raw = b'<!DOCTYPE book [<!ENTITY x "secret">]>' + raw
    if drift == "second_table":
        raw = docbook([LISTED_HEADER, ROW], [ROW])
    if drift == "wrong_role":
        raw = docbook([APPLICANT_HEADER, ROW])
    with pytest.raises(ValueError):
        word.extract(LISTED, raw)
    with pytest.raises(ValueError):
        word.extract("chieti-applicants", raw)


def receipt(word, monkeypatch, drift):
    raw = docx([APPLICANT_HEADER, APPLICANT])
    digest = sha256(raw).hexdigest()
    captured = "2026-12-28T13:30:07+00:00"
    job = dict(url="private", capture={"captured_at": captured})
    identity = dict(document_bytes=len(raw), document_sha256=digest, source_series_hypothesis=CAMP,
                    capture_source_key="campobasso-robot-discovery", implementation="synthetic")
    manifest = dict(capture_id="private", source_key=identity["capture_source_key"], captured_at=captured)
    proof = dict(identity=identity, code_revision=word.CODE, capture_id="private",
                 capture_manifest_sha256=word.queue._digest(manifest),
                 review_status="quarantined_candidate_extraction", error_type="RuntimeError",
                 records=[], qa_flags=[], diagnostics={"stage": "registered_reader"}, publication_approved=False)
    if drift == "stage":
        proof["diagnostics"] = {"stage": "header_pdf"}
    if drift == "revision":
        proof["code_revision"] = "9" * 40
    if drift == "status":
        proof["review_status"] = "unapproved_candidate_extraction"
    if drift == "manifest":
        manifest["capture_id"] = "different"
    if drift == "capture_time":
        job["capture"]["captured_at"] = "2026-12-28T13:30:08+00:00"
    if drift == "content":
        raw += b"x"
    if drift == "approved":
        proof["publication_approved"] = True
    proof["payload_sha256"] = word.queue._digest(proof) if drift != "checksum" else "0" * 64
    changed = datetime(2026, 12, 28, 22, 7, 7 if drift == "time" else 8, tzinfo=timezone.utc)
    client = SimpleNamespace(
        head_object=lambda **kwargs: {"LastModified": changed},
        get_object=lambda **kwargs: {"Body": io.BytesIO(json.dumps(proof).encode())})
    monkeypatch.setattr(word.queue, "_identity", lambda *args: identity)
    monkeypatch.setattr(word.queue, "_implementation", lambda code: "synthetic")
    monkeypatch.setattr(word.queue, "_verified_capture", lambda *args: (manifest, {}, raw))
    monkeypatch.setattr(word, "cohort", lambda: ({CAMP: {"current_check": 1}}, {CAMP: job}))
    return SimpleNamespace(client=client, config=SimpleNamespace(bucket="synthetic"))


@pytest.mark.parametrize("drift", ["stage", "revision", "status", "manifest", "capture_time",
                                   "content", "approved", "checksum", "time"])
def test_no_reader_or_snapshot_without_original_refusal(word, monkeypatch, drift):
    store = receipt(word, monkeypatch, drift)
    calls = []
    monkeypatch.setattr(word, "extract", lambda *args: calls.append("read"))
    monkeypatch.setattr(word, "save_snapshot", lambda *args: calls.append("write"))
    result = word.run(store, "2" * 40)
    assert result["failed"] == [{"hypothesis": CAMP, "stage": "receipt"}]
    assert not calls and not result["verified_receipts"] and not result["promotions"]
    assert "private" not in json.dumps(result)


def test_separate_proof_after_verified_readback_only(word, monkeypatch, capsys):
    store = receipt(word, monkeypatch, None)
    snapshots = []
    monkeypatch.setattr(word, "save_snapshot", lambda store, payload: snapshots.append(payload) or word.queue._digest(payload))
    read_only = word.run(store)
    assert read_only["outcomes"][0]["eligible_pairs"] == 1
    assert read_only["retained_pairs"] == 0 and not snapshots
    result = word.run(store, "2" * 40)
    assert result["retained_pairs"] == result["inspected"] == result["verified_receipts"] == 1
    assert not result["failed"] and not result["promotions"]
    assert snapshots[0]["cells"][0]["position"] == (1, 2)
    assert not any(snapshots[0][key] for key in ("publication_approved", "binding_approved", "edition_verified"))
    assert not any(secret in json.dumps(result) for secret in ("private", "Synthetic", "12345678903"))

    def fail(*args):
        print("private")
        raise RuntimeError("private")

    monkeypatch.setattr(word, "save_snapshot", fail)
    blocked = word.run(store, "2" * 40)
    assert blocked["retained_pairs"] == 0 and blocked["failed"][0]["stage"] == "retention"
    assert "private" not in repr(capsys.readouterr()) + json.dumps(blocked)
    with pytest.raises(ValueError):
        word.run(store, "short")


def test_age_and_content_aggregates_do_not_certify_an_unread_case(word, monkeypatch):
    store = receipt(word, monkeypatch, None)
    _, jobs = word.cohort()
    monkeypatch.setattr(word, "cohort", lambda: ({}, {LISTED: jobs[CAMP], **jobs}))
    result = word.run(store)
    assert result["failed"] == [{"hypothesis": LISTED, "stage": "layout", "reason": "doc_type"}]
    assert result["inspected"] == 1
    assert result["outcomes"][1]["eligible_pairs"] == 1
    assert result["retained_pairs"] == 0


def test_bounded_doc_conversion_uses_only_the_supplied_bytes(word, monkeypatch):
    raw = word.legacy.OLE + b"synthetic"

    def convert(command, **kwargs):
        assert command[:3] == ["antiword", "-x", "db"]
        assert Path(command[3]).read_bytes() == raw
        assert kwargs["timeout"] == 30
        kwargs["stdout"].write(docbook([LISTED_HEADER, ROW]))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(word.subprocess, "run", convert)
    assert len(word.extract(LISTED, raw).rows) == 1
    monkeypatch.setattr(word.legacy, "MAX_XML", 8)
    with pytest.raises(word.LayoutError, match="doc_conversion"):
        word.extract(LISTED, raw)


def test_failed_retention_digest_has_zero_credit(word, monkeypatch):
    store = receipt(word, monkeypatch, None)
    monkeypatch.setattr(word, "save_snapshot", lambda *args: "0" * 64)
    result = word.run(store, "2" * 40)
    assert result["failed"] == [{"hypothesis": CAMP, "stage": "retention"}]
    assert result["inspected"] == 1 and not result["retained_pairs"]


def test_frozen_metadata_never_targets_other_queued_bodies(word, monkeypatch):
    # A full-size synthetic queue. Match the private selection digests only for
    # the test, then show that drift in either group blocks the whole lookup.
    def item(index, key=None, group="historical"):
        parser, role, extension = word.PROFILES.get(key, ("other", "listed", ".pdf"))
        area = key.split("-")[0] if key else "other"
        return dict(authority_key=area, source_key_hypothesis=key or "other",
                    config={"population_scope": role, "register_key": area + "-ordinary"},
                    capture={"capture_id": str(index)}, url="private" + extension,
                    parser=parser, queue=group)

    sizes = [646, 216, 359, 213]
    groups, keys = [], []
    for shard, size in enumerate(sizes):
        jobs = [item(shard * 1000 + i) for i in range(size)]
        for i in range(18):
            group = "historical" if i % 3 == 2 else "current_check"
            key = word.TARGETS.get(i) if shard == 0 else None
            jobs[i] = item(shard * 1000 + i, key, group)
            keys.append(jobs[i]["capture"]["capture_id"])
        groups.append(jobs)
    for i in range(18, 104):
        groups[0][i] = item(i, "chieti-applicants")
    all_jobs = sum(groups, [])
    words = [[j["capture"]["capture_id"], j["queue"], j["capture"]["capture_id"]]
             for j in all_jobs if j["source_key_hypothesis"] in word.PROFILES]
    monkeypatch.setattr(word, "read", lambda *args: {})
    monkeypatch.setattr(word.queue, "select_candidate_jobs", lambda *args, shard=None, **kw:
                        (all_jobs if shard is None else groups[shard], []))
    monkeypatch.setattr(word.queue, "_scheduled_jobs", lambda jobs, *args: iter(jobs))
    monkeypatch.setattr(word.queue, "_identity", lambda j, revision:
                        dict(parser_hypothesis=j["parser"], source_series_hypothesis=j["source_key_hypothesis"],
                             key=j["capture"]["capture_id"]))
    monkeypatch.setattr(word.queue, "_key", lambda ident: ident["key"])
    monkeypatch.setattr(word, "WORD_DIGEST", word.queue._digest(words))
    monkeypatch.setattr(word, "LOOKUP_DIGEST", word.queue._digest(keys))
    profile, cases = word.cohort()
    assert set(cases) == {CAMP, LISTED} and sum(v.total() for v in profile.values()) == 88
    groups[2][4]["capture"]["capture_id"] = "other"
    with pytest.raises(ValueError, match="Frozen lookups"):
        word.cohort()
    groups[0][18]["queue"] = "current_check"
    with pytest.raises(ValueError, match="Word population"):
        word.cohort()


@pytest.mark.parametrize("drift", ["none", "event", "job", "ref", "revision", "marker", "different",
                                   "missing", "no_second", "incomplete", "promoted", "failed", "error"])
def test_worker_limits_and_no_disclosure(word, monkeypatch, tmp_path, capsys, drift):
    import logging
    import review_candidate_receipts as prior
    from unittest.mock import Mock

    monkeypatch.setattr(logging, "disable", Mock())
    rev = "c"*40
    event = tmp_path / "event"
    event.write_text(json.dumps({"head_commit": {
        "message": "[word-52393971951]" if drift != "marker" else "",
        "id": rev if drift != "different" else "e"*40}}))
    for k, v in {"EVENT_PATH": str(event), "EVENT_NAME": "push" if drift != "event" else "pull_request",
                 "SHA": rev if drift != "revision" else "bad",
                 "JOB": "replay-916" if drift != "job" else "fiscal",
                 "REF": "refs/heads/main" if drift != "ref" else "refs/heads/test"}.items():
        monkeypatch.setenv("GITHUB_"+k, v)

    def simulate(store, revision):
        assert revision == rev
        print("private")
        if drift == "error":
            raise ValueError("private")
        return dict(verified_receipts=2, inspected=1 if drift == "incomplete" else 2,
                    retained_pairs=3, promotions=int(drift == "promoted"), failed=[1] if drift == "failed" else [],
                    outcomes=[dict(hypothesis=CAMP, retained_pairs=1), dict(
                        hypothesis=CAMP if drift == "no_second" else LISTED, retained_pairs=0 if drift == "missing" else 2)])
    config = Mock()
    monkeypatch.setattr(prior, "StoreConfig", config)
    monkeypatch.setattr(prior, "client_for", Mock())
    monkeypatch.setattr(prior, "EvidenceStore", Mock())
    monkeypatch.setattr(word, "run", simulate)
    assert word.main() == int(drift != "none")
    if drift in {"event", "job", "ref", "revision", "marker", "different"}:
        config.from_env.assert_not_called()
    assert "private" not in repr(capsys.readouterr())


def test_explicit_sector_recovery_never_inherits_a_header(word, monkeypatch):
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    wrong = LISTED_HEADER[:2] + ["Unknown"] + LISTED_HEADER[3:]
    raw = docbook([ROW, LISTED_HEADER, ROW, wrong, ROW], [ROW], [LISTED_HEADER, ROW])
    with pytest.raises(word.LayoutError, match="missing_header"):
        word.extract(LISTED, raw)
    profile = {}
    evidence = word.extract(LISTED, raw, partition=True, layout=profile)
    assert [r["position"] for r in evidence.rows] == [(1, 3), (3, 2)]
    assert evidence.held == [((1, 1), "no_local_header"), ((1, 4), "unresolved_label"),
                             ((1, 5), "no_local_header"), ((2, 1), "no_local_header")]
    assert evidence.counts == dict(tables=3, physical_rows=8, data_rows=6, headers=2)
    assert profile["without_header"] == 3 and profile["ordered_dates"] == 5
    assert profile["unresolved_labels"] == 1 and profile["matched_fiscal_label"] == 0
    assert "Unknown" not in repr(profile) and "Synthetic" not in repr(profile)


@pytest.mark.parametrize("defect", ["width", "geometry", "no_headers", "no_cells", "applicants"])
def test_sector_recovery_cannot_override_a_structural_failure(word, monkeypatch, defect):
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    raw = docbook([LISTED_HEADER, ROW])
    if defect == "no_headers":
        raw = docbook([ROW, ROW])
    elif defect == "no_cells":
        raw = docbook([LISTED_HEADER])
    elif defect == "width":
        raw = docbook([LISTED_HEADER, ROW], [ROW[:-1]])
    elif defect == "geometry":
        raw = raw.replace(b"<entry>", b'<entry morerows="2">', 1)
    else:
        raw = docx([APPLICANT_HEADER, APPLICANT])
    with pytest.raises(ValueError):
        word.extract(CAMP if defect == "applicants" else LISTED, raw, partition=True, layout={})


@pytest.mark.parametrize("defect", ["none", "revision", "content", "digest", "size", "trailing", "missing"])
def test_only_the_original_campobasso_snapshot_counts_as_reuse(word, monkeypatch, defect):
    import gzip
    archive = {}
    writes = []
    raw = docx([cell for _ in range(4) for cell in [APPLICANT_HEADER, *([APPLICANT] * 9)]])
    doc = docbook([ROW], [LISTED_HEADER, ROW])
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    monkeypatch.setattr(word, "CHIETI_DOCUMENT", sha256(doc).hexdigest())
    proof = dict(records=[], payload_sha256="7" * 64, capture_id="sealed", capture_manifest_sha256="4" * 64)
    monkeypatch.setattr(word, "cohort", lambda: ({}, {CAMP: raw}))
    monkeypatch.setattr(word, "verified_input", lambda _, b: (b, proof))

    def save(store, payload):
        writes.append(payload)
        digest = word.queue._digest(payload)
        archive[digest] = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        return digest

    def get(Bucket, Key):
        assert Bucket == "bucket" and Key.startswith("history/v1/observations/")
        assert Key.endswith(".json.gz")
        data = archive[Key.split("/")[-1].split(".")[0]]
        if defect == "content":
            data = data.replace(b"12345678903", b"12345678904")
        if defect == "size":
            data = b"x" * 1_000_001
        if defect == "trailing":
            data += b"x"
        return dict(Body=io.BytesIO(gzip.compress(data)))

    store = SimpleNamespace(client=SimpleNamespace(get_object=get), config=SimpleNamespace(bucket="bucket"))
    monkeypatch.setattr(word, "save_snapshot", save)
    prior = word.run(store, "b" * 40 if defect == "revision" else word.CAMP_PROOF_REVISION)
    assert prior["retained_pairs"] == 36
    if defect == "missing":
        archive.clear()
    if defect == "digest":
        monkeypatch.setattr(word, "CHIETI_DOCUMENT", "0" * 64)
    monkeypatch.setattr(word, "cohort", lambda: ({}, {CAMP: raw, LISTED: doc}))
    result = word.run(store, "2" * 40, partition=True)
    assert result["verified_receipts"] == 2 and result["promotions"] == 0
    if defect == "digest":
        assert result["retained_pairs"] == 36 and result["failed"][0]["stage"] == "layout"
        assert len(writes) == 1
        return
    assert len(writes) == 2 and writes[-1]["hypothesis"] == LISTED
    assert writes[-1]["method"] == "word_cells_52393971951_v2"
    assert writes[-1]["held"] == [((1, 1), "no_local_header")]
    assert not any(writes[-1][k] for k in ("edition_verified", "publication_approved", "binding_approved"))
    if defect == "none":
        assert result["retained_pairs"] == 37 and result["outcomes"][0]["reused"]
        assert result["outcomes"][0]["snapshot"] == prior["outcomes"][0]["snapshot"]
        assert not result["failed"]
    else:
        assert result["retained_pairs"] == 1
        assert result["failed"] == [{"hypothesis": CAMP, "stage": "retention"}]
    assert all(value not in repr(result) for value in ("Synthetic", "12345678903", "sealed"))


def _antiword(value):
    return "\n" + value + "\n       "


def _story(rows, breaks):
    return "".join(("\r" if i in breaks else "") + "\x07".join(row) + "\x07\x07"
                   for i, row in enumerate(rows)) + "\r"


def test_docbook_margin_is_not_part_of_name_control_check(word, monkeypatch):
    padded = list(map(_antiword, ROW))
    raw = docbook([list(map(_antiword, LISTED_HEADER)), padded, ["First\nSecond", *padded[1:]],
                   ["First\tSecond", *padded[1:]], ["First\ufffd", *padded[1:]]])
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    monkeypatch.setattr(word, "DOC_PROFILE", word._cell_profile(word.docbook_tables(raw)))
    assert not word.extract(LISTED, raw, partition=True).rows
    native = {}
    evidence = word.extract(LISTED, raw, partition=True, layout={}, cells=native)
    assert native == {"state": "unavailable"}
    assert len(evidence.rows) == 1 and len(evidence.held) == 3
    assert evidence.rows[0]["name_cell"] == _antiword(ROW[0])
    assert evidence.rows[0]["name_content"] == ROW[0]
    assert evidence.rows[0]["fiscal_cell"] == _antiword(ROW[2])
    assert evidence.rows[0]["identifier_literal"] == "12345678903"
    assert evidence.counts["local_heading"] == 1 and not evidence.counts["native_heading"]


@pytest.mark.parametrize("drift", ["none", "separate", "no_header", "changed_data", "changed_last",
                                   "missing_mark", "different_name", "scrambled", "width", "disagree"])
def test_split_docbook_requires_independent_contiguous_native_header(word, monkeypatch, drift):
    other = ["Synthetic B", *ROW[1:]]
    tables = [[LISTED_HEADER, ROW], [other]]
    raw = docbook(*tables)
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    monkeypatch.setattr(word, "DOC_PROFILE", word._cell_profile(word.docbook_tables(raw)))
    rows = list(map(tuple, [LISTED_HEADER, ROW, other]))
    breaks = {0, 2} if drift == "separate" else {0}
    if drift == "no_header":
        rows[0] = tuple(APPLICANT_HEADER)
    if drift in {"changed_data", "changed_last"}:
        i = 1 if drift == "changed_data" else 2
        rows[i] = (*rows[i][:-1], "Different")
    if drift == "scrambled":
        rows[1], rows[2] = rows[2], rows[1]
    story = _story(rows, breaks)
    if drift == "missing_mark":
        story = story.replace("\x07", "", 1)
    if drift == "different_name":
        story = story.replace("Synthetic", "Other", 1)

    def convert(data):
        assert data == raw
        result = word._boundaries(rows, story)
        if drift == "width":
            result[-1] = (False, rows[2][:-1])
        if drift == "disagree":
            result.pop()
        return result

    monkeypatch.setattr(word, "_native_cells", convert)
    native = {}
    result = word.extract(LISTED, raw, partition=True, layout={}, cells=native)
    if drift == "none":
        assert len(result.rows) == 2 and not result.held
        assert result.rows[1]["native_header_and_row"] == (1, 3)
        assert result.counts["corroborated"] == 2 and result.counts["native_heading"] == 1
        assert native == dict(headers=1, supported=2, rows=3, state="compared")
    else:
        assert len(result.rows) == 1 and result.held == [((2, 1), "no_local_header")]
        assert not result.counts["native_heading"]


def test_native_exception_cannot_change_reader_bounds(word, monkeypatch):
    from white_list_archive.acquisition import rovigo_intake
    for raw in (b"", word.legacy.OLE + b"x" * 2_600_440):
        with pytest.raises(word.LayoutError, match="native_pin"):
            word._native_cells(raw)
        if raw:
            assert not rovigo_intake._doc_size_allowed(raw)
    monkeypatch.setattr(word, "chieti_tables", word.docbook_tables)
    with pytest.raises(word.LayoutError, match="different_chieti_layout"):
        word.extract(LISTED, docbook([LISTED_HEADER, ROW]), partition=True, layout={}, cells={})
    with pytest.raises(ValueError, match="partitioned"):
        word.run(object(), "a" * 40, cells=True)
