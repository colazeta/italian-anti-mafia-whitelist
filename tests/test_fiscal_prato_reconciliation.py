"""Private checks on synthetic Prato cells only. No live documents or archive service."""
from copy import deepcopy
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from test_fiscal_mixed_access import number
from test_fiscal_prato_roles import inputs, pipes, LABELS, workbook

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_prato_cells as cells
import fiscal_prato_reconciliation as p
import fiscal_prato_roles as old

PRIVATE = "RISERVATO DI PROVA"


def listing(n, *, extra=False):
    code = number(n)
    if extra:
        code += "  " + number(40000+n)
    return (PRIVATE+str(n), "Prima sede", "", code, date(2026, 12, 21), date(2027, 12, 21), "")


def application(n, *, extra=False):
    first = listing(n, extra=extra)[:4]
    return (*first, "- Settore A – Settore B", "22/12/2026", "")


def listed_view(records):
    a = cells.Reading()
    for i, roman in enumerate(cells.prato._ROMAN, 1):
        a.rows[i, 4] = (f"SEZIONE {roman} - Settore {roman}", *("",)*6)
        a.rows[i, 5] = cells.prato._LISTED_HEADER
    for where, value in records.items():
        a.rows[where] = value
    return a


def applicants(records):
    rows = [cells.prato._APPLICANT_HEADER, *records]
    a = cells._word_rows(rows, [LABELS["applicant"]])
    b = cells._converted([], [LABELS["applicant"], "|", pipes(rows)])
    return a, b


def groups(records):
    raw = listed_view(records)
    return p._ledger("listed", "a"*64, raw, deepcopy(raw))


def replace(row, i, value):
    data = list(row)
    data[i] = value
    return tuple(data)


def previous():
    common = dict.fromkeys(old._STATES, "checked")
    common.update(partition="balanced", formal="review", edition="observation_only", multiplicity="review")
    return dict(old.CLOSED, results=dict(
        listed=dict(common, title="absent", reconciliation="review", readback="openxml_cells"),
        applicant=dict(common, title="matching", readback="native_and_pipes"),
        role_separation="review", edition_alignment="review"))


@pytest.fixture
def pair(monkeypatch):
    case = inputs(old, monkeypatch)

    def edit(book, sheet):
        for i, item in enumerate(book):
            item["A1"] = None
            item["A4"] = f"SEZIONE {cells.prato._ROMAN[i]} - Settore {i}"
            for j, v in enumerate(listing(i, extra=True), 1):
                item.cell(6, j, v)
        for i in range(10, 30):
            sheet.append(listing(i))
        for i in range(10, 20):
            book.worksheets[1].append(listing(i))
        for i in range(20, 30):
            book.worksheets[2].append(replace(listing(i), 4, "21/12/2026"))

    raw = workbook(cells, edit)
    case.chunks["listed"] = case.chunks["listed"][0], raw
    case.meta["listed"][-2:] = [len(raw), sha256(raw).hexdigest()]
    url = case.meta["listed"][4]
    case.blobs[url] = raw
    resource = case.args[0]["resources"][url]
    for row in (resource, *resource["capture_history"], *resource["reviewed_capture_history"], case.args[2][0]):
        row.update(sha256=sha256(raw).hexdigest(), byte_size=len(raw))
    resource["archived_sha256"] = resource["sha256"]
    pin = sha256(json.dumps(sorted([r, *row] for r, row in case.meta.items()), separators=(",", ":")).encode())
    monkeypatch.setattr(p, "INPUTS", pin.hexdigest())
    monkeypatch.setattr(old, "INPUTS", pin.hexdigest())
    a, b = applicants([application(i, extra=i == 100) for i in range(100, 120)])
    monkeypatch.setattr(cells, "_word", lambda raw: (a, b))
    return case


@pytest.fixture
def measured(pair):
    return p._measure(pair.meta, pair.chunks)


