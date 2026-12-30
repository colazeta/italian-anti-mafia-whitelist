"""Reproduce the disclosed #1042 proof and exercise complete sets on synthetic PDFs."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from types import SimpleNamespace as Obj

import pdfplumber
import pytest

from test_fiscal_row_residue import FIRST, HEADER, SECOND, _old, _pdf, _reports, _review


@pytest.fixture
def sets(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_row_sections
    return fiscal_row_sections


@pytest.fixture
def precision(sets):
    import fiscal_row_precision
    return fiscal_row_precision


def _prior(sets, precision):
    """The distribution below is synthetic. Only the aggregate causes are bound by #1042."""
    old = sets.old
    proof = _reports(precision, old)
    for k in ("ascoli-piceno-listed", "ascoli-piceno-applicants"):
        proof[k]["extension"]["native_index"] = "missing_trailer"
    proof[old.ANCONA]["extension"] = dict(added=3, held={"prior_decline": 1},
        mapping_sha256="e5db3cb0b67e276a1bf678d5023d47510455b756f1ee9c1891df473a72b6ba29")
    proof[old.GORIZIA]["extension"] = dict(added=1, held={},
        mapping_sha256="883aa4d40d20bdb6de0650b2b2293336304ff705f4df651ff721ee235b1844a0")
    proof[old.BAT]["extension"]["held"] = dict(repeated_section=13, ambiguous_key=4, incomplete_key=7,
                                                changed_field=2, literal_geometry=1)
    proof[old.ASTI]["extension"]["held"] = dict(repeated_section=4, ambiguous_key=4, incomplete_key=6)
    proof[old.BRINDISI]["extension"]["held"] = dict(incomplete_key=1, changed_field=1)
    return proof


def _proof(sets, precision, bat=(0, 0, 0), asti=(0, 0, 0), brindisi=(0, 0, 0)):
    reports = _prior(sets, precision)
    for k, additions in zip((sets.old.BAT, sets.old.ASTI, sets.old.BRINDISI), (bat, asti, brindisi), strict=True):
        prior = reports[k]["extension"]
        bits = []
        for reason, n in zip(sets.ELIGIBLE, additions, strict=True):
            count = prior["held"].get(reason, 0)
            assert n <= count
            bits.append(int(n > 0) + 2*int(n < count))
        digest = sets._digest([k, additions]) if sum(additions) else prior["mapping_sha256"]
        prior["sections"] = dict(added=sum(additions), membership=bits, mapping_sha256=digest)
    return reports


ORIGINALS = dict(objects_requested=25, objects_verified=25, bytes_verified=23476769)


@pytest.mark.parametrize("bat,asti,brindisi,visible", [
    ((0, 0, 0), (0, 0, 0), (0, 0, 0), True),
    ((4, 2, 3), (0, 0, 0), (0, 0, 0), False),  # only nine
    ((7, 2, 5), (1, 1, 1), (0, 0, 0), True),   # 17 across unrelated causes
    ((5, 2, 4), (1, 1, 1), (0, 0, 0), True),   # 14 is not a complement of 17
    ((12, 0, 0), (3, 0, 0), (0, 0, 0), False), # a proper subset of the 17
    ((13, 0, 1), (4, 0, 0), (0, 0, 0), False), # all 17 and a single other position
    ((4, 2, 4), (4, 4, 6), (0, 0, 0), True),   # 14 complete, difference exactly 10
    ((1, 0, 0), (4, 4, 6), (0, 0, 0), False),  # includes a complete series and one
    ((9, 3, 7), (0, 0, 0), (0, 0, 0), False),  # all in a single series, eight left
    ((10, 4, 6), (2, 2, 5), (0, 0, 1), False), # nine eligible holds left
])
def test_one_complete_profile_and_only_provable_complements(sets, precision, bat, asti, brindisi, visible):
    raw = _proof(sets, precision, bat, asti, brindisi)
    preserved = deepcopy(raw)
    previous = sets.old.finish(_prior(sets, precision), precision.validate)
    result = sets.finish(raw, precision.validate, originals=ORIGINALS)
    assert raw == preserved
    extra = result.pop("sections")
    assert result == previous and sets._digest(result) == sets.CORE
    assert sets._digest(dict(result, originals=ORIGINALS, registry=precision.REGISTRY)) == sets.PROFILE
    assert result["summary"] == dict(checked=25, prior_rows=104, rows=8465, geometry=4682, remaining_pages=127)
    assert extra["previous_job"] == 162302560187 and extra["previous_result_sha256"] == sets.PROFILE
    assert extra["reviewed"] + extra["carried"] + extra["unchanged_veto"] == 127
    assert extra["rule"] == "section-complete-set-v4"
    assert not any(v in json.dumps(extra) for v in ("membership", "held", "brindisi", "repeated_section", "positions"))
    total = sum(bat+asti+brindisi)
    assert extra["advanced"] == bool(total)
    if visible:
        assert (extra["added"], extra["geometry"], extra["remaining_pages"]) == (total, 4682+total, 127-total)
    else:
        assert extra["added"] is extra["geometry"] is extra["remaining_pages"] is None


