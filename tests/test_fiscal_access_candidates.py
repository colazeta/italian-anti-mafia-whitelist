"""Private dossier control with synthetic observations on public series metadata."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
import logging
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from test_fiscal_minimal_review import number, population
from test_fiscal_access_sources import national

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import fiscal_access_candidates as audit


AREA = "la-spezia"
SOURCE = "la-spezia-listed-observed-20261226"
EXPECTED = dict(status="compared", rows=1362, isolated=1178, inputs=38, verified_series=11,
                coverage=dict(position_and_role=1178, same_pair=1178, explicit_form=1178,
                              corporate_form=1178, fiscal_heading=1178, event_date=1178,
                              literal_status=0, joint_documentary=1178, joint_with_status=0),
                publication_approved=False, recoverable_cards=None)


def coordinates(area, role, n):
    app = role == "applicant"
    return {
        "la-spezia": (0, 1, n+2),
        "latina": (int(app), n+1),
        "mantova": (0, n+17),
        "monza-e-della-brianza": (0, n, 101.25),
        "sondrio": (1 if app else 2, n+2),
        "varese": (2, n+1, 2),
        "vicenza": (0, 1, n+1),
    }[area]


def metadata(current):
    minimal = {"series": {}}
    for s in current:
        if s["source_key"] in audit.prior.TARGETS:
            label = "documented_listing" if s["population_scope"] == "listed" else "documented_request"
            minimal["series"][s["source_key"]] = dict(date=s["reference_date"], cells={label: s["presences"]})
    return minimal


@pytest.fixture
def staged(national, monkeypatch):
    inputs, current, supplement, seen = national
    for v in supplement:
        v["name"] = v["name"].replace("Fixture", "Impresa Prova")
    def read(parts, selected):
        area = selected["listed"]["authority_key"]
        seen.append(area)
        for i, v in enumerate(supplement):
            if v["authority_key"] == area:
                role = v["population_scope"]
                point = coordinates(area, role, i)
                yield audit.sources._Trace(role, (v["name"], v["identifier_field_raw"]), (point,), True, True)
    for area in audit.sources.READERS:
        monkeypatch.setitem(audit.sources.READERS, area, read)
    monkeypatch.setattr(audit, "ANCHOR", audit._digest(EXPECTED))
    monkeypatch.setattr(audit.dossier, "_products", lambda *a: {"series": []})
    monkeypatch.setattr(audit.dossier.mixed, "_load", lambda path: metadata(current))
    return inputs, current, supplement, seen


def make(i, name=None, points=None):
    item = audit.sources._Trace("listed", (name or f"Impresa Prova {i:03d} Srl", number(i)),
                               points or ((0, 1, i+2),), True, True)
    return audit._Observation(SOURCE, item, audit.sources._fields(item), True)


def target():
    return {s["source_key"]: s for area in audit.sources.READERS for s in audit.depth.groups(area)
            if s["source_key"] in audit.prior.TARGETS}


def test_one_pass_original_report_national_vetoes_and_no_data_egress(staged, capsys):
    inputs, current, supplement, seen = staged
    before = deepcopy(supplement)
    base, result = audit.run(inputs, "synthetic", current, list(reversed(supplement)))
    assert base == EXPECTED and audit.complete(result)
    assert Counter(seen) == Counter({k: 1 for k in audit.sources.READERS})
    assert not inputs._plan and not inputs._copies
    assert (result["rows"], result["isolated"], result["minimal_rows"]) == (1362, 1178, 5360)
    assert result["coverage"]["also_explicit_status"] in (None, 0)
    assert result["publication_approved"] is False and result["writes"] == 0
    assert result["recoverable_cards"] is result["decision_only_cards"] is None
    assert supplement == before
    assert not any(v in json.dumps(result) for v in (number(200), "Impresa", *audit.sources.READERS))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("drift", ["earlier", "input", "changed", "source", "multiplicity",
                                   "products", "national", "screen", "suppression"])
def test_error_paths_close_inputs_without_partial_release(staged, drift, monkeypatch, capsys):
    inputs, current, supplement, seen = staged

    def fail(*args):
        print(number(300))
        logging.error(number(300))
        raise ValueError("Untrusted raw row")

    if drift == "earlier":
        monkeypatch.setattr(audit, "ANCHOR", "0"*64)
    elif drift == "input":
        inputs._copies.pop(next(iter(inputs._copies)))
    elif drift == "changed":
        supplement[0]["reference_date"] = "1900-01-01"
    elif drift == "source":
        monkeypatch.setitem(audit.sources.READERS, AREA, fail)
    elif drift == "multiplicity":
        original = audit.sources.READERS[AREA]

        def extra(*args):
            items = list(original(*args))
            return items + [items[0]]

        monkeypatch.setitem(audit.sources.READERS, AREA, extra)
    elif drift == "products":
        monkeypatch.setattr(audit.dossier, "_products", fail)
    elif drift == "national":
        monkeypatch.setattr(audit, "_vetoes", fail)
    elif drift == "screen":
        monkeypatch.setattr(audit, "_screen", fail)
    else:
        monkeypatch.setattr(audit, "_coverage", fail)
    base, result = audit.run(inputs, "synthetic", current, supplement)
    assert result["status"].startswith("held_") and not audit.complete(result)
    assert "coverage" not in result and not inputs._copies and not inputs._plan
    assert not any(v in json.dumps((base, result)) for v in (number(300), "Untrusted", "Impresa"))
    if drift in {"products", "national", "screen", "suppression", "earlier"}:
        assert base == EXPECTED
    if drift == "source":
        assert len(seen) == 6 and base["status"] == "held_sources"
    assert capsys.readouterr() == ("", "")


def test_corporate_form_alone_does_not_confirm_a_releasable_name():
    protected = make(0, "Esempio Fittizio Srl")
    assert protected.fields["corporate_form"]
    _, _, result = audit._screen(target(), [protected], set())[0]
    assert not result["name_retained"] and not result["private_review"]


@pytest.mark.parametrize("n,expected", [(1, 0), (9, 0), (10, 10), (55, 55), (56, 0), (65, 65)])
def test_private_rehearsal_suppresses_small_series_and_complement(n, expected):
    rows = [make(i, points=((0, 1, i+2), (0, 2, i+2))) for i in range(65)]
    veto = {number(i) for i in range(n, 65)}
    profiles = audit._screen(target(), rows, veto)
    assert sum(p["before_group_check"] for _, _, p in profiles) == n
    assert sum(p["private_review"] for _, _, p in profiles) == expected
    assert len(profiles) == len(rows) == 65


@pytest.mark.parametrize("kind", ["role", "position", "number", "duplicate_position", "fields"])
def test_unbound_observation_does_not_consume_a_minimal_unit(kind):
    rows = [make(0), make(1)]
    bad = rows[1]
    if kind == "role":
        bad = replace(bad, trace=replace(bad.trace, role="applicant"))
    elif kind == "position":
        bad = replace(bad, trace=replace(bad.trace, positions=((0, 1, 1),)))
    elif kind == "number":
        bad = replace(bad, trace=replace(bad.trace, pair=(bad.trace.pair[0], number(0))))
    elif kind == "duplicate_position":
        bad = replace(bad, trace=replace(bad.trace, positions=rows[0].trace.positions))
    else:
        bad = replace(bad, fields=dict(bad.fields, same_pair=False))
    with pytest.raises(ValueError):
        audit._screen(target(), [rows[0], bad], set())


def test_national_name_stems_and_the_actual_final_index_are_additional_vetoes():
    observations = [make(i) for i in range(1178)]
    groups = {i: [dict(name="Outside")] for i in range(188)}
    groups[0] = [dict(name=v.trace.pair[0]) for v in observations]
    groups[1] = [dict(name="Different")] * (85088-1178-186)
    groups[1][0] = dict(name="IMPRESA PROVA 002 S.P.A.")
    cards = [dict(name="Distinct", identifier="", **{key: f"Impresa Prova {i:03d} Srl"})
             for i, key in enumerate(("source_name", "previous_name", "abbreviation"), 3)]
    cards += [dict(name="Impresa Prova 006 Spa", identifier=number(7),
                   source_codes=[dict(value=number(8))])]
    original = deepcopy(cards)
    conflicts = audit._vetoes(target(), observations, groups, dict(series=[dict(rows=cards)]))
    assert conflicts == {number(i) for i in range(2, 9)} and cards == original
    with pytest.raises(ValueError):
        audit._vetoes(target(), observations[:-1], groups, dict(series=[]))


@pytest.mark.parametrize("drift", ["role", "edition", "url", "minimal", "present", "missing", "duplicate"])
def test_all_areas_and_both_roles_must_remain_exactly_the_selected_metadata(population, drift):
    current, _, _ = population
    minimal = metadata(current)
    index = dict(series=[])
    assert audit._targets(current, minimal, index) == target()
    src = next(s for s in current if s["source_key"] == SOURCE)
    if drift == "role":
        src["population_scope"] = "applicant"
    elif drift == "edition":
        src["date_basis"] = "edition"
    elif drift == "url":
        src["source_url"] += "/later"
    elif drift == "minimal":
        minimal["series"][SOURCE]["cells"] = {"documented_request": 65}
    elif drift == "present":
        index["series"].append(dict(authority=AREA, key="another"))
    elif drift == "missing":
        current.remove(src)
    else:
        current.append(src)
    with pytest.raises(ValueError):
        audit._targets(current, minimal, index)


def test_manifest_and_digest_only_paths_are_distinct():
    inputs = audit.sources.Inputs(None)
    inputs._copies = dict.fromkeys(inputs._plan, (b"synthetic",))
    for area in audit.sources.READERS:
        assert audit._receipts(inputs, area) is (area != "latina")
    key, _ = audit.sources._plans("latina")[0]
    del inputs._copies[key]
    with pytest.raises(ValueError):
        audit._receipts(inputs, "latina")


def test_a_longer_public_label_cannot_recover_the_missing_capture_receipt():
    records = []
    items = target()
    source = next(k for k, s in items.items() if s["authority_key"] == "latina" and s["population_scope"] == "listed")
    for i in range(30):
        item = make(i, points=((0, i+1),))
        records.append(replace(item, source=source, checked_manifest=False))
    statuses = [profile for _, _, profile in audit._screen(items, records, set())]
    assert all(v["name_screen"] and not v["private_review"] for v in statuses)
    records[0] = replace(records[0], checked_manifest=True)
    with pytest.raises(ValueError):
        audit._screen(items, records, set())


def _profiles(positive, *, visible=600):
    keys = list(audit.prior.TARGETS)
    records = []
    for i in range(1178):
        earlier = dict(same_pair=True, corporate_form=True, joint_with_status=False,
                       example=i < visible, hidden=i < 3)
        new = dict.fromkeys(audit.METRICS, False)
        new["private_review"] = i in positive
        records.append((keys[i % len(keys)], earlier, new))
    return records, dict(same_pair=1178, corporate_form=1178, joint_with_status=0, example=visible, hidden=None)


def test_cannot_recover_a_suppressed_prior_field_or_a_small_cross_cell():
    records, previous = _profiles(set(range(602)))
    result = audit._coverage(records, set(), previous)
    assert "hidden" not in result and result["private_review"] is None
    # Both margins are large and far apart, but the overlap is a small positive cell.
    records, previous = _profiles({1, *range(700, 1000)})
    assert audit._coverage(records, set(), previous)["private_review"] is None
    records, previous = _profiles(set(range(200)))
    assert audit._coverage(records, set(), previous)["private_review"] == 200
    with pytest.raises(ValueError):
        audit._coverage(records[:-1], set(), previous)


def test_previously_masked_series_cannot_be_isolated_by_the_new_checks():
    a, b, c = list(audit.prior.TARGETS)[:3]
    records, previous = _profiles(set(range(25)), visible=1178)
    records = [(a if i < 25 else b if i < 55 else c, prior, trial)
               for i, (_, prior, trial) in enumerate(records)]
    assert audit._coverage(records, set(), previous)["private_review"] == 25
    assert audit._coverage(records, {a, b}, previous)["private_review"] is None


@pytest.mark.parametrize("bad", [True, -1, 3, 1177, 916, 146, 1179, "42"])
def test_job_contract_rejects_small_or_unsafe_counts(bad):
    report = dict(audit.FIXED, status="compared", rows=1362, isolated=1178, verified_series=11,
                  inputs=38, national_rows=85088, index_rows=79728, minimal_rows=5360,
                  coverage=dict.fromkeys(audit.METRICS))
    assert audit.complete(report)
    assert not audit.complete(dict(report, individual="other"))
    assert not audit.complete(dict(report, publication_approved=True))
    assert not audit.complete(dict(report, writes=1))
    report["coverage"]["private_review"] = bad
    assert not audit.complete(report)


@pytest.mark.parametrize("area,role,bad", [
    ("la-spezia", "listed", (0, 0, 2)),
    ("latina", "applicant", (0, 2)),
    ("mantova", "applicant", (0, 16)),
    ("monza-e-della-brianza", "listed", (0, 1, float("nan"))),
    ("sondrio", "applicant", (2, 2)),
    ("varese", "listed", (12, 1, 2)),
    ("vicenza", "listed", (0, 1, 2.5)),
])
def test_location_is_a_real_physical_coordinate_in_the_correct_input(area, role, bad):
    trace = replace(make(1).trace, role=role, positions=(coordinates(area, role, 2),))
    audit._location(area, trace)
    with pytest.raises(ValueError):
        audit._location(area, replace(trace, positions=(bad,)))


@pytest.mark.parametrize("case", ["missing", "duplicate", "fragment", "after", "ref", "repository", "good"])
def test_protected_candidates_require_the_same_source_check(tmp_path, monkeypatch, case):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    repo = "colazeta/italian-anti-mafia-whitelist"
    rev = "c"*40
    message = "[access-sources] [access-candidates]"
    if case == "missing":
        message = "[access-candidates]"
    if case == "duplicate":
        message += " [access-sources]"
    if case == "fragment":
        message += " serial[access-candidates]"
    event = tmp_path / "push.json"
    event.write_text(json.dumps(dict(after="d"*40 if case == "after" else rev,
                                     repository={"full_name": "other" if case == "repository" else repo},
                                     ref="other" if case == "ref" else "refs/heads/main",
                                     head_commit={"id": rev, "message": message})))
    for k, v in dict(EVENT_NAME="push", REF="refs/heads/main", SHA=rev, JOB="protected-pairs",
                     REPOSITORY=repo, EVENT_PATH=str(event)).items():
        monkeypatch.setenv("GITHUB_"+k, v)
    if case != "good":
        with pytest.raises(SystemExit, match="Unverified"):
            runner._field_source(None)
    else:
        store = object()
        source, markers = runner._field_source(store)
        assert markers == message.split() and source._store is store and len(source._plan) == 38
        source.close()


@pytest.mark.parametrize("base,detail", [(True, True), (True, False), (False, True), (False, False)])
def test_candidates_share_inputs_and_cannot_exempt_a_veto(monkeypatch, capsys, base, detail):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    source = object()
    report = dict(audit.FIXED, status="compared", rows=1362, isolated=1178, verified_series=11,
                  inputs=38, national_rows=85088, index_rows=79728, minimal_rows=5360,
                  coverage=dict.fromkeys(audit.METRICS))
    if not detail:
        report["other"] = "NO RECORDS"
    args = (Path("registry.json"), [], [])
    with patch.object(audit, "run", return_value=(dict(EXPECTED, publication_approved=not base), report)) as check, \
            patch.object(audit.sources, "run", side_effect=AssertionError("second pass")):
        errors = runner._field_checks(["[access-sources]", "[access-candidates]"], source, None, *args)
        check.assert_called_once_with(source, *args)
    assert ("access-sources" in errors) != base
    assert ("access-candidates" in errors) != detail
    text = capsys.readouterr().out
    assert "NO RECORDS" not in text and "Access sources" in text and "Access candidates" in text
    assert ("unverified" not in text) == detail
