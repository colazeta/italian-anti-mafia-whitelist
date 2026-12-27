"""History invariants; synthetic rows are fixtures, never released source facts."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import subprocess

import pytest
from white_list_archive.publishing.public_history import (
    aggregate_registry, build_history, compare_releases, compare_rows,
    edition_id, empty_history, iso_date, merge_histories,
    validate_history, validate_history_registry, write_history,
)

ROOT = Path(__file__).resolve().parents[1]


def fixture_registry(day="2026-06-01", sha="a" * 64, statuses=("pending", "listed"), parser="1"):
    rows = []
    for i, status in enumerate(statuses, 1):
        rows.append(dict(record_locator=f"fixture:{day}:{i}", source_key="fixture-combined", authority_key="fixture", authority_name="Fixture Prefecture", register_key="fixture-ordinary", register_name="Fixture register", population_scope="listed_and_applicant", reference_date=day, name=f"Synthetic company {i}", identifiers=[f"{i:011d}"], identifier_field_raw=f"{i:011d}", requested_activities=["fixture"], source_status=status, source_row_ordinal=i, source_page_url="https://example.test/page", resource_url="https://example.test/document", capture_sha256=sha, parser_name="fixture_parser", parser_version=parser))
    return reconcile(rows)


def reconcile(rows):
    sources = {}
    for row in rows:
        key = (row['source_key'], row['reference_date'], row['capture_sha256'])
        sources[key] = dict(source_key=key[0], reference_date=key[1], sha256=key[2], document_checked_at="2026-09-15T12:00:00Z")
    return {"records": rows, "meta": {"record_count": len(rows), "source_count": len(sources), "authority_count": len({r['authority_key'] for r in rows}), "register_count": len({r['register_key'] for r in rows}), "authority_counts": dict(Counter(r['authority_key'] for r in rows)), "register_counts": dict(Counter(r['register_key'] for r in rows)), "status_counts": dict(Counter(r['source_status'] for r in rows)), "sources": list(sources.values())}}


def seed():
    return json.loads((ROOT / "data/history/public_history.json").read_text())


def test_frozen_cosenza_counts_and_evidence_reconcile():
    h = seed()
    validate_history(h)
    diff = next(c for c in h['comparisons'] if c['basis'] == 'frozen_observational_diff')
    e = {x['id']: x for x in h['editions']}
    assert (e[diff['before_id']]['total'], e[diff['after_id']]['total']) == (1327, 1334)
    assert (diff['added'], diff['disappeared'], diff['common'], diff['content_changed'], diff['status_changed']) == (21, 14, 1313, 66, 55)
    assert sum(diff['transition_counts'].values()) == 55
    assert all(x['evidence'] for x in e.values())


def test_bundle_capture_identity_keeps_history_sha_contract_and_comparisons():
    digest_a, digest_b = "b" * 64, "c" * 64
    previous = fixture_registry("2026-06-01", f"bundle:{digest_a}")
    current = fixture_registry("2026-07-01", f"bundle:{digest_b}", ("listed", "listed", "pending"))
    aggregated = aggregate_registry(previous)
    assert aggregated["editions"][0]["document_sha256"] == digest_a
    validate_history_registry(aggregated, previous)
    compared = compare_releases(previous, current)
    assert compared["comparisons"][0]["common"] == 2
    assert compared["comparisons"][0]["added"] == 1


def test_malformed_bundle_capture_identity_fails_closed():
    with pytest.raises(ValueError, match="Invalid public capture content identity"):
        aggregate_registry(fixture_registry(sha="bundle:not-a-sha256"))


def test_repeating_an_edition_is_idempotent_but_keeps_new_checks():
    reg = fixture_registry()
    h = aggregate_registry(reg)
    assert merge_histories(h, h) == merge_histories(h)
    reg['meta']['sources'][0]['document_checked_at'] = '2026-09-16T12:00:00Z'
    joined = build_history(reg, h)
    assert len(joined['editions']) == 1 and len(joined['checks']) == 2
    assert not joined['comparisons']


def test_fingerprint_ignores_order_whitespace_and_physical_row_movement():
    a = fixture_registry()
    b = deepcopy(a)
    b['records'].reverse()
    b['records'][0]['name'] += '  '
    b['records'][0]['source_fields'] = {'physical_locator': 'p9:r200'}
    assert aggregate_registry(a)['editions'][0]['data_fingerprint'] == aggregate_registry(b)['editions'][0]['data_fingerprint']
    b['records'][0]['source_fields']['notes'] = ['A new source note']
    assert aggregate_registry(a)['editions'][0]['data_fingerprint'] != aggregate_registry(b)['editions'][0]['data_fingerprint']


def test_parser_revision_is_a_separate_version_not_an_overwrite():
    a = aggregate_registry(fixture_registry())
    b = aggregate_registry(fixture_registry(parser='2'))
    h = merge_histories(a, b)
    assert len(h['editions']) == 2
    assert len({e['document_sha256'] for e in h['editions']}) == 1
    assert not h['comparisons']


def test_safe_observational_deltas_reconcile():
    a = fixture_registry()
    b = fixture_registry('2026-07-01', 'b'*64, ('listed','listed','pending'))
    h = compare_releases(a,b)
    c = h['comparisons'][0]
    assert (c['added'],c['disappeared'],c['common'],c['content_changed'],c['status_changed']) == (1,0,2,1,1)
    assert c['transition_counts'] == {'pending->listed':1}
    assert len(merge_histories(h,h)['comparisons']) == 1


@pytest.mark.parametrize('problem', ['missing','duplicate','changed_bundle','name_conflict'])
def test_identity_uncertainty_never_becomes_complete_entrances_or_exits(problem):
    a = fixture_registry()['records']
    b = fixture_registry('2026-07-01','b'*64)['records']
    if problem == 'missing': b[0]['identifiers'] = []
    if problem == 'duplicate': b[1]['identifiers'] = b[0]['identifiers']
    if problem == 'changed_bundle': b[0]['identifiers'].append('99999999999')
    if problem == 'name_conflict': b[0]['name'] = 'Another legal identity'
    c = compare_rows(a,b,'a','b')
    assert c['added'] is None and c['disappeared'] is None
    assert c['unresolved_before'] + c['unresolved_after'] > 0


def test_different_registers_are_not_comparable():
    a = fixture_registry()
    b = fixture_registry('2026-07-01','b'*64)
    for r in b['records']: r['register_key'] = 'fixture-special'
    b = reconcile(b['records'])
    assert not compare_releases(a,b)['comparisons']


@pytest.mark.parametrize('raw', ['', '2026', '2026-02-30', '03/08/2026', '2026-08'])
def test_unknown_dates_do_not_use_capture_time(raw):
    assert iso_date(raw) is None
    h = aggregate_registry(fixture_registry(day=raw))
    assert h['editions'][0]['reference_date'] is None
    assert h['editions'][0]['reference_date_raw'] == raw


def test_partial_history_preserves_absent_scopes_and_does_not_zero_fill():
    old = seed()
    h = build_history(fixture_registry(),old)
    assert {e['authority_key'] for e in h['editions']} >= {'fixture','cosenza'}
    assert len(h['comparisons']) == len(old['comparisons'])


def test_conflicting_same_revision_fails_without_mutating_input():
    a = aggregate_registry(fixture_registry())
    saved = deepcopy(a)
    b = deepcopy(a)
    b['editions'][0]['data_fingerprint'] = 'c'*64
    with pytest.raises(ValueError,match='Same bytes/parser'):
        merge_histories(a,b)
    assert a == saved


@pytest.mark.parametrize('location',['edition','check','comparison'])
def test_closed_contract_rejects_unapproved_fields(location):
    h=seed()
    key={'edition':'editions','check':'checks','comparison':'comparisons'}[location]
    h[key][0]['private_information']='never publish'
    with pytest.raises(ValueError,match='[Uu]napproved|Invalid'):
        validate_history(h)


def test_current_registry_must_reconcile_and_full_rows_never_enter_history(tmp_path):
    reg=fixture_registry();h=build_history(reg,empty_history())
    validate_history_registry(h,reg)
    output=tmp_path/'history.json';write_history(output,h)
    content=output.read_text()
    assert 'Synthetic company' not in content and '00000000001' not in content
    h['editions'][0]['total'] += 1
    with pytest.raises(ValueError):validate_history_registry(h,reg)


def test_optional_previous_release_network_failure_is_explicit(monkeypatch,capsys):
    import white_list_archive.publishing.public_history as m
    def fail(*args,**kwargs):raise OSError('test-only unavailable')
    monkeypatch.setattr(m,'urlopen',fail)
    assert m.fetch_previous_public() == (None,None)
    assert 'no missing comparison is filled with zero' in capsys.readouterr().out


def test_js_history_invariants():
    subprocess.run(['node','--test','tests/public_history.test.cjs'],cwd=ROOT,check=True)


def test_independent_public_history_updates_converge_without_duplicate_editions():
    """Two releases start from the same ledger and retry after a competing append."""
    base = empty_history()
    first = build_history(fixture_registry(), base)
    second = build_history(fixture_registry("2026-07-01", "b" * 64), base)

    combined = merge_histories(first, second)
    validate_history(combined)
    assert len(combined["editions"]) == 2
    assert {row["id"] for row in combined["editions"]} == {
        first["editions"][0]["id"], second["editions"][0]["id"]
    }
    assert combined == merge_histories(second, first)
    assert merge_histories(combined, first, second) == combined
    assert merge_histories(combined, empty_history()) == combined
    assert base == empty_history()


def test_history_delivery_routes(tmp_path):
    import os
    import sys

    remote = tmp_path / "remote"
    checkout = tmp_path / "checkout"
    def git(*args, cwd=checkout):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()

    git("init", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    git("clone", str(remote), str(checkout), cwd=tmp_path)
    ledger = "data/history/public_history.json"
    target = checkout / ledger
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(empty_history()))
    git("add", ledger)
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "seed")
    git("push", "origin", "HEAD:main")
    release = tmp_path / "release.json"
    summary = tmp_path / "summary"
    first = build_history(fixture_registry(), empty_history())
    second = build_history(fixture_registry("2026-07-01", "b" * 64), empty_history())

    def deliver(history, run, via_pr):
        release.write_text(json.dumps(history))
        env = dict(os.environ, GITHUB_ACTIONS="true", GITHUB_RUN_ID=str(run),
                   GITHUB_RUN_ATTEMPT="1", GITHUB_STEP_SUMMARY=str(summary),
                   HISTORY_VIA_PR=via_pr, INCOMING_HISTORY=str(release),
                   PYTHONPATH=str(ROOT / "src"),
                   PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
        subprocess.run(["bash", str(ROOT / "scripts/persist_public_history.sh")],
                       env=env, cwd=checkout, check=True)

    def read(ref):
        return json.loads(git("show", f"{ref}:{ledger}", cwd=remote))

    deliver(first, 1, "false")
    assert read("main") == first
    deliver(first, 2, "true")
    assert not summary.exists()
    hook = remote / "hooks/update"
    hook.write_text('#!/bin/sh\ntest "$1" != refs/heads/main\n')
    hook.chmod(0o755)
    deliver(second, 3, "false")
    deliver(second, 4, "true")
    assert read("main") == first
    for run in (3, 4):
        branch = f"history/pending-{run}-1"
        assert read(branch) == merge_histories(first, second)
        assert git("diff", "--name-only", "main", branch, cwd=remote) == ledger
        assert git("rev-parse", branch, cwd=remote) in summary.read_text()
