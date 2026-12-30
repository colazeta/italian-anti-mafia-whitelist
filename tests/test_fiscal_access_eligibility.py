"""No private inputs. Use only synthetic observations and published metadata."""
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
from test_fiscal_access_candidates import EXPECTED, coordinates, metadata, staged, target

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import fiscal_access_eligibility as proof

audit = proof.candidates
SOURCES = dict(EXPECTED, coverage=dict(
    position_and_role=1178, same_pair=1178, explicit_form=1086, corporate_form=915,
    fiscal_heading=None, event_date=None, literal_status=181, joint_documentary=None, joint_with_status=143))
CANDIDATES = dict(audit.FIXED, status="compared", rows=1362, isolated=1178, verified_series=11,
                  inputs=38, national_rows=85088, index_rows=79728, minimal_rows=5360,
                  coverage=dict(private_review=None, name_retained=572, name_screen=None,
                                national_and_index_clear=None, before_group_check=None, also_explicit_status=43))
WHOLE = dict(status="compared", checked=43, isolated=1178, rights_review=None,
             publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0,
             technical_scope="whole")


def test_only_the_two_complete_suppressed_aggregates_are_pinned():
    assert audit.complete(CANDIDATES)
    assert audit._digest(SOURCES) == audit.ANCHOR
    assert audit._digest(CANDIDATES) == proof.ANCHOR
    changed = dict(CANDIDATES, coverage=dict(CANDIDATES["coverage"], name_retained=570))
    assert audit.complete(changed)
    with pytest.raises(ValueError):
        proof.assess(changed, *([None] * 8))


def test_reviewed_editions_and_supplements_do_not_cover_the_target_series():
    # Test the repository decisions here. The protected pass needs no file access.
    catalog = proof.company_index
    targets = target()
    for trial, _ in catalog.reviews().values():
        assert not targets.keys() & json.loads(trial.read_bytes())["changes"].keys()
    terms = set(targets) | {s["sha256"] for s in targets.values()}
    for path in catalog.ROOT.rglob("*.json"):
        body = path.read_text()
        assert not any(token in body for token in terms)


def _receipt(area):
    return all(isinstance(k, tuple) for k, _ in audit.sources._plans(area))


def _choose(rows):
    # Synthetic distribution, unrelated to the protected geographic allocation.
    counts = Counter(r["source_key"] for r in rows[184:])
    return next(s["source_key"] for s in rows[184:] if counts[s["source_key"]] >= 70
                and s["population_scope"] == "listed" and _receipt(s["authority_key"]))


@pytest.fixture(scope="module")
def sample():
    targets = target()
    rows = []
    for key, s in targets.items():
        for _ in range(s["presences"]):
            i = len(rows)
            rows.append(dict(s, name=f"Impresa Prova {i} Srl", identifier_field_raw=number(i)))
    chosen = _choose(rows)
    observed = []
    selected = 0
    for i, row in enumerate(rows):
        if i < 184:
            continue
        key, area, role = row["source_key"], row["authority_key"], row["population_scope"]
        status = key == chosen and selected < 43
        selected += int(status)
        trace = audit.sources._Trace(role, (row["name"], row["identifier_field_raw"]),
                                     (coordinates(area, role, i),), True, True, status)
        observed.append(audit._Observation(key, trace, audit.sources._fields(trace), _receipt(area)))
    included = []
    profiles = audit._screen(targets, observed, set(), included_items=included)
    old = audit.sources._coverage([(v.source, v.fields) for v in observed], set())
    report = dict(CANDIDATES, coverage=audit._coverage(profiles, set(), old))
    assert audit.complete(report) and report["coverage"]["also_explicit_status"] == len(included) == 43
    return dict(report=report, targets=targets, minimal=metadata(targets.values()), supplement=rows,
                observations=observed, profiles=profiles, included=included, vetoes=set(), masked=set())


@pytest.fixture
def case(sample, monkeypatch):
    monkeypatch.setattr(proof, "ANCHOR", audit._digest(sample["report"]))
    return deepcopy(sample)