@pytest.mark.parametrize("defect", [
    "changed_map", "new_veto", "old_reason", "old_count", "shape", "missing", "extra", "text", "hex",
    "same_hash", "bool", "negative", "too_many", "wrong_hash", "bits", "unknown", "counts", "other",
])
def test_no_partial_result_after_drift_or_worker_injection(sets, precision, defect):
    reports = _proof(sets, precision, (5, 2, 4))
    key = sets.old.BAT
    item = reports[key]["extension"]["sections"]
    originals = dict(ORIGINALS)
    if defect == "changed_map":
        reports[sets.old.GORIZIA]["extension"]["mapping_sha256"] = "1"*64
    elif defect == "new_veto":
        reports["ascoli-piceno-listed"]["extension"]["native_index"] = "offsets_match"
    elif defect == "old_reason":
        reports[key]["extension"]["held"]["changed_field"] -= 1
        reports[key]["extension"]["held"]["literal_geometry"] += 1
    elif defect == "old_count":
        originals["bytes_verified"] -= 1
    elif defect == "shape":
        item["membership"] = [True, 1, 1]
    elif defect == "missing":
        del reports[key]["extension"]["sections"]
    elif defect == "extra":
        reports[sets.old.ANCONA]["extension"]["sections"] = item
    elif defect == "text":
        item["comment"] = "private"
    elif defect == "hex":
        item["mapping_sha256"] = "private"
    elif defect == "same_hash":
        item["mapping_sha256"] = reports[key]["extension"]["mapping_sha256"]
    elif defect == "bool":
        item["added"] = True
    elif defect == "negative":
        item["added"] = -1
    elif defect == "too_many":
        item["added"] = 25
    elif defect == "wrong_hash":
        reports[sets.old.ASTI]["extension"]["sections"]["mapping_sha256"] = "c"*64
    elif defect == "bits":
        item["membership"] = [0, 0, 0]
    elif defect == "unknown":
        item["membership"] = [4, 2, 2]
    elif defect == "counts":
        item["membership"] = [1, 1, 1]
    else:
        reports["agrigento-listed"]["mapping_sha256"] = "f"*64
    with pytest.raises(ValueError):
        sets.finish(reports, precision.validate, originals=originals)


def _record(key, row=FIRST, locator="opaque"):
    asti = key == "asti-listed"
    fields = dict(sections=["Sezione I" if asti else "Sezione 1"])
    if not asti:
        fields.update(listing_date_raw_variants=[row[4]], expiry_date_raw_variants=[row[5]])
    return dict(record_locator=locator, source_key=key, name=row[0], registered_office=row[1],
                secondary_office=row[2], identifier_field_raw=row[3], source_status="listed", outcome_raw=row[6],
                observed_listing_date="2026-01-01", observed_expiry_date="2027-01-01",
                requested_activities=["ATTIVITA" if asti else "Sezione 1"], source_fields=fields)


