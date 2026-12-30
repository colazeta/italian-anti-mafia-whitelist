"""Public selection and synthetic observations only. No private inputs or services."""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
import json
import logging
from pathlib import Path
from unittest.mock import Mock

import pytest

from white_list_archive.publishing import presences
from white_list_archive.semantic import fiscal_audit as fiscal


NUMBER = "12345678002"
ALPHA = "AAAAAA01A01Z001G"
INVALID = "12345678003"


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_residue_map
    return fiscal_residue_map


def _item(source, n, area="test", role="listed"):
    return dict(authority_key=area, register_key="register", source_key=source, presences=n,
                population_scope=role, reference_date="2026-01-01")


def _row(source, raw):
    return dict(_item(source, 1), name="PRIVATE", identifiers=[], identifier_field_raw=raw)


def test_pinned_public_cohort_and_roles(check):
    data = presences.exports(Path("data/publication"))["presenze.json"]
    assert check.companies.digest(data) == "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"
    current = json.loads(data)["series"]
    families = check._families(current)
    assert sum(i["presences"] for i in current) == 85088
    assert Counter(families.values()) == dict(pdf=127, workbooks=23, tables=16, mixed=12, word=10)
    assert families["brescia-listed"] == families["brescia-applicants"] == "workbooks"
    assert families["gorizia-listed"] == families["gorizia-applicants"] == "mixed"
    assert families["piacenza-listed"] == "workbooks"
    assert families["chieti-listed"] == families["bolzano-bozen-applicants"] == "word"
    assert families["biella-listed"] == "tables"
    assert families["reggio-calabria-observed-20261221"] == "pdf"
    assert sum(check.PREVIOUS.values()) + sum(check.REMAINING.values()) == 1852
    for change in ({"population_scope": "wrong"}, {"reference_date": "2026-01-02"},
                   {"sha256": "0"*64}, {"presences": True}):
        with pytest.raises(ValueError):
            check._families([dict(current[0], **change), *current[1:]])
    for changed in (current[:-1], list(reversed(current)), current + [current[0]]):
        with pytest.raises(ValueError):
            check._families(changed)


@pytest.mark.parametrize(("source", "text", "category"), [
    ("caserta-listed", "01234", "pdf_literals"),
    ("livorno-observed-20261221", "OTHER", "pdf_literals"),
    ("arezzo-listed", "01234", "xlsx_short"),
    ("arezzo-listed", " 01234", None),
    ("arezzo-listed", "012345678901", None),
    ("arezzo-applicants", "01234", None),
    ("brescia-listed", "01234", None),
    ("bergamo-applicants", ALPHA[:-1], "pdf_short_alpha"),
    ("bergamo-listed", ALPHA[:-1], None),
    ("bergamo-applicants", "ABCDEFGHIJKLMNO", None),
    ("frosinone-listed", ALPHA[:10] + " " + ALPHA[10:], "pdf_cell_review"),
    ("barletta-andria-trani-listed", "P.IVA" + NUMBER[:4] + " " + NUMBER[4:], "pdf_cell_review"),
    ("frosinone-listed", ALPHA[:-1], None),
    ("pesaro-urbino-combined", "123", None),
])
def test_exact_membership_not_the_whole_edition(check, source, text, category):
    row = _row(source, text)
    assert fiscal.measure([row])["unresolved"]
    assert check._previous(row) == category