def test_the_exact_subset_is_independent_of_order_and_creates_no_card(case, capsys):
    for k in ("observations", "profiles", "supplement", "included"):
        case[k].reverse()
    before = deepcopy(case)
    out = proof.assess(**case)
    assert proof.complete(out) and out == WHOLE
    assert case == before
    assert not any(v in json.dumps(out) for v in (number(400), "Impresa", *audit.sources.READERS))
    assert capsys.readouterr() == ("", "")


def _change(case, old, updated):
    for key in ("observations", "included"):
        case[key][case[key].index(old)] = updated


def test_repeated_physical_rows_cost_one_unit(case):
    item = case["included"][0]
    point = coordinates(case["targets"][item.source]["authority_key"], item.trace.role, 9000)
    _change(case, item, replace(item, trace=replace(item.trace, positions=(*item.trace.positions, point))))
    assert proof.assess(**case) == WHOLE


@pytest.mark.parametrize("flag", ["private_review", "before_group_check", "also_explicit_status"])
def test_independent_group_counts_must_agree_even_when_the_earlier_margin_was_hidden(case, flag):
    profile = next(p for _, _, p in case["profiles"] if p["also_explicit_status"])
    profile[flag] = False
    with pytest.raises(ValueError):
        proof.assess(**case)


@pytest.mark.parametrize("kind", ["swap", "copy", "duplicate", "omitted", "other_role", "receipt", "veto",
                                  "lost_position", "shared_position", "header", "day", "blank_status", "flag",
                                  "conflicting_text", "name", "extra", "removed", "renamed", "wrong_series",
                                  "supplement_duplicate", "numerical", "no_profiles", "misallocated"])
def test_same_size_substitutions_missing_evidence_and_unexpected_fields_fail(case, kind):
    item, other = case["included"][:2]
    peers = case["included"]
    trace = item.trace
    row = next(r for r in case["supplement"] if r["identifier_field_raw"] == trace.pair[1])
    if kind == "swap":
        peers[0] = next(v for v in case["observations"] if v.source == item.source and v not in peers)
    elif kind == "copy":
        peers[0] = replace(item)
    elif kind == "duplicate":
        peers[0] = other
    elif kind == "omitted":
        peers.pop()
    elif kind == "other_role":
        _change(case, item, replace(item, trace=replace(trace, role="applicant")))
    elif kind == "receipt":
        _change(case, item, replace(item, checked_manifest=False))
    elif kind == "flag":
        _change(case, item, replace(item, trace=replace(trace, literal_status=1)))
    elif kind == "veto":
        case["vetoes"].add(trace.pair[1])
    elif kind in ("lost_position", "shared_position"):
        positions = () if kind == "lost_position" else other.trace.positions
        _change(case, item, replace(item, trace=replace(trace, positions=positions)))
    elif kind in ("header", "day", "blank_status", "conflicting_text"):
        key = dict(header="fiscal_heading", day="event_date", blank_status="literal_status",
                   conflicting_text="same_text")[kind]
        _change(case, item, replace(item, trace=replace(trace, **{key: False})))
    elif kind == "name":
        row["name"] = "Impresa Prova LEGALE RAPPRESENTANTE Srl"
        _change(case, item, replace(item, trace=replace(trace, pair=(row["name"], trace.pair[1]))))
    elif kind == "extra":
        row["personal_note"] = "not in scope"
    elif kind == "removed":
        case["supplement"].remove(row)
    elif kind == "renamed":
        row["name"] += " "
    elif kind == "wrong_series":
        row["source_key"] = "different"
    elif kind == "supplement_duplicate":
        case["supplement"].append(row)
    elif kind == "numerical":
        _change(case, item, replace(item, fields=dict(item.fields, literal_status=1)))
    elif kind == "no_profiles":
        case["profiles"].pop()
    else:
        pos = next(i for i, (_, _, p) in enumerate(case["profiles"]) if p["also_explicit_status"])
        _, fields, status = case["profiles"][pos]
        case["profiles"][pos] = (next(k for k in case["targets"] if k != item.source), fields, status)
    with pytest.raises(ValueError):
        proof.assess(**case)