def _example(sets, monkeypatch, key, rows=(FIRST, FIRST), records=None, title="Sezione I"):
    pytest.importorskip("pymupdf")
    if not shutil.which("pdfinfo"):
        pytest.skip("protected reader requires Poppler")
    old = sets.old
    records = [_record(key)] if records is None else records
    if key == old.ASTI:
        data = _pdf(rows=[HEADER[:7], *(row[:7] for row in rows)], page_offsets={1: 100},
                    header=(title, "ATTIVITA", "", "", "", "", ""))
        with pdfplumber.open(BytesIO(data)) as doc:
            members = [dict(item, page=1) for item, _ in sets.grid._asti_page(doc.pages[0], 1)]
        causes = {record["record_locator"]: "repeated_section" for record in records}
    else:
        data = _pdf(rows=list(rows), title=title, header=HEADER)
        _review(monkeypatch, sets.grid.bat if key == old.BAT else sets.grid.brindisi, ("I", len(rows)))
        members = []
        with pdfplumber.open(BytesIO(data)) as doc:
            causes = old._sector_checks(doc, key, records, {r["record_locator"]: r for r in records},
                                        members_out=members)
    monkeypatch.setitem(sets.grid.SOURCES, key, sets.grid.SOURCES[key]._replace(pages=1))
    mapping = {r["record_locator"]: _old() for r in records}
    return data, records, mapping, causes, members


@pytest.mark.parametrize("key", ["barletta-andria-trani-listed", "asti-listed", "brindisi-listed"])
def test_all_occurrences_of_a_repeated_section_have_distinct_glyphs_and_one_credit(sets, monkeypatch, key):
    body, records, mapping, causes, members = _example(sets, monkeypatch, key)
    assert causes == {"opaque": "repeated_section"}
    before = deepcopy(mapping)
    plans = sets._plan(key, records, mapping, causes, members)
    fields = sets._check(body, key, plans, mapping)
    assert list(fields) == ["opaque"]
    a, b = fields["opaque"]
    assert a.position != b.position and a.physical_row != b.physical_row
    assert ":x" in a.position and ":r" not in a.position
    assert sets._check(body, key, sets._plan(key, records, mapping, causes, members[::-1]), mapping) == fields
    monkeypatch.setitem(sets.SCOPE, key, (1, 2, 1))
    monkeypatch.setitem(sets.old.RESIDUE, key, (1, sets._digest(mapping)))
    result = sets.measure(body, key, records, mapping, causes, members)
    assert result["added"] == 1 and result["mapping_sha256"] != sets._digest(mapping) and mapping == before
    assert not any(key in repr(result) for key in ("opaque", a.position, b.position, a.physical_row))


@pytest.mark.parametrize("key,bad", [("barletta-andria-trani-listed", "14/072026"), ("brindisi-listed", "0S-03-2027")])
def test_approved_unparsed_expiry_remains_unparsed(sets, monkeypatch, key, bad):
    row = (*FIRST[:5], bad, *FIRST[6:])
    record = _record(key, row)
    record["observed_expiry_date"] = ""
    if key == sets.old.BRINDISI:
        row = (*row[:4], "01-01-2026", *row[5:])
        record["source_fields"]["listing_date_raw_variants"] = [row[4]]
    body, records, mapping, causes, members = _example(sets, monkeypatch, key, [row], [record])
    assert causes == {"opaque": "incomplete_key"}
    plans = sets._plan(key, records, mapping, causes, members)
    assert len(sets._check(body, key, plans, mapping)["opaque"]) == 1
    assert record["observed_expiry_date"] == "" and record["source_fields"]["expiry_date_raw_variants"] == [bad]
    record["source_fields"]["expiry_date_raw_variants"] = [bad.replace("0", "9")]
    assert not sets._plan(key, records, mapping, causes, members)