@pytest.mark.parametrize(("raw", "cause"), [
    ("IT" + NUMBER, "literal_probe"),
    ("PIVA" + NUMBER, "literal_probe"),
    ("CF" + NUMBER, "literal_probe"),
    ("P.IVA" + NUMBER[:6] + " " + NUMBER[6:], "literal_probe"),
    ("C.F. " + ALPHA[:6] + "\n" + ALPHA[6:], "literal_probe"),
    ("ITALIA01 A01Z001U", "literal_probe"),
    (ALPHA[:10] + " " + ALPHA[10:], "literal_probe"),
    (NUMBER[:4] + " " + NUMBER[4:], "literal_probe"),
    ("0123456789", "short_digits"), ("0", "short_digits"),
    ("P. IVA 123456", "short_digits"), ("C.F. 123456789012", "long_digits"),
    ("000000000000", "long_digits"), (ALPHA[:-1], "short_alpha"),
    ("P.IVA " + ALPHA[:6] + " " + ALPHA[6:], "split_review"),
    (INVALID[:5] + " " + INVALID[5:], "split_review"),
    ("1 234 5678002", "other_format"), ("IT"+INVALID, "other_format"),
    ("UNKNOWN", "no_digits"), ("–", "other_format"),
    ("123456789０", "other_format"), (NUMBER[:5] + "\t" + NUMBER[5:], "other_format"),
    ("123 / 45678002", "mixed_cells"), ("123 | 45678002", "mixed_cells"),
    ("P.IVA / C.F. 01234", "mixed_cells"), ("123+45678002", "mixed_cells"),
    ("X:" + ALPHA[:-1], "other_format"), ("12345-678002", "other_format"),
    ("IT" + NUMBER + " note", "split_review"),
])
def test_only_single_whole_field_with_no_character_repairs(check, raw, cause):
    row = dict(_row("test-listed", raw), registered_office=NUMBER, outcome_raw=ALPHA)
    before = deepcopy(row)
    assert fiscal.measure([row])["unresolved"]
    assert check._cause(row) == cause
    assert row == before


@pytest.mark.parametrize("extra", [
    {"identifiers": ["malformed"]}, {"fiscal_cells": ["123", "45678002"]},
    {"source_fields": {"fiscal_cells": ["123456"]}}, {"review": ["candidate_elsewhere"]},
    {"review": ["repeat_disagreement"]}, {"review": ["reader_disagreement"]},
    {"fiscal_hold": "formula"}, {"verified_fiscal_columns": [["cf", NUMBER]]}, {"reader_review": True},
])
def test_disagreement_vetoes_even_a_formally_plausible_probe(check, extra):
    row = dict(_row("test", "123 45678002"), **extra)
    assert check._cause(row) == "mixed_cells"


def test_prior_projection_or_recognised_token_does_not_prompt_an_identical_probe(check):
    for source in check.READBACK:
        row = _row(source, "123 45678002")
        assert check._previous(row) is None
        assert check._cause(row) == "recheck_projection"
    for observed in ("C.F. " + NUMBER, "IT " + NUMBER, "P.IVA " + INVALID):
        row = _row("test", observed)
        assert not fiscal.measure([row])["unresolved"]
        assert check._cause(row) != "literal_probe"


def _overlays(check, monkeypatch):
    pesaro, grid = check.spacing.SOURCE, "frosinone-listed"
    first, second = _item(pesaro, 93), _item(grid, 19)
    extra = _item("test-private", 1)
    groups = defaultdict(list)
    for item in (first, second):
        for i in range(item["presences"]):
            row = dict(item, record_locator=str(i), identifiers=[], identifier_field_raw=ALPHA[:12]+" "+ALPHA[12:])
            groups[fiscal.key(item)].append(row)
    current = [first, second, extra]
    original = deepcopy(groups)
    monkeypatch.setattr(check.prior, "selected", lambda path: (
        {fiscal.key(i): i for i in current}, deepcopy(original)))
    monkeypatch.setattr(check.spacing, "RECORDS", check._digest(groups[fiscal.key(first)]))
    pin = replace(check.residual.PINS[grid], records=check._digest(groups[fiscal.key(second)]))
    monkeypatch.setitem(check.residual.PINS, grid, pin)
    spacing = check.spacing._overlay(fiscal.key(first), {str(i): (ALPHA, (i,)) for i in range(93)})
    residual = check.residual._overlay({fiscal.key(second): {
        str(i): (("cf", ALPHA), [(1, i)]) for i in range(19)}})
    checks = [({pesaro}, spacing, 93), (set(check.residual.PINS), residual, 19)]
    supplemental = [dict(extra, identifier_field_raw=NUMBER)]
    return current, groups, supplemental, checks