@pytest.mark.parametrize("kind", ["changed_date", "untrusted_link", "role", "stale", "partial", "approved",
                                  "correction", "minimal", "wrong_day", "extra_cell"])
def test_current_approval_and_edition_boundaries_are_mandatory(case, kind, monkeypatch):
    key = case["included"][0].source
    source = case["targets"][key]
    cell = case["minimal"]["series"][key]
    if kind == "changed_date":
        source["date_basis"] = "edition"
    elif kind == "untrusted_link":
        source["source_url"] += "?extra"
    elif kind == "role":
        source["population_scope"] = "applicant"
    elif kind == "stale":
        monkeypatch.setattr(proof.company_index, "SUPERSEDED", frozenset({key}))
    elif kind == "partial":
        monkeypatch.setitem(proof.company_index.PARTIAL_APPROVED, "fixture", ("digest", {key: 0}))
    elif kind == "approved":
        monkeypatch.setitem(proof.depth.PDF_SERIES, key, ())
    elif kind == "correction":
        monkeypatch.setattr(proof.structural_rows, "correction", lambda s: int(s == source))
    elif kind == "minimal":
        cell["cells"] = {"withheld": source["presences"]}
    elif kind == "wrong_day":
        cell["date"] = "1900-01-01"
    else:
        cell["note"] = "unexpected"
    with pytest.raises(ValueError):
        proof.assess(**case)


@pytest.mark.parametrize("n,expected", [(0, True), (1, False), (9, False), (10, True), (55, True),
                                        (56, False), (64, False), (65, True)])
def test_safe_broader_group_does_not_prove_a_safe_subset(n, expected):
    total = Counter(a=65)
    assert audit.prior._safe(65, 65)
    assert proof._balanced(total, total, total, total, Counter(a=n), set()) is expected


@pytest.mark.parametrize("unsafe", ["isolated", "private", "joint"])
def test_small_difference_with_the_prior_groups_blocks_the_whole_scope(unsafe):
    groups = {k: Counter(a=65, b=70) for k in ("isolated", "private", "joint")}
    groups[unsafe]["a"] = 30
    if unsafe == "isolated":
        groups.update(private=Counter(a=23, b=70), joint=Counter(a=23, b=70))
    assert not proof._balanced(Counter(a=65, b=70), **groups, debits=Counter(a=23, b=20), masked=set())


def test_previously_masked_series_cannot_be_recovered_by_subtraction():
    total, hidden = Counter(a=23, b=40), {"a", "b"}
    for n in (Counter(a=10), Counter(a=23, b=20)):
        assert proof._balanced(total, total, total, total, n, set())
        assert not proof._balanced(total, total, total, total, n, hidden)
    assert proof._balanced(total, total, total, total, Counter(a=10, b=20), hidden)
    with pytest.raises(ValueError):
        proof._balanced(total, total, total, total, Counter(a=24, b=19), hidden)


def test_identical_aggregates_can_hide_a_small_source_split(case):
    observations = case["observations"]
    first = case["included"][0]
    other = next(v for v in observations if v.source != first.source and v.checked_manifest)
    for item in (first, other):
        trace = replace(item.trace, literal_status=not item.trace.literal_status)
        observations[observations.index(item)] = replace(item, trace=trace, fields=audit.sources._fields(trace))
    case["included"] = []
    case["profiles"] = audit._screen(case["targets"], observations, set(), included_items=case["included"])
    old = audit.sources._coverage([(v.source, v.fields) for v in observations], set())
    assert audit._coverage(case["profiles"], set(), old) == case["report"]["coverage"]
    out = proof.assess(**case)
    assert proof.complete(out) and out == dict(WHOLE, technical_scope=None)


@pytest.mark.parametrize("word", ["Ritiro", "Rettifica", "Sospeso", "Opposizione", "Scaduta"])
def test_never_trim_a_possible_qualification_or_release_a_remainder(case, word):
    item = case["included"][0]
    name = f"Impresa {word} Srl"
    assert audit.dossier._privacy(name)
    row = next(r for r in case["supplement"] if r["identifier_field_raw"] == item.trace.pair[1])
    row["name"] = name
    _change(case, item, replace(item, trace=replace(item.trace, pair=(name, item.trace.pair[1]))))
    out = proof.assess(**case)
    assert proof.complete(out) and out == dict(WHOLE, technical_scope=None)
    assert word not in json.dumps(out)


