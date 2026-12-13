"""Private, aggregate checks for the Taranto HTML pair."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from test_release_readiness import _taranto_census_fixture
from test_taranto_html import _cfg
from white_list_archive.acquisition import release_readiness as ready, taranto_field_review as review
from white_list_archive.publishing import public_national_registry as registry
from white_list_archive.publishing.publication_handoff import records_digest


def parsed(tmp_path, population="listed", edit=lambda x: x):
    kind = "listed" if population == "listed" else "applicants"
    raw = (edit(_taranto_census_fixture(population)) +
           "<p>Ultimo aggiornamento 7 settembre 2026</p>").encode()
    cfg = {**_cfg(kind), "parser": "taranto_html_" + kind, "expected_source_rows": 1,
           "sha256": hashlib.sha256(raw).hexdigest()}
    path = tmp_path / "source.html"
    path.write_bytes(raw)
    cells = ready.taranto_evidence_rows(path, population)
    records = registry._parse_source(path, cfg).records
    cfg["semantic_sha256"] = registry._semantic_digest(records)
    return cfg, cells, records, raw


@pytest.mark.parametrize("pop", ["listed", "applicant"])
def test_dates_raw_values_remain_unrepaired_and_all_fields_are_checked(tmp_path, pop):
    cfg, cells, records, _ = parsed(tmp_path, pop, lambda x: x.replace(
        "01/09/2026", "31/02/2026").replace("01234567890", "0123456789"))
    counts, _ = review.reconcile(cells, records, cfg)
    assert counts["malformed_rows"] == counts["raw_only_short_numeric_rows"] == 1
    assert counts["section_count"] == 1
    assert not records[0]["primary_date"] and records[0]["identifiers"] == []
    for field in records[0]:
        value = records[0][field]
        replacement = {str: "unexpected", int: 2, list: ["changed"], dict: {}}[type(value)]
        damaged = {**records[0], field: replacement}
        with pytest.raises(ValueError):
            review.reconcile(cells, [damaged], cfg)
    with pytest.raises(ValueError):
        review.reconcile(cells, records, {**cfg, "source_key": "unknown"})


def test_comparison_respects_multiplicity_and_separates_raw_new_contexts(tmp_path):
    cfg, cells, rows, _ = parsed(tmp_path, edit=lambda x: x.replace(
        "01234567890", "0123456789").replace("01/09/2026", "1/9/26"))
    _, old = review.reconcile(cells, rows, cfg)
    copy = {**rows[0], "record_locator": "taranto-listed:2026-09-07:2", "source_row_ordinal": 2}
    _, current = review.reconcile(cells * 2, rows + [copy], cfg)
    delta = review.compare(current, old)
    assert delta["same_substantive_rows"] == delta["current_unmatched_rows"] == 1
    assert delta["prior_unmatched_rows"] == 0
    assert delta["new_malformed_contexts"] == delta["new_raw_only_contexts"] == 1
    assert delta.keys() <= review.COUNTERS


def test_private_tokens_and_arbitrary_diagnostics_cannot_escape(tmp_path):
    cfg, cells, rows, _ = parsed(tmp_path, edit=lambda x: x.replace(
        "01234567890", "RSSMRA80A01L049X").replace("EXAMPLE COMPANY",
        "EXAMPLE COMPANY XYZABC80A01L049X private@example.test"))
    counts, seen = review.reconcile(cells, rows, cfg)
    assert counts["identifier_shape_rows"] == counts["structured_16_rows"] == 1
    assert counts["other_field_shape_rows"] == counts["email_shape_rows"] == 1
    assert all(v == 0 for k, v in review.compare(seen, seen).items() if k.startswith("new_"))
    source = {"taranto_field_counts": {**counts, "unexpected": 999, "raw": cells,
              "checked_rows": True, "blank_office_rows": -1, "new_identifier_shapes": "private"}}
    summary = ready.public_summary({"kind": "test", "results": [
        {"authority_key": "taranto", "status": "review_metadata_ready", "sources": [source]}]})
    safe = summary["results"][0]["sources"][0]["taranto_field_counts"]
    assert safe["identifier_shape_rows"] == 1
    assert not {"checked_rows", "unexpected", "raw", "blank_office_rows", "new_identifier_shapes"} & safe.keys()
    assert not any(token in json.dumps(summary) for token in ("RSSMRA", "XYZABC", "EXAMPLE", "private@"))


@pytest.mark.parametrize("population", ["listed", "applicant"])
def test_archive_baseline_replay_and_comparison_fail_closed(tmp_path, population, monkeypatch):
    cfg, cells, records, raw = parsed(tmp_path, population)
    key = cfg["source_key"]
    pin = dict(sha256=cfg["sha256"], reference_date=cfg["reference_date"],
               records_sha256=records_digest(records), count=1)
    request = {"config": {"sources": [cfg]}, "changes": {key: pin}}
    captured_at = "2026-12-11T21:00:00Z"
    store = SimpleNamespace(read_digest_verified=lambda sha: raw)
    new = raw.replace(b"7 settembre", b"11 dicembre")
    sha = hashlib.sha256(new).hexdigest()
    job = {"source_key": key, "config": cfg,
           "captures": {"primary": {"url": cfg["resource_url"], "state": {"sha256": sha}}}}
    monkeypatch.setattr(ready.transform, "_verified_capture", lambda store, entry: (
        {"sha256": sha, "byte_size": len(new), "captured_at": captured_at}, {}, new))
    latest = ready.inspect_job(job, object())
    assert "prior_rows" not in latest["taranto_field_counts"]
    result = ready.inspect_job(job, store, prior_request=request)
    assert not result["publication_approved"]
    counts = result["taranto_field_counts"]
    assert counts["same_substantive_rows"] == counts["prior_rows"] == counts["checked_rows"] == 1
    assert counts.keys() <= review.COUNTERS
    assert result["reference_date"] == "2026-12-11"
    assert result["previous_reference_date"] == "2026-09-07"
    for field in ("records_sha256", "count", "reference_date", "sha256"):
        broken = {**request, "changes": {key: {**pin, field: "wrong"}}}
        with pytest.raises(ValueError):
            ready.inspect_job(job, store, prior_request=broken)
    with pytest.raises(ValueError):
        review.prior_evidence(SimpleNamespace(read_digest_verified=lambda _: new), cfg, request, captured_at)


@pytest.mark.parametrize("event", ["push", "workflow_run"])
def test_comparison_requires_both_populations_and_private_readback(tmp_path, monkeypatch, capsys, event):
    from white_list_archive.acquisition import dec10_candidate_readback as trigger
    from white_list_archive.storage import evidence

    state = tmp_path / "input.json"
    state.write_text("{}")
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: object())
    monkeypatch.setattr(evidence, "client_for", lambda _: object())
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *_: object())
    monkeypatch.setattr(ready, "frozen_biella_jobs", lambda *_: [])
    monkeypatch.setattr(trigger, "selected_from_environment", lambda *, marker: event == "push" and marker == review.MARKER)
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("ROBOT_STATE_REVISION", "a" * 40)
    from pathlib import Path
    old = json.loads(Path("data/publication/archive_replay_requests/taranto-2026-11-06.json").read_bytes())
    jobs = [{"source_key": cfg["source_key"], "config": cfg,
             "captures": {"primary": {"state": {"sha256": "e"*64}}}} for cfg in old["config"]["sources"]]
    monkeypatch.setattr(review, "prior_request", lambda job: old)
    monkeypatch.setattr(ready.transform, "select_reviewed_jobs", lambda *a, **k: (jobs, []))
    saved = []
    monkeypatch.setattr(ready.transform, "persist_operational_report", lambda _, r: saved.append(r))

    def inspect(job, store, prior_request):
        assert job["source_key"] in prior_request["changes"]
        return {"source_key": job["source_key"], "status": "source_candidate_requires_review",
                "taranto_field_counts": {"prior_rows": 1}, "publication_approved": False}

    monkeypatch.setattr(ready, "inspect_job", inspect)
    args = ["--state", str(state), "--source-config", str(state)]
    assert ready.main(args) == 0
    assert saved[-1]["taranto_comparison_revision"] == "a" * 40
    assert json.loads(capsys.readouterr().out)["approvals"] == 0
    if event == "workflow_run":
        monkeypatch.setattr(ready, "inspect_job", lambda *a, **k: {
            "status": "source_candidate_requires_review", "publication_approved": False})
        assert ready.main(args) == 1
        return
    jobs.pop()
    assert ready.main(args) == 1
    assert saved[-1]["results"][2]["status"] == "incomplete_population_inputs"


def test_correcting_one_malformed_date_leaves_the_other_context_unchanged(tmp_path):
    def edit(x):
        return x.replace("01/09/2026", "31/02/2026").replace("01/09/2027", "31/02/2027")

    def occurrences(change):
        cfg, cells, rows, _ = parsed(tmp_path, edit=change)
        return review.reconcile(cells, rows, cfg)[1]

    both = occurrences(edit)
    assert both["malformed_contexts"].total() == 2
    for wrong, fixed in (("31/02/2026", "01/09/2026"), ("31/02/2027", "01/09/2027")):
        one = occurrences(lambda x: edit(x).replace(wrong, fixed))
        assert review.compare(one, both)["new_malformed_contexts"] == 0
        assert review.compare(both, one)["new_malformed_contexts"] == 1
    swapped = occurrences(lambda x: edit(x).replace("31/02/2026", "31/02/2027"))
    assert review.compare(swapped, both)["new_malformed_contexts"] == 1


def test_changed_pair_requires_both_roles_and_ignores_checks_without_new_bytes():
    jobs = [{'source_key': 'taranto-'+role, 'config': {'authority_key': 'taranto', 'sha256': 'a'*64},
             'captures': {'primary': {'state': {'sha256': 'a'*64}}}} for role in ['listed', 'applicants']]
    assert not review.changed_pair(jobs)
    jobs[0]['captures']['primary']['state']['sha256'] = 'b'*64
    assert not review.changed_pair(jobs[:1])
    assert review.changed_pair(jobs)
    assert not review.changed_pair(jobs+[jobs[0]])


def test_comparison_resolves_selected_fulfilled_inputs_only():
    from pathlib import Path
    from white_list_archive.acquisition.replay_queue import pending
    root = Path('data/publication')
    monitor = json.loads(Path('data/monitoring/national_coverage.json').read_bytes())
    rows = next(r for r in monitor['prefectures'] if r['authority_key'] == 'taranto')['selected_public_sources']
    active = pending(root)
    for path in (root/'archive_replay_requests').glob('*.json'):
        if path in active:
            continue
        req = json.loads(path.read_bytes())
        for cfg in req['config']['sources']:
            if cfg['authority_key'] != 'taranto' or not any(
                    r['source_key'] == cfg['source_key'] and r['sha256'] == cfg['sha256'] for r in rows):
                continue
            job = {'source_key': cfg['source_key'], 'config': cfg}
            assert review.prior_request(job) == req
            with pytest.raises(ValueError):
                review.prior_request({**job, 'config': {**cfg, 'sha256': 'f'*64}})