def test_same_two_readings_and_exact_1051_projection(pair, monkeypatch):
    assert p._digest(previous()) == p.PROFILE
    baseline = cells.compare(pair.meta, pair.chunks, old.OBSERVED)
    assert baseline == previous()["results"]
    before = deepcopy(pair.chunks)
    calls = []

    for name in ("_label", "_xml_book", "_open_book", "_word", "_summary"):
        original = getattr(cells, name)

        def wrapped(*args, original=original, name=name):
            calls.append(name)
            return original(*args)
        monkeypatch.setattr(cells, name, wrapped)
    result = p._measure(pair.meta, pair.chunks)
    assert calls == ["_label", "_xml_book", "_open_book", "_summary", "_label", "_word", "_summary"]
    assert before == pair.chunks
    assert result["previous"] == previous()
    assert result["results"]["cross_role_literals"] == "no_common_token"
    listed = result["results"]["listed"]
    assert listed["round_trip"] == listed["isolated_sectors"] == "checked"
    assert listed["causes"] == ["calendar_notation"]
    assert {k for k, v in listed["checks"].items() if v == "review"} == {"one_literal_per_token", "calendar_cells"}
    assert set(result["results"]["applicant"]["checks"].values()) == {"checked"}
    for role in old.ROLES:
        assert result["results"][role]["attribution"] == "review"
    encoded = json.dumps(result, sort_keys=True)
    assert len(encoded) < 4096
    assert not any(v in encoded for v in [PRIVATE, "Prima sede", "Settore", number(10), number(100)])
    assert all(type(result[k]) is int and result[k] == 0 for k in p.ZERO)


def test_reading_hook_preserves_both_prior_outcomes_even_on_conversion_failure(pair, monkeypatch):
    monkeypatch.setattr(cells, "_word", lambda raw: (_ for _ in ()).throw(ValueError()))
    seen = []
    baseline = cells.compare(pair.meta, pair.chunks, old.OBSERVED)
    watched = cells.compare(pair.meta, pair.chunks, old.OBSERVED, observer=lambda role, a, b: seen.append(role))
    assert seen == ["listed"] and baseline == watched and watched["applicant"] == "reader_hold"
    with pytest.raises(ValueError):
        p._measure(pair.meta, pair.chunks)


@pytest.mark.parametrize("drift", ["missing", "duplicate", "other_role", "projection"])
def test_observation_must_be_unique_and_complete_before_comparing_cells(pair, monkeypatch, drift):
    def compare(meta, chunks, observed, *, observer):
        observer("listed", None, None)
        if drift != "missing":
            observer({"duplicate": "listed", "other_role": "other"}.get(drift, "applicant"), None, None)
        results = previous()["results"]
        if drift == "projection":
            results["listed"]["title"] = "matching"
        return results

    monkeypatch.setattr(cells, "compare", compare)
    monkeypatch.setattr(p, "_ledger", lambda *_: pytest.fail("No analysis of unverified observations"))
    with pytest.raises(ValueError):
        p._measure(pair.meta, pair.chunks)


@pytest.mark.parametrize("value", ["", number(1)+" "+number(1), number(1)+"?", "01234567898", "0123456789",
                                    "IT"+number(4), number(2)+"/"+number(3), number(3)+" CF", 1234567890])
def test_anomaly_never_becomes_a_verified_multiple_or_a_repaired_value(value):
    with pytest.raises(ValueError):
        p._literal("listed", replace(listing(1), 3, value))


def test_keep_raw_order_and_all_offsets_within_mixed_header():
    raw = "  "+number(0)+"\n"+number(2)+"   "+number(1)+" "
    item = p._literal("listed", replace(listing(3), 3, raw))
    assert item.cells[3] == raw and item.tokens == tuple(number(i) for i in (0, 2, 1))
    assert tuple(raw[a:b] for a, b in item.spans) == item.tokens
    assert PRIVATE not in repr(item)


def test_nonempty_positions_keep_section_and_duplicate_occurrence():
    item = listing(0, extra=True)
    records = {(1, 6): item, (1, 7): item, (2, 6): item, (5, 6): ("",)*7}
    ledger = groups(records)
    assert len(ledger) == 1
    key, = ledger
    positions = ledger[key]
    assert [pos.coordinate for pos in positions] == [(1, 6), (1, 7), (2, 6)]
    assert [pos.activity for pos in positions] == ["Settore I", "Settore I", "Settore II"]
    assert p._defects({key}, ledger) == {"same_section"}
    result = p._role("listed", ledger, previous()["results"]["listed"])
    assert result["checks"]["unique_section"] == result["isolated_sectors"] == "review"
    assert result["causes"] == [] and result["round_trip"] == "checked"