@pytest.mark.parametrize("key,bad", [("status", "held"), ("checked", 42), ("isolated", 1178.0),
                                     ("rights_review", False), ("decision_only_cards", 0), ("writes", False),
                                     ("publication_approved", 0), ("publication_approved", True),
                                     ("technical_scope", "partial"), ("technical_scope", True),
                                     ("recoverable_cards", 43), ("detail", {})])
def test_the_job_must_never_log_partial_or_enriched_results(key, bad):
    assert not proof.complete(dict(WHOLE, **{key: bad}))
    assert not proof.complete({k: v for k, v in WHOLE.items() if k != "technical_scope"})
    assert not proof.complete(None)


@pytest.mark.parametrize("mode", ["audit", "measure", "deliver", "failure"])
def test_one_pass_original_receipts_and_reports_are_preserved(staged, monkeypatch, capsys, mode):
    inputs, current, supplement, seen = staged
    chosen = _choose(supplement)
    positive = {r["identifier_field_raw"] for r in [r for r in supplement[184:] if r["source_key"] == chosen][:43]}
    reader = next(iter(audit.sources.READERS.values()))

    def read(*args):
        for trace in reader(*args):
            yield replace(trace, literal_status=trace.pair[1] in positive)

    for area in audit.sources.READERS:
        monkeypatch.setitem(audit.sources.READERS, area, read)
    base = dict(EXPECTED, coverage=dict(EXPECTED["coverage"], literal_status=43, joint_with_status=43))
    report = dict(CANDIDATES, coverage=dict(private_review=1054, name_retained=1178, name_screen=1178,
                                            national_and_index_clear=1178, before_group_check=1054,
                                            also_explicit_status=43))
    monkeypatch.setattr(audit, "ANCHOR", audit._digest(base))
    monkeypatch.setattr(proof, "ANCHOR", audit._digest(report))
    rows = [dict(name=r["name"], authority=r["authority_name"], role=r["population_scope"],
                 observed_on=r["reference_date"], source_url=r["source_url"])
            for r in supplement if r["identifier_field_raw"] in positive]
    expected = proof.companies.encode(dict(schema_version=1, observations=sorted(rows, key=proof.companies.encode)))
    receipt = dict(count=43, bytes=len(expected), sha256=proof.companies.digest(expected))
    extra, projection, calls = {}, {}, []

    def accept(body, summary):
        assert type(body) is bytes and body == expected and summary == receipt
        calls.append(True)
        summary["extra"] = "not for reporting"
        if mode == "failure":
            print("PRIVATE")
            logging.error("PRIVATE")
            raise SystemExit("PRIVATE")

    options = {} if mode == "audit" else {"projection": projection}
    if mode in {"deliver", "failure"}:
        options["on_projection"] = accept
    before = deepcopy(supplement)
    with patch.object(audit.dossier, "_products", wraps=audit.dossier._products) as products:
        prior, actual = audit.run(inputs, "synthetic", current, supplement, eligibility=extra, **options)
    assert prior == base and actual == report
    assert proof.complete(extra) and extra == WHOLE
    assert calls == ([True] if mode in {"deliver", "failure"} else [])
    assert projection == {"audit": {}, "failure": {"status": "held"}}.get(mode, receipt)
    assert proof.complete_projection(projection) is (mode in {"measure", "deliver"})
    assert products.call_count == 1 and Counter(seen) == Counter({k: 1 for k in audit.sources.READERS})
    assert not inputs._plan and not inputs._copies
    assert before == supplement and capsys.readouterr() == ("", "")