def test_reuse_both_real_overlays_before_main_with_identical_inputs(check, monkeypatch):
    current, groups, supplemental, checks = _overlays(check, monkeypatch)
    before = deepcopy((current, groups, supplemental))
    after, changes = check._groups("synthetic", current, supplemental, checks)
    assert changes.total() == 112 and len(after) == 3
    assert all(r["identifiers"] == [ALPHA] for k in groups for r in after[k])
    original = [r for rows in groups.values() for r in rows]
    national = fiscal.reconcile(["test"], current, original, supplemental, reviews=checks)
    assert national["selected"]["valid_rows"] == 113
    assert national["historical"]["unresolved"] == 112
    pin = check._digest({k: national[k] for k in ("authorities", "selected")})
    monkeypatch.setattr(check, "NATIONAL", pin)
    assert check._national(current, after) == national["selected"]
    assert (current, groups, supplemental) == before
    assert check._groups("synthetic", current, supplemental, checks) == (after, changes)
    modified = deepcopy(after)
    modified[fiscal.key(current[2])][0]["identifier_field_raw"] = INVALID
    with pytest.raises(ValueError):
        check._national(current, modified)


def test_prior_private_pdf_still_requires_the_exact_cell_link(check, monkeypatch):
    import fiscal_pdf_literals

    current, groups, supplemental, checks = _overlays(check, monkeypatch)
    source = check.residual.LIVORNO
    current[-1]["source_key"] = source
    item = current[-1]
    pin = replace(fiscal_pdf_literals.PINS[source], rows=1, shapes=(1, 0, 0))
    monkeypatch.setitem(fiscal_pdf_literals.PINS, source, pin)
    row = dict(item, identifier_field_raw="012", name="SYNTHETIC",
               record_locator=source + "/2026-01-01/1",
               occurrences=[dict(table=1, cells=["012", "SYNTHETIC", "", ""])])
    assert check._groups("synthetic", current, [row], checks)[1].total() == 112
    # Same shape and fiscal aggregate, different physical text.
    row["occurrences"][0]["cells"][0] = "021"
    with pytest.raises(ValueError):
        check._groups("synthetic", current, [row], checks)


@pytest.mark.parametrize("change", ["duplicate", "missing", "unknown", "changed", "overlap", "count", "omit"])
def test_failed_detail_and_overlays_cannot_pass(check, monkeypatch, change):
    current, groups, supplemental, checks = _overlays(check, monkeypatch)
    if change == "duplicate":
        supplemental *= 2
    elif change == "missing":
        supplemental.clear()
    elif change == "unknown":
        supplemental[0]["population_scope"] = "alien"
    elif change == "changed":
        current = list(reversed(current))
    elif change == "overlap":
        supplemental.append(next(iter(groups.values()))[0])
    elif change == "count":
        checks[0] = (*checks[0][:2], 92)
    else:
        checks.pop()
    with pytest.raises(ValueError):
        check._groups("synthetic", current, supplemental, checks)