@pytest.mark.parametrize("drift", ["same_reader", "cells", "roles", "activity", "section", "removed", "swap",
                                   "numeric", "date", "order", "untrusted", "extra_sheet", "duplicate_section"])
def test_second_reader_must_reconstruct_the_same_original_positions(drift):
    a = listed_view({(1, 6): listing(2, extra=True), (1, 7): listing(3), (2, 6): listing(2, extra=True)})
    b = deepcopy(a)
    if drift == "same_reader":
        b = a
    elif drift == "cells":
        b.rows[1, 6] = replace(b.rows[1, 6], 1, "Altro")
    elif drift == "roles":
        b.rows[1, 5] = cells.prato._APPLICANT_HEADER
    elif drift == "activity":
        b.rows[1, 4] = ("SEZIONE I - Altro", *("",)*6)
    elif drift == "section":
        b.rows[3, 6] = b.rows.pop((2, 6))
    elif drift == "removed":
        del b.rows[1, 7]
    elif drift == "swap":
        b.rows[1, 6], b.rows[1, 7] = b.rows[1, 7], b.rows[1, 6]
    elif drift == "numeric":
        b.rows[1, 7] = replace(b.rows[1, 7], 3, int(number(3)))
    elif drift == "date":
        b.rows[1, 7] = replace(b.rows[1, 7], 4, "21/12/2026")
    elif drift == "order":
        b.rows[1, 6] = replace(b.rows[1, 6], 3, " ".join(reversed(b.rows[1, 6][3].split())))
    elif drift == "untrusted":
        b.blocked = True
    elif drift == "extra_sheet":
        b.rows[11, 6] = listing(4)
    else:
        b.rows[2, 4] = b.rows[1, 4]
    with pytest.raises(ValueError):
        p._ledger("listed", "a"*64, a, b)


def test_mixed_field_does_not_assign_type_or_ignore_an_invalid_member():
    stem = "ZZZZZZ85T10Z999"
    code = next(stem+c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if cells.valid_cf(stem+c))
    value = number(12) + "\n" + code.lower()
    row = replace(listing(4), 3, value)
    item = p._literal("listed", row)
    assert item.cells == row and item.tokens == (number(12), code)
    assert not hasattr(item, "qualifications")
    wrong = code[:-1] + ("A" if code[-1] != "A" else "B")
    with pytest.raises(ValueError):
        p._literal("listed", replace(row, 3, value.replace(code.lower(), wrong)))


def contrast(kind, n):
    item = listing(n, extra=True)
    altered = replace(item, 1, "Altro ufficio")
    return item, {
        "same_section": item,
        "party_cells": altered,
        "fiscal_members": replace(item, 3, number(n)),
        "fiscal_text": replace(item, 3, " ".join(reversed(item[3].split()))),
        "calendar_days": replace(item, 4, "22/12/2026"),
        "calendar_notation": replace(item, 4, "21/12/2026"),
        "status_cells": replace(item, 6, cells.prato._UPDATE_RENEWAL),
        "combined": replace(altered, 6, cells.prato._UPDATE_RENEWAL),
        "combined_date": replace(altered, 4, "21/12/2026"),
        "sector": item,
    }[kind]


def repeated(kinds, singles=10):
    records = {(5, 6+n): listing(n+500) for n in range(singles)}
    for n, kind in enumerate(kinds):
        a, b = contrast(kind, n)
        records[1, 6+n] = a
        records[(1, 206+n) if kind == "same_section" else (2, 6+n)] = b
    return groups(records)


@pytest.mark.parametrize("kind,failed", [
    ("same_section", {"unique_section"}),
    ("party_cells", {"party_cells"}),
    ("fiscal_members", {"fiscal_members", "fiscal_text"}),
    ("fiscal_text", {"fiscal_text"}),
    ("calendar_days", {"calendar_cells", "calendar_days"}),
    ("calendar_notation", {"calendar_cells"}),
    ("status_cells", {"status_cells"}),
    ("combined", {"party_cells", "status_cells"}),
])
def test_diagnostics_tied_to_previous_failure(measured, kind, failed):
    ledger = repeated([kind]*10)
    profile = p._role("listed", ledger, previous()["results"]["listed"])
    assert profile["causes"] == [kind]
    assert profile["isolated_sectors"] == "review"
    expected = failed | ({"one_literal_per_token"} if kind != "same_section" else set())
    assert {k for k, v in profile["checks"].items() if v == "review"} == expected
    measured["results"]["listed"] = profile
    assert p._validate(measured) == measured