def test_one_unambiguous_documentary_key_per_member_never_the_observation_order(sets, monkeypatch):
    key = sets.old.BRINDISI
    second = ("PROVA B", *FIRST[1:6], "ANNOTAZIONE", "")
    rows = (FIRST, second)
    records = [_record(key, row, name) for row, name in zip(rows, ("p", "q"))]
    body, selected, mapping, causes, members = _example(sets, monkeypatch, key, rows, records)
    assert set(causes.values()) == {"ambiguous_key"}
    plans = sets._plan(key, selected[::-1], mapping, causes, members)
    answers = sets._check(body, key, plans, mapping)
    assert answers["p"][0].physical_row == "p1:t1:r2"
    assert answers["q"][0].physical_row == "p1:t1:r3"
    assert answers == sets._check(body, key, sets._plan(key, selected, mapping, causes, members[::-1]), mapping)
    monkeypatch.setattr(sets.grid, "confirm_pdf", lambda *_: {"p"})
    assert not sets._check(body, key, plans, mapping)
    assert not sets._plan(key, [records[0], dict(records[0], record_locator="q")], mapping, causes, members)


@pytest.mark.parametrize("defect", [
    "duplicate_signature", "repeat_identity", "missing_day", "unmatched_day", "non_calendar", "changed",
    "note", "status", "name", "office", "sections", "activities", "pages", "row_alias", "already_bound",
    "continuation", "unavailable", "more_ids", "missing_member", "prior_decline", "changed_field",
    "literal_geometry", "secondary_disagreement", "unbound_member", "document_veto", "index_veto", "proposal",
])
def test_existing_vetoes_and_incomplete_documentary_sets_never_reach_the_native_readers(sets, monkeypatch, defect):
    key = sets.old.BAT
    _, records, mapping, causes, members = _example(sets, monkeypatch, key)
    row = records[0]
    if defect == "duplicate_signature":
        records.append(dict(row, record_locator="alias"))
        mapping["alias"] = _old()
        causes["alias"] = "ambiguous_key"
    elif defect == "repeat_identity":
        row["identifier_field_raw"] += " " + FIRST[3]
    elif defect == "missing_day":
        members[1]["last"] = ""
    elif defect == "unmatched_day":
        row["source_fields"]["listing_date_raw_variants"].append("01/01/2025")
    elif defect == "non_calendar":
        row["observed_listing_date"] = "2026-02-31"
    elif defect == "changed":
        row["observed_expiry_date"] = "2027-01-02"
    elif defect == "note":
        row["outcome_raw"] = "EXTRA"
    elif defect == "status":
        row["source_status"] = "pending"
    elif defect == "name":
        row["name"] += " ALTERED"
    elif defect == "office":
        row["registered_office"] += " ALTERED"
    elif defect == "sections":
        row["source_fields"]["sections"] = ["Sezione 2"]
    elif defect == "activities":
        row["requested_activities"] = []
    elif defect == "pages":
        mapping["opaque"]["positions"] = ["p1", "p2"]
    elif defect == "row_alias":
        members[1]["position"] = members[0]["position"]
    elif defect == "already_bound":
        mapping["opaque"]["precision"] = "geometry"
    elif defect == "continuation":
        members[1]["continuations"] = [["", "", SECOND[3]]]
    elif defect == "unavailable":
        members[1]["position"] = None
    elif defect == "more_ids":
        row["identifier_field_raw"] += " " + SECOND[3]
    elif defect == "missing_member":
        members.pop()
    elif defect == "proposal":
        causes["opaque"] = []
    else:
        causes["opaque"] = defect
    assert not sets._plan(key, records, mapping, causes, members)