def test_projection_requires_unambiguous_origin_for_all_eleven_inputs(case, population):
    current, *_ = population
    checked = proof.assess(**case)
    included = case["included"]
    body, receipt = proof._project(checked, current, case["targets"], included)
    assert proof.complete_projection(receipt)
    assert (body, receipt) == proof._project(checked, current, case["targets"], included[::-1])
    unused = next(s for k, s in case["targets"].items() if k != included[0].source)
    i = next(i for i, src in enumerate(current) if src["source_key"] not in case["targets"])
    current[i] = dict(unused, source_key=current[i]["source_key"])
    with pytest.raises(ValueError):
        proof._project(checked, current, case["targets"], included)


@pytest.mark.parametrize("change", [dict(count=42), dict(count=43.0), dict(bytes=True), dict(bytes=0),
                                     dict(sha256="0"*63), dict(sha256="x"*64), dict(detail={}),
                                     dict(publication_approved=True)])
def test_only_the_whole_payload_receipt_can_be_reported(change):
    assert not proof.complete_projection({**dict(count=43, bytes=12345, sha256="a"*64), **change})


@pytest.mark.parametrize("invalid", ["alias", "missing_eligibility", "missing_projection", "stale"])
def test_handoff_requires_separate_empty_outputs(monkeypatch, invalid, capsys):
    source = audit.sources.Inputs(None)
    eligibility = None if invalid == "missing_eligibility" else {}
    projection = {"alias": eligibility, "missing_projection": None, "stale": {"status": "held"}}.get(invalid, {})
    monkeypatch.setattr(audit, "_read", lambda *_: pytest.fail("unexpected private input"))
    _, report = audit.run(source, None, None, None, eligibility=eligibility, projection=projection,
                          on_projection=lambda *_: pytest.fail("unexpected handoff"))
    assert not audit.complete(report) and not source._plan and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("kind", ["old_source", "old_candidates", "failure", "unsafe", "masked", "disabled"])
def test_failure_never_exports_an_observation_or_replaces_either_previous_audit(case, monkeypatch, capsys, kind):
    inputs = audit.sources.Inputs(None)
    extra = {}
    monkeypatch.setattr(audit, "_read", lambda *a: (SOURCES, (case["observations"], set())))
    monkeypatch.setattr(audit.dossier, "_products", lambda *a: {"series": []})
    monkeypatch.setattr(audit.dossier.mixed, "_load", lambda path: case["minimal"])
    monkeypatch.setattr(audit, "_targets", lambda *a: case["targets"])
    monkeypatch.setattr(audit.prior, "_groups", lambda *a: {})
    monkeypatch.setattr(audit, "_vetoes", lambda *a: set())
    monkeypatch.setattr(audit, "_coverage", lambda *a: case["report"]["coverage"])
    if kind == "old_source":
        monkeypatch.setattr(audit, "ANCHOR", "0" * 64)
    elif kind == "old_candidates":
        monkeypatch.setattr(proof, "ANCHOR", "0" * 64)
    elif kind == "failure":
        def fail(*args):
            print(number(300))
            logging.error(number(300))
            raise SystemExit("Private observation")
        monkeypatch.setattr(proof, "assess", fail)
    elif kind == "unsafe":
        monkeypatch.setattr(proof, "assess", lambda *a: dict(WHOLE, detail=number(300)))
    elif kind == "masked":
        monkeypatch.setattr(proof, "assess", lambda *a: dict(WHOLE, technical_scope=None))
    else:
        monkeypatch.setattr(proof, "assess", lambda *a: pytest.fail("unexpected additional audit"))
    projection = {}
    args = {} if kind == "disabled" else dict(eligibility=extra, projection=projection,
                                              on_projection=lambda *_: pytest.fail("unexpected handoff"))
    base, result = audit.run(inputs, "synthetic", [], case["supplement"], **args)
    assert base == SOURCES
    if kind == "old_source":
        assert result["status"] == "held_sources"
    else:
        assert result == case["report"]
    held = {} if kind == "disabled" else {"status": "held"}
    assert extra == (dict(WHOLE, technical_scope=None) if kind == "masked" else held)
    assert proof.complete(extra) is (kind == "masked")
    assert projection == held and not proof.complete_projection(projection)
    assert not inputs._plan and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("scope", ["whole", "masked", "partial", "stale", "malformed"])