@pytest.mark.parametrize("kinds,singles,sectors", [
    (["same_section"]*9, 10, "review"),
    (["fiscal_members"]*10, 9, "review"),
    (["calendar_days"]*10 + ["sector"]*9, 10, "review"),
    (["combined"]*9 + ["combined_date"]*9, 10, "review"),
    (["party_cells"] + ["sector"]*10, 10, "checked"),
    (["calendar_days"]*10 + ["same_section"] + ["sector"]*10, 10, "checked"),
    (["party_cells"]*9 + ["sector"]*10, 0, "review"),
])
def test_gate_suppression_protects_the_whole_partition_and_small_complements(kinds, singles, sectors):
    profile = p._role("listed", repeated(kinds, singles), previous()["results"]["listed"])
    assert profile["causes"] == [] and set(profile["checks"].values()) == {"review"}
    assert profile["isolated_sectors"] == sectors


def test_cannot_relabel_a_reconciled_population_or_a_conflicting_one():
    base = previous()["results"]["listed"]
    with pytest.raises(ValueError):
        p._role("listed", repeated(["sector"]*10), base)
    with pytest.raises(ValueError):
        p._role("listed", repeated(["calendar_days"]*10), dict(base, reconciliation="checked"))
    with pytest.raises(ValueError):
        p._role("applicant", groups({(1, 6): listing(0, extra=True)}), base)


def test_transitive_sharing_veto_does_not_merge_literals():
    fields = [(1,), (1, 2), (2, 3), (3,)]
    records = {(1, 6+i): replace(listing(i), 3, " ".join(map(number, ns))) for i, ns in enumerate(fields)}
    ledger = groups(records)
    connected, = p._components(ledger)
    assert len(connected) == len(ledger) == 4
    assert sum(map(len, ledger.values())) == 4
    assert p._defects(connected, ledger) == {"party_cells", "fiscal_members"}
    assert all(records[pos.coordinate] == k.cells for k, values in ledger.items() for pos in values)


@pytest.mark.parametrize("whole,partial,left,right,expected", [
    (0, 0, 10, 10, "no_common_token"),
    (0, 0, 9, 10, "review"),
    (9, 0, 20, 20, "review"),
    (10, 0, 10, 10, "shared_first_four"),
    (10, 0, 9, 11, "review"),
    (10, 0, 10, 9, "review"),
    (0, 10, 10, 10, "shared_with_differences"),
    (0, 10, 10, 0, "review"),
    (10, 9, 10, 10, "review"),
    (9, 10, 10, 10, "review"),
    (10, 10, 10, 10, "mixed"),
])
def test_cross_role_partition_uses_complete_first_four_fields_and_safe_complements(whole, partial, left,
                                                                                  right, expected):
    a = [listing(i, extra=True) for i in range(whole+partial)]
    b = [application(i, extra=i < whole) for i in range(whole+partial)]
    a.extend(listing(100+i) for i in range(left))
    b.extend(application(200+i) for i in range(right))
    assert p._cross({"listed": [p._literal("listed", v) for v in a],
                     "applicant": [p._literal("applicant", v) for v in b]}) == expected


def test_repeating_one_token_cannot_inflate_the_cross_role_support():
    listed = [listing(i+100) for i in range(10)]
    applicant = [application(i+200) for i in range(10)]
    for i in range(10):
        value = number(i)+" "+number(500)
        listed.append(replace(listing(i), 3, value))
        applicant.append(application(i))
    assert p._cross({"listed": [p._literal("listed", v) for v in listed],
                     "applicant": [p._literal("applicant", v) for v in applicant]}) == "review"