@pytest.mark.parametrize("defect", ["omitted", "shift", "column", "outside", "pdfium_text", "missing_glyph",
                                    "mutated_section", "changed_address", "counterfeit", "reuse", "foreign",
                                    "collision", "date_collision", "warning", "xref", "page_count", "structure"])
def test_any_unproven_copy_prevents_credit_even_when_the_first_copy_is_exact(sets, monkeypatch, defect):
    key = sets.old.BAT
    raw, records, mapping, causes, members = _example(sets, monkeypatch, key)
    plans = sets._plan(key, records, mapping, causes, members)
    if defect == "omitted":
        raw = _pdf(rows=[FIRST], title="Sezione I", header=HEADER)
    elif defect == "shift":
        raw = raw.replace(b"512 463 Td", b"512 462 Td")
    elif defect == "column":
        raw = raw.replace(b"412 463 Td", b"398 463 Td")
    elif defect == "outside":
        raw = _pdf(rows=[FIRST, FIRST], title="Sezione I "+FIRST[3], header=HEADER)
    elif defect == "pdfium_text":
        read = sets.pdfium.PdfTextPage.get_text_bounded
        def damaged(layer, *args, **kwargs):
            result = read(layer, *args, **kwargs)
            return "extra" if args and args[1] < 460 and result.strip() == FIRST[4] else result
        monkeypatch.setattr(sets.pdfium.PdfTextPage, "get_text_bounded", damaged)
    elif defect == "missing_glyph":
        monkeypatch.setattr(sets.grid, "_trace", lambda *_: {})
    elif defect == "mutated_section":
        raw = _pdf(rows=[FIRST, FIRST], title="Sezione X", header=HEADER)
    elif defect == "changed_address":
        plans[FIRST[3]][1]["opaque"] = {"p1:t2:r2", "p1:t2:r3"}
    elif defect == "counterfeit":
        monkeypatch.setattr(sets.grid, "confirm_pdf", lambda *_: {"outside"})
    elif defect == "reuse":
        mapping["other"] = dict(precision="row", positions=["p1:t1:r2"])
    elif defect == "foreign":
        mapping["opaque"]["positions"] = ["p2"]
    elif defect in ("collision", "date_collision"):
        position = ("p1:t8:x312000-319000:y86000-93000" if defect == "collision"
                    else "p1:t8:x412000-419000:y86000-93000")
        mapping["other"] = dict(precision="geometry", positions=[position])
    else:
        fields = dict(pdfium_xref_valid=defect != "xref", poppler_warnings=defect == "warning",
                      pages_confirmed=2 if defect == "page_count" else 1)
        if defect == "structure":
            def refusal(*args):
                raise sets.grid.DocumentGate("repaired")
            monkeypatch.setattr(sets.grid, "inspect_structure", refusal)
        else:
            monkeypatch.setattr(sets.grid, "inspect_structure", lambda *_: fields)
    if defect == "structure":
        with pytest.raises(sets.grid.DocumentGate):
            sets._check(raw, key, plans, mapping)
    elif defect in ("reuse", "foreign", "collision", "date_collision", "counterfeit", "xref", "warning", "page_count"):
        with pytest.raises(ValueError):
            sets._check(raw, key, plans, mapping)
    else:
        assert not sets._check(raw, key, plans, mapping)