def test_protected_read_uses_one_pass_and_only_closed_eligibility(monkeypatch, capsys, scope):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    markers = ["[access-sources]", "[access-candidates]", "[access-eligibility]"]
    source = object()
    seen = []

    def replay(inputs, path, current, supplement, *, eligibility):
        assert inputs is source and eligibility == {}
        seen.append(1)
        if scope in ("whole", "malformed", "stale"):
            eligibility.update(WHOLE)
        if scope == "partial":
            eligibility.update(status="partial", text="prohibited")
        if scope == "masked":
            eligibility.update(WHOLE, technical_scope=None)
        return (dict(SOURCES, extra="prohibited") if scope == "malformed" else SOURCES,
                dict(CANDIDATES, extra="prohibited") if scope == "stale" else CANDIDATES)

    monkeypatch.setattr(audit, "run", replay)
    monkeypatch.setattr(audit.sources, "run", lambda *args: pytest.fail("second pass"))
    errors = runner._field_checks(markers, source, None, Path("registry.json"), [], [])
    assert seen == [1]
    result = capsys.readouterr()
    assert not result.err and "prohibited" not in result.out
    logs = [json.loads(x.removeprefix("Access eligibility ")) for x in result.out.splitlines()
            if x.startswith("Access eligibility ")]
    if scope in ("whole", "masked"):
        assert not errors and logs == [dict(WHOLE, technical_scope="whole" if scope == "whole" else None)]
    else:
        assert logs == [dict(status="held")] and "access-eligibility" in errors
        assert ("access-sources" in errors) == (scope == "malformed")
        assert ("access-candidates" in errors) == (scope == "stale")


@pytest.mark.parametrize("case", ["whole", "partial", "alone", "duplicate", "fragment", "other"])
def test_require_all_three_exact_markers(tmp_path, monkeypatch, case):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    repository = "colazeta/italian-anti-mafia-whitelist"
    rev = "b" * 40
    message = "[access-sources] [access-candidates] [access-eligibility]"
    if case == "partial":
        message = "[access-sources] [access-eligibility]"
    if case == "alone":
        message = "[access-eligibility]"
    if case == "duplicate":
        message += " [access-eligibility]"
    if case == "fragment":
        message = message.replace("[access-eligibility]", "pre[access-eligibility]")
    event = tmp_path / "event.json"
    event.write_text(json.dumps(dict(after=rev, ref="refs/heads/main", repository=dict(full_name=repository),
                                     head_commit=dict(id=rev, message=message))))
    for field, value in dict(REPOSITORY=repository, EVENT_NAME="push", REF="refs/heads/main",
                             JOB="fiscal" if case == "other" else "protected-pairs", SHA=rev,
                             EVENT_PATH=str(event)).items():
        monkeypatch.setenv("GITHUB_" + field, value)
    if case == "whole":
        source, markers = runner._field_source(object())
        assert markers == message.split() and len(source._plan) == 38
        source.close()
    else:
        with pytest.raises(SystemExit, match="Unverified"):
            runner._field_source(None)