@pytest.mark.parametrize("field,value", [
    ("previous_revision", "f"*40), ("previous_job", float(p.JOB)), ("archive_writes", False),
    ("identifier_assignments", 1), ("merged_positions", 1), ("approvals", True), ("payload", PRIVATE),
    ("previous.results.listed.title", "matching"), ("previous.results.applicant", "reader_hold"),
    ("previous.results.listed.payload", PRIVATE), ("previous.results.role_separation", "disjoint"),
    ("previous.approvals", 1), ("results.extra", PRIVATE), ("results.listed.hidden", PRIVATE),
    ("results.applicant.checks.party_cells", "review"), ("results.applicant.causes", []),
    ("results.listed.causes", ["calendar_days"]), ("results.listed.causes", ["combined"]),
    ("results.listed.causes", []), ("results.listed.causes", ["calendar_notation"]*2),
    ("results.listed.causes", ["same_section", "calendar_notation"]),
    ("results.listed.causes", [PRIVATE]), ("results.listed.causes", [True]),
    ("results.listed.isolated_sectors", "merged"), ("results.listed.checks.token", PRIVATE),
    ("results.listed.checks.one_literal_per_token", "checked"), ("results.listed.round_trip", "review"),
    ("results.cross_role_literals", "overlap"), ("results.listed.attribution", "checked"),
    ("results.applicant.fiscal_fields", "assigned"), ("method", PRIVATE),
])
def test_closed_output_rejects_projection_drift_and_untrusted_details(measured, field, value):
    data = measured
    *path, leaf = field.split(".")
    for key in path:
        data = data[key]
    data[leaf] = value
    with pytest.raises(ValueError) as exc:
        p._validate(measured)
    assert PRIVATE not in str(exc.value)


def envelope(pair):
    return json.dumps(pair.meta).encode()+b"\n"+b"".join(v for role in old.ROLES for v in pair.chunks[role])


@pytest.fixture
def archive(pair, monkeypatch):
    from white_list_archive.storage import capture_catalogue as catalogue, evidence

    meta, entries = old._entries(*pair.args)
    assert meta == pair.meta
    monkeypatch.setattr(old, "frozen_inputs", lambda: (meta, entries))
    data, expected, seen = {}, [], []
    for role in old.ROLES:
        for entry in entries[role]:
            url = entry["url"]
            manifest = dict(entry["state"], resolved_url=url, resource_url=url)
            receipt = dict(manifest, verified_at=manifest["captured_at"], manifest_sha256=p._digest(manifest))
            record = catalogue.freeze_capture_record(manifest, receipt)
            key = catalogue.capture_record_key(record)
            content = evidence.object_key(manifest)
            data[key] = json.dumps(record).encode()
            data[content] = pair.blobs[url]
            # The existing authenticated reader verifies the catalogue twice per original.
            expected.extend((key, key, content))

    class Client:
        break_at = 0

        def __getattr__(self, attr):
            pytest.fail("Only get_object is permitted")

        def get_object(self, *, Bucket, Key):
            assert Bucket == "local"
            seen.append(Key)
            print(PRIVATE)
            logging.error(PRIVATE)
            if self.break_at == len(seen):
                if self.break_at % 3 == 2:
                    # Even a semantically identical rewritten catalogue entry changes the receipt.
                    return dict(Body=BytesIO(data[Key]+b" "))
                return dict(Body=BytesIO(PRIVATE.encode()))
            return dict(Body=BytesIO(data[Key]))

    store = evidence.EvidenceStore(Client(), SimpleNamespace(bucket="local"))
    return SimpleNamespace(store=store, expected=expected, seen=seen, entries=entries, data=data, meta=meta)


def test_same_cost_and_identical_1051_projection_through_actual_catalogue(archive, pair, measured,
                                                                       monkeypatch, capsys):
    calls = []

    def execute(argv, **kwargs):
        path = Path(argv[-2]).resolve()
        calls.append(path)
        assert argv == [sys.executable, "-I", "-B", str(path), "--read"]
        assert kwargs == dict(input=envelope(pair), timeout=130, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
        result = measured if path == Path(p.__file__).resolve() else previous()["results"]
        return SimpleNamespace(stdout=json.dumps(result).encode())

    monkeypatch.setattr(subprocess, "run", execute)
    disabled = logging.root.manager.disable
    before = old.run(archive.store)
    assert before == previous()
    assert archive.seen == archive.expected and len(archive.seen) == 12
    archive.seen.clear()
    after = p.run(archive.store)
    assert after == measured and after["previous"] == before
    assert archive.seen == archive.expected
    assert calls == [Path(old.__file__).resolve(), Path(p.__file__).resolve()]
    assert capsys.readouterr() == ("", "") and logging.root.manager.disable == disabled


@pytest.mark.parametrize("index", range(1, 13))
def test_stop_after_first_bad_catalogue_record_or_original(index, archive, monkeypatch, capsys):
    archive.store.client.break_at = index
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("No child"))
    disabled = logging.root.manager.disable
    with pytest.raises(ValueError, match="^Prato comparison unavailable$"):
        p.run(archive.store)
    assert archive.seen == archive.expected[:index]
    assert capsys.readouterr() == ("", "") and logging.root.manager.disable == disabled