def _partition(check, monkeypatch):
    """Use invented profiles with the same national totals, never model a real small cell."""
    groups, families = {}, {}

    def add(source, n, raw, family="pdf", *, area=None, role="listed", **extra):
        item = _item(source, n, area or source, role)
        groups[fiscal.key(item)] = [dict(item, identifier_field_raw=raw, identifiers=[], **extra) for _ in range(n)]
        families[source] = family

    pdf, book, band, grid = "caserta-listed", "arezzo-listed", check.residual.BERGAMO, "frosinone-listed"
    add(pdf, 821, "1234")
    add(book, 137, "01234", "workbooks")
    add(band, 48, ALPHA[:-1])
    add(grid, 13, ALPHA[:4] + " " + ALPHA[4:])
    # These are deliberately artificial, incompatible with the frozen series.
    expected = [{pdf: [821, 821, {"short_digits": 821}]}, {book: [137, 137, 137]},
                {band: [48, 48, 0, 0, 48], grid: [13, 13, 19, 32, 0]}]
    monkeypatch.setattr(check, "DIAGNOSTICS", check._digest(expected))
    changes = Counter({grid: 19})
    add("one", 200, "123 45678002")
    add("two", 272, "123456789012")
    for i in range(66):
        add(f"other-{i}", 1, "123")
    for family in ("workbooks", "mixed", "tables", "word"):
        add(family, check.REMAINING[family], "01234", family)
    add("no-field", 114, "")
    add("vicenza-observed-20261228", 95, "", role="applicant")
    add("held", 21, "", fiscal_hold="conflict")
    add("invalid", 386, INVALID)
    add("invalid-and-valid", 78, INVALID + " / " + NUMBER)
    add("verona-observed-20261226", 212, "IT" + NUMBER)
    for row in groups[fiscal.key(_item("verona-observed-20261226", 212, "verona-observed-20261226"))]:
        row["identifiers"] = [NUMBER]
    total = fiscal.measure(row for rows in groups.values() for row in rows)
    return groups, changes, families, total


def test_disjoint_partition_side_populations_and_priority(check, monkeypatch, capsys):
    groups, changes, families, total = _partition(check, monkeypatch)
    before = deepcopy(groups)
    monkeypatch.setattr(check, "_families", lambda current: families)
    monkeypatch.setattr(check, "_groups", lambda *args: (groups, changes))
    monkeypatch.setattr(check, "_national", lambda *args: total)
    result = check.review(None, (), (), ())
    assert check.complete(result)
    assert result["literal_probes"] == 200 and result["priority"][0] == ["pdf", "literal_probe"]
    assert result["remaining"]["pdf"] == dict(literal_probe=200, long_digits=272, short_digits=66, pooled=0)
    assert result["separate"] == dict(failed_only=386, failed_with_valid=78, no_column=95, no_field_review=114, held=21)
    assert result["unresolved"] == sum(result["previous"].values()) + sum(
        sum(c.values()) for c in result["remaining"].values())
    assert result["corrections"] == result["writes"] == 0 and result["publication_approved"] is False
    assert (ALPHA not in json.dumps(result) and NUMBER not in json.dumps(result)
            and all(k[2] not in json.dumps(result) for k in groups if k[2].startswith("other-")))
    assert groups == before and not any(capsys.readouterr())


@pytest.mark.parametrize("fail", [False, True])
def test_observer_borrows_verified_groups_and_cannot_replace_the_map(check, monkeypatch, capsys, caplog, fail):
    groups, changes, families, total = _partition(check, monkeypatch)
    monkeypatch.setattr(check, "_families", lambda current: families)
    monkeypatch.setattr(check, "_groups", lambda *args: (groups, changes))
    monkeypatch.setattr(check, "_national", lambda *args: total)
    current, calls = [], []
    expected = check.review(None, current, (), ())

    def observe(selected, rows, report):
        calls.append((selected is current, rows is groups, check.complete(report), report == expected))
        report["remaining"]["word"].clear()
        print("PRIVATE")
        logging.error(NUMBER)
        if fail:
            raise SystemExit(ALPHA)
        return "PRIVATE"

    level = logging.root.manager.disable
    result = check.review(None, current, (), (), inspect_groups=observe)
    assert calls == [(True, True, True, True)]
    assert result == expected and check.complete(result)
    assert logging.root.manager.disable == level and not any(capsys.readouterr()) and not caplog.records