@pytest.mark.parametrize("defect", ["none", "digest", "members", "set_count", "mapped", "sha"])
def test_optional_path_reuses_one_enumeration_and_original_map(sets, monkeypatch, tmp_path, defect):
    key = sets.old.BAT
    raw, rows, mapping, _, _ = _example(sets, monkeypatch, key)
    old = sets.old
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(raw)
    digest = sets._digest(mapping)
    report = dict(mapping_sha256=digest, remaining_pages=1, status="checked")
    monkeypatch.setitem(old.RESIDUE, key, (1, digest))
    monkeypatch.setitem(sets.SCOPE, key, (1, 3 if defect == "members" else 2, 2 if defect == "set_count" else 1))
    real = old._sector_members
    calls = []

    def observe(doc, source):
        calls.append(source)
        return real(doc, source)

    monkeypatch.setattr(old, "_sector_members", observe)
    if defect == "digest":
        report["mapping_sha256"] = "c"*64
    elif defect == "mapped":
        mapping["opaque"]["precision"] = "geometry"
    cfg = dict(source_key=key, sha256="d"*64 if defect == "sha" else sha256(raw).hexdigest())
    if defect != "none":
        with pytest.raises(ValueError):
            old.measure(path, cfg, rows, mapping, report, {}, sections=True)
        return
    proof = old.measure(path, cfg, rows, mapping, report, {}, sections=True)
    assert calls == [key] and sets._digest(mapping) == digest
    extra = proof.pop("sections")
    assert extra["added"] == 1 and extra["mapping_sha256"] != digest
    assert proof == dict(added=0, mapping_sha256=digest, held={"repeated_section": 1})
    assert proof == old.measure(path, cfg, rows, mapping, report, {})


@pytest.mark.parametrize("defect", ["none", "first", "second", "duplicate", "substring", "fork", "head", "event",
                                    "ref", "repository", "job", "after", "failure"])
def test_all_three_distinct_markers_before_storage(sets, precision, tmp_path, capsys, monkeypatch, defect):
    from white_list_archive.storage import evidence

    path = tmp_path / "event"
    rev, alternative = "e"*40, "b"*40
    repo = "colazeta/italian-anti-mafia-whitelist"
    markers = ["[row-precision]", "[row-residue]", "[row-sections]"]
    if defect == "first":
        markers.pop(0)
    elif defect == "second":
        markers.pop(1)
    elif defect == "duplicate":
        markers.append(markers[2])
    elif defect == "substring":
        markers[-1] = "not"+markers[-1]
    path.write_text(json.dumps(dict(
        head_commit=dict(id=alternative if defect == "head" else rev, message="Review "+" ".join(markers)),
        repository=dict(full_name="another/repo" if defect == "fork" else repo),
        ref="refs/heads/another" if defect == "ref" else "refs/heads/main",
        after=alternative if defect == "after" else rev)))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="pull_request" if defect == "event" else "push",
                     REF="refs/heads/main", JOB="wrong" if defect == "job" else "protected-pairs", SHA=rev,
                     REPOSITORY="another/repo" if defect == "repository" else repo).items():
        monkeypatch.setenv("GITHUB_"+k, v)

    calls = []

    def evaluate(store, file, *, residue, sections):
        assert file == path and residue and sections
        print("private")
        if defect == "failure":
            raise ValueError("private")
        report = sets.finish(_proof(sets, precision), precision.validate, originals=ORIGINALS)
        return dict(report, originals=ORIGINALS, registry=precision.REGISTRY)

    monkeypatch.setattr(precision, "run", evaluate)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: calls.append(True))
    monkeypatch.setattr(evidence, "client_for", lambda _: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: object())
    assert precision.archive(path) == int(defect != "none")
    assert len(calls) == int(defect in ("none", "failure"))
    text, err = capsys.readouterr()
    assert not err and "private" not in text and "membership" not in text
    if defect == "none":
        assert len(text.splitlines()) == 1
        assert json.loads(text.removeprefix("Row precision "))["sections"]["added"] == 0
    else:
        assert not text or text == "Row precision unavailable\n"