@pytest.mark.parametrize("issue", ["missing", "extra", "url", "size", "capture", "hash", "pair", "index",
                                   "CODE", "STATE", "OBSERVED", "INPUTS"])
def test_verify_whole_plan_before_any_storage_access(archive, monkeypatch, issue, capsys):
    if issue.isupper():
        monkeypatch.setattr(old, issue, PRIVATE)
    elif issue == "missing":
        del archive.entries["listed"]
    elif issue == "extra":
        archive.entries["wrong"] = archive.entries["applicant"]
    elif issue == "pair":
        archive.entries["applicant"] += (archive.entries["listed"][0],)
    elif issue == "index":
        archive.meta["applicant"][-1] = "f"*64
    else:
        last = archive.entries["applicant"][-1]
        if issue == "url":
            last["url"] = PRIVATE
        elif issue == "capture":
            last["state"]["capture_id"] = archive.entries["listed"][0]["state"]["capture_id"]
        elif issue == "size":
            last["state"]["byte_size"] += 1
        else:
            last["state"]["sha256"] = "0"*64
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("No child"))
    with pytest.raises(ValueError, match="^Prato comparison unavailable$"):
        p.run(archive.store)
    assert not archive.seen and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("issue", ["duplicate", "changed_projection", "large", "text", "payload", "timeout",
                                   "process", "exit"])
def test_failed_child_never_causes_retry_or_free_text(archive, measured, monkeypatch, capsys, issue):
    calls = []

    def execute(argv, **kwargs):
        calls.append(True)
        print(PRIVATE)
        logging.error(PRIVATE)
        if issue == "timeout":
            raise subprocess.TimeoutExpired(argv, 130, stderr=PRIVATE.encode())
        if issue == "process":
            raise subprocess.CalledProcessError(1, argv, stderr=PRIVATE.encode())
        if issue == "exit":
            raise SystemExit(PRIVATE)
        if issue == "payload":
            measured["results"]["applicant"]["payload"] = PRIVATE
        if issue == "changed_projection":
            measured["previous"]["results"]["listed"]["reconciliation"] = "checked"
        raw = json.dumps(measured).encode()
        if issue == "large":
            raw += b" "*4097
        if issue == "duplicate":
            raw = b'{"method":"duplicate",'+raw[1:]
        if issue == "text":
            raw += PRIVATE.encode()
        return SimpleNamespace(stdout=raw)

    monkeypatch.setattr(subprocess, "run", execute)
    disabled = logging.root.manager.disable
    with pytest.raises(ValueError, match="^Prato comparison unavailable$"):
        p.run(archive.store)
    assert calls == [True] and archive.seen == archive.expected
    assert capsys.readouterr() == ("", "") and logging.root.manager.disable == disabled


@pytest.mark.parametrize("issue", ["ok", "trailing", "truncated", "header", "mismatch"])
def test_bounded_child_uses_same_framing_and_only_emits_closed_results(pair, measured, issue,
                                                                       monkeypatch, capsys):
    resource = pytest.importorskip("resource")
    limits = {}
    raw = envelope(pair)
    if issue == "trailing":
        raw += b"X"
    elif issue == "truncated":
        raw = raw[:-1]
    elif issue == "header":
        raw = b" "*8192+raw
    elif issue == "mismatch":
        raw = raw[:-1]+b"X"
    monkeypatch.setattr(resource, "setrlimit", lambda key, value: limits.update({key: value}))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=BytesIO(raw)))
    disabled = logging.root.manager.disable
    try:
        if issue == "ok":
            old._child(reader=p._measure)
            result = capsys.readouterr()
            assert result.err == "" and json.loads(result.out) == measured and PRIVATE not in result.out
        else:
            with pytest.raises(ValueError):
                old._child(reader=lambda *_: pytest.fail("Do not read invalid input"))
            assert capsys.readouterr() == ("", "")
    finally:
        logging.disable(disabled)
    assert limits == {resource.RLIMIT_AS: (768*1024**2,)*2, resource.RLIMIT_CPU: (100,)*2,
                      resource.RLIMIT_FSIZE: (16_000_000,)*2, resource.RLIMIT_CORE: (0, 0)}