@pytest.mark.parametrize("drift", ["profile", "verona", "overlay", "authority", "hold", "pending", "family"])
def test_profile_overlay_and_observation_drift_are_vetoes(check, monkeypatch, drift):
    groups, changes, families, total = _partition(check, monkeypatch)
    if drift == "profile":
        next(iter(groups.values()))[0]["identifier_field_raw"] = "1234567890123"
    elif drift == "verona":
        next(v for k, v in groups.items() if k[2] == "verona-observed-20261226")[0]["identifiers"] = []
    elif drift == "overlay":
        changes["frosinone-listed"] -= 1
    elif drift == "authority":
        next(iter(groups.values()))[0]["population_scope"] = "changed"
    elif drift == "hold":
        total["held_formula"] += 1
    elif drift == "pending":
        total["unresolved"] -= 1
    else:
        families["one"] = "tables"
    with pytest.raises(ValueError):
        check._classify(groups, changes, families, total)


@pytest.mark.parametrize(("observed", "outside"), [
    ((9, 1, 90), (9, 1, 90)), ((99, 1), (99, 1)), ((56, 44), (1, 40)),
    ((50, 25, 16, 9), (50, 25, 16, 9)), ((50, 40, 10), (50, 1, 9)),
    ((85, 15), (10, 0)), ((19,), (1,)), ((10, 10), (10, 10)), ((20,), (20,)),
])
def test_suppression_protects_small_differences_including_known_profiles(check, observed, outside):
    counts = Counter(dict(zip(check.CAUSES, observed)))
    others = Counter(dict(zip(check.CAUSES, outside)))
    public = check._suppress(counts, others)
    assert sum(public.values()) == counts.total()
    assert all(type(v) is int and (not v or v >= 10) for v in public.values())
    exposed = [k for k in public if k != "pooled"]
    hidden = [k for k, n in counts.items() if n and k not in exposed]
    assert not exposed or len(hidden) != 1
    for source in (counts, others):
        unions = {0}
        for k in exposed:
            unions |= {s + source[k] for s in unions}
        assert all(not 0 < n < 10 and not 0 < source.total() - n < 10 for n in unions if n)
    assert list(public) == list(check._suppress(Counter(dict(reversed(counts.items()))), others))


def _report(check, probe=10):
    groups = {k: Counter(short_digits=n) for k, n in check.REMAINING.items()}
    for k in ("pdf", "workbooks"):
        groups[k]["short_digits"] -= probe
        groups[k]["literal_probe"] += probe
    separate = Counter(failed_only=386, failed_with_valid=78, no_column=95, no_field_review=114, held=21)
    return check._report(separate, groups, groups)


def test_no_cross_format_subtraction_for_hidden_probes(check):
    for n, expected in ((0, 0), (1, None), (9, None), (10, 20)):
        report = _report(check, n)
        assert check.complete(report) and report["literal_probes"] == expected
        if expected is None:
            assert all(k != "literal_probe" for _, k in report["priority"])
            assert report["remaining"]["pdf"] == {"pooled": 538}
    with pytest.raises(ValueError):
        check._suppress(Counter(no_digits=9), Counter(no_digits=10))
    with pytest.raises(ValueError):
        check._suppress(Counter(private=20), Counter())


@pytest.mark.parametrize("path,value", [
    (("status",), "held_privacy"), (("publication_approved",), 0), (("writes",), False),
    (("corrections",), 1), (("prior_job",), 0), (("extra",), "private"),
    (("literal_probes",), 1), (("literal_probes",), None), (("priority",), []),
    (("previous", "pdf_literals"), 822), (("verified_inputs", "it_prefix"), 212.0),
    (("remaining", "word", "short_digits"), 4), (("remaining", "word", "pooled"), False),
    (("remaining", "pdf", "unexpected"), 0), (("remaining", "word"), {"pooled": 9, "no_digits": 89}),
    (("remaining", "mixed"), {"pooled": 10, "no_digits": 9}), (("separate", "held"), 20),
    (("separate", "failed_with_valid"), 0), (("separate", "no_field_review"), 12),
])
def test_closed_report_schema_and_complete_gate(check, path, value):
    report = _report(check)
    parent = report
    for k in path[:-1]:
        parent = parent[k]
    parent[path[-1]] = value
    assert not check.complete(report)
    assert check.complete(_report(check))
    assert not check.complete({}) and not check.complete(None)