@pytest.mark.parametrize("defect", ["none", "size", "registry", "worker", "unknown", "omitted", "bare"])
def test_both_processes_verify_the_old_proof_and_reuse_one_staged_copy(
        sets, precision, tmp_path, monkeypatch, defect):
    raw = _pdf(rows=[FIRST], title="Sezione I", header=HEADER)
    digest = sha256(raw).hexdigest()
    reports = _proof(sets, precision, (4, 2, 4))
    registry = tmp_path/"registry.json"
    tasks = [(dict(source_key=k), []) for k in reports]
    monkeypatch.setattr(precision, "selection", lambda _: ({digest: len(raw)}, tasks))
    calls = []

    class Pool:
        def __init__(self, *, max_workers):
            assert max_workers == 2

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, callback, jobs):
            assert callback == precision._verify_one
            assert len(jobs) == 25 and all(task[3:] == (True, True) for task in jobs)
            return reports.items()

    def stage(store, sizes, directory):
        assert sizes == {digest: len(raw)}
        calls.append(directory)
        (directory/digest).write_bytes(raw)
        if defect == "size":
            return dict(ORIGINALS, objects_verified=24)
        return ORIGINALS

    def child(cmd, **kwargs):
        assert cmd[1:4] == ["scripts/fiscal_row_precision.py", "--residue", "--sections"]
        assert kwargs["timeout"] == 600 and kwargs["check"]
        assert set(kwargs["env"]) == {"PATH", "PYTHONPATH", "HOME", "TMPDIR", "LANG"}
        directory = Path(cmd[-1])
        assert (directory/digest).read_bytes() == raw
        if defect == "worker":
            reports[sets.old.GORIZIA]["extension"]["mapping_sha256"] = "0"*64
        output = precision.offline(registry, directory, residue=True, sections=True)
        if defect == "omitted":
            output["series"][sets.old.BAT]["extension"].pop("sections")
        elif defect == "unknown":
            output["note"] = "private"
        return Obj(stdout=json.dumps(output).encode())

    monkeypatch.setattr(precision, "_stage", stage)
    monkeypatch.setattr(precision, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(precision.subprocess, "run", child)
    if defect == "registry":
        monkeypatch.setattr(precision, "REGISTRY", "a"*64)
    if defect == "none":
        result = precision.run(None, registry, residue=True, sections=True)
        assert result["sections"]["added"] == 10 and result["originals"] == ORIGINALS
        assert result["summary"]["geometry"] == 4682 and result["sections"]["geometry"] == 4692
        assert "membership" not in json.dumps(result)
    else:
        with pytest.raises(ValueError):
            precision.run(None, registry, residue=defect != "bare", sections=True)
    assert len(calls) == int(defect != "bare") and not any(directory.exists() for directory in calls)


def test_complete_multiset_on_two_pages_and_independent_veto_on_second_page(sets, monkeypatch):
    pytest.importorskip("pymupdf")
    if not shutil.which("pdfinfo"):
        pytest.skip("protected reader requires Poppler")
    key = sets.old.BAT
    intro = ("Sezione I", "", "", "", "", "", "", "")
    data = _pdf(dates=("", ""), title="PROVA", per_page={1: [intro, FIRST], 2: [FIRST]}, header=HEADER)
    _review(monkeypatch, sets.grid.bat, ("I", 2))
    monkeypatch.setitem(sets.grid.SOURCES, key, sets.grid.SOURCES[key]._replace(pages=2))
    record = _record(key)
    mapping = {"opaque": dict(_old(), positions=["p1", "p2"])}
    members = []
    with pdfplumber.open(BytesIO(data)) as doc:
        causes = sets.old._sector_checks(doc, key, [record], {"opaque": record}, members_out=members)
    assert causes == {"opaque": "repeated_section"}
    plans = sets._plan(key, [record], mapping, causes, members[::-1])
    fields = sets._check(data, key, plans, mapping)
    assert [f.page for f in fields["opaque"]] == [1, 2]
    assert [f.physical_row for f in fields["opaque"]] == ["p1:t1:r3", "p2:t1:r2"]
    conflicting = _pdf(dates=("", ""), title="PROVA", per_page={1: [intro, FIRST], 2: [FIRST, FIRST]},
                       header=HEADER)
    assert sets._check(conflicting, key, plans, mapping) == {}