def test_isolated_script_rejects_an_unpinned_synthetic_pair_without_traceback(pair):
    done = subprocess.run([sys.executable, "-I", "-B", str(Path(p.__file__).resolve()), "--read"],
                          input=envelope(pair), env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
                          capture_output=True, timeout=30)
    assert done.returncode == 1 and not done.stdout and not done.stderr


@pytest.fixture
def event(tmp_path, monkeypatch):
    revision = "a"*40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=old.REPOSITORY, GITHUB_REF="refs/heads/main", GITHUB_JOB="review-914",
                  GITHUB_EVENT_NAME="push", GITHUB_SHA=revision, GITHUB_EVENT_PATH=str(path))
    for k, v in values.items():
        monkeypatch.setenv(k, v)
    head = dict(id=revision, message="Review " + p.MARKER)
    data = dict(head_commit=head, after=revision, ref=values["GITHUB_REF"], repository=dict(full_name=old.REPOSITORY))
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: revision.encode())
    path.write_text(json.dumps(data))
    return SimpleNamespace(data=data, head=head, path=path)


@pytest.mark.parametrize("issue", [
    "repository", "branch", "job", "pr", "repo", "ref", "head", "event", "checkout", "none",
    "duplicate", "upper", "prefix", "suffix", "other", "both", "casefold", "duplicate_key",
])
def test_untrusted_or_competing_command_has_no_provider_access(event, issue, monkeypatch, capsys):
    from white_list_archive.storage import evidence

    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("No provider configuration"))
    variables = {"repository": "GITHUB_REPOSITORY", "branch": "GITHUB_REF", "job": "GITHUB_JOB",
                 "pr": "GITHUB_EVENT_NAME"}
    if issue in variables:
        monkeypatch.setenv(variables[issue], "pull_request")
    elif issue == "checkout":
        monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: b"0"*40)
    elif issue == "repo":
        event.data["repository"]["full_name"] = PRIVATE
    elif issue == "ref":
        event.data["ref"] = "refs/heads/other"
    elif issue == "event":
        event.data["after"] = "b"*40
    elif issue == "head":
        event.head["id"] = "b"*40
    elif issue != "duplicate_key":
        event.head["message"] = {
            "none": "", "other": old.MARKER, "duplicate": p.MARKER+" "+p.MARKER,
            "upper": p.MARKER+" "+p.MARKER.upper(), "prefix": "X"+p.MARKER, "suffix": p.MARKER+".",
            "both": p.MARKER+" "+old.MARKER, "casefold": p.MARKER+" "+old.MARKER.upper(),
        }[issue]
    payload = json.dumps(event.data)
    if issue == "duplicate_key":
        payload = '{"after":"wrong",'+payload[1:]
    event.path.write_text(payload)
    assert p.main() == 1
    if issue == "both":
        assert old.main() == 1
    assert capsys.readouterr() == ("prato_reconciliation_review unavailable\n", "")


@pytest.mark.parametrize("issue", [None, "drift", "exception"])
def test_only_success_is_a_closed_report(event, measured, issue, monkeypatch, capsys):
    from white_list_archive.storage import evidence

    called = []

    def compare(store):
        called.append(store)
        print(PRIVATE)
        logging.error(PRIVATE)
        if issue == "exception":
            raise RuntimeError(PRIVATE)
        if issue == "drift":
            measured["previous"]["results"]["listed"]["title"] = "matching"
        return measured

    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: "cfg")
    monkeypatch.setattr(evidence, "client_for", lambda cfg: "client")
    monkeypatch.setattr(evidence, "EvidenceStore", lambda client, cfg: (client, cfg))
    monkeypatch.setattr(p, "run", compare)
    disabled = logging.root.manager.disable
    assert p.main() == int(issue is not None)
    out, err = capsys.readouterr()
    assert called == [("client", "cfg")] and logging.root.manager.disable == disabled
    assert err == "" and PRIVATE not in out
    name, message = out.split(maxsplit=1)
    assert name == "prato_reconciliation_review"
    if issue is None:
        assert json.loads(message) == measured
    else:
        assert message == "unavailable\n"