@pytest.mark.parametrize("index,stage", list(enumerate(["selection", "evidence", "national", "partition", "privacy"])))
def test_failures_hide_messages_and_partial_results(check, monkeypatch, capsys, caplog, index, stage):
    def refusal(*args):
        print("PRIVATE")
        logging.error(NUMBER)
        raise SystemExit(ALPHA)

    functions = ("_families", "_groups", "_national", "_classify", "_report")
    for i, (name, value) in enumerate(zip(functions, ({}, ({}, {}), {}, ({}, {}, {}), {}), strict=True)):
        monkeypatch.setattr(check, name, refusal if i == index else Mock(return_value=value))
    level = logging.root.manager.disable
    observe = Mock()
    result = check.review("private", [], [], [], inspect_groups=observe)
    observe.assert_not_called()
    assert result == dict(check.FIXED, status="held_" + stage)
    assert not check.complete(result) and not any(capsys.readouterr()) and not caplog.records
    assert logging.root.manager.disable == level


@pytest.mark.parametrize("drift", ["none", "separate", "prior", "bad", "malformed", "extra", "absent", "revision",
                                   "wrong_job", "wrong_repository", "repeated", "suffix", "outside", "other"])
def test_only_the_requested_verified_push_can_reuse_prior_checks(check, monkeypatch, tmp_path, capsys, drift):
    from white_list_archive.semantic.brescia_replay import _residue_map
    ref = "refs/heads/main"
    repo = "colazeta/italian-anti-mafia-whitelist"
    rev = "c" * 40
    path = tmp_path / "event.json"
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=rev, EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    message = "[residue-map] [fiscal-display] [fiscal-inheritance]"
    if drift == "separate":
        message = "[residue-map]"
    if drift in {"absent", "suffix", "repeated"}:
        message = {"absent": "[residue-map]-skip", "suffix": message + " skip[residue-map]",
                   "repeated": message + " [residue-map]"}[drift]
    if drift == "outside":
        monkeypatch.setenv("GITHUB_REF", "refs/heads/another")
    if drift == "wrong_job":
        monkeypatch.setenv("GITHUB_JOB", "fiscal")
    event = dict(after=rev, repository=dict(full_name=repo), ref=ref, head_commit=dict(id=rev, message=message))
    if drift == "revision":
        event["after"] = "b" * 40
    if drift == "wrong_repository":
        event["repository"]["full_name"] = "other"
    if drift == "other":
        event["head_commit"]["message"] = "other"
    path.write_text(json.dumps(event))
    calls = []

    def diagnostic(*args):
        calls.append(args)
        if drift == "bad":
            return {"status": "held_evidence", "context": "PRIVATE"}
        if drift == "malformed":
            return "PRIVATE"
        if drift == "extra":
            return dict(_report(check), unexpected="PRIVATE")
        return _report(check)

    monkeypatch.setattr(check, "review", diagnostic)
    expected_args = (path, [], [], [object()])
    if drift in {"repeated", "suffix", "outside", "wrong_job", "revision", "wrong_repository", "other"}:
        with pytest.raises(SystemExit):
            _residue_map(message, *expected_args, [])
        assert not calls
        return
    failed = _residue_map(message, *expected_args, ["earlier"] if drift == "prior" else [])
    out, err = capsys.readouterr()
    assert "PRIVATE" not in out and not err
    assert (failed == ["residue-map"]) == (drift in {"bad", "malformed", "extra", "prior"})
    assert calls == ([] if drift in {"prior", "absent"} else [expected_args])
    assert ("Fiscal residue map" in out) == (drift != "absent")