@pytest.mark.parametrize("flaw", ["none", "stale", "partial", "duplicate", "mismatch", "corrupt", "missing"])
def test_protected_whole_projection_is_retained_once_without_publishing(flaw, monkeypatch, capsys):
    from white_list_archive.semantic import brescia_replay as runner
    from test_recover_five_cells import Store

    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    markers = "[access-sources] [access-candidates] [access-eligibility] [access-projection]".split()
    payload = proof.companies.encode(dict(schema_version=1, observations=[
        dict(name=f"Synthetic Private {n}", role="applicant", authority="Area",
             observed_on="2026-12-26", source_url="https://example.org/") for n in range(43)]))
    receipt = dict(count=43, bytes=len(payload), sha256=proof.companies.digest(payload))
    store = Store()
    seen = []

    def replay(inputs, path, current, supplement, *, eligibility, projection, on_projection):
        seen.append(1)
        eligibility.update(WHOLE)
        if flaw == "partial":
            eligibility["technical_scope"] = None
        projection.update(receipt)
        if flaw != "missing":
            on_projection(payload + (b" " if flaw == "mismatch" else b""), receipt)
        if flaw == "duplicate":
            on_projection(payload, receipt)
        return (dict(SOURCES, unexpected=True) if flaw == "stale" else SOURCES), CANDIDATES

    monkeypatch.setattr(audit, "run", replay)
    if flaw == "corrupt":
        key = f"history/v1/observations/{receipt['sha256']}.json.gz"
        store.bodies[key] = b"bad"
    for attempt in range(2 if flaw == "none" else 1):
        errors = runner._field_checks(markers, None, store, Path("registry.json"), [], [])
        log = capsys.readouterr()
        assert "Synthetic Private" not in repr(log) and not log.err
        result, = [json.loads(x.removeprefix("Access projection ")) for x in log.out.splitlines()
                   if x.startswith("Access projection ")]
        if flaw == "none":
            assert not errors and result == dict(receipt, status="retained_private", reused=bool(attempt),
                                                 publications=0)
            assert len(store.creations) == 1
        else:
            assert "access-projection" in errors and result == {"status": "held"} and not store.creations
    assert len(seen) == attempt + 1


@pytest.mark.parametrize("kind", ["ok", "missing", "duplicate", "mixed", "wrong_push"])
def test_access_projection_requires_exact_protected_opt_in(tmp_path, monkeypatch, kind):
    from white_list_archive.semantic import brescia_replay as runner
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    repository = "colazeta/italian-anti-mafia-whitelist"
    rev, ref = "f"*40, "refs/heads/main"
    message = "[access-sources] [access-candidates] [access-eligibility] [access-projection]"
    if kind == "missing":
        message = message.replace("[access-eligibility] ", "")
    if kind == "duplicate":
        message += " [access-projection]"
    if kind == "mixed":
        message += " [partial-sources]"
    event = tmp_path / "event.json"
    event.write_text(json.dumps(dict(after=rev, ref=ref, repository=dict(full_name=repository),
                                     head_commit=dict(id=rev, message=message))))
    for field, value in dict(REPOSITORY=repository, EVENT_NAME="push", REF=ref, JOB="protected-pairs",
                             SHA="b"*40 if kind == "wrong_push" else rev, EVENT_PATH=str(event)).items():
        monkeypatch.setenv("GITHUB_" + field, value)
    if kind == "ok":
        source, tokens = runner._field_source(object())
        assert tokens == message.split() and len(source._plan) == 38
        source.close()
    else:
        with pytest.raises(SystemExit):
            runner._field_source(None)


def test_vicenza_separate_corroboration_never_upgrades_a_blank_status(case, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_vicenza_sheets as sheets

    base = proof.companies.encode(dict(schema_version=1, observations=[
        dict(proof._origin(case["targets"][item.source]), name=item.trace.pair[0]) for item in case["included"]]))
    monkeypatch.setattr(sheets, "PREVIOUS", proof.companies.digest(base))
    pairs = [item.trace.pair for item in case["observations"] if item.source == sheets.KEY]
    confirmed = set(pairs[:25])
    monkeypatch.setattr(sheets, "_confirmed", lambda *_: confirmed)
    args = [case[k] for k in ("targets", "supplement", "observations", "profiles", "vetoes", "masked")]
    raw, receipt = sheets.project(None, base, [], *args)
    assert receipt["count"] == 68 and sheets.complete(receipt) and not proof.complete_projection(receipt)
    rows = json.loads(raw)["observations"]
    assert {r["name"] for r in rows if r["observed_on"] == "2026-12-28"} == {n for n, _ in confirmed}
    assert all(r.keys() == {"name", "role", "authority", "observed_on", "source_url"} for r in rows)
    assert proof.assess(**case) == WHOLE
    case["masked"].add(sheets.KEY)
    with pytest.raises(ValueError):
        sheets.project(None, base, [], *args)
    case["masked"].clear()
    confirmed.intersection_update(pairs[:9])
    with pytest.raises(ValueError):
        sheets.project(None, base, [], *args)
